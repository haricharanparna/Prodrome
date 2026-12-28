"""Version 3 (VERSION3_PLAN.md): the vital signs, blood pressure and blood tests in a hospital record. Never opens the final test.

  python -m prodrome.phase3.v3 inputs --work <folder>                 after store.build has made <folder>/train and /val
  python -m prodrome.phase3.v3 fit    --work <folder> --set v1|L|P|M|S|T out-of-fold scores on the training patients
  python -m prodrome.phase3.v3 choose --work <folder> --results <new folder>
  python -m prodrome.phase3.v3 ways   --work <folder> --results <folder>      sets S and T against set L (VERSION3_PLAN.md, Changes)
  python -m prodrome.phase3.v3 val    --work <folder> --results <folder>      once, for the chosen set only
  python -m prodrome.phase3.v3 why    --work <folder> --results <folder>      do the named readings carry the risk? (training patients)
  python -m prodrome.phase3.v3 app    --work <folder> --results <folder>      adds the kept model to the app's own model file

The results folder gets group results only: no patient, no patient ID.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from .. import chart as C
from . import metrics as M, run as R, simple as S, v2 as V
from .store import Store, _save

SETS = {"P": C.P, "L": C.L, "M": C.L, "S": C.L, "T": C.L}
WAYS = {"S": C.WAYS, "T": C.TEST_WAYS}
CV_SEEDS, KEEP = (0, 1), 1 / 3
AGES = {"under 50": (0, 50), "50 to 64": (50, 65), "65 to 79": (65, 80), "80 or over": (80, 200)}


class Data:
    """One part, as the functions of v2 expect it."""

    def __init__(self, work, part):
        st = Store(work, part)
        self.st, self.rows, self.pts = st, st.rows, st.patients
        self.y, self.pid = st.rows["y"], st.rows["pid"]
        self.days = np.bincount(self.pid, minlength=len(st.patients["onset"])) / 24
        f = Path(work, part, "chart.npy")
        if f.exists():
            self.X = np.load(f, mmap_mode="r")
            self.age, self.sex = np.load(Path(work, part, "people.npy"))


def inputs(root, work, part, log=print):
    d = Data(work, part)
    X, who = np.zeros((len(d.y), len(C.COLUMNS)), np.float32), np.zeros((2, len(d.pts["id"])))
    ends = np.append(np.flatnonzero(np.diff(d.pid)) + 1, len(d.y))
    a = 0
    for b in ends:
        p = d.pid[a]
        path = Path(root, "training_set" + d.pts["hosp"][p], d.pts["id"][p] + ".psv")
        chart, age = C.rows(path)
        with open(path, encoding="utf-8") as f:
            who[:, p] = age, float(dict(zip(f.readline().strip().split("|"), f.readline().strip().split("|")))["Gender"])
        X[a:b] = C.features(chart, age, d.rows["hour"][a:b])
        a = b
    _save(Path(work, part, "people.npy"), lambda f: np.save(f, who))
    _save(Path(work, part, "chart.npy"), lambda f: np.save(f, X))
    log("%s: %d patient-hours" % (part, len(X)))


def thin(y, seed):
    """Every row before sepsis and a random third of the others, weighted 3."""
    use = np.flatnonzero((y == 1) | (np.random.default_rng([seed, 3]).random(len(y)) < KEEP))
    return use, np.where(y[use] == 1, 1.0, 1 / KEEP)


def train(X, y, seed, usual=None, ways=None):
    use, w = thin(y, seed)
    Z = X[use]
    return R.boosting(R.GBM_LEAVES[0], seed).set_params(monotonic_cst=ways).fit(Z if usual is None else C.fill(Z, usual), y[use], sample_weight=w)


def score(models, X, usual=None):
    Z = np.asarray(X) if usual is None else C.fill(X, usual)
    return np.mean([m.decision_function(Z) for m in models], 0).astype(np.float32)


def fit(work, name, log=print):
    """Out-of-fold scores: each patient is scored by models that never saw them."""
    f = Path(work, "oof_%s.npy" % name)
    if f.exists():
        return
    d = Data(work, "train")
    fold = S.folds(d.pts)[d.pid]
    if name == "v1":
        cols = R.columns(d.st, "off")
        X = np.concatenate([d.st.features("off", k)[:, cols] for k in range(d.st.n_pieces)])
    else:
        X = np.asarray(d.X)[:, SETS[name]]
    s = np.zeros(len(d.y), np.float32)
    for k in range(V.K):
        a, b = fold != k, fold == k
        if name == "v1":
            Xa, ya = X[a], d.y[a]
            ms, usual = [V.fit("gbm", Xa, ya, seed) for seed in CV_SEEDS], None
            del Xa
        else:
            usual = None if name == "M" else C.usual_values(X[a], SETS[name])
            Xa, ya = X[a], d.y[a]
            ms = [train(Xa, ya, seed, usual, WAYS.get(name)) for seed in CV_SEEDS]
            del Xa
        s[b] = score(ms, X[b], usual)
        log("%s fold %d: AUROC %.4f" % (name, k + 1, M.Ranking(d.y[b], s[b], d.pid[b])()[0]))
    _save(f, lambda o: np.save(o, s))


# ------------------------------------------------------------------ measuring
def one(d, at, people, draws):
    """Caught, the same hours without sepsis, beyond luck, calls and any alarm, with intervals from resampled patients."""
    from .luck import windows
    call = np.zeros(len(d.y), np.int8)
    call[at] = 1
    keep, who = people[d.pid], np.flatnonzero(people)
    pts = {k: v[who] for k, v in d.pts.items()}
    got, same = windows({"pid": np.searchsorted(who, d.pid[keep]), "hour": d.rows["hour"][keep]}, pts, call[keep])
    calls = np.bincount(d.pid, call, len(people))
    never = people & (d.pts["onset"] == M.NEVER)
    rng, n = np.random.default_rng(0), len(got)
    ix = [rng.integers(0, n, n) for _ in range(draws)]
    ci = lambda v: {"value": float(np.nanmean(v)), "ci95": M.interval([np.nanmean(v[i]) for i in ix])}
    return {"septic": n, "patients": int(people.sum()), "caught": ci(got), "same_hours_without_sepsis": ci(same), "beyond_luck": ci(got - same),
            "calls_per_day": float(calls[never].sum() / d.days[never].sum()), "any_alarm": float((calls[people] > 0).mean())}, got - same


def alerts_cv(d, s, make_cuts=V.cuts_for, worse=V.WORSE, calibrate=True):
    """Alert rows at each workload. Calibration and settings for a fold come from the other four."""
    pf = S.folds(d.pts)
    out = {r: [] for r in V.RATES}
    for f in range(V.K):
        rest, mine = pf != f, pf == f
        a, b = V.platt(s[rest[d.pid]], d.y[rest[d.pid]]) if calibrate else (1.0, 0.0)
        z = a * s + b
        t = V.Table(d, z, make_cuts(z[rest[d.pid]]), worse)
        for r, limit in V.RATES.items():
            i = t.choose(rest, V.news2_rate(d, rest)[0] if limit is None else limit)
            if i is not None:
                at = V.apply(d, z, t.settings[i], worse)[0]
                out[r].append(at[mine[d.pid[at]]])
    return {r: np.sort(np.concatenate(v)) if v else np.zeros(0, int) for r, v in out.items()}


def news2_usual(d):
    return np.flatnonzero(M.calls(d.pid, d.rows["NEWS2"], np.zeros(len(d.y), bool), V.NEWS2_LIMIT) == 1)


def groups(d):
    out = {k: (d.age >= a) & (d.age < b) for k, (a, b) in AGES.items()}
    return out | {"women": d.sex == 0, "men": d.sex == 1, "hospital A": d.pts["hosp"] == "A", "hospital B": d.pts["hosp"] == "B"}


def report(d, at, scores, draws=1000, pairs=None):
    """at: {method: {workload: alert rows}}. -> every number for the report."""
    all_, res, luck = np.ones(len(d.pts["onset"]), bool), {}, {}
    for name, by in at.items():
        for r, rows in by.items():
            res.setdefault(name, {})[r], luck[name, r] = one(d, rows, all_, draws)
            res[name][r]["groups"] = {g: one(d, rows, m, 200)[0] for g, m in groups(d).items()} if r in ("0.5", "usual") else {}
    pairs = pairs or [(a, "Version 1") for a in scores if a.startswith("Version 3")] + [(a, "NEWS2") for a in scores if a != "NEWS2"]
    return {"alerts": res, "ranking": V.ranking(d, scores, all_, draws, pairs)}, luck


def gain(d, x, y, draws=1000):
    """Mean difference between two per-patient numbers, on the same resampled patients."""
    v, rng = x - y, np.random.default_rng(0)
    return {"value": float(np.nanmean(v)), "ci95": M.interval([np.nanmean(v[rng.integers(0, len(v), len(v))]) for _ in range(draws)])}


def rule(d, fold, s, s1, luck, name):
    """The three conditions of the plan, section 3."""
    auc = V.auroc_gain(V.Sub(d, np.ones(len(d.y), bool)), s, s1, fold, range(V.K))
    diff = {r: gain(d, luck[name, r], luck["Version 1", r]) for r in V.RATES}
    ok = [auc["gain"] >= 0.01 and sum(g > 0 for g in auc["per_fold"]) >= 4 and auc["ci95"][0] > 0,
          diff["0.5"]["value"] > 0, all(v["value"] >= -0.02 for v in diff.values())]
    return {"auroc": auc, "beyond_luck_minus_version_1": diff, "conditions": [bool(x) for x in ok], "passed": all(ok)}


def choose(work, results, log=print):
    d, results = Data(work, "train"), Path(results)
    results.mkdir(parents=True, exist_ok=True)
    fold = S.folds(d.pts)[d.pid]
    s = {"Version 1": np.load(Path(work, "oof_v1.npy")), "NEWS2": d.rows["NEWS2"].astype(np.float32)}
    names = {"L": "Version 3", "P": "Version 3, no blood tests", "M": "Version 3, tests ordered visible"}
    for k, n in names.items():
        if Path(work, "oof_%s.npy" % k).exists():
            s[n] = np.load(Path(work, "oof_%s.npy" % k))
    at = {n: alerts_cv(d, v) if n != "NEWS2" else alerts_cv(d, v, V.whole_numbers, 2, False) for n, v in s.items()}
    at["NEWS2"]["usual"] = news2_usual(d)
    log("alerts ready")
    res, luck = report(d, at, s)
    u = res["alerts"]["NEWS2"]["usual"]
    res["check"] = {"news2_usual_caught": u["caught"]["value"], "news2_usual_calls": u["calls_per_day"]}
    res["rule"], res["chosen"] = {}, None
    for k in ("L", "P"):
        if names[k] in s:
            res["rule"][k] = rule(d, fold, s[names[k]], s["Version 1"], luck, names[k])
            if res["rule"][k]["passed"]:
                res["chosen"] = k
                break
    V.jsave(results / "training_folds.json", res)
    log("chosen: %s" % res["chosen"])
    return res


def ways(work, results):
    """Sets S and T against L on the training folds (VERSION3_PLAN.md, Changes). To replace L, the AUROC may be at most 0.005 lower."""
    d = Data(work, "train")
    fold, load = S.folds(d.pts)[d.pid], lambda k: np.load(Path(work, "oof_%s.npy" % k))
    res = {k: V.auroc_gain(V.Sub(d, np.ones(len(d.y), bool)), load(k), load("L"), fold, range(V.K)) for k in ("S", "T")}
    res = {k: dict(v, within_limit=bool(v["gain"] >= -0.005)) for k, v in res.items()}
    V.jsave(Path(results) / "ways.json", res)
    return res


def final_model(work, k, seeds=V.SEEDS, log=print):
    """The chosen set on every training patient, with the calibration and alert settings of the out-of-fold scores."""
    import joblib
    f = Path(work, "model_%s.joblib" % k)
    if not f.exists():
        d = Data(work, "train")
        X = np.asarray(d.X)[:, SETS[k]]
        usual = C.usual_values(X, SETS[k])
        ms = [train(X, d.y, seed, usual, WAYS.get(k)) for seed in seeds]
        s = np.load(Path(work, "oof_%s.npy" % k))
        fin = V.final_settings(d, s, np.ones(len(d.pts["onset"]), bool))
        _save(f, lambda o: joblib.dump({"set": k, "cols": np.asarray(SETS[k]), "usual": usual, "models": ms, **fin}, o))
    return joblib.load(f)


def validate(work, results, log=print):
    """Once, for the chosen set only."""
    results = Path(results)
    out = results / "validation.json"
    if out.exists():
        raise SystemExit("validation has already been run: %s" % out)
    k = json.loads((results / "training_folds.json").read_text())["chosen"]
    if k is None:
        raise SystemExit("no set was chosen, so version 1 stays")
    m, t, d = final_model(work, k), Data(work, "train"), Data(work, "val")
    import joblib
    old = joblib.load(Path(__file__).resolve().parents[2] / "data" / "icu_models.joblib")["past"]
    X1 = np.concatenate([d.st.features("off", i)[:, old["cols"]] for i in range(d.st.n_pieces)])
    z1 = old["platt"][0] * np.mean([x.decision_function(X1) for x in old["models"]], 0) + old["platt"][1]
    z3 = m["platt"][0] * score(m["models"], np.asarray(d.X)[:, m["cols"]], m["usual"]) + m["platt"][1]
    v1 = json.loads((Path(__file__).resolve().parents[2] / "results/v2_validation" / "results.json").read_text())["cross_validation"]["final_settings"]["v1"]["settings"]
    everyone = np.ones(len(t.pts["onset"]), bool)
    n2 = V.final_settings(t, t.rows["NEWS2"].astype(float), everyone, V.whole_numbers, 2, False)["settings"]
    s = {"Version 1": z1, "Version 3": z3, "NEWS2": d.rows["NEWS2"].astype(float)}
    at = {n: {r: V.apply(d, s[n], c[r], w)[0] for r in V.RATES} for n, c, w in (("Version 1", v1, V.WORSE), ("Version 3", m["settings"], V.WORSE), ("NEWS2", n2, 2))}
    at["NEWS2"]["usual"] = news2_usual(d)
    res, luck = report(d, at, s)
    res["beyond_luck_difference"] = {b: {r: gain(d, luck["Version 3", r], luck[b, r]) for r in V.RATES} for b in ("Version 1", "NEWS2")}
    res["beyond_luck_difference"]["NEWS2 at 5 or more"] = gain(d, luck["Version 3", "NEWS2"], luck["NEWS2", "usual"])
    res["calibration"] = M.calibration(d.y, V.sigmoid(z3))
    pages(d, {"Version 3": z3, "Version 1": z1}, at, results)
    a = res["ranking"]["A and B"]
    res["kept"] = bool(a["Version 3"]["auroc"]["value"] >= a["Version 1"]["auroc"]["value"])
    V.jsave(out, res)
    log("kept: %s" % res["kept"])
    return res


def pages(d, risks, at, results):
    """risks: {version: risk on the log-odds scale}, the new version first. The same validation answers as the app's Evidence and Research pages read them: curves, fairness by age and sex, and the luck check."""
    from . import v2_checks as VC, v2_curves as Q
    d.hosp = d.pts["hosp"][d.pid]
    N, n2 = "NEWS2 at 5 or more", d.rows["NEWS2"].astype(float)
    new = next(iter(risks))
    luck = {r: VC.measure(d, {**{n: at[n][r] for n in risks}, "NEWS2 tuned": at["NEWS2"][r], N: at["NEWS2"]["usual"]}) for r in V.RATES}
    V.jsave(results / "luck_all.json", {"validation": luck})
    s = {**risks, "NEWS2": n2}
    res = {"patients": int(len(d.days)), "septic": int((d.pts["onset"] >= 0).sum()), "patient_hours": int(len(d.y)), "share_of_hours": float(d.y.mean()),
           "curves": {n: Q.curves(d.y, v) for n, v in s.items()}, "calibration": Q.reliability(d, V.sigmoid(risks[new]), list(M.resamples(d.pts["hosp"], V.BOOT))),
           "calibration_summary": M.calibration(d.y, V.sigmoid(risks[new])), "ranking": V.ranking(d, s, np.ones(len(d.days), bool))["A and B"], "groups": []}
    on = {n: np.isin(np.arange(len(d.y)), rows) for n, rows in [(n, at[n]["0.5"]) for n in risks] + [(N, at["NEWS2"]["usual"])]}
    for kind, name, who in [("Age", n, (d.age >= a) & (d.age < b)) for a, b, n in Q.AGES] + [("Sex", n, d.sex == k) for k, n in ((0, "Women"), (1, "Men"))]:
        q = Q.Some(d, who)
        g = {"kind": kind, "group": name, "patients": int(who.sum()), "septic": int((q.pts["onset"] >= 0).sum())}
        if g["septic"] >= Q.FEW:
            g["auroc"] = {k: r["auroc"] for k, r in V.ranking(Q.d_with_hosp(q), {n: v[q.keep] for n, v in s.items()}, np.ones(len(q.days), bool))["A and B"].items()}
            g["alerts"] = VC.measure(q, {n: np.flatnonzero(v[q.keep]) for n, v in on.items()})
        res["groups"].append(g)
    V.jsave(results / "curves.json", res)


