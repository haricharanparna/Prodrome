"""Metrics: AUROC, AUPRC, sensitivity at fixed specificity, calibration (ECE), patient-level
detection, hours of warning, false alarms per patient-day, and subgroup (fairness) breakdowns."""
import numpy as np
from sklearn.metrics import roc_auc_score, average_precision_score

from .config import EPOCHS_PER_HOUR


NEVER, LATE = -1, -2


def eval_onset(cohort):
    """Onset per patient for patient-level results (DATA_RULES.md, 3): the onset epoch if it falls inside the
    observed record; NEVER if there is none; LATE if it comes after the record ends (left out, but counted)."""
    onset = np.asarray(cohort.onset)
    seen = cohort.y >= 0
    end = np.where(seen.any(1), seen.shape[1] - np.argmax(seen[:, ::-1], 1), 0)      # first epoch after the last label
    return np.where((onset >= 0) & (onset > end), LATE, onset)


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
        elif onset[p] == NEVER:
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


def subjects(cohort):
    """One label per stay saying whose it is (DATA_RULES.md, 5). Without that information every stay is a person."""
    s = cohort.meta.get("subject_ids")
    return np.arange(cohort.n_patients).astype(str) if s is None or len(s) != cohort.n_patients else np.asarray(s).astype(str)


def split_people(cohort, fractions, rng):
    """Random split BY PERSON: all stays of one person land in the same part. The last part takes the rest.
    With one stay per person this is a plain permutation of the stays."""
    who = subjects(cohort)
    people, first, inv = np.unique(who, return_index=True, return_inverse=True)
    rank = np.empty(len(people), int)
    rank[np.argsort(first)] = np.arange(len(people))        # number people in file order
    owner = rank[inv]
    perm = rng.permutation(len(people))
    cuts = np.cumsum([int(f * len(people)) for f in fractions[:-1]])
    order = np.argsort(owner, kind="stable")
    lo, hi = np.searchsorted(owner[order], perm), np.searchsorted(owner[order], perm, side="right")
    return [np.concatenate([order[lo[j]:hi[j]] for j in part]) if len(part) else np.zeros(0, int)
            for part in np.split(np.arange(len(people)), cuts)]


def fingerprint(cohort, *parts):
    """Short code for who is in each part, so a saved model can't be tested on people it was trained on."""
    import hashlib
    who = subjects(cohort)
    text = "|".join(",".join(sorted(set(who[np.asarray(p)]))) for p in parts)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def subgroups(demo, idx):
    """Patient-level demographic group labels mapped onto each scored epoch."""
    p = idx[:, 0]
    age, sex, tone = demo["age"][p], demo["sex"][p], demo["skin_tone"][p]
    return {
        "age <50": age < 50, "age 50-75": (age >= 50) & (age <= 75), "age >75": age > 75,
        "sex F": sex == 0, "sex M": sex == 1,
        "skin I-II": (tone >= 1) & (tone <= 2), "skin III-IV": (tone >= 3) & (tone <= 4), "skin V-VI": tone >= 5,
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
