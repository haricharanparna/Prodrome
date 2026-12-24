"""Phase 3 measures (PHASE3_PLAN.md, 4). Every method goes through the same code.

A *call* is a nurse being asked to look: a new ALERT, or a new REVIEW ("I don't know, please check"). Workload counts
both. Detection counts ALERTs only. The same patient isn't called about again for 4 hours, except that an ALERT may
follow a REVIEW at once.
"""
import numpy as np

QUIET_H = 4
WINDOW_H = 12                                                   # an ALERT this long before onset counts as detected
NEVER = -1


def calls(pid, score, unsure, thr, sustain=1):
    """Per row, in patient and time order: 0 nothing, 1 ALERT, 2 REVIEW. `sustain`: hours in a row above thr."""
    out = np.zeros(len(score), np.int8)
    last_p, last_k, run, alert_k, call_k = -1, -2, 0, -99, -99
    for k in np.flatnonzero(score >= thr).tolist():
        p = pid[k]
        if p != last_p:
            alert_k = call_k = -99
        run = run + 1 if p == last_p and k == last_k + 1 else 1
        last_p, last_k = p, k
        if run < sustain:
            continue
        if unsure[k]:
            if k - call_k >= QUIET_H:
                out[k], call_k = 2, k
        elif k - alert_k >= QUIET_H:
            out[k], alert_k, call_k = 1, k, k
    return out


def per_patient(rows, patients, call):
    """Everything the patient-level results need, one number per patient, so the bootstrap can resample patients."""
    n, pid = len(patients["onset"]), rows["pid"]
    onset = patients["onset"][pid]
    near = (onset >= 0) & (rows["hour"] >= onset - WINDOW_H)
    add = lambda m: np.bincount(pid, m.astype(float), n)
    lead = np.zeros(n)
    np.maximum.at(lead, pid, np.where(near & (call == 1), onset - rows["hour"], 0))
    return {"septic": patients["onset"] >= 0, "never": patients["onset"] == NEVER, "late": patients["onset"] == -2,
            "detected": lead > 0, "flagged": add(near & (call > 0)) > 0, "lead": lead,
            "alerts": add(call == 1), "reviews": add(call == 2), "days": np.bincount(pid, minlength=n) / 24.0}


def summary(pp, w=None):
    """Patient-level results; w = how often each patient was drawn in a bootstrap sample."""
    w = np.ones(len(pp["days"])) if w is None else w
    ws, wn = w * pp["septic"], w * pp["never"]
    days = max((wn * pp["days"]).sum(), 1e-9)
    leads = np.repeat(pp["lead"], (ws * pp["detected"]).astype(int))
    a, r = (wn * pp["alerts"]).sum() / days, (wn * pp["reviews"]).sum() / days
    return {"detected": (ws * pp["detected"]).sum() / max(ws.sum(), 1e-9),
            "detected_or_reviewed": (ws * pp["flagged"]).sum() / max(ws.sum(), 1e-9),
            "median_warning_h": float(np.median(leads)) if len(leads) else np.nan,
            "false_alarms_per_day": a, "reviews_per_day": r, "workload_per_day": a + r}


class Ranking:
    """AUROC and AUPRC of one score, fast to recompute for many patient weightings."""

    def __init__(self, y, s, pid):
        o = np.argsort(-s, kind="stable")
        self.y, self.pid, s = y[o].astype(float), pid[o], s[o]
        self.ends = np.append(np.flatnonzero(np.diff(s)), len(s) - 1)               # tied scores move together

    def __call__(self, w=None):
        w = np.ones(len(self.y)) if w is None else w[self.pid]
        tp, fp = (np.cumsum(w * v)[self.ends] for v in (self.y, 1 - self.y))
        t0, f0 = np.append(0, tp[:-1]), np.append(0, fp[:-1])
        auroc = ((fp - f0) * (tp + t0) / 2).sum() / (tp[-1] * fp[-1])
        return auroc, ((tp - t0) * tp / np.maximum(tp + fp, 1e-12)).sum() / tp[-1]


def calibration(y, p, bins=10):
    """Slope and intercept (1 and 0 are perfect), observed over expected, and ECE in ten equal-sized groups."""
    from sklearn.linear_model import LogisticRegression
    z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    lr = LogisticRegression(C=1e6).fit(z[:, None], y)
    groups = np.array_split(np.argsort(p, kind="stable"), bins)
    return {"slope": float(lr.coef_[0, 0]), "intercept": float(lr.intercept_[0]),
            "observed_over_expected": float(y.mean() / p.mean()),
            "ece": float(sum(len(g) * abs(y[g].mean() - p[g].mean()) for g in groups) / len(y))}


def resamples(hosp, n, seed=0):
    """Bootstrap weights: patients drawn with replacement within each hospital."""
    rng = np.random.default_rng(seed)
    for _ in range(n):
        w = np.zeros(len(hosp))
        for h in np.unique(hosp):
            m = np.flatnonzero(hosp == h)
            w[m] = np.bincount(rng.integers(0, len(m), len(m)), minlength=len(m))
        yield w


def interval(values):
    lo, hi = np.nanpercentile(values, [2.5, 97.5])
    return [float(lo), float(hi)]


def fit_platt(y, logit):
    from sklearn.linear_model import LogisticRegression
    lr = LogisticRegression(C=1e4).fit(logit[:, None], y)
    return float(lr.coef_[0, 0]), float(lr.intercept_[0])


def fit_unsure(y, p, alpha=0.2):
    """'I don't know' limits (split conformal, one per class), as in the model's own calibration."""
    from ..model import ProdromeEnsemble
    return [ProdromeEnsemble._q(p[y == 0], alpha), ProdromeEnsemble._q(1 - p[y == 1], alpha)]


def is_unsure(p, limits, quality, min_quality=0.5):
    """Neither or both answers plausible, or fewer than 2 of the 4 vital signs the dataset records."""
    return (((1 - p) <= limits[1]) == (p <= limits[0])) | (quality < min_quality)


def tune(rows, patients, p, unsure, max_workload, sustains=(1, 2, 3), use=(True, False)):
    """Alert settings with the most septic patients detected (then the earliest warning) whose workload on these
    patients is at most max_workload. 'I don't know' may be switched off if it costs more than it gives."""
    best = None
    grid = np.unique(np.quantile(p, 1 - np.geomspace(0.4, 0.0005, 30)))
    for use_unsure in use:
        u = unsure if use_unsure else np.zeros(len(p), bool)
        for sustain in sustains:
            for thr in grid:
                m = summary(per_patient(rows, patients, calls(rows["pid"], p, u, thr, sustain)))
                key = (m["detected"], np.nan_to_num(m["median_warning_h"]), -m["workload_per_day"])
                if m["workload_per_day"] <= max_workload and (best is None or key > best[0]):
                    best = key, {"threshold": float(thr), "sustain": sustain, "use_unsure": use_unsure}, m
    if best is None:
        raise ValueError("no setting stays within the workload")
    return best[1], best[2]
