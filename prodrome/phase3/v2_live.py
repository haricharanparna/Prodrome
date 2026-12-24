"""Report only (VERSION2_PLAN.md, 9c): models for a live bed with fewer sensors, by version 2's recipe.

Version 1 is used for past patients, but its inputs include whether a reading was just taken, which our sensors can't match.

Run after the sensor check of 9b. It changes no choice, and its models never enter the final test. The readings a bed doesn't
have are erased from every training patient, so no model learns from a stand-in value for them.

  python -m prodrome.phase3.v2_live --root <challenge2019> --built <version 1 folder> --out <version 2 folder> --results <folder>
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

from .. import inputs as I
from . import metrics as M, simple as S, v2 as V, v2_sensors as V9
from .store import Store, _save

LIVE = {"heart rate and breathing": ("temp", "spo2"), "heart rate, breathing and temperature": ("spo2",),
        "heart rate, breathing and oxygen": ("temp",)}
LABEL = "Trained on ICU records. Not tested with our sensors."


def table(d, gone):
    """Version 2's inputs with some readings never there."""
    W = np.array(d.W)
    W[:, [I.VITALS.index(v) for v in gone]] = np.nan
    X = I.from_window(W)
    person = I.columns(["person"])
    X[:, person] = d.X[:, person]
    return X


def _file(name):
    return name.replace(",", "").replace(" ", "_")


def varying(X):
    return np.flatnonzero((X != X[0]).any(0))


class LiveFits(V.Fits):
    """The same class, with the inputs of a bed that has fewer sensors."""

    def cols(self, groups):
        return self.X


def train(name, X, d, recipe, folder, log):
    """X: every input, with this bed's missing readings erased."""
    # out-of-fold scores for the calibration and alert settings, then the model on every training patient
    import joblib
    path = Path(folder, _file(name) + ".joblib")
    if not path.exists():
        everyone = np.ones(len(d.pts["onset"]), bool)
        F = LiveFits(d, S.folds(d.pts)[d.pid], path.with_suffix(""), log=log)
        keep = np.array([c for c in I.columns(recipe["groups"]) if c in set(varying(X))])
        F.X = X[:, keep]
        kinds = ("lr", "gbm") if recipe["kind"] == "average" else (recipe["kind"],)
        z = {k: F.oof(["live"], k, range(V.K), seeds=V.seeds_of(k)) for k in kinds}
        mine = {"groups": recipe["groups"], "kind": recipe["kind"], "platt": {k: V.platt(z[k], d.y) for k in kinds}}
        fin = V.final_settings(d, V.blend(mine, z.get), everyone)
        models = {k: [V.fit(k, F.X, d.y, sd) for sd in V.seeds_of(k)] for k in kinds}
        _save(path, lambda f: joblib.dump({"label": LABEL, "readings": name, "recipe": mine, "columns": keep, "models": models, "final": fin}, f))
        log("ready: " + name)
    return joblib.load(path)


def score(m, X):
    X = X[:, m["columns"]]
    return V.blend(m["recipe"], lambda k: np.mean([x.decision_function(X) for x in m["models"][k]], 0))


def run(root, built, out, log=print):
    import joblib
    out = Path(out)
    val, cv = (json.loads((out / f).read_text()) for f in ("validation.json", "cv.json"))
    d, v = V.Part(Store(built, "train"), out / "train"), V.Part(Store(built, "val"), out / "val")
    full = joblib.load(out / "model_AB" / "model.joblib")
    recipe, whole = full["recipe"], V.score_with(full, v.X)
    # every model and its settings is finished before a validation patient is scored
    ready = {n: train(n, table(d, gone), d, recipe, out / "live", log) for n, gone in LIVE.items()}
    n2, people = v.rows["NEWS2"].astype(float), np.ones(len(v.pts["onset"]), bool)
    scores = {V9.FULL: whole, "NEWS2": n2} | {n: score(ready[n], table(v, gone)) for n, gone in LIVE.items()}
    log("scored the validation patients, once")
    fin = {V9.FULL: cv["final_settings"]["v2"], "NEWS2": cv["final_settings"]["news2"]} | {n: ready[n]["final"] for n in LIVE}
    names, got, bad, quiet, prob = {"NEWS2": "NEWS2 tuned"}, {}, V9.trouble(root, v.st), {}, {}
    for n, s in scores.items():
        z, worse = fin[n]["platt"][0] * s + fin[n]["platt"][1], 2 if n == "NEWS2" else V.WORSE
        got[names.get(n, n)] = {r: dict(zip(("calls", "lead"), V.apply(v, z, fin[n]["settings"][r], worse)[1:])) for r in V.RATES}
        if n != "NEWS2":
            prob[n] = V.sigmoid(z)
            level = (fin[n]["settings"]["0.5"] or {"threshold": 99})["threshold"]
            fitted = [k for k, x in enumerate(I.VITALS) if x not in LIVE.get(n, ())]
            quiet[n] = float((bad[:, fitted].any(1) & (z < level)).mean())
    against = [(n, o) for n in LIVE for o in (V9.FULL, "NEWS2")]
    rank = V.ranking(v, scores, people, pairs=against)
    before = val["ranking"]["A and B"]["Version 2"]["auroc"]["value"]
    if abs(rank["A and B"][V9.FULL]["auroc"]["value"] - before) > 1e-4:
        raise SystemExit("the full version doesn't give the validation result again")
    _, calls, lead = V.news2_rate(v, people)
    why = {}
    for n, gone in LIVE.items():                                # section 6 for each model, on its own ALERT hours in training
        F = LiveFits(d, S.folds(d.pts)[d.pid], Path(out, "live", _file(n)))
        F.X = None                                              # every fit is already there
        s = V.blend(ready[n]["recipe"], lambda k: F.oof(["live"], k, range(V.K), seeds=V.seeds_of(k)))
        z = fin[n]["platt"][0] * s + fin[n]["platt"][1]
        why[n] = V.check_explanations(d, lambda X, n=n, gone=gone: score(ready[n], X), V.apply(d, z, fin[n]["settings"]["0.5"], V.WORSE)[0], gone)
    pairs = [("%s at %s" % (a, r), "%s at %s" % (names.get(b, b), r)) for a, b in against for r in V.RATES] + [("%s at NEWS2" % n, "NEWS2 at 5 or more") for n in LIVE]
    alerts = V.outcome(v, V.table_of(got, {"NEWS2 at 5 or more": {"calls": calls, "lead": lead}}), people, pairs=pairs)
    return {"status": "report only: it changed no choice, and these models never enter the final test. Validation patients.", "label": LABEL,
            "date": time.strftime("%Y-%m-%d"), "recipe_from_version": 2, "recipe": {k: recipe[k] for k in ("groups", "kind")}, "ranking": rank, "alerts": alerts,
            "calibration": {n: V.calibrated(v, p, people) for n, p in prob.items()}, "settings": {n: fin[n]["settings"] for n in LIVE}, "explanations": why,
            "share_shown_as_no_recent_reading": quiet}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("root", "built", "out", "results"):
        ap.add_argument("--" + name, required=True)
    a = ap.parse_args(argv)
    path = Path(a.results, "live.json")
    if path.exists():
        raise SystemExit("%s is already there: these models are scored once" % path)
    if not Path(a.results, "sensors.json").exists():
        raise SystemExit("the sensor check (v2_sensors) comes first")
    V.jsave(path, run(a.root, a.built, a.out, lambda m: print("%s  %s" % (time.strftime("%H:%M:%S"), m), flush=True)))


if __name__ == "__main__":
    main()
