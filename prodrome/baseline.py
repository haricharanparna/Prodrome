"""Stage 4: personal baseline + change-point detection for sustained drift from the patient's normal.

Online and causal: at epoch t only data up to t is used, so the same code runs on the gateway.
"""
from collections import deque

import numpy as np
from .config import FEATURES, BASE_FEATURES, DERIVED, POP_PRIOR, SEPSIS_DIRECTION, EPOCHS_PER_HOUR

PRIOR_MU = np.array([POP_PRIOR[f][0] for f in FEATURES])
PRIOR_SD = np.array([POP_PRIOR[f][1] for f in FEATURES])
MAX_COVER = EPOCHS_PER_HOUR      # one reading speaks for at most 1 hour, however long the gap before it (DATA_RULES.md, 1)
DIRECTION = np.array([SEPSIS_DIRECTION[f] for f in FEATURES], dtype=float)


_HR, _TC, _RR = (BASE_FEATURES.index(f) for f in ("hr", "t_core", "resp_rate"))


class DerivedFeatures:
    """Causal features from each patient's recent history (same code offline and on the gateway).
      temp_trend  core temperature slope over the last 2 h, degC per hour
      rr_var      breathing-rate standard deviation over the last 30 min
      rel_tachy   heart rate above what fever alone explains: (HR - usual HR) - 10 bpm x (T - usual T)
    """

    def __init__(self, n_patients, trend_h=2.0, rr_min=30):
        self.tc = deque(maxlen=int(trend_h * EPOCHS_PER_HOUR))
        self.rr = deque(maxlen=max(3, rr_min // 5))
        self.P = n_patients

    def step(self, x, mu_hr, mu_tc, fresh=None):
        """x: (P, n_base) one epoch of measured features (NaN = missing). fresh: which of them are new
        readings; a value carried forward is not a second measurement (default: all measured ones are new)."""
        new = ~np.isnan(x) if fresh is None else fresh & ~np.isnan(x)
        self.tc.append(np.where(new[:, _TC], x[:, _TC], np.nan))
        self.rr.append(np.where(new[:, _RR], x[:, _RR], np.nan))
        out = np.full((self.P, len(DERIVED)), np.nan)
        W = np.array(self.tc)                                    # (k, P)
        if len(W) >= 6:
            t = np.arange(len(W), dtype=float)[:, None] / EPOCHS_PER_HOUR
            m = ~np.isnan(W)
            n = m.sum(0)
            with np.errstate(invalid="ignore", divide="ignore"):
                tb = (t * m).sum(0) / n
                xb = np.where(m, W, 0).sum(0) / n
                num = (m * (t - tb) * (np.where(m, W, 0) - xb)).sum(0)
                den = (m * (t - tb) ** 2).sum(0)
                slope = num / den
            out[:, 0] = np.where(n >= 6, slope, np.nan)
        R = np.array(self.rr)
        if len(R) >= 3:
            with np.errstate(invalid="ignore"):
                ok = (~np.isnan(R)).sum(0) >= 3
                out[:, 1] = np.where(ok, np.nanstd(np.where(np.isnan(R), np.nan, R), axis=0), np.nan) \
                    if ok.any() else np.nan
        out[:, 2] = (x[:, _HR] - mu_hr) - 10.0 * (x[:, _TC] - mu_tc)
        return out


class PersonalBaseline:
    """Per-patient running mean/sd, seeded from population priors and shrunk toward them early on.

    Updates are slow (half-life ~24 h) and paused while the patient is far from baseline,
    so a developing deterioration is not absorbed into "normal".

    Everything runs on time, not on the number of readings: a reading weighs as much as the time since the previous
    reading of the same vital sign (1 h at most), so hourly and 5-minute data learn and drift at the same speed.
    """

    def __init__(self, n_patients, halflife_h=24, prior_weight_h=2, freeze_z=2.5,
                 cusum_k=0.5, cusum_h=8.0, personal=True, free_h=0):
        """free_h: learn from every reading, however unusual, for this many hours after a vital sign's first one.
        personal=False: relative tachycardia uses the population's normal, for the "no baseline" comparison."""
        self.personal = personal
        self.alpha = 1 - 0.5 ** (1 / (halflife_h * EPOCHS_PER_HOUR))
        self.prior_n = prior_weight_h * EPOCHS_PER_HOUR
        self.freeze_z = freeze_z
        self.free = free_h * EPOCHS_PER_HOUR
        self.k, self.h = cusum_k, cusum_h
        P, F = n_patients, len(FEATURES)
        self.mu = np.tile(PRIOR_MU, (P, 1))
        self.var = np.tile((PRIOR_SD * 0.6) ** 2, (P, 1))   # individuals vary less than the population
        self.n = np.zeros((P, F))                           # readings learned from
        self.learned = np.zeros((P, F))                     # time they cover, in epochs
        self.gap = np.full((P, F), np.nan)                  # epochs since the last reading; NaN = none yet
        self.gap_any = np.full(P, np.nan)
        self.age = np.full((P, F), np.nan)                  # epochs since the first reading; NaN = none yet
        self.cusum = np.zeros(P)
        self.last = np.tile(PRIOR_MU, (P, 1))

    def step(self, x, fresh=None):
        """x: (P, F) one epoch, NaN = missing. Returns z (P,F), drift score (P,), cusum (P,).
        fresh: (P, F) which values are new readings (default: every measured one). Only those teach the
        baseline and move the CUSUM, each once, weighted by the time it covers (DATA_RULES.md, 1)."""
        miss = np.isnan(x)
        fresh = ~miss if fresh is None else fresh & ~miss
        self.gap, self.gap_any = self.gap + 1, self.gap_any + 1
        cover = np.where(np.isnan(self.gap), 1.0, np.minimum(self.gap, MAX_COVER))           # a first reading: 1 epoch
        cover_any = np.where(np.isnan(self.gap_any), 1.0, np.minimum(self.gap_any, MAX_COVER))
        self.gap = np.where(fresh, 0.0, self.gap)
        self.age = np.where(fresh & np.isnan(self.age), 0.0, self.age + 1)
        self.gap_any = np.where(fresh.any(1), 0.0, self.gap_any)
        x = np.where(miss, self.last, x)                    # carry forward for scoring only
        self.last = x
        z = (x - self.mu) / np.sqrt(self.var)
        z = np.where(miss, 0.0, np.clip(z, -6, 6))

        # update only with observed, not-extreme values
        upd = fresh & ((np.abs(z) < self.freeze_z) | (self.age < self.free))
        w = np.maximum(1 - (1 - self.alpha) ** cover, cover / (self.learned + cover + self.prior_n))   # fast, then slow
        d = x - self.mu
        self.mu = np.where(upd, self.mu + w * d, self.mu)
        self.var = np.where(upd, (1 - w) * (self.var + w * d ** 2), self.var)
        self.var = np.maximum(self.var, (PRIOR_SD * 0.1) ** 2)
        self.n += upd
        self.learned += upd * cover

        # signed drift in the sepsis direction (temperature counts either way)
        signed = np.where(DIRECTION == 0, np.abs(z), z * DIRECTION)
        drift = signed.mean(1)
        new = np.where(fresh, signed * cover, 0.0).mean(1)                   # each vital sign over its own time
        self.cusum = np.where(fresh.any(1), np.maximum(0, self.cusum + new - self.k * cover_any), self.cusum)
        return z, drift, self.cusum.copy()

    def step_measured(self, x_base, fresh=None):
        """One epoch of measured features only: adds the derived features, then steps.
        Returns (z, drift, cusum, x_full)."""
        if not hasattr(self, "derived"):
            self.derived = DerivedFeatures(self.mu.shape[0])
        fresh = ~np.isnan(x_base) if fresh is None else fresh
        mu = self.mu if self.personal else np.tile(PRIOR_MU, (len(x_base), 1))
        d = self.derived.step(x_base, mu[:, _HR], mu[:, _TC], fresh)
        x = np.concatenate([x_base, d], 1)
        # a derived value is new when a reading behind it is new: temp_trend, rr_var, rel_tachy
        fd = np.stack([fresh[:, _TC], fresh[:, _RR], fresh[:, _HR] | fresh[:, _TC]], 1)
        z, drift, c = self.step(x, np.concatenate([fresh, fd], 1))
        return z, drift, c, x

    def run(self, X, fresh=None):
        """X: (P, T, n_base) measured features (derived ones are added) or (P, T, F) full.
        fresh: same shape as X, True where the value is a new reading (default: wherever there is a value).
        Returns Z (P,T,F), drift (P,T), cusum (P,T), alarm (P,T). Full feature array in self.X_full."""
        P, T, Fin = X.shape
        F = len(FEATURES)
        Z, D, C = np.zeros((P, T, F)), np.zeros((P, T)), np.zeros((P, T))
        self.X_full = np.zeros((P, T, F))
        for t in range(T):
            f = None if fresh is None else fresh[:, t]
            if Fin == len(BASE_FEATURES):
                Z[:, t], D[:, t], C[:, t], self.X_full[:, t] = self.step_measured(X[:, t], f)
            else:
                Z[:, t], D[:, t], C[:, t] = self.step(X[:, t], f)
                self.X_full[:, t] = X[:, t]
        return Z, D, C, C > self.h