# ------------------------------------------------------------------ the reasons, and the app
def risk(m, X):
    """Inputs -> risk on the log-odds scale."""
    return m["platt"][0] * score(m["models"], np.asarray(X)[:, m["cols"]], m["usual"]) + m["platt"][1]


def carry(m, X, usual, name, risk=risk, without=C.without):
    """In these ALERT hours, do the named readings carry more of the risk than all the others together?"""
    reads = m.get("reads") or [r for r in C.READS if set(C.READS[r]) & set(np.asarray(m["cols"]).tolist())]
    full = risk(m, X)
    fall = {r: full - risk(m, without(X, usual, [r])) for r in reads}
    names = [name({r: float(fall[r][i]) for r in reads}) for i in range(len(X))]
    part = lambda pick: full - risk(m, np.concatenate([without(X[i:i + 1], usual, pick(n)) for i, n in enumerate(names)]))
    a, b = part(lambda n: n), part(lambda n: [r for r in reads if r not in n])
    right = (a > b) & np.array([len(n) > 0 for n in names])
    return {"alert_hours": len(X), "named_beat_unnamed": float(right.mean()), "median_fall_named": float(np.median(a)), "median_fall_unnamed": float(np.median(b)),
            "how_many_named": {str(k): sum(len(n) == k for n in names) for k in range(5)},
            "first_named": {r: sum(bool(n) and n[0] == r for n in names) for r in reads}, "shown": bool(right.mean() >= .9)}


