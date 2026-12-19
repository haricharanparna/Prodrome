"""Stage 4: personal baseline + change-point detection for sustained drift from the patient's normal.

Online and causal: at epoch t only data up to t is used, so the same code runs on the gateway.
"""
from collections import deque

import numpy as np
from .config import FEATURES, BASE_FEATURES, DERIVED, POP_PRIOR, SEPSIS_DIRECTION, EPOCHS_PER_HOUR

PRIOR_MU = np.array([POP_PRIOR[f][0] for f in FEATURES])
PRIOR_SD = np.array([POP_PRIOR[f][1] for f in FEATURES])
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

    def step(self, x, mu_hr, mu_tc):
        """x: (P, n_base) one epoch of measured features (NaN = missing)."""
        self.tc.append(x[:, _TC].copy())
        self.rr.append(x[:, _RR].copy())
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
    """

    def __init__(self, n_patients, halflife_h=24, prior_weight_h=2, freeze_z=2.5,
                 cusum_k=0.5, cusum_h=8.0):
        self.alpha = 1 - 0.5 ** (1 / (halflife_h * EPOCHS_PER_HOUR))
        self.prior_n = prior_weight_h * EPOCHS_PER_HOUR
        self.freeze_z = freeze_z
        self.k, self.h = cusum_k, cusum_h
        P, F = n_patients, len(FEATURES)
        self.mu = np.tile(PRIOR_MU, (P, 1))
        self.var = np.tile((PRIOR_SD * 0.6) ** 2, (P, 1))   # individuals vary less than the population
        self.n = np.zeros((P, F))
        self.cusum = np.zeros(P)
        self.last = np.tile(PRIOR_MU, (P, 1))

    def step(self, x):
        """x: (P, F) one epoch, NaN = missing. Returns z (P,F), drift score (P,), cusum (P,)."""
        miss = np.isnan(x)
        x = np.where(miss, self.last, x)                    # carry forward for scoring only
        self.last = x
        z = (x - self.mu) / np.sqrt(self.var)
        z = np.where(miss, 0.0, np.clip(z, -6, 6))

        # update only with observed, not-extreme values
        upd = ~miss & (np.abs(z) < self.freeze_z)
        w = np.maximum(self.alpha, 1.0 / (self.n + 1 + self.prior_n))   # fast at first, then slow
        d = x - self.mu
        self.mu = np.where(upd, self.mu + w * d, self.mu)
        self.var = np.where(upd, (1 - w) * (self.var + w * d ** 2), self.var)
        self.var = np.maximum(self.var, (PRIOR_SD * 0.1) ** 2)
        self.n += upd

        # signed drift in the sepsis direction (temperature counts either way)
        signed = np.where(DIRECTION == 0, np.abs(z), z * DIRECTION)
        drift = signed.mean(1)
        self.cusum = np.maximum(0, self.cusum + drift - self.k)
        return z, drift, self.cusum.copy()

    def step_measured(self, x_base):
        """One epoch of measured features only: adds the derived features, then steps.
        Returns (z, drift, cusum, x_full)."""
        if not hasattr(self, "derived"):
            self.derived = DerivedFeatures(self.mu.shape[0])
        d = self.derived.step(x_base, self.mu[:, _HR], self.mu[:, _TC])
        x = np.concatenate([x_base, d], 1)
        z, drift, c = self.step(x)
        return z, drift, c, x

    def run(self, X):
        """X: (P, T, n_base) measured features (derived ones are added) or (P, T, F) full.
        Returns Z (P,T,F), drift (P,T), cusum (P,T), alarm (P,T). Full feature array in self.X_full."""
        P, T, Fin = X.shape
        F = len(FEATURES)
        Z, D, C = np.zeros((P, T, F)), np.zeros((P, T)), np.zeros((P, T))
        self.X_full = np.zeros((P, T, F))
        for t in range(T):
            if Fin == len(BASE_FEATURES):
                Z[:, t], D[:, t], C[:, t], self.X_full[:, t] = self.step_measured(X[:, t])
            else:
                Z[:, t], D[:, t], C[:, t] = self.step(X[:, t])
                self.X_full[:, t] = X[:, t]
        return Z, D, C, C > self.h
