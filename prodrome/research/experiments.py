"""Experiments on simulated patients: compare models, remove ingredients, stress the sensors, check fairness.
Patients used for training, choosing thresholds and testing are always different simulated people."""
import threading

import numpy as np

from ..alerting import policy_metrics
from ..config import EPOCHS_PER_HOUR
from ..evaluate import ece, patient_metrics, threshold_at_spec
from ..model import n_params, skin_band
from ..scores import news2, qsofa, sirs
from ..simulate import CONDITIONS, MEDS
from . import engine as E

MODELS = {"prodrome": "Prodrome (3 transformers)", "member1": "Transformer A alone", "member2": "Transformer B alone", "member3": "Transformer C alone",
          "logistic": "Logistic regression", "forest": "Random forest", "boosting": "Gradient boosting", "news2": "NEWS2", "qsofa": "qSOFA", "sirs": "SIRS"}
ABLATIONS = {"no_personal": "No personal baseline", "no_pulse": "No pulse or oxygen", "no_temp": "No temperature", "no_breath": "No breathing or movement",
             "no_history": "No memory beyond 1 hour", "latest_only": "Latest reading only", "late_fusion": "No joint fusion (average of one-sensor answers)",
             "no_uncertainty": "Never says REVIEW"}
METRICS = {"auroc": "AUROC", "auprc": "AUPRC", "sensitivity": "Sensitivity (recall)", "specificity": "Specificity", "precision": "Precision (PPV)", "npv": "NPV",
           "f1": "F1", "fpr": "False-positive rate", "fnr": "False-negative rate", "brier": "Brier score", "ece": "Calibration error"}
PUBLISHED = {"news2": 5, "qsofa": 2, "sirs": 2}
MIN_GROUP = 20                                              # patients (and 8 with sepsis) before a group is judged


# ------------------------------------------------------------------ metrics with patient-level intervals
def boot_weights(pid, n_boot, seed=0):
    """(n_boot + 1, windows): how often each window counts when whole patients are redrawn. Row 0 is the real sample."""
    people, inv = np.unique(pid, return_inverse=True)
    rng = np.random.default_rng(seed)
    W = np.ones((n_boot + 1, len(people)), np.float32)
    for b in range(n_boot):
        W[b + 1] = np.bincount(rng.integers(0, len(people), len(people)), minlength=len(people))
    return W, inv


def curve_metrics(y, s, thr, W, inv, prob=False):
    """{metric: array over bootstrap rows}; ties in s are handled exactly."""
    vals, vi = np.unique(-np.asarray(s, float), return_inverse=True)
    out = {k: np.full(len(W), np.nan) for k in METRICS}
    on = s >= thr
    for b in range(len(W)):
        w = W[b][inv]
        pos, neg = np.bincount(vi, w * y, len(vals)), np.bincount(vi, w * (1 - y), len(vals))
        P, N = pos.sum(), neg.sum()
        if P == 0 or N == 0:
            continue
        tp, fp = np.cumsum(pos), np.cumsum(neg)
        out["auroc"][b] = float(np.sum(neg * (tp - pos / 2)) / (P * N))
        out["auprc"][b] = float(np.sum(pos * tp / np.maximum(tp + fp, 1e-9)) / P)
        t, f = float(np.sum(w * y * on)), float(np.sum(w * (1 - y) * on))
        out["sensitivity"][b], out["specificity"][b] = t / P, 1 - f / N
        out["fnr"][b], out["fpr"][b] = 1 - t / P, f / N
        out["precision"][b] = t / (t + f) if t + f else np.nan
        out["npv"][b] = (N - f) / max(N - f + P - t, 1e-9)
        out["f1"][b] = 2 * t / (P + t + f)
        if prob:
            out["brier"][b] = float(np.sum(w * (s - y) ** 2) / w.sum())
    if prob:
        out["ece"][0] = ece(y, s)
    return out


def ci(a):
    """[value, low, high]; no interval when too few redraws worked."""
    v, r = a[0], a[1:][np.isfinite(a[1:])]
    if not np.isfinite(v):
        return [None, None, None]
    return [float(v)] + ([float(np.quantile(r, .025)), float(np.quantile(r, .975))] if len(r) >= 20 else [None, None])


def thin(x, y, n=80):
    k = np.unique(np.linspace(0, len(x) - 1, min(n, len(x))).astype(int))
    return [[float(x[i]), float(y[i])] for i in k]


def curves(y, s, prob):
    vals, vi = np.unique(-s, return_inverse=True)
    tp, fp = np.cumsum(np.bincount(vi, y, len(vals))), np.cumsum(np.bincount(vi, 1 - y, len(vals)))
    P, N = tp[-1], fp[-1]
    out = {"roc": [[0.0, 0.0]] + thin(fp / N, tp / P), "pr": thin(tp / P, tp / (tp + fp))}
    if prob:
        cal, edges = [], np.unique(np.quantile(s, np.linspace(0, 1, 11)))
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (s >= lo) & (s <= hi)
            if m.sum() > 20:
                cal.append([float(s[m].mean()), float(y[m].mean()), int(m.sum())])
        out["calibration"] = cal
        pts, prev = np.linspace(.01, .5, 25), P / (P + N)
        nb = lambda t: float((np.sum(y[s >= t]) - np.sum(1 - y[s >= t]) * t / (1 - t)) / len(y))
        out["decision"] = [[float(t), nb(t), float(prev - (1 - prev) * t / (1 - t))] for t in pts]
    return out