def why(work, results, most=4000):
    """The reasons check (VERSION3_PLAN.md, Changes). First rule: 2 or 3 names, on training patients. Second rule: up to 4 names, once, on validation patients."""
    from ..inputs import named
    results = Path(results)
    k = json.loads((results / "training_folds.json").read_text())["chosen"]
    m, d = final_model(work, k), Data(work, "train")
    usual = C.usual_values(np.asarray(d.X))
    alerts = lambda d, s: V.apply(d, s, m["settings"]["0.5"], V.WORSE)[0]
    if k == "L" and not (results / "explain.json").exists():
        s = m["platt"][0] * np.load(Path(work, "oof_%s.npy" % k)) + m["platt"][1]
        V.jsave(results / "explain.json", carry(m, np.asarray(d.X[np.sort(np.random.default_rng(0).permutation(alerts(d, s))[:most])]), usual, named))
    if (results / "explain_2.json").exists():
        raise SystemExit("both checks have been run")
    d = Data(work, "val")
    out = carry(m, np.asarray(d.X[alerts(d, risk(m, d.X))]), usual, C.named)
    V.jsave(results / "explain_2.json", out)
    return out


def to_app(work, results):
    """Adds the model to the app's file, beside version 1, which stays as it is."""
    import joblib
    import os
    from .. import icu
    results = Path(results)
    if not json.loads((results / "validation.json").read_text())["kept"]:
        raise SystemExit("version 3 wasn't kept")
    k = json.loads((results / "training_folds.json").read_text())["chosen"]
    m, f = final_model(work, k), icu.model_file()
    every = C.usual_values(np.asarray(Data(work, "train").X))
    b = joblib.load(f)
    b["chart"] = {"models": m["models"], "cols": m["cols"], "usual": m["usual"], "every": every, "platt": m["platt"], "setting": m["settings"][icu.RATE],
                  "reasons": bool(json.loads((results / "explain_2.json").read_text())["shown"])}
    joblib.dump(b, str(f) + ".tmp")
    os.replace(str(f) + ".tmp", str(f))
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("inputs", "fit", "choose", "ways", "val", "why", "app"))
    ap.add_argument("--root", default="data/challenge2019")
    ap.add_argument("--work", required=True)
    ap.add_argument("--set", choices=("v1", *SETS))
    ap.add_argument("--part", choices=("train", "val"))
    ap.add_argument("--results")
    a = ap.parse_args(argv)
    log = lambda s: print(s, flush=True)
    if a.step == "inputs":
        for p in (a.part,) if a.part else ("train", "val"):
            inputs(a.root, a.work, p, log)
    elif a.step == "fit":
        fit(a.work, a.set, log)
    elif a.step == "choose":
        choose(a.work, a.results, log)
    elif a.step == "val":
        validate(a.work, a.results, log)
    else:
        log({"why": why, "ways": ways, "app": to_app}[a.step](a.work, a.results))


if __name__ == "__main__":
    main()
