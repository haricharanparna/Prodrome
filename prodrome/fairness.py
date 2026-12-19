"""Fairness audit: does Prodrome work equally well across skin tone, age and sex?

Everything is summarised per PATIENT first, then compared across groups with bootstrap 95%
confidence intervals (resampling patients). Each group is compared with a reference group, and
a gap is flagged only when its interval excludes zero. Small groups get wide intervals, which
is the honest answer.

Metrics per group
  detection          septic patients with an ALERT in the 12 h before onset
  flagged            septic patients with an ALERT or REVIEW in that window
  hours_warning      median hours from first ALERT to onset (detected patients)
  false_alarms_day   ALERTs per patient-day on never-septic patients
  reviews_day        REVIEW episodes per patient-day (all patients)
  abstain_rate       share of scored windows where the model said "I don't know"
  ppg_rejected       share of epochs whose PPG was rejected for poor quality
  spo2_bias          measured minus true SpO2 (simulator knows the truth) - occult hypoxaemia check
  auroc, ece         window-level discrimination and calibration
"""
import numpy as np
from sklearn.metrics import roc_auc_score

from .config import EPOCHS_PER_HOUR, FEATURES

GROUPINGS = {
    "skin tone": {"I-II": lambda d: d["skin_tone"] <= 2, "III-IV": lambda d: (d["skin_tone"] >= 3) & (d["skin_tone"] <= 4),
                  "V-VI": lambda d: d["skin_tone"] >= 5},
    "age": {"<50": lambda d: d["age"] < 50, "50-75": lambda d: (d["age"] >= 50) & (d["age"] <= 75), ">75": lambda d: d["age"] > 75},
    "sex": {"female": lambda d: d["sex"] == 0, "male": lambda d: d["sex"] == 1},
}
REFERENCE = {"skin tone": "I-II", "age": "50-75", "sex": "female"}

# metric: (higher is better?, how to aggregate per-patient arrays)
METRICS = ["detection", "flagged", "hours_warning", "false_alarms_day", "reviews_day",
           "abstain_rate", "ppg_rejected", "spo2_bias"]
HIGHER_BETTER = {"detection": True, "flagged": True, "hours_warning": True, "false_alarms_day": False,
                 "reviews_day": False, "abstain_rate": False, "ppg_rejected": False, "spo2_bias": None,
                 "auroc": True, "ece": False}


def patient_table(cohort, idx, status, abstain, window_h=12):
    """One row per patient: everything group metrics need, so bootstrapping is cheap."""
    P = cohort.n_patients
    rows = {k: np.full(P, np.nan) for k in ["septic", "detected", "flagged", "lead", "fa", "days",
                                            "rev_eps", "abstain", "windows", "ppg_rej", "spo2_bias"]}
    pidx = idx[:, 0]
    order = np.lexsort((idx[:, 1], pidx))
    idx, status, abstain = idx[order], status[order], abstain[order]
    starts = np.searchsorted(idx[:, 0], np.arange(P))
    ends = np.searchsorted(idx[:, 0], np.arange(P), side="right")
    ppg_col = FEATURES.index("spo2")
    for p in range(P):
        s, e = starts[p], ends[p]
        if s == e:
            continue
        t, st = idx[s:e, 1], status[s:e]
        alert, rev = st == "ALERT", st == "REVIEW"
        on = cohort.onset[p]
        rows["septic"][p] = on >= 0
        rows["windows"][p] = e - s
        rows["abstain"][p] = abstain[s:e].sum()
        rows["days"][p] = (e - s) / (24 * EPOCHS_PER_HOUR)
        rows["rev_eps"][p] = int(rev[0]) + int(np.sum(rev[1:] & ~rev[:-1]))
        if on >= 0:
            w = (t >= on - window_h * EPOCHS_PER_HOUR) & (t < on)
            hit = alert & w
            rows["detected"][p] = hit.any()
            rows["flagged"][p] = ((alert | rev) & w).any()
            rows["lead"][p] = (on - t[hit].min()) / EPOCHS_PER_HOUR if hit.any() else np.nan
            rows["fa"][p] = 0
        else:
            rows["fa"][p] = alert.sum()
        x = cohort.X[p, :, ppg_col]
        rows["ppg_rej"][p] = np.isnan(x).mean()
        ok = ~np.isnan(x)
        if "spo2_true" in cohort.meta and ok.any():
            rows["spo2_bias"][p] = np.mean(x[ok] - cohort.meta["spo2_true"][p][ok])
    return rows


def group_metrics(rows, sel):
    """sel: boolean mask over patients."""
    sep = sel & (rows["septic"] == 1)
    neg = sel & (rows["septic"] == 0)
    seen = sel & (rows["windows"] > 0)
    out = {
        "n_patients": int(seen.sum()), "n_septic": int(sep.sum()),
        "detection": np.nanmean(rows["detected"][sep]) if sep.any() else np.nan,
        "flagged": np.nanmean(rows["flagged"][sep]) if sep.any() else np.nan,
        "hours_warning": np.nanmedian(rows["lead"][sep]) if np.isfinite(rows["lead"][sep]).any() else np.nan,
        "false_alarms_day": rows["fa"][neg].sum() / rows["days"][neg].sum() if neg.any() else np.nan,
        "reviews_day": rows["rev_eps"][seen].sum() / rows["days"][seen].sum() if seen.any() else np.nan,
        "abstain_rate": rows["abstain"][seen].sum() / rows["windows"][seen].sum() if seen.any() else np.nan,
        "ppg_rejected": np.nanmean(rows["ppg_rej"][seen]) if seen.any() else np.nan,
        "spo2_bias": np.nanmean(rows["spo2_bias"][seen]) if seen.any() else np.nan,
    }
    return out