# ------------------------------------------------------------------ comparison models
_fitted, _fit_lock = {}, threading.Lock()


def table(xs):
    """All sensors side by side in one row (early fusion): latest values, 1-hour means and the 12-hour averages."""
    from ..config import GROUP_NAMES
    lab = [xs[g][:, -1].numpy() for g in GROUP_NAMES + ["glob"]] + [xs[g].mean(1).numpy() for g in GROUP_NAMES + ["glob"]]
    h = xs["hist"].numpy()
    w = h[..., -1:]
    return np.concatenate(lab + [(h[..., :-1] * w).sum(1) / np.maximum(w.sum(1), 1)], 1)


def fit(name, horizon, kit, weights=None):
    """A comparison model trained on its own simulated patients, with its risk calibrated on others."""
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    key = (name, horizon, kit, weights)
    with _fit_lock:
        for s, k in ((E.TRAIN_SEED, "train"), (E.VAL_SEED, "val")):
            if (k, horizon, kit) not in _fitted:
                c = E.cohort(s, 150 if k == "train" else 80, kit=kit, dark_skin_frac=.25 if k == "train" else .5)
                xs, y, idx = E.windows(c, 6, horizon)
                _fitted[(k, horizon, kit)] = (table(xs), y, c.demo["skin_tone"][idx[:, 0]])
        if key not in _fitted:
            X, y, tone = _fitted[("train", horizon, kit)]
            m = {"logistic": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=.1, max_iter=500)),
                 "forest": lambda: RandomForestClassifier(150, max_depth=9, min_samples_leaf=10, n_jobs=4, random_state=0),
                 "boosting": lambda: HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=15, learning_rate=.06, random_state=0)}[name]()
            kw = {}
            if weights == "skin":                           # every skin-tone band counts the same
                b = np.array([skin_band(t) for t in tone])
                w = np.zeros(len(b))
                for g in np.unique(b):
                    w[b == g] = len(b) / (len(np.unique(b)) * np.sum(b == g))
                kw = {"sample_weight": w}
            m.fit(X, y, **kw)
            Xv, yv, _ = _fitted[("val", horizon, kit)]
            z = _logit(m.predict_proba(Xv)[:, 1])
            _fitted[key] = (m, LogisticRegression(C=1e4).fit(z[:, None], yv))
        return _fitted[key]


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def predict(fitted, xs):
    m, cal = fitted
    return cal.predict_proba(_logit(m.predict_proba(table(xs))[:, 1])[:, None])[:, 1]


def ward_score(name, c, idx):
    w = c.ward
    s = news2(w, copd=c.demo["copd"][:, None]) if name == "news2" else (qsofa if name == "qsofa" else sirs)(w)
    return np.asarray(s, float)[idx[:, 0], idx[:, 1]]


def _late_fusion(ens, xs):
    out = [ens.raw(*E.variant(xs, "only_" + g))[0] for g in ("pulse", "temp", "breath")]
    return ens.prob_from_logit(np.mean(out, 0))


# ------------------------------------------------------------------ alerts per patient
def outcomes(policy, idx, risk, spread, unsure, y, onset, stride):
    pol = E.scaled(policy, stride)
    st = pol.apply(idx, risk, spread, unsure)
    m = policy_metrics(idx, st, y, onset)
    for k in ("false_alarms_per_patient_day", "reviews_per_patient_day"):
        m[k] = m[k] / stride                                # policy_metrics counts every scored window as 5 minutes
    return st, {k: m[k] for k in ("septic_patients", "patients_detected", "patients_flagged_alert_or_review", "median_hours_warning",
                                  "false_alarms_per_patient_day", "reviews_per_patient_day")}


def per_patient(idx, status, onset):
    rows = []
    for p in np.unique(idx[:, 0]):
        m = idx[:, 0] == p
        t, a = idx[m, 1], status[m] == "ALERT"
        o = onset[p]
        hit = a & (t >= o - 12 * EPOCHS_PER_HOUR) & (t < o) if o >= 0 else a
        rows.append({"p": int(p), "septic": bool(o >= 0), "alerts": int(a.sum()), "review": bool((status[m] == "REVIEW").any()),
                     "caught": bool(hit.any()) if o >= 0 else None, "warning_h": float((o - t[hit].min()) / EPOCHS_PER_HOUR) if o >= 0 and hit.any() else None})
    return rows


def _who(c, p):
    d = c.demo
    return {"age": int(d["age"][p]), "sex": "M" if d["sex"][p] else "F", "skin_tone": int(d["skin_tone"][p]), "conditions": [k for k in CONDITIONS if d[k][p]],
            "medications": [k for k in MEDS if d[k][p]]}


