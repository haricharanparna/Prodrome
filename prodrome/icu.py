"""The simple models trained on real past ICU records, as the app uses them (VERSION2_PLAN.md).

  past   version 1. It gives the status of the six real past patients in the Ward.
  chart  version 4 or 3 (VERSION4_PLAN.md, VERSION3_PLAN.md), if this computer has it. It also reads blood pressure and blood tests, and then it gives that status.
  live   version 2's inputs, one model for each set of readings a live bed can have. Report only.

Both use the alert setting for about 0.5 calls per patient per day, chosen on training patients only. REVIEW is off: on past
records it caught far fewer sepsis patients. The file in results/ward_model.joblib holds learned rules only, no patient
records. A newer one next to the data folder is used first. Without either, the app says that the risk isn't available.

  python -m prodrome.icu --built <version 1 folder> --out <version 2 folder> --results <folder>      # makes the file
  python -m prodrome.icu --remake <folder outside Git>      # a computer with Challenge 2019 but no version folders: trains
                                                            # version 1 again from its published settings (past patients only)
"""
import argparse
import json
import os
from pathlib import Path

import numpy as np

from . import chart as C, inputs as I
from .records import PROJECT_DATA, data_dir

RATE = "0.5"
NEVER = {"threshold": 99.0, "hours_in_a_row": 1, "rising": False, "quiet_h": 8}       # no setting stayed within the limit: no ALERTs
WORSE = float(np.log(1.5))                                      # a new ALERT inside the quiet time needs odds this much higher
LABEL = "Trained on ICU records. Not tested with our sensors."
ALL_FOUR = "all four readings"
INCLUDED = Path(__file__).resolve().parents[1] / "results" / "ward_model.joblib"      # comes with the project
_cache = {}


def model_file():
    d = data_dir()                                          # beside the data folder, or inside the project's own, which Git ignores
    return Path(os.environ.get("PRODROME_ICU_MODELS") or (d if d == PROJECT_DATA else d.parent) / "icu_models.joblib")


def load():
    """The bundle, or None if this computer doesn't have it."""
    path = model_file()
    if not path.exists() and not os.environ.get("PRODROME_ICU_MODELS"):
        path = INCLUDED
    if not path.exists():
        return None
    key = (str(path), path.stat().st_mtime)
    if key not in _cache:
        import joblib
        _cache.clear()
        try:
            _cache[key] = joblib.load(path)
        except Exception as e:                              # saved by another version of scikit-learn
            if path != INCLUDED:
                raise
            print("The included Ward model couldn't be opened (%s). It was saved with scikit-learn 1.9." % e)
            _cache[key] = None
    return _cache[key]


def sigmoid(z):
    return float(1 / (1 + np.exp(-z)))


class Policy:
    """The alert rule of the results, hour by hour. `call` is True when a new ALERT is raised; `over` while the risk is at the alert level."""

    def __init__(self, setting):
        self.s, self.z, self.run, self.last = setting, [], 0, None

    def step(self, hour, z):
        s = self.s
        self.run = self.run + 1 if z >= s["threshold"] else 0
        rising = len(self.z) >= 3 and z > self.z[-3]
        self.z.append(z)
        over = self.run >= s["hours_in_a_row"] and (rising or not s["rising"])
        call = over and (self.last is None or hour - self.last[0] >= s["quiet_h"] or z >= self.last[1] + WORSE)
        if call:
            self.last = (hour, z)
        return over, call


# ------------------------------------------------------------------ past patients: version 3 if it is here, or version 1
def for_past(bundle):
    return bundle.get("chart") or bundle["past"]


def version(model):
    return model.get("version", 3 if "every" in model else 1)


def _kit(model):
    """The code that makes the inputs of version 3 or 4."""
    if version(model) == 3:
        return C
    from .phase3 import v4
    return v4


def reads(model):
    """The readings the model uses, in the app's own names."""
    if version(model) == 4:
        return list(_kit(model).READS)
    return [k for k, at in C.READS.items() if set(at) & set(np.asarray(model["cols"]).tolist())] if version(model) == 3 else list(I.VITALS)


def _chart(paths, model, change=None):
    """-> each row's patient and hour, and version 3's inputs. The hours are those of version 1's own code."""
    from .phase3.store import ARMS, make_piece
    index, _ = make_piece([str(p) for p in paths], {"off": ARMS["off"]})
    X, K = [], _kit(model)
    for p, path in enumerate(paths):
        chart, age = K.rows(path)
        hours = index["hour"][index["pid"] == p]
        for k, (hour, v) in (change or {}).items():
            for c in K.KEYS[k]:
                chart[c][hour] = v
        X.append(K.features(chart, age, hours))
    return index["pid"], index["hour"], np.concatenate(X)


