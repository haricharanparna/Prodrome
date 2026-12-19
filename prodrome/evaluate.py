"""Metrics: AUROC, AUPRC, sensitivity at fixed specificity, calibration (ECE), patient-level
detection, hours of warning, false alarms per patient-day, and subgroup (fairness) breakdowns."""
import numpy as np
from sklearn.metrics import roc_auc_score, average_precision_score

from .config import EPOCHS_PER_HOUR


def threshold_at_spec(y, s, spec=0.95):
    return float(np.quantile(s[y == 0], spec))


def ece(y, p, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    tot = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (p >= lo) & (p < hi) if hi < 1 else (p >= lo)
        if m.any():
            tot += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(tot)


def epoch_metrics(y, s, thr):
    out = {"AUROC": roc_auc_score(y, s) if len(np.unique(y)) > 1 else np.nan,
           "AUPRC": average_precision_score(y, s) if y.any() else np.nan}
    alert = s >= thr
    out["sensitivity"] = float(alert[y == 1].mean()) if y.any() else np.nan
    out["specificity"] = float((~alert[y == 0]).mean())
    return out


def patient_metrics(idx, s, thr, onset, window_h=12):
    """Detection = any alert in the `window_h` hours before onset; warning = onset - first such alert.
    False alarms counted on never-septic patients, as alert episodes (rising edges) per patient-day."""
    det, lead, fa_eps, fa_days = [], [], 0, 0.0
    for p in np.unique(idx[:, 0]):
        m = idx[:, 0] == p
        t, a = idx[m, 1], s[m] >= thr
        if onset[p] >= 0:
            w = (t >= onset[p] - window_h * EPOCHS_PER_HOUR) & (t < onset[p])
            hit = a & w
            det.append(hit.any())
            if hit.any():
                lead.append((onset[p] - t[hit].min()) / EPOCHS_PER_HOUR)
        else:
            fa_eps += int(a[0]) + int(np.sum(a[1:] & ~a[:-1]))
            fa_days += len(t) / (24 * EPOCHS_PER_HOUR)
    return {"patients_detected": float(np.mean(det)) if det else np.nan,
            "median_hours_warning": float(np.median(lead)) if lead else np.nan,
            "false_alarms_per_patient_day": fa_eps / fa_days if fa_days else np.nan}


def full_report(y, s, idx, onset, thr, p_cal=None):
    r = epoch_metrics(y, s, thr) | patient_metrics(idx, s, thr, onset)
    if p_cal is not None:
        r["ECE"] = ece(y, p_cal)
    return r


def subgroups(demo, idx):
    """Patient-level demographic group labels mapped onto each scored epoch."""
    p = idx[:, 0]
    age, sex, tone = demo["age"][p], demo["sex"][p], demo["skin_tone"][p]
    return {
        "age <50": age < 50, "age 50-75": (age >= 50) & (age <= 75), "age >75": age > 75,
        "sex F": sex == 0, "sex M": sex == 1,
        "skin I-II": tone <= 2, "skin III-IV": (tone >= 3) & (tone <= 4), "skin V-VI": tone >= 5,
    }


def fairness_table(y, s, idx, onset, thr, demo, abstain=None, quality=None):
    rows = {}
    for name, m in subgroups(demo, idx).items():
        if m.sum() < 50:
            continue
        r = epoch_metrics(y[m], s[m], thr) | patient_metrics(idx[m], s[m], thr, onset)
        r["n_patients"] = int(len(np.unique(idx[m, 0])))
        if abstain is not None:
            r["abstain_rate"] = float(abstain[m].mean())
        if quality is not None:
            r["signal_observed"] = float(quality[m].mean())
        rows[name] = r
    return rows