def compare(ens, policy, cfg, tick=lambda f, m: None):
    """One experiment. cfg: see lab.clean_config."""
    stride, hz, kit = cfg["interval"] // 5, cfg["horizon"], cfg["kit"]
    tick(.02, "Making practice patients")
    kw = dict(faults=cfg["faults"], kit=kit, dark_skin_frac=cfg["dark_skin"], noise_scale=cfg["variability"], age_mean=cfg["age_mean"], sepsis_rate=cfg["sepsis_rate"])
    c = E.cohort(cfg["seed"], cfg["patients"], cfg["hours"], **kw)
    d = E.score(ens, c, stride, hz)
    y, idx, xs = d["y"], d["idx"], d["xs"]
    if len(np.unique(y)) < 2:
        raise ValueError("This group has no patient with sepsis in the scored hours. Use more patients or a higher sepsis rate.")
    tick(.2, "Choosing thresholds on other patients")
    v = E.cohort(E.VAL_SEED, 60, kit=kit)
    dv = E.score(ens, v, 6, hz)
    W, inv = boot_weights(idx[:, 0], cfg["boot"], cfg["seed"])
    out, raw = {"models": {}, "ablations": {}, "curves": {}, "warnings": {}}, {}

    def add(where, name, label, s, sv, prob=True, thr=None, kind="network"):
        thr = threshold_at_spec(dv["y"], sv) if thr is None else thr
        m = curve_metrics(y, s, thr, W, inv, prob)
        raw[name] = m
        pm = patient_metrics(idx, s, thr, d["onset"])
        out[where][name] = {"label": label, "kind": kind, "threshold": float(thr), "metrics": {k: ci(a) for k, a in m.items()},
                            "patients_caught": pm["patients_detected"], "false_alarms": pm["false_alarms_per_patient_day"] / stride, "warning_h": pm["median_hours_warning"]}
        if name != "prodrome" and "prodrome" in raw:
            out[where][name]["vs_prodrome"] = ci(raw["prodrome"]["auroc"] - m["auroc"])

    add("models", "prodrome", MODELS["prodrome"], d["risk"], dv["risk"])
    out["curves"]["prodrome"] = curves(y, d["risk"], True)
    todo = [m for m in cfg["models"] if m != "prodrome"] + cfg["ablations"]
    mem = E.member_risks(ens, xs) if any(m.startswith("member") for m in todo) else None
    memv = E.member_risks(ens, dv["xs"]) if mem is not None else None
    for i, name in enumerate(todo):
        tick(.25 + .55 * i / max(len(todo), 1), (MODELS.get(name) or ABLATIONS[name]))
        if name.startswith("member"):
            k = int(name[-1]) - 1
            add("models", name, MODELS[name], mem[k], memv[k])
        elif name in PUBLISHED:
            s = ward_score(name, c, idx)
            add("models", name, MODELS[name], s, None, False, PUBLISHED[name], "hospital score")
            out["curves"][name] = curves(y, s, False)
        elif name in MODELS:
            f = fit(name, hz, kit)
            s = predict(f, xs)
            add("models", name, MODELS[name], s, predict(f, dv["xs"]), kind="simple model")
            out["curves"][name] = curves(y, s, True)
        elif name == "no_personal":
            x1, x2 = E.windows(c, stride, hz, False)[0], E.windows(v, 6, hz, False)[0]
            add("ablations", name, ABLATIONS[name], ens.prob_from_logit(ens.raw(x1)[0]), ens.prob_from_logit(ens.raw(x2)[0]))
        elif name == "late_fusion":
            add("ablations", name, ABLATIONS[name], _late_fusion(ens, xs), _late_fusion(ens, dv["xs"]))
        elif name != "no_uncertainty":
            add("ablations", name, ABLATIONS[name], ens.prob_from_logit(ens.raw(*E.variant(xs, name))[0]), ens.prob_from_logit(ens.raw(*E.variant(dv["xs"], name))[0]))
    tick(.85, "Applying the alert rules")
    st, pm = outcomes(policy, idx, d["risk"], d["spread"], d["unsure"], y, d["onset"], stride)
    out["alerts"] = {"with_review": pm}
    if "no_uncertainty" in cfg["ablations"]:
        from ..alerting import AlertPolicy
        never = AlertPolicy(policy.threshold, policy.sustain, float("inf"), policy.refractory)
        out["alerts"]["never_review"] = outcomes(never, idx, d["risk"], d["spread"], np.zeros(len(y), bool), y, d["onset"], stride)[1]
    sweep = []
    for q in (2, 4, 8, 12, 24, 48):                         # hours of quiet after an alert
        p2 = E.AlertPolicy(policy.threshold, policy.sustain, policy.max_spread, q * EPOCHS_PER_HOUR)
        sweep.append(dict(outcomes(p2, idx, d["risk"], d["spread"], d["unsure"], y, d["onset"], stride)[1], quiet_h=q))
    out["quiet_time"] = sweep
    out["thresholds"] = [dict(outcomes(E.AlertPolicy(float(t), policy.sustain, policy.max_spread, policy.refractory), idx, d["risk"], d["spread"], d["unsure"], y, d["onset"], stride)[1],
                              threshold=float(t)) for t in (.02, .05, .1, policy.threshold, .2, .3, .5)]
    rows = per_patient(idx, st, d["onset"])
    out["warnings"] = [r["warning_h"] for r in rows if r["warning_h"] is not None]
    out["missed"] = [dict(_who(c, r["p"]), patient=r["p"], review=r["review"]) for r in rows if r["septic"] and not r["caught"]][:20]
    out["false_alarm_patients"] = [dict(_who(c, r["p"]), patient=r["p"], alerts=r["alerts"]) for r in rows if not r["septic"] and r["alerts"]][:20]
    on = d["risk"] >= out["models"]["prodrome"]["threshold"]
    out["confusion"] = {"tp": int((on & (y == 1)).sum()), "fp": int((on & (y == 0)).sum()), "fn": int((~on & (y == 1)).sum()), "tn": int((~on & (y == 0)).sum())}
    rel = (idx[:, 1] - d["onset"][idx[:, 0]]) / float(EPOCHS_PER_HOUR)
    sep = d["onset"][idx[:, 0]] >= 0
    out["trajectory"] = [[-h, float(np.median(d["risk"][m])), float(np.quantile(d["risk"][m], .25)), float(np.quantile(d["risk"][m], .75))]
                         for h in range(18, 0, -1) for m in [sep & (rel >= -h) & (rel < -h + 1)] if m.sum() >= 5]
    out["usual_risk"] = float(np.median(d["risk"][~sep])) if (~sep).any() else None
    conf = ~d["unsure"]
    out["uncertainty"] = {"coverage": float(conf.mean()), "error_when_sure": float(np.mean(on[conf] != (y[conf] == 1))) if conf.any() else None,
                          "error_when_unsure": float(np.mean(on[~conf] != (y[~conf] == 1))) if (~conf).any() else None}
    out["counts"] = {"patients": c.n_patients, "septic": int((d["onset"] >= 0).sum()), "windows": len(y), "positive_windows": int(y.sum())}
    return out