def _votes(model, X):
    X = X if version(model) == 4 else X[:, model["cols"]]
    s = np.array([m.decision_function(C.fill(X, model["usual"])) for m in model["models"]])
    return model["platt"][0] * s + model["platt"][1]


def tests_on_file(paths, model):
    """For each record: {hour: {blood test: (value, hours old, the one before)}}, or nothing for version 1, which doesn't read them."""
    K = _kit(model) if version(model) > 1 else None
    return [K.results(K.rows(p)[0], range(1, 73)) for p in paths] if K else [{} for _ in paths]


def _past(paths, model, **kw):
    """-> each row's patient and hour, and each of the five models' own risk on the log-odds scale. Their mean is the risk Prodrome uses."""
    from .phase3.store import ARMS, make_piece
    index, X = make_piece([str(p) for p in paths], {"off": ARMS["off"]}, **kw)
    s = np.array([m.decision_function(X["off"][:, model["cols"]]) for m in model["models"]])
    return index["pid"], index["hour"], model["platt"][0] * s + model["platt"][1]


def past_details(paths, model):
    """For each record: {hour: risk on the log-odds scale}, the vital signs that raised it if the model may give reasons, and
    {hour: {"votes": each model's risk, "usual": {vital sign: the risk if all its readings were usual}}}. All records go through together."""
    if version(model) > 1:
        pid, hours, X = _chart(paths, model)
        each, names, name = _votes(model, X), reads(model), C.named
        usual = {v: _votes(model, _kit(model).without(X, model["every"], [v])).mean(0) for v in names} if model.get("reasons") else {}
    else:
        pid, hours, each = _past(paths, model)
        names, name = I.VITALS, I.named
        usual = {v: _past(paths, model, usual={v: float(u)})[2].mean(0) for v, u in zip(I.VITALS, I.USUAL)} if model.get("reasons") else {}
    z, out = each.mean(0), []
    for p in range(len(paths)):
        rows = [(int(hours[i]), i) for i in np.flatnonzero(pid == p)]
        out.append(({h: float(z[i]) for h, i in rows},
                    {h: name({v: float(z[i] - usual[v][i]) for v in names}) for h, i in rows} if usual else {},
                    {h: {"votes": [sigmoid(x) for x in each[:, i]], "usual": {v: sigmoid(q[i]) for v, q in usual.items()}} for h, i in rows}))
    return out


def past_scores(path, model):
    return past_details([path], model)[0][:2]


def what_if(path, model, hour, change):
    """The model's answer at one hour if these readings had been different then. {vital sign: value} -> (risk, the five votes)."""
    change = {k: (hour, v) for k, v in change.items()} or None
    if version(model) > 1:
        _, hours, X = _chart([path], model, change)
        each = _votes(model, X)
    else:
        _, hours, each = _past([path], model, change=change)
    i = hours.tolist().index(hour)
    return sigmoid(each.mean(0)[i]), [sigmoid(x) for x in each[:, i]]


# ------------------------------------------------------------------ making the file
def bundle(built, out, results):
    import joblib
    from .phase3 import run as R, v2_live as VL
    from .phase3.store import Store
    out, results = Path(out), Path(results)
    fin = json.loads((out / "cv.json").read_text())["final_settings"]
    read = lambda n: json.loads((results / n).read_text())
    whole, live = joblib.load(out / "model_AB" / "model.joblib"), read("live.json")
    past = {"models": joblib.load(out / "model_AB" / "old.joblib"), "cols": np.asarray(R.columns(Store(built, "train"), "off")),
            "platt": fin["v1"]["platt"], "setting": fin["v1"]["settings"][RATE], "reasons": bool(read("explain_v1.json")["shown"])}
    beds = {ALL_FOUR: {"gone": (), "recipe": whole["recipe"], "models": whole["models"], "columns": I.columns(whole["recipe"]["groups"]),
                       "platt": fin["v2"]["platt"], "setting": fin["v2"]["settings"][RATE], "reasons": bool(read("results.json")["cross_validation"]["explanations"]["shown"])}}
    for n, gone in VL.LIVE.items():
        m = joblib.load(out / "live" / (VL._file(n) + ".joblib"))
        beds[n] = {"gone": gone, "recipe": m["recipe"], "models": m["models"], "columns": m["columns"], "platt": m["final"]["platt"],
                   "setting": m["final"]["settings"][RATE] or NEVER, "reasons": bool(live["explanations"][n]["shown"])}
    return {"past": past, "live": beds, "label": LABEL}


