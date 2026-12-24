"""The simple models trained on real past ICU records, as the app uses them (VERSION2_PLAN.md).

  past   version 1. It gives the status of the six real past patients in the Ward.
  live   version 2's inputs, one model for each set of readings a live bed can have. Report only.

Both use the alert setting for about 0.5 calls per patient per day, chosen on training patients only. REVIEW is off: on past
records it caught far fewer sepsis patients. The model file is made from patient records, so it stays on this computer, next to
the data folder, and never goes in Git. Without it the app says that the risk isn't available.

  python -m prodrome.icu --built <version 1 folder> --out <version 2 folder> --results <folder>      # makes the file
"""
import argparse
import json
import os
from pathlib import Path

import numpy as np

from . import inputs as I
from .records import data_dir

RATE = "0.5"
NEVER = {"threshold": 99.0, "hours_in_a_row": 1, "rising": False, "quiet_h": 8}       # no setting stayed within the limit: no ALERTs
WORSE = float(np.log(1.5))                                      # a new ALERT inside the quiet time needs odds this much higher
LABEL = "Trained on ICU records. Not tested with our sensors."
ALL_FOUR = "all four readings"
_cache = {}


def model_file():
    return Path(os.environ.get("PRODROME_ICU_MODELS") or data_dir().parent / "icu_models.joblib")


def load():
    """The bundle, or None if this computer doesn't have it."""
    path = model_file()
    if not path.exists():
        return None
    key = (str(path), path.stat().st_mtime)
    if key not in _cache:
        import joblib
        _cache.clear()
        _cache[key] = joblib.load(path)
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


# ------------------------------------------------------------------ past patients: version 1
def past_scores(path, model, series=None):
    """One record -> {hour: risk on the log-odds scale}, and the vital signs that raised it if the model may give reasons."""
    from .phase3.store import ARMS, make_piece

    def score(**kw):
        index, X = make_piece([str(path)], {"off": ARMS["off"]}, **kw)
        s = np.mean([m.decision_function(X["off"][:, model["cols"]]) for m in model["models"]], 0)
        return index["hour"].tolist(), model["platt"][0] * s + model["platt"][1]
    hours, z = score()
    why = {}
    if model.get("reasons"):
        fall = {v: z - score(usual={v: float(u)})[1] for v, u in zip(I.VITALS, I.USUAL)}
        why = {h: I.named({v: float(fall[v][i]) for v in I.VITALS}) for i, h in enumerate(hours)}
    return dict(zip(hours, z.tolist())), why


# ------------------------------------------------------------------ making the file
def bundle(built, out, results):
    import joblib
    from .phase3 import run as R, v2 as V, v2_live as VL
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


def main(argv=None):
    import joblib
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("built", "out", "results"):
        ap.add_argument("--" + n, required=True)
    a = ap.parse_args(argv)
    path = model_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle(a.built, a.out, a.results), str(path) + ".tmp")
    os.replace(str(path) + ".tmp", path)
    print("saved %s" % path)


if __name__ == "__main__":
    main()