# ------------------------------------------------------------------ fairness
def _groups(demo, idx):
    p = idx[:, 0]
    age, sex, tone = demo["age"][p], demo["sex"][p], demo["skin_tone"][p]
    g = {"Skin tone": {"I-II": tone <= 2, "III-IV": (tone >= 3) & (tone <= 4), "V-VI": tone >= 5}, "Sex": {"Female": sex == 0, "Male": sex == 1},
         "Age": {"Under 50": age < 50, "50 to 75": (age >= 50) & (age <= 75), "Over 75": age > 75},
         "Condition": {k.replace("_", " "): demo[k][p] for k in CONDITIONS}, "Medicine": {k.replace("_", " "): demo[k][p] for k in MEDS}}
    g["Skin tone and sex"] = {t + ", " + s.lower(): a & b for t, a in g["Skin tone"].items() for s, b in g["Sex"].items()}
    return g


def fairness(ens, policy, cfg, tick=lambda f, m: None):
    stride = cfg["interval"] // 5
    tick(.05, "Making practice patients")
    c = E.cohort(cfg["seed"], cfg["patients"], cfg["hours"], faults=cfg["faults"], kit=cfg["kit"], dark_skin_frac=.45, sepsis_rate=.5)
    d = E.score(ens, c, stride)
    y, idx, risk = d["y"], d["idx"], d["risk"]
    v = E.cohort(E.VAL_SEED, 100, kit=cfg["kit"], dark_skin_frac=.45, sepsis_rate=.5)
    tick(.35, "Choosing thresholds on other patients")
    dv = E.score(ens, v, 6)
    thr = threshold_at_spec(dv["y"], dv["risk"])
    st, _ = outcomes(policy, idx, risk, d["spread"], d["unsure"], y, d["onset"], stride)
    W, inv = boot_weights(idx[:, 0], cfg["boot"], cfg["seed"])
    qual = {k: d["xs"][k][..., -1, 2 * n:].mean(-1).numpy() for k, n in (("pulse", 6),)}
    rows, flags, tested = [], [], 0
    kinds = _groups(c.demo, idx)
    for gi, (kind, sub) in enumerate(kinds.items()):
        tick(.45 + .35 * gi / len(kinds), "Comparing groups: " + kind.lower())
        for name, m in sub.items():
            people = np.unique(idx[m, 0])
            n, ns = len(people), int((d["onset"][people] >= 0).sum()) if len(people) else 0
            row = {"kind": kind, "group": name, "patients": n, "septic": ns, "enough": n >= MIN_GROUP and ns >= 8 and n - ns >= 8}
            rows.append(row)
            if n < 8 or len(np.unique(y[m])) < 2:
                continue
            a = curve_metrics(y[m], risk[m], thr, W, inv[m], True)
            b = curve_metrics(y[~m], risk[~m], thr, W, inv[~m], True)
            w1, w0 = W[:, inv[m]], W[:, inv[~m]]
            for k, x in (("review_share", st == "REVIEW"), ("coverage", ~d["unsure"]), ("pulse_seen", qual["pulse"])):
                a[k] = (w1 * x[m]).sum(1) / np.maximum(w1.sum(1), 1)
                b[k] = (w0 * x[~m]).sum(1) / np.maximum(w0.sum(1), 1)
            row["metrics"] = {k: ci(z) for k, z in a.items()}
            if row["enough"]:
                for k in ("sensitivity", "specificity", "auroc", "auprc", "review_share", "coverage", "pulse_seen"):
                    g = ci(a[k] - b[k])
                    tested += 1
                    if g[1] is not None and (g[1] > 0 or g[2] < 0) and abs(g[0]) >= .02:
                        flags.append({"kind": kind, "group": name, "metric": k, "gap": g, "patients": n})
    sets = sensor_sets(ens, cfg, tick)
    out = {"rows": rows, "flags": flags, "comparisons": tested, "sensor_sets": sets, "threshold": float(thr), "counts": {"patients": c.n_patients, "septic": int((d["onset"] >= 0).sum())}}
    tick(.85, "Trying ways to close gaps")
    band, bandv = (np.array([skin_band(t) for t in q.demo["skin_tone"][i[:, 0]]]) for q, i in ((c, idx), (v, dv["idx"])))
    boost, fair = fit("boosting", 6, cfg["kit"]), fit("boosting", 6, cfg["kit"], "skin")
    own = np.zeros(len(y))
    for g in np.unique(band):
        own[band == g] = threshold_at_spec(dv["y"][bandv == g], dv["risk"][bandv == g])
    s1, s2 = predict(boost, d["xs"]), predict(fair, d["xs"])
    t1, t2 = threshold_at_spec(dv["y"], predict(boost, dv["xs"])), threshold_at_spec(dv["y"], predict(fair, dv["xs"]))
    out["interventions"] = []
    for label, on in (("Prodrome, one threshold (before)", risk >= thr), ("Prodrome, own threshold per skin-tone group", risk >= own),
                      ("Gradient boosting (before)", s1 >= t1), ("Gradient boosting, groups weighted equally", s2 >= t2)):
        g = {b: {"sensitivity": float(on[(band == b) & (y == 1)].mean()) if ((band == b) & (y == 1)).any() else None,
                 "specificity": float((~on[(band == b) & (y == 0)]).mean())} for b in ("I-II", "III-IV", "V-VI") if (band == b).any()}
        gap = lambda k: max(x[k] for x in g.values() if x[k] is not None) - min(x[k] for x in g.values() if x[k] is not None)
        out["interventions"].append({"label": label, "groups": g, "gap_sensitivity": gap("sensitivity"), "gap_specificity": gap("specificity"),
                                     "sensitivity": float(on[y == 1].mean()), "specificity": float((~on[y == 0]).mean())})
    return out