def live_score(m, W, age=np.nan, sex=0):
    """inputs.window rows -> risk on the log-odds scale, by one live bed model."""
    W = I.without(W, list(m["gone"])) if m["gone"] else W
    X = I.from_window(W, age, sex)[:, m["columns"]]
    r = m["recipe"]
    ks = ("lr", "gbm") if r["kind"] == "average" else (r["kind"],)
    s = sum(r["platt"][k][0] * np.mean([x.decision_function(X) for x in m["models"][k]], 0) + r["platt"][k][1] for k in ks) / len(ks)
    return m["platt"][0] * s + m["platt"][1]


def _piece(job):
    """One piece of the training inputs, saved so a stopped run carries on where it was."""
    import torch
    from .phase3.store import ARMS, _save, make_piece
    torch.set_num_threads(1)
    folder, k, paths = job
    f = Path(folder, "piece_%03d.npz" % k)
    if not f.exists():
        index, X = make_piece(paths, {"off": ARMS["off"]})
        _save(f, lambda o: np.savez(o, X=X["off"], y=index["y"], pid=index["pid"]))
    return k


def _inputs(root, out, part, workers):
    from concurrent.futures import ProcessPoolExecutor
    from .phase3.split import check
    from .phase3.store import PIECE, _names, shuffled
    folder, ids = Path(out, part), shuffled(check(root, part))
    folder.mkdir(parents=True, exist_ok=True)
    where = {i: h for h in "AB" for i in _names(root, h)}
    paths = [str(Path(root, "training_set" + where[i], i + ".psv")) for i in ids]
    jobs = [(str(folder), n, paths[k:k + PIECE]) for n, k in enumerate(range(0, len(paths), PIECE))]
    with ProcessPoolExecutor(workers) as ex:
        for k in ex.map(_piece, jobs):
            print("%s: piece %d of %d" % (part, k + 1, len(jobs)), flush=True)
    return [Path(folder, "piece_%03d.npz" % n) for n in range(len(jobs))]


def _join(files, cols):
    X, y = [], []
    for f in files:
        with np.load(f) as z:
            X.append(z["X"][:, cols])
            y.append(z["y"])
    return np.concatenate(X), np.concatenate(y)


def remake(out, workers=3, results=None):
    """Version 1 again: the same training patients, inputs, seeds and published settings. Nothing is chosen here. The result must
    rank the validation patients as well as the published model did (AUROC within 0.005), or no file is made."""
    from sklearn.metrics import roc_auc_score
    from .phase3 import v2 as V
    root = data_dir() / "challenge2019"
    results = Path(results or Path(__file__).resolve().parent.parent / "results/v2_validation")
    r = json.loads((results / "results.json").read_text())
    fin, want = r["cross_validation"]["final_settings"]["v1"], r["validation"]["ranking"]["A and B"]["Version 1"]["auroc"]["value"]
    train, val = _inputs(root, out, "train", workers), _inputs(root, out, "val", workers)
    lo, hi = np.inf, -np.inf
    for f in train:                                         # inputs that ever vary, as in run.columns
        with np.load(f) as z:
            lo, hi = np.minimum(lo, z["X"].min(0)), np.maximum(hi, z["X"].max(0))
    cols = np.flatnonzero(hi > lo)
    X, y = _join(train, cols)
    models = []
    for seed in V.SEEDS:
        models.append(V.fit("gbm", X, y, seed))
        print("model %d of %d" % (seed + 1, len(V.SEEDS)), flush=True)
    X, y = _join(val, cols)
    got = float(roc_auc_score(y, np.mean([m.decision_function(X) for m in models], 0)))
    print("validation AUROC %.4f, published %.4f" % (got, want), flush=True)
    if abs(got - want) > 0.005:
        raise SystemExit("this isn't the published model, so no file was made")
    return {"past": {"models": models, "cols": cols, "platt": fin["platt"], "setting": fin["settings"][RATE],
                     "reasons": bool(json.loads((results / "explain_v1.json").read_text())["shown"])}, "label": LABEL}


def main(argv=None):
    import joblib
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("built", "out", "results"):
        ap.add_argument("--" + n)
    ap.add_argument("--remake", metavar="FOLDER")
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(argv)
    if not a.remake and not (a.built and a.out and a.results):
        ap.error("give --remake, or --built, --out and --results")
    path = model_file()
    if a.remake and path.exists():
        raise SystemExit("%s is already there" % path)      # never replaces the original
    made = remake(a.remake, a.workers, a.results) if a.remake else bundle(a.built, a.out, a.results)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(made, str(path) + ".tmp")
    os.replace(str(path) + ".tmp", path)
    print("saved %s" % path)


if __name__ == "__main__":
    main()