def _window_metrics(y, risk, pidx, patients):
    m = np.isin(pidx, patients)
    yy, rr = y[m], risk[m]
    auc = roc_auc_score(yy, rr) if len(np.unique(yy)) > 1 else np.nan
    bins = np.linspace(0, 1, 11)
    ece = 0.0
    for lo, hi in zip(bins[:-1], bins[1:]):
        b = (rr >= lo) & ((rr < hi) | (hi == 1))
        if b.any():
            ece += b.mean() * abs(yy[b].mean() - rr[b].mean())
    return auc, ece


def audit(cohort, idx, status, abstain, y, risk, n_boot=1000, n_boot_auc=200, seed=0):
    """Full audit. Returns {grouping: {group: {metric: {est, lo, hi}}, ...}, gaps: ...}."""
    rng = np.random.default_rng(seed)
    rows = patient_table(cohort, idx, status, abstain)
    d = cohort.demo
    pidx = idx[:, 0]
    out = {}
    for gname, groups in GROUPINGS.items():
        res, boots = {}, {}
        for name, fn in groups.items():
            members = np.where(fn(d) & (rows["windows"] > 0))[0]
            est = group_metrics(rows, np.isin(np.arange(cohort.n_patients), members))
            auc, ece_v = _window_metrics(y, risk, pidx, members)
            est["auroc"], est["ece"] = auc, ece_v
            # bootstrap patients within the group
            B = {m: [] for m in METRICS}
            for _ in range(n_boot):
                pick = rng.choice(members, len(members), replace=True)
                cnt = np.bincount(pick, minlength=cohort.n_patients)
                w = {k: np.repeat(v, cnt) for k, v in rows.items()}   # resampled patient rows
                g = group_metrics(w, np.ones(len(pick), bool))
                for m in METRICS:
                    B[m].append(g[m])
            B["auroc"], B["ece"] = [], []
            for _ in range(n_boot_auc):
                pick = rng.choice(members, len(members), replace=True)
                a, e = _window_metrics(y, risk, pidx, np.unique(pick))
                B["auroc"].append(a)
                B["ece"].append(e)
            boots[name] = {m: np.array(v, float) for m, v in B.items()}
            res[name] = {"n_patients": est["n_patients"], "n_septic": est["n_septic"]}
            for m in METRICS + ["auroc", "ece"]:
                b = boots[name][m]
                b = b[np.isfinite(b)]
                lo, hi = (np.percentile(b, [2.5, 97.5]) if len(b) > 10 else (np.nan, np.nan))
                res[name][m] = {"est": _num(est[m]), "lo": _num(lo), "hi": _num(hi)}
        # gaps vs reference group: difference of independent bootstraps
        ref = REFERENCE[gname]
        gaps = {}
        for name in groups:
            if name == ref:
                continue
            gaps[name] = {}
            for m in METRICS + ["auroc", "ece"]:
                a, b = boots[name][m], boots[ref][m]
                k = min(len(a), len(b))
                diff = a[:k] - b[:k]
                diff = diff[np.isfinite(diff)]
                est = _sub(res[name][m]["est"], res[ref][m]["est"])
                if len(diff) > 10:
                    lo, hi = np.percentile(diff, [2.5, 97.5])
                    flag = bool(lo > 0 or hi < 0)
                else:
                    lo = hi = np.nan
                    flag = False
                hb = HIGHER_BETTER[m]
                worse = None if (hb is None or est is None) else bool((est < 0) if hb else (est > 0))
                gaps[name][m] = {"diff": est, "lo": _num(lo), "hi": _num(hi), "significant": flag,
                                 "worse": worse}
        out[gname] = {"reference": ref, "groups": res, "gaps": gaps}
    return out


def _num(v):
    v = float(v) if v is not None else np.nan
    return None if not np.isfinite(v) else v


def _sub(a, b):
    return None if a is None or b is None else a - b


LABELS = {"detection": "Septic patients detected", "flagged": "Septic patients alerted or reviewed",
          "hours_warning": "Median hours of warning", "false_alarms_day": "False alarms per patient-day",
          "reviews_day": "Reviews per patient-day", "abstain_rate": "\"I don't know\" rate",
          "ppg_rejected": "PPG rejected for poor quality", "spo2_bias": "SpO2 bias (measured - true)",
          "auroc": "AUROC", "ece": "Calibration error (ECE)"}


def findings(audit_res, sensor_audit=None):
    """Plain-language list of significant gaps, worst first."""
    out = []
    for gname, a in audit_res.items():
        for grp, ms in a["gaps"].items():
            for m, g in ms.items():
                if g["significant"] and g["diff"] is not None:
                    out.append({"grouping": gname, "group": grp, "reference": a["reference"], "metric": m,
                                "diff": g["diff"], "lo": g["lo"], "hi": g["hi"], "worse": g["worse"]})
    out.sort(key=lambda f: (f["worse"] is not True, -abs(f["diff"])))
    return out