SENSOR_SETS = {"full": ("Pulse board, camera, chest and finger temperature", ()), "kit": ("Pulse board, camera, chest temperature", ("t_periph",)),
               "camera": ("Camera and chest temperature", ("t_periph", "rmssd", "sdnn", "spo2", "perf_index", "pulse_amp_var")),
               "pulse": ("Pulse board and chest temperature, no camera", ("t_periph", "resp_rate", "activity"))}


def sensor_sets(ens, cfg, tick):
    """The same people measured with different sensors, by skin tone. Each set gets its own threshold from other patients."""
    import copy
    from ..config import BASE_FEATURES
    out, stride = [], max(3, cfg["interval"] // 5)
    # made again with every sensor, because the kit's patients have no finger temperature
    c = E.cohort(cfg["seed"], cfg["patients"], cfg["hours"], faults=cfg["faults"], dark_skin_frac=.45, sepsis_rate=.5)
    v = E.cohort(E.VAL_SEED, 60, dark_skin_frac=.45, sepsis_rate=.5)
    for i, (key, (label, off)) in enumerate(SENSOR_SETS.items()):
        tick(.8 + .05 * i / len(SENSOR_SETS), "Sensors: " + label.lower())
        a, b = copy.copy(c), copy.copy(v)
        for q in (a, b):
            q.X = q.X.copy()
            for f in off:
                q.X[..., BASE_FEATURES.index(f)] = np.nan
        d, dv = E.score(ens, a, stride), E.score(ens, b, 6)
        thr = threshold_at_spec(dv["y"], dv["risk"])
        W, inv = boot_weights(d["idx"][:, 0], cfg["boot"], cfg["seed"])
        tone, rows = c.demo["skin_tone"][d["idx"][:, 0]], []
        for name, m in (("Everyone", tone > 0), ("I-II", tone <= 2), ("III-IV", (tone >= 3) & (tone <= 4)), ("V-VI", tone >= 5)):
            if len(np.unique(d["y"][m])) < 2:
                continue
            k = curve_metrics(d["y"][m], d["risk"][m], thr, W, inv[m], True)
            rows.append({"group": name, "patients": int(len(np.unique(d["idx"][m, 0]))), "auroc": ci(k["auroc"]), "sensitivity": ci(k["sensitivity"])})
        out.append({"key": key, "label": label, "unsure": float(d["unsure"].mean()), "groups": rows})
    return out


# ------------------------------------------------------------------ ingredients removed, then trained again
RETRAIN = ("no_personal", "no_pulse", "no_temp", "no_breath", "no_history", "latest_only")


def _without(xs, name):
    """Inputs for training and testing with one ingredient gone: a removed sensor group is all zeros, "never measured"."""
    xs = E.variant(xs, name)[0] if name in ("no_history", "latest_only") else dict(xs)
    if name in ("no_pulse", "no_temp", "no_breath"):
        xs[name[3:]] = xs[name[3:]] * 0
    return xs


def retrain(ens, policy, cfg, tick=lambda f, m: None):
    """Does an ingredient help? Every version is trained from the start on the same patients, length and seeds; only the ingredient differs."""
    from ..model import predict_logits, train_model
    names = ["full"] + [a for a in cfg["ablations"] if a in RETRAIN]
    if len(names) == 1:
        names += ["no_personal"]
    groups = (("train", E.TRAIN_SEED, 160, 12), ("val", E.VAL_SEED, 60, 6), ("test", cfg["seed"], cfg["patients"], 6))
    data, plain = {}, {}
    for k, (part, seed, n, stride) in enumerate(groups):
        tick(.02 + .03 * k, "Making practice patients")
        kw = {} if part != "test" else dict(faults=cfg["faults"], dark_skin_frac=cfg["dark_skin"], noise_scale=cfg["variability"], age_mean=cfg["age_mean"], sepsis_rate=cfg["sepsis_rate"])
        c = E.cohort(seed, n, 48, kit=cfg["kit"], **kw)
        data[part] = E.windows(c, stride, cfg["horizon"])
        if "no_personal" in names:
            plain[part] = E.windows(c, stride, cfg["horizon"], False)
    y, idx = data["test"][1], data["test"][2]
    if len(np.unique(y)) < 2:
        raise ValueError("This group has no patient with sepsis in the scored hours. Use more patients or a higher sepsis rate.")
    import torch
    W, inv = boot_weights(idx[:, 0], cfg["boot"], cfg["seed"])
    rows, first, seeds = [], None, 2
    for i, name in enumerate(names):
        src = plain if name == "no_personal" else data
        xt, xv, xs = (_without(src[p][0], name) for p in ("train", "val", "test"))
        lv, ls, each = 0, 0, []
        for s in range(seeds):
            tick(.1 + .88 * (i * seeds + s) / (len(names) * seeds), "Training: " + ("everything" if name == "full" else ABLATIONS[name].lower()) + ", network %d" % (s + 1))
            m = train_model(xt, torch.tensor(src["train"][1], dtype=torch.float32), epochs=4, seed=s)
            a = predict_logits(m, xs)
            lv, ls = lv + predict_logits(m, xv) / seeds, ls + a / seeds
            each.append(float(curve_metrics(y, a, 0, W[:1], inv, False)["auroc"][0]))
        k = curve_metrics(y, ls, threshold_at_spec(src["val"][1], lv), W, inv, False)
        first = k["auroc"] if first is None else first
        rows.append({"name": name, "label": "Everything" if name == "full" else ABLATIONS[name], "auroc": ci(k["auroc"]), "sensitivity": ci(k["sensitivity"]), "each": each,
                     "full_minus_this": None if name == "full" else ci(first - k["auroc"])})
    return {"rows": rows, "networks": seeds, "trained_on": 160, "patients": cfg["patients"], "septic": int(len(np.unique(idx[y == 1, 0])))}


# ------------------------------------------------------------------ stress and repeated runs
def stress(ens, policy, cfg, tick=lambda f, m: None):
    """The same patients again and again, with one sensor fault getting worse."""
    out, faults = {}, [f for f in cfg["stress"] if f in E.FAULTS] or list(E.FAULTS)
    levels, n = (0.0, .25, .5, .8), 0
    clean = None
    for f in faults:
        out[f] = []
        for lv in levels:
            if lv == 0 and clean is not None:
                out[f].append(clean)
                continue
            tick(.03 + .95 * n / (len(faults) * 3 + 1), "%s, %d%%" % (E.FAULTS[f], 100 * lv))
            n += 1
            c = E.cohort(cfg["seed"], cfg["patients"], cfg["hours"], faults={f: lv}, kit=cfg["kit"], sepsis_rate=.5)
            d = E.score(ens, c, 6)
            W, inv = boot_weights(d["idx"][:, 0], 100)
            m = curve_metrics(d["y"], d["risk"], policy.threshold, W, inv)
            r = outcomes(policy, d["idx"], d["risk"], d["spread"], d["unsure"], d["y"], d["onset"], 6)[1]
            row = dict(r, level=lv, auroc=ci(m["auroc"]), unsure=float(d["unsure"].mean()), observed=float(d["quality"].mean()))
            out[f].append(row)
            if lv == 0:
                clean = row
    return {"faults": out, "names": E.FAULTS, "patients": cfg["patients"]}


def monte_carlo(ens, policy, cfg, overrides, tick=lambda f, m: None):
    """The same scenario in many simulated bodies: how much does the answer vary?"""
    tick(.05, "Making %d versions" % cfg["patients"])
    c = E.cohort(cfg["seed"], cfg["patients"], cfg["hours"], faults=cfg["faults"], kit=True, overrides=overrides)
    d = E.score(ens, c, 3)
    tick(.8, "Applying the alert rules")
    st, pm = outcomes(policy, d["idx"], d["risk"], d["spread"], d["unsure"], d["y"], d["onset"], 3)
    rows = per_patient(d["idx"], st, d["onset"])
    band = []
    for t in np.unique(d["idx"][:, 1])[::4]:
        r = d["risk"][d["idx"][:, 1] == t]
        band.append([float(t) / EPOCHS_PER_HOUR] + [float(np.quantile(r, q)) for q in (.05, .25, .5, .75, .95)])
    first = [float(d["idx"][m, 1].min()) / EPOCHS_PER_HOUR for p in np.unique(d["idx"][:, 0]) for m in [(d["idx"][:, 0] == p) & (st == "ALERT")] if m.any()]
    return {"band": band, "first_alert": first, "warnings": [r["warning_h"] for r in rows if r["warning_h"] is not None], "alerts": pm, "patients": cfg["patients"],
            "any_alert": float(np.mean([r["alerts"] > 0 for r in rows])), "onset": float(c.onset[0]) / EPOCHS_PER_HOUR if c.onset[0] >= 0 else None, "threshold": policy.threshold}


# ------------------------------------------------------------------ drift
def psi(a, b, bins=10):
    e = np.unique(np.quantile(a, np.linspace(0, 1, bins + 1)))
    if len(e) < 3:
        return None
    e[0], e[-1] = -np.inf, np.inf
    p, q = np.histogram(a, e)[0] / float(len(a)) + 1e-4, np.histogram(b, e)[0] / float(len(b)) + 1e-4
    return float(np.sum((q - p) * np.log(q / p)))


def severity(x):
    """Usual rule of thumb for the population stability index."""
    return None if x is None else "large" if x >= .25 else "some" if x >= .1 else "little"


def drift(ens, policy, cfg, tick=lambda f, m: None):
    """Do the inputs and answers in one group still look like the patients the model was made for?"""
    from ..config import BASE_FEATURES
    from ..gateway import LABEL, NOT_IN_KIT
    tick(.05, "Reference group")
    ref = E.cohort(E.REF_SEED, 80, kit=True)
    new = E.cohort(cfg["seed"], cfg["patients"], cfg["hours"], faults=cfg["faults"], kit=True, dark_skin_frac=cfg["dark_skin"], noise_scale=cfg["variability"],
                   age_mean=cfg["age_mean"], sepsis_rate=cfg["sepsis_rate"])
    a, b = E.score(ens, ref, 6), None
    tick(.5, "New group")
    b = E.score(ens, new, 6)
    rows, times = [], []
    for i, f in enumerate(BASE_FEATURES):
        if f in NOT_IN_KIT:
            continue
        x, z = ref.X[..., i].ravel(), new.X[..., i].ravel()
        mx, mz = float(np.isnan(x).mean()), float(np.isnan(z).mean())
        x, z = x[np.isfinite(x)][::7], z[np.isfinite(z)][::7]
        p = psi(x, z) if len(z) > 50 else None
        h = lambda q: np.histogram(np.clip(q, lo, hi), 24, (lo, hi))[0] / float(max(len(q), 1))
        lo, hi = float(np.quantile(x, .002)), float(np.quantile(x, .998))
        rows.append({"feature": f, "name": LABEL[f], "psi": p, "severity": severity(p), "missing_before": mx, "missing_now": mz, "range": [lo, hi],
                     "mean_before": float(x.mean()), "mean_now": float(z.mean()) if len(z) else None, "before": h(x).tolist(), "now": h(z).tolist()})
        blocks = []
        for t in range(0, new.X.shape[1] - 71, 72):
            q = new.X[:, t:t + 72, i].ravel()
            q = q[np.isfinite(q)]
            blocks.append([t / float(EPOCHS_PER_HOUR), psi(x, q) if len(q) > 50 else None])
        times.append({"feature": f, "name": LABEL[f], "psi": blocks})
    def answers(d):
        W, inv = boot_weights(d["idx"][:, 0], 100)
        r = outcomes(policy, d["idx"], d["risk"], d["spread"], d["unsure"], d["y"], d["onset"], 6)[1]
        ok = len(np.unique(d["y"])) > 1
        return dict(r, auroc=ci(curve_metrics(d["y"], d["risk"], policy.threshold, W, inv)["auroc"]) if ok else [None] * 3, mean_risk=float(d["risk"].mean()),
                    unsure=float(d["unsure"].mean()), spread=float(d["spread"].mean()), unfamiliar=float((E.familiarity(d["xs"]) >= 99).mean()))
    tick(.9, "Comparing")
    age = psi(np.repeat(ref.demo["age"], 3), np.repeat(new.demo["age"], 3), 5)
    moved = [r["name"] for r in rows if r["severity"] == "large"]
    B, N = answers(a), answers(b)
    worse = None not in (B["auroc"][1], N["auroc"][2]) and N["auroc"][2] < B["auroc"][1]
    return {"rows": rows, "timeline": times, "risk_psi": psi(a["risk"], b["risk"]), "age_psi": age, "before": B, "now": N, "moved": moved, "worse": bool(worse),
            "advice": ("Performance is clearly lower on the new group. Investigate the inputs listed, then consider retraining." if worse else
                       "Inputs have moved, but performance is not clearly lower. Investigate; retraining isn't justified by this alone." if moved else
                       "No large change in the inputs. Retraining isn't justified."), "changed_model": False}


_usual = {}
PULSE_BOARD = ("rmssd", "sdnn", "spo2", "perf_index", "pulse_amp_var")


def live_drift(readings, sensors=None):
    """One live bed: how many readings fall outside what 98% of the reference readings cover, and how many are missing."""
    from ..config import BASE_FEATURES
    from ..gateway import LABEL, NOT_IN_KIT
    if "x" not in _usual:
        _usual["x"] = E.cohort(E.REF_SEED, 80, kit=True).X
    ref, rows = _usual["x"], []
    fitted = [f for f in BASE_FEATURES if f not in NOT_IN_KIT and not all(f in (r.get("none") or []) for r in readings)
              and (f not in PULSE_BOARD or sensors is None or "ppg" in sensors or any(r.get(f) is not None for r in readings))]
    for f in fitted:
        a = ref[..., BASE_FEATURES.index(f)].ravel()
        v = np.array([r.get(f) if r.get(f) is not None else np.nan for r in readings], float)
        gone, before = float(np.isnan(v).mean()), float(np.isnan(a).mean())
        a, v = a[np.isfinite(a)], v[np.isfinite(v)]
        lo, hi = np.quantile(a, [.01, .99])
        out = float(((v < lo) | (v > hi)).mean()) if len(v) else None
        rows.append({"feature": f, "name": LABEL[f], "range": [float(lo), float(hi)], "median": float(np.median(v)) if len(v) else None, "outside": out, "missing": gone,
                     "missing_before": before, "flag": bool((out or 0) > .1 or gone > before + .15)})
    n = sum(r["flag"] for r in rows)
    return {"rows": rows, "flagged": n, "advice": "Nothing stands out." if not n else "%d input%s unlike the patients the networks learned from. Check the sensors first, and trust the risk less. This never changes the model." % (n, " is" if n == 1 else "s are")}


# ------------------------------------------------------------------ speed and size
def benchmark(ens, results, tick=lambda f, m: None):
    """Speed and size of each network on this computer, one prediction at a time."""
    import io
    import time
    import torch
    from ..edge import load_member
    x = E.windows(E.cohort(E.REF_SEED, 2, 16), 6)[0]
    xs = {k: v[:40] for k, v in x.items()}
    one = {k: v[:1] for k, v in xs.items()}
    items = [("Full ensemble (3 networks)", ens.members)]
    items.append(("One network", ens.members[:1]))
    try:
        items.append(("Small network for the Raspberry Pi", [load_member(str(results / "prodrome_student.pt"), student=True)]))
    except (OSError, KeyError, RuntimeError):
        pass
    out, threads = [], torch.get_num_threads()
    fast = getattr(torch.backends, "mha", None)
    try:                                                    # 8-bit weights
        if fast:
            fast.set_fastpath_enabled(False)
        items.append(("Full ensemble, 8-bit weights", [torch.quantization.quantize_dynamic(m, {torch.nn.Linear}, dtype=torch.qint8) for m in ens.members]))
    except Exception:
        pass
    full = None
    for i, (name, ms) in enumerate(items):
        tick(.1 + .85 * i / len(items), name)
        try:
            with torch.no_grad():
                for m in ms:
                    m(one)
                ts = []
                for _ in range(40):
                    t = time.perf_counter()
                    for m in ms:
                        m(one)
                    ts.append(1000 * (time.perf_counter() - t))
                p = torch.sigmoid(torch.stack([m(xs) for m in ms]).mean(0)).numpy()
            buf = io.BytesIO()
            torch.save([m.state_dict() for m in ms], buf)
        except Exception as e:                              # e.g. this processor has no 8-bit support
            out.append({"name": name, "error": type(e).__name__})
            continue
        full = p if full is None else full
        out.append({"name": name, "ms": float(np.median(ts)), "ms_p95": float(np.quantile(ts, .95)), "size_mb": buf.tell() / 1e6,
                    "parameters": int(sum(n_params(m) for m in (ens.members if "8-bit" in name else ms))), "difference": float(np.abs(p - full).mean())})
    if fast:
        fast.set_fastpath_enabled(True)
    return {"rows": out, "threads": threads, "budget_ms": 300000}
