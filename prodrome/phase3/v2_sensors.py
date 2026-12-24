"""Report only (VERSION2_PLAN.md, 9b): the chosen version on the validation patients, as if a sensor had never been there.

Run after the choice between versions is fixed. It changes no choice, trains nothing, and keeps the calibration and alert settings.

  python -m prodrome.phase3.v2_sensors --root <challenge2019> --built <version 1 folder> --out <version 2 folder> --results <folder>
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

from .. import inputs as I
from ..datasets.challenge2019 import read_stay
from . import metrics as M, run as R, v2 as V
from .store import ARMS, PIECE, Store, make_piece

TESTS = {"without temperature": ("temp",), "without oxygen": ("spo2",), "without both": ("temp", "spo2")}
FULL = "all readings"


def erased(stay, vitals):
    return dict(stay, series={k: x for k, x in stay["series"].items() if k not in vitals})


def stays(root, st):
    """Every patient of a Store, in its order, with their rows."""
    ends = np.append(np.flatnonzero(np.diff(st.rows["pid"])) + 1, len(st.rows["pid"]))
    a = 0
    for b in ends:
        p = st.rows["pid"][a]
        yield slice(a, b), read_stay(str(Path(root, "training_set" + st.patients["hosp"][p], st.patients["id"][p] + ".psv")))
        a = b


def new_inputs(root, st, vitals):
    """Version 2's inputs, through prodrome/inputs.py."""
    X = np.zeros((len(st.rows["y"]), len(I.COLUMNS)), np.float32)
    for rows, s in stays(root, st):
        X[rows] = I.inputs(erased(s, vitals)["series"], st.rows["hour"][rows], s["age"], s["sex"])
    return X


def old_inputs(root, st, vitals, cols):
    """Version 1's inputs, through its own code."""
    out, ids, hosp = [], st.patients["id"], st.patients["hosp"]
    for k in range(0, len(ids), PIECE):
        paths = [str(Path(root, "training_set" + h, i + ".psv")) for h, i in zip(hosp[k:k + PIECE], ids[k:k + PIECE])]
        index, X = make_piece(paths, {"off": ARMS["off"]}, without=vitals)
        out.append((index["pid"] + k, index["hour"], X["off"][:, cols]))
    pid, hour, X = (np.concatenate(a) for a in zip(*out))
    if not (np.array_equal(pid, st.rows["pid"]) and np.array_equal(hour, st.rows["hour"])):
        raise SystemExit("erasing readings changed which patient-hours are scored")
    return X


def trouble(root, st):
    """(rows, vital signs): the reading can't be trusted. Each vital sign on its own, so one that isn't fitted can be left out."""
    out = np.zeros((len(st.rows["y"]), len(I.VITALS)), bool)
    for rows, s in stays(root, st):
        for i, now in zip(range(rows.start, rows.stop), st.rows["hour"][rows]):
            for v in I.problems(s["series"], now):
                out[i, I.VITALS.index(v)] = True
    return out


def differences(v, got, people):
    """Change in caught and in calls per day against the full version, on the same resampled patients."""
    out, o, boots = {}, v.pts["onset"], list(M.resamples(v.pts["hosp"], V.BOOT))
    for where, here in V.sites(v, people).items():
        sick, never = (here & (o >= 0)).astype(float), (here & (o == M.NEVER)).astype(float)
        out[where] = {}
        for name in TESTS:
            for r in V.RATES:
                a, b = got[name][r], got[FULL][r]
                hit, more = (a["lead"] > 0).astype(float) - (b["lead"] > 0), a["calls"].astype(float) - b["calls"]
                caught = lambda w: float((w * sick) @ hit / max((w * sick).sum(), 1e-9))
                calls = lambda w: float((w * never) @ more / max((w * never) @ v.days, 1e-9))
                one = np.ones(len(o))
                out[where]["%s at %s" % (name, r)] = {"caught": {"value": caught(one), "ci95": M.interval([caught(w) for w in boots])},
                                                      "calls_per_day": {"value": calls(one), "ci95": M.interval([calls(w) for w in boots])}}
    return out


def run(root, built, out, log=print, version=None):
    """version: 2 for the live bed's model. Left out: the version chosen for past patients."""
    import joblib
    out = Path(out)
    if not (out / "validation.json").exists():
        raise SystemExit("the choice between versions isn't fixed yet: this check comes after it")
    val, cv = (json.loads((out / f).read_text()) for f in ("validation.json", "cv.json"))
    which, st = version or val["confirm"]["version"], Store(built, "val")
    v = V.Part(st, out / "val")
    fin, people = cv["final_settings"]["v%d" % which], np.ones(len(st.patients["onset"]), bool)
    if which == 2:
        model = joblib.load(out / "model_AB" / "model.joblib")
        score, make = (lambda X: V.score_with(model, X)), (lambda gone: new_inputs(root, st, gone))
    else:
        models, cols = joblib.load(out / "model_AB" / "old.joblib"), R.columns(Store(built, "train"), "off")
        score, make = (lambda X: np.mean([m.decision_function(X) for m in models], 0)), (lambda gone: old_inputs(root, st, gone, cols))
    scores, got, bad, quiet = {}, {}, trouble(root, st), {}
    for name, gone in ({FULL: ()} | TESTS).items():
        s = scores[name] = score(make(gone))
        z = fin["platt"][0] * s + fin["platt"][1]
        got[name] = {}
        for r in V.RATES:
            _, c, lead = V.apply(v, z, fin["settings"][r], V.WORSE)
            got[name][r] = {"calls": c, "lead": lead}
        level = (fin["settings"]["0.5"] or {"threshold": 99})["threshold"]
        fitted = [k for k, x in enumerate(I.VITALS) if x not in gone]
        quiet[name] = float((bad[:, fitted].any(1) & (z < level)).mean())
        log("scored " + name)
    rank = V.ranking(v, scores, people, pairs=[(n, FULL) for n in TESTS])
    before = val["ranking"]["A and B"]["Version %d" % which]["auroc"]["value"]
    if abs(rank["A and B"][FULL]["auroc"]["value"] - before) > 1e-4:
        raise SystemExit("the full version doesn't give the validation result again: %.5f, was %.5f" % (rank["A and B"][FULL]["auroc"]["value"], before))
    return {"status": "report only: it changed no choice. Validation patients. The final test has not been opened.", "date": time.strftime("%Y-%m-%d"),
            "version": which, "ranking": rank, "alerts": V.outcome(v, V.table_of(got), people), "differences": differences(v, got, people),
            "share_shown_as_no_recent_reading": quiet}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("root", "built", "out", "results"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--version", type=int, choices=(1, 2), help="default: the chosen version")
    a = ap.parse_args(argv)
    path = Path(a.results, "sensors.json")
    if path.exists():
        raise SystemExit("%s is already there" % path)
    res = run(a.root, a.built, a.out, lambda m: print("%s  %s" % (time.strftime("%H:%M:%S"), m), flush=True), a.version)
    path.parent.mkdir(parents=True, exist_ok=True)
    V.jsave(path, res)


if __name__ == "__main__":
    main()
