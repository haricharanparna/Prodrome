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
from .evaluate import eval_onset, NEVER, LATE

GROUPINGS = {
    "skin tone": {"I-II": lambda d: (d["skin_tone"] >= 1) & (d["skin_tone"] <= 2), "III-IV": lambda d: (d["skin_tone"] >= 3) & (d["skin_tone"] <= 4),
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
    onset = eval_onset(cohort)                              # late onsets are neither septic nor well here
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
        on = onset[p]
        rows["septic"][p] = np.nan if on == LATE else on >= 0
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
        elif on == NEVER:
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


# ============================================================================ sensor level
SKIN_GROUPS = {"I-II": (1, 2), "III-IV": (3, 4), "V-VI": (5, 6)}


def _ci_mean(x, rng, n_boot=1000):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) == 0:
        return {"est": None, "lo": None, "hi": None, "n": 0}
    b = [rng.choice(x, len(x)).mean() for _ in range(n_boot)]
    return {"est": float(x.mean()), "lo": float(np.percentile(b, 2.5)), "hi": float(np.percentile(b, 97.5)),
            "n": int(len(x))}


def sensor_audit(hrs=(55, 75, 100, 125), motions=(0.0, 0.06, 0.15), seeds=8, n_boot=1000, seed=0, log=None):
    """Optical sensors measured directly on simulated raw signals, per skin tone and movement.
    Camera heart rate (rPPG): how often a reading passes the quality check ('kept'), how accurate
    kept readings are, and how often a WRONG reading is kept (the dangerous case).
    Pulse board: how often it passes, and SpO2 error against the true value."""
    from .simulate import simulate_window
    from .signals import extract_features
    rng = np.random.default_rng(seed)
    rows = []
    for tone in range(1, 7):
        for hr in hrs:
            for m in motions:
                for s in range(seeds):
                    spo2 = float(rng.uniform(88, 99))
                    w = simulate_window(hr=hr, spo2=spo2, skin_tone=tone, motion=m, seed=s * 1000 + tone * 100 + hr)
                    w["missing"] = ["ecg", "acc_x", "acc_y", "acc_z"]
                    f, q = extract_features(w)
                    cam, qc = f.get("hr_camera"), q.get("camera_hr", 0.0)
                    rows.append({"tone": tone, "hr": hr, "motion": m,
                                 "cam_kept": qc >= 0.5, "cam_err": abs(cam - hr) if cam is not None else np.nan,
                                 "ppg_kept": q.get("ppg", 0) >= 0.5,
                                 "spo2_err": (f["spo2"] - spo2) if "spo2" in f else np.nan})
        if log:
            log("sensor audit: skin type %d done" % tone)
    out = {"by_skin": {}, "by_skin_motion": {}, "config": {"hrs": list(hrs), "motions": list(motions), "seeds": seeds}}
    for name, (lo, hi) in SKIN_GROUPS.items():
        sel = [r for r in rows if lo <= r["tone"] <= hi]
        kept = [r for r in sel if r["cam_kept"]]
        out["by_skin"][name] = {
            "camera_kept": _ci_mean([r["cam_kept"] for r in sel], rng, n_boot),
            "camera_within5_when_kept": _ci_mean([r["cam_err"] < 5 for r in kept], rng, n_boot),
            "camera_mae_when_kept": _ci_mean([r["cam_err"] for r in kept], rng, n_boot),
            "camera_wrong_but_kept": _ci_mean([r["cam_kept"] and r["cam_err"] >= 10 for r in sel], rng, n_boot),
            "pulse_kept": _ci_mean([r["ppg_kept"] for r in sel], rng, n_boot),
            "spo2_bias": _ci_mean([r["spo2_err"] for r in sel if r["ppg_kept"]], rng, n_boot),
        }
        for m in motions:
            sm = [r for r in sel if r["motion"] == m]
            km = [r for r in sm if r["cam_kept"]]
            out["by_skin_motion"]["%s|%s" % (name, m)] = {
                "camera_kept": float(np.mean([r["cam_kept"] for r in sm])),
                "camera_sd_when_kept": float(np.std([r["cam_err"] for r in km])) if km else None}
    # per-tone keep rate and error, used to simulate camera heart rate in the system-level audit
    out["per_tone"] = {}
    for tone in range(1, 7):
        for m in motions:
            sm = [r for r in rows if r["tone"] == tone and r["motion"] == m]
            km = [r["cam_err"] for r in sm if r["cam_kept"]]
            out["per_tone"]["%d|%s" % (tone, m)] = {"kept": float(np.mean([r["cam_kept"] for r in sm])),
                                                   "rmse": float(np.sqrt(np.mean(np.square(km)))) if km else 5.0}
    return out


def camera_only_cohort(cohort, per_tone, seed=0):
    """'Pulse board off' scenario: every pulse-board measure is gone, and heart rate comes only from
    the camera, available and accurate per skin tone and movement as measured by sensor_audit."""
    from .config import BASE_FEATURES, GROUPS
    rng = np.random.default_rng(seed)
    X, sqi = cohort.X.copy(), cohort.sqi.copy()
    P, T, _ = X.shape
    hr_true = cohort.meta["hr_true"]
    act = np.nan_to_num(cohort.X[..., BASE_FEATURES.index("activity")], nan=0.2)
    levels = sorted({float(k.split("|")[1]) for k in per_tone})
    lvl = np.array(levels)[np.argmin(np.abs(act[..., None] - np.array(levels)), -1)]   # nearest motion level
    keep = np.zeros((P, T), bool)
    hr_cam = np.full((P, T), np.nan)
    for p in range(P):
        tone = int(cohort.demo["skin_tone"][p])
        for L in levels:
            st = per_tone["%d|%s" % (tone, L)]
            m = lvl[p] == L
            k = m & (rng.random(T) < st["kept"])
            keep[p] |= k
            hr_cam[p, k] = hr_true[p, k] + rng.normal(0, st["rmse"], k.sum())
    for f in GROUPS["pulse"]:
        X[..., BASE_FEATURES.index(f)] = np.nan
    X[..., BASE_FEATURES.index("hr")] = np.where(keep, hr_cam, np.nan)
    sqi[..., 0] = np.where(keep, 0.7, 0.0)
    from .simulate import Cohort
    return Cohort(X, sqi, cohort.y, cohort.onset, cohort.ward, cohort.demo, cohort.site, cohort.meta, cohort.fresh)
