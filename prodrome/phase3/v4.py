"""Version 4 (VERSION4_PLAN.md): version 3's inputs and more, and a worse blood test can never lower the risk. Never opens the final test.

  python -m prodrome.phase3.v4 inputs --work <version 3 folder> --out <folder> --part train|val
  python -m prodrome.phase3.v4 fit    --work .. --out ..                         out-of-fold scores, two seeds
  python -m prodrome.phase3.v4 final  --work .. --out ..                         the five models on every training patient
  python -m prodrome.phase3.v4 choose --work .. --out .. --results <new folder>
  python -m prodrome.phase3.v4 val    --work .. --out .. --results <folder>      once
  python -m prodrome.phase3.v4 app    --out .. --results <folder>                adds the kept model to the app's own model file
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from .. import chart as C
from ..scores import news2

# Blood tests version 3 didn't read, and which way is worse (0: the model decides)
OTHER = {"AST": 1, "Alkalinephos": 1, "BaseExcess": -1, "Calcium": -1, "Chloride": 0, "Magnesium": 0, "Phosphate": 1, "PTT": 1, "Hct": 0, "SaO2": -1, "EtCO2": 0,
         "Bilirubin_direct": 1, "TroponinI": 1, "Fibrinogen": 0}
WORST = {"Lactate": 1, "Creatinine": 1, "BUN": 1, "Bilirubin_total": 1, "FiO2": 1, "Platelets": -1, "HCO3": -1, "pH": -1}
LONG = ("HR", "Resp", "O2Sat", "Temp", "MAP")
EXTRA = [t + " " + p for t in OTHER for p in ("now", "change")] + [t + " worst48" for t in WORST] + [v + " " + p for v in LONG for p in ("mean24", "away24", "low24", "high24", "spread12")] \
    + ["fever", "white cells away", "vital points", "organ points"]
COLUMNS = C.COLUMNS + EXTRA


def _ways(vitals):
    out = []
    for c in COLUMNS:
        n = c.split(" ")[0]
        test = n in C.TESTS or n in OTHER
        w = {"organ points": 1, "fever": 1 if vitals else 0, "vital points": 1 if vitals else 0}.get(c, C.WORSE.get(n, OTHER.get(n, 0)))
        out.append(w if (test or c == "organ points" or vitals) and "spread" not in c else 0)
    return out


WAYS = {"tests": _ways(False), "all": _ways(True)}


def rows(path):
    """chart.rows and the other blood tests."""
    chart, age = C.rows(path)
    with open(path, encoding="utf-8") as f:
        head = f.readline().strip().split("|")
        a = np.array([[np.nan if v in ("NaN", "") else float(v) for v in ln.strip().split("|")] for ln in f if ln.strip()])
    t = a[:, head.index("ICULOS")].astype(int)
    for c in OTHER:
        chart[c] = np.full(t.max() + 1, np.nan)
        chart[c][t] = a[:, head.index(c)]
    return chart, age


def _window(x, k):
    return np.lib.stride_tricks.sliding_window_view(np.concatenate([np.full(k - 1, np.nan), x]), k)


def _points(x, cuts):
    """How many of the cuts a value has passed. Missing: none."""
    return sum((np.nan_to_num(np.where(np.isfinite(x), x, np.nan), nan=c - s) * s >= c * s).astype(float) for c, s in cuts)


def features(chart, age, hours):
    hours = np.asarray(hours, int)
    n, out = len(chart["HR"]), []
    held = {}
    with np.errstate(all="ignore"):
        for c in (*C.VITALS, *C.TESTS, *OTHER):
            held[c], at = C._held(chart[c], C.FRESH_V if c in C.VITALS else C.FRESH_T)
            if c in OTHER:
                before, k = np.full(n, np.nan), np.flatnonzero(np.isfinite(chart[c]))
                for i, j in zip(k[:-1], k[1:]):
                    before[j:] = chart[c][i]
                out += [held[c], held[c] - before]
        for c, s in WORST.items():
            w = _window(chart[c] * s, 48)
            out.append(np.where(np.isfinite(w).any(1), np.where(np.isfinite(w), w, -np.inf).max(1), np.nan) * s)
        for c in LONG:
            w, w12 = _window(chart[c], 24), _window(chart[c], 12)
            ok, seen = np.isfinite(w), np.isfinite(w).any(1)
            mean = np.nansum(w, 1) / ok.sum(1)
            m12 = np.nansum(w12, 1) / np.isfinite(w12).sum(1)
            out += [mean, held[c] - mean, np.where(seen, np.where(ok, w, np.inf).min(1), np.nan), np.where(seen, np.where(ok, w, -np.inf).max(1), np.nan),
                    np.sqrt(np.nansum((w12 - m12[:, None]) ** 2, 1) / np.isfinite(w12).sum(1))]
        out += [np.full(n, np.nan)] * 4
    return derive(np.concatenate([C.features(chart, age, hours), np.stack(out, 1)[hours].astype(np.float32)], 1))


def derive(X):
    """The columns that follow from other columns: two ratios, how far temperature and white cells are from usual, and two counts of points."""
    with np.errstate(all="ignore"):
        X, now = C.ratios(X), lambda c: X[:, COLUMNS.index(c + " now")]
        f = lambda c, u: np.where(np.isfinite(now(c)), now(c), u).astype(float)
        X[:, -4], X[:, -3] = np.abs(now("Temp") - 37), np.maximum(now("WBC") - 12, 0) + np.maximum(4 - now("WBC"), 0)
        X[:, -2] = news2({"hr": f("HR", 75.0), "rr": f("Resp", 16.0), "spo2": f("O2Sat", 98.0), "temp": f("Temp", 37.0), "sbp": f("SBP", 120.0), "gcs": np.full(len(X), 15.0)})
        X[:, -1] = (_points(now("Creatinine"), [(1.2, 1), (2, 1), (3.5, 1), (5, 1)]) + _points(now("Bilirubin_total"), [(1.2, 1), (2, 1), (6, 1), (12, 1)])
                    + _points(now("Platelets"), [(150, -1), (100, -1), (50, -1), (20, -1)]) + _points(now("MAP"), [(70, -1)]))
    return X


KEYS = dict(C.KEYS, ast=("AST",), alp=("Alkalinephos",), base=("BaseExcess",), calcium=("Calcium",), chloride=("Chloride",), magnesium=("Magnesium",), phosphate=("Phosphate",),
            ptt=("PTT",), haematocrit=("Hct",), sao2=("SaO2",), etco2=("EtCO2",), bilirubin_direct=("Bilirubin_direct",), troponin=("TroponinI",), fibrinogen=("Fibrinogen",))
READS = {k: [i for i, c in enumerate(COLUMNS) if c.split(" ")[0] in cols] for k, cols in KEYS.items()}


def without(X, usual, names):
    X = np.array(X)
    for n in names:
        X[:, READS[n]] = usual[READS[n]]
    return derive(X) if names else X


def results(chart, hours):
    return C.results(chart, hours, {k: c[0] for k, c in KEYS.items() if c[0] in C.TESTS or c[0] in OTHER})


def usual_values(X):
    m = np.nan_to_num(np.nanmedian(X, 0))
    m[["change" in c or "away24" in c for c in COLUMNS]] = 0
    return m.astype(np.float32)


# ------------------------------------------------------------------ the recipe: three kinds of trees, averaged
KINDS = ({"trees": 300, "ahead": 12, "cols": len(COLUMNS)}, {"trees": 300, "ahead": 12, "cols": len(C.COLUMNS)}, {"trees": 200, "ahead": 6, "cols": len(COLUMNS)})      # C, E and F in the plan
SHARE, CV_SEEDS, SEEDS = 0.15, (0, 1), (0, 1, 2, 3, 4)


def fill(X, usual):
    X = np.asarray(X)
    return np.where(np.isfinite(X), X, usual).astype(np.float32)


def train(X, d, who, seed, usual):
    from sklearn.ensemble import HistGradientBoostingClassifier as Trees
    onset, out = d.pts["onset"][d.pid], []
    for k in KINDS:
        y = (d.y == 1) | ((onset >= 0) & (d.rows["hour"] >= onset - k["ahead"]) & (d.rows["hour"] < onset))
        use = np.flatnonzero(who & (y | (np.random.default_rng([seed, 3]).random(len(y)) < SHARE)))
        m = Trees(learning_rate=0.05, max_iter=k["trees"], max_leaf_nodes=7, min_samples_leaf=200, max_features=0.5, early_stopping=False, random_state=seed, monotonic_cst=WAYS["tests"][:k["cols"]])
        out.append(m.fit(fill(X[use], usual)[:, :k["cols"]], y[use], sample_weight=np.where(y[use], 1, 1 / SHARE)))
    return C.Average(out, [k["cols"] for k in KINDS])


def scores(models, X, usual):
    return np.concatenate([np.mean([m.decision_function(fill(q, usual)) for m in models], 0) for q in np.array_split(X, max(1, len(X) // 40000))])


def _data(work, out, part):
    from .v3 import Data
    return Data(work, part), np.load(Path(out, part, "x.npy"), mmap_mode="r")


def _fold(job):
    work, out, k = job
    from . import simple as S
    d, X = _data(work, out, "train")
    fold = S.folds(d.pts)[d.pid]
    usual = usual_values(np.asarray(X[np.flatnonzero(fold != k)[::4]]))
    at = np.flatnonzero(fold == k)
    np.save(Path(out, "fold_%d.npy" % k), scores([train(X, d, fold != k, seed, usual) for seed in CV_SEEDS], np.asarray(X[at]), usual))
    return k


def fit(work, out, workers=2, log=print):
    from . import metrics as M, simple as S
    with ProcessPoolExecutor(workers) as ex:
        list(ex.map(_fold, [(work, out, k) for k in range(5)]))
    d, _ = _data(work, out, "train")
    fold, s = S.folds(d.pts)[d.pid], np.zeros(len(d.y), np.float32)
    for k in range(5):
        s[fold == k] = np.load(Path(out, "fold_%d.npy" % k))
        log("fold %d: AUROC %.4f" % (k + 1, M.Ranking(d.y[fold == k], s[fold == k], d.pid[fold == k])()[0]))
    np.save(Path(out, "oof.npy"), s)


def _seed(job):
    work, out, seed = job
    d, X = _data(work, out, "train")
    return train(X, d, np.ones(len(d.y), bool), seed, usual_values(np.asarray(X[::4])))


def final(work, out, workers=2, log=print):
    import joblib
    from . import v2 as V
    d, X = _data(work, out, "train")
    with ProcessPoolExecutor(workers) as ex:
        ms = list(ex.map(_seed, [(work, out, s) for s in SEEDS]))
    fin = V.final_settings(d, np.load(Path(out, "oof.npy")), np.ones(len(d.pts["onset"]), bool))
    joblib.dump({"version": 4, "models": ms, "usual": usual_values(np.asarray(X[::4])), **fin}, Path(out, "model.joblib"))


def risk(m, X):
    return m["platt"][0] * scores(m["models"], X, m["usual"]) + m["platt"][1]


def _part(job):
    folder, k, todo = job
    np.save(Path(folder, "x_%03d.npy" % k), np.concatenate([features(*rows(p), h) for p, h in todo]))
    return k


def inputs(work, part, out, root="data/challenge2019", workers=5):
    from .v3 import Data
    d, out = Data(work, part), Path(out, part)
    out.mkdir(parents=True, exist_ok=True)
    ends = np.append(np.flatnonzero(np.diff(d.pid)) + 1, len(d.y))
    todo = [(str(Path(root, "training_set" + d.pts["hosp"][d.pid[a]], d.pts["id"][d.pid[a]] + ".psv")), d.rows["hour"][a:b]) for a, b in zip(np.append(0, ends[:-1]), ends)]
    jobs = [(str(out), n, todo[i:i + 300]) for n, i in enumerate(range(0, len(todo), 300))]
    with ProcessPoolExecutor(workers) as ex:
        list(ex.map(_part, jobs))
    X, a = np.lib.format.open_memmap(str(out / "x.npy"), "w+", np.float32, (len(d.y), len(COLUMNS))), 0
    for _, k, _ in jobs:
        f = out / ("x_%03d.npy" % k)
        q = np.load(f)
        X[a:a + len(q)] = q
        a += len(q)
        f.unlink()
    assert a == len(d.y)
    X.flush()


def choose(work, out, results, log=print):
    from . import simple as S, v2 as V, v3
    d, results = v3.Data(work, "train"), Path(results)
    results.mkdir(parents=True, exist_ok=True)
    fold = S.folds(d.pts)[d.pid]
    s = {"Version 4": np.load(Path(out, "oof.npy")), "Version 3": np.load(Path(work, "oof_L.npy"))}
    at = {n: v3.alerts_cv(d, v) for n, v in s.items()}
    log("alerts ready")
    s["NEWS2"] = d.rows["NEWS2"].astype(np.float32)
    res, luck = v3.report(d, at, s, pairs=[("Version 4", "Version 3"), ("Version 4", "NEWS2")])
    auc = V.auroc_gain(V.Sub(d, np.ones(len(d.y), bool)), s["Version 4"], s["Version 3"], fold, range(V.K))
    diff = {r: v3.gain(d, luck["Version 4", r], luck["Version 3", r]) for r in V.RATES}
    ok = [auc["gain"] >= 0, all(v["value"] >= -0.02 for v in diff.values())]
    res["rule"] = {"auroc": auc, "beyond_luck_minus_version_3": diff, "conditions": [bool(x) for x in ok]}
    res["chosen"] = all(ok)
    V.jsave(results / "training_folds.json", res)
    log("chosen: %s" % res["chosen"])


def validate(work, out, results, log=print):
    """Once. Version 3 and version 1 are scored again on the same patients, to compare."""
    import joblib
    from . import v2 as V, v3
    results = Path(results)
    if (results / "validation.json").exists():
        raise SystemExit("validation has already been run")
    if not json.loads((results / "training_folds.json").read_text())["chosen"]:
        raise SystemExit("version 4 wasn't chosen")
    m, (d, X), t = joblib.load(Path(out, "model.joblib")), _data(work, out, "val"), v3.Data(work, "train")
    root = Path(__file__).resolve().parents[2]
    m3, old = v3.final_model(work, "L"), joblib.load(root / "data" / "icu_models.joblib")["past"]
    X1 = np.concatenate([d.st.features("off", i)[:, old["cols"]] for i in range(d.st.n_pieces)])
    s = {"Version 4": risk(m, X), "Version 3": v3.risk(m3, d.X), "Version 1": old["platt"][0] * np.mean([x.decision_function(X1) for x in old["models"]], 0) + old["platt"][1],
         "NEWS2": d.rows["NEWS2"].astype(float)}
    v1 = json.loads((root / "results_v2_validation" / "results.json").read_text())["cross_validation"]["final_settings"]["v1"]["settings"]
    n2 = V.final_settings(t, t.rows["NEWS2"].astype(float), np.ones(len(t.pts["onset"]), bool), V.whole_numbers, 2, False)["settings"]
    at = {n: {r: V.apply(d, s[n], c[r], w)[0] for r in V.RATES} for n, c, w in (("Version 4", m["settings"], V.WORSE), ("Version 3", m3["settings"], V.WORSE), ("Version 1", v1, V.WORSE), ("NEWS2", n2, 2))}
    at["NEWS2"]["usual"] = v3.news2_usual(d)
    res, luck = v3.report(d, at, s, pairs=[("Version 4", n) for n in ("Version 3", "Version 1", "NEWS2")])
    res["beyond_luck_difference"] = {b: {r: v3.gain(d, luck["Version 4", r], luck[b, r]) for r in V.RATES} for b in ("Version 3", "Version 1", "NEWS2")}
    a = {n: q["auroc"]["value"] for n, q in res["ranking"]["A and B"].items()}
    res["kept"] = bool(a["Version 4"] >= a["Version 3"] - 0.01 and a["Version 4"] >= a["Version 1"])
    v3.pages(d, {k: v for k, v in s.items() if k != "NEWS2"}, at, results)
    from .. import icu
    alert = at["Version 4"]["0.5"]
    over = V.apply(d, s["Version 4"], m["settings"]["0.5"], V.WORSE)[0]
    assert len(alert) == len(over)
    res["reasons"] = v3.carry(dict(m, reads=list(READS)), np.asarray(X[over]), m["usual"], C.named, risk, without)
    res["reasons_shown"] = res["reasons"]["shown"]
    V.jsave(results / "validation.json", res)
    log("kept: %s, reasons shown: %s, setting at %s" % (res["kept"], res["reasons_shown"], icu.RATE))


def to_app(out, results):
    import joblib
    import os
    from .. import icu
    r = json.loads((Path(results) / "validation.json").read_text())
    if not r["kept"]:
        raise SystemExit("version 4 wasn't kept")
    m, f = joblib.load(Path(out, "model.joblib")), icu.model_file()
    b = joblib.load(f)
    b["chart"] = {"version": 4, "models": m["models"], "usual": m["usual"], "every": m["usual"], "platt": m["platt"], "setting": m["settings"][icu.RATE], "reasons": r["reasons_shown"]}
    joblib.dump(b, str(f) + ".tmp")
    os.replace(str(f) + ".tmp", str(f))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("inputs", "fit", "final", "choose", "val", "app"))
    ap.add_argument("--work")
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", choices=("train", "val"))
    ap.add_argument("--results")
    a = ap.parse_args(argv)
    if a.step == "inputs":
        inputs(a.work, a.part, a.out)
    elif a.step in ("fit", "final"):
        {"fit": fit, "final": final}[a.step](a.work, a.out)
    elif a.step == "app":
        to_app(a.out, a.results)
    else:
        {"choose": choose, "val": validate}[a.step](a.work, a.out, a.results)


if __name__ == "__main__":
    main()
