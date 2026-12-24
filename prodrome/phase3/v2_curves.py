"""ROC, precision-recall and calibration curves, and fairness by age and sex, for version 1 and NEWS2 on the validation patients.

Added on 24 December 2026, AFTER the validation results were seen (VERSION2_PLAN.md, Changes). It changes no choice, trains nothing and
never opens the final test. Only group totals are saved: no patient, and no group with fewer than 10 sepsis patients gets a detection number.

  python -m prodrome.phase3.v2_curves --built <version 1 folder> --out <version 2 folder> --results <folder>
"""
import argparse
import json
from pathlib import Path

import numpy as np

from .. import inputs as I
from . import metrics as M, run as R, v2 as V
from .store import Store
from .v2_checks import measure, usual_news2, version1_scores

AGES = ((0, 50, "Under 50"), (50, 65, "50 to 64"), (65, 80, "65 to 79"), (80, 200, "80 or over"))
FEW = 10
BANDS = 10


def thin(x, y, n=120):
    """At most n points of a curve, evenly spread along it, with both ends."""
    step = np.append(0, np.cumsum(np.hypot(np.diff(x), np.diff(y))))
    k = np.unique(np.searchsorted(step, np.linspace(0, step[-1], n)).clip(0, len(x) - 1))
    return [[round(float(a), 4), round(float(b), 4)] for a, b in zip(x[k], y[k])]


def curves(y, s):
    o = np.argsort(-s, kind="stable")
    y, s = y[o].astype(float), s[o]
    ends = np.append(np.flatnonzero(np.diff(s)), len(s) - 1)
    tp, fp = np.cumsum(y)[ends], np.cumsum(1 - y)[ends]
    recall = tp / tp[-1]
    return {"roc": thin(np.append(0, fp / fp[-1]), np.append(0, recall)), "pr": thin(recall, tp / (tp + fp))}


def reliability(d, p, boots):
    """Ten equal groups of patient-hours by risk: what was predicted, and how often sepsis came, with intervals over patients."""
    group = np.empty(len(p), int)
    for g, k in enumerate(np.array_split(np.argsort(p, kind="stable"), BANDS)):
        group[k] = g
    n = len(d.pts["onset"])
    hours, sepsis = np.zeros((BANDS, n)), np.zeros((BANDS, n))
    np.add.at(hours, (group, d.pid), 1)
    np.add.at(sepsis, (group, d.pid), d.y)
    many = np.array([(sepsis @ w) / np.maximum(hours @ w, 1e-9) for w in boots])
    return [{"predicted": float(p[group == g].mean()), "observed": float(d.y[group == g].mean()), "ci95": M.interval(many[:, g])} for g in range(BANDS)]


class Some:
    """A Part with only these patients."""

    def __init__(self, d, who):
        keep, new = who[d.pid], np.cumsum(who) - 1
        self.rows = {k: v[keep] for k, v in d.rows.items()}
        self.rows["pid"] = self.pid = new[d.pid[keep]]
        self.pts, self.y, self.days = {k: v[who] for k, v in d.pts.items()}, d.y[keep], d.days[who]
        self.keep = keep


def everything(built, out, log=print):
    v = V.Part(Store(built, "val"), Path(out, "val"))
    fin = json.loads(Path(out, "cv.json").read_text())["final_settings"]["v1"]
    st = Store(built, "train")
    z = version1_scores(out, R.table(v.st, "off", R.columns(st, "off")))
    p, n2 = V.sigmoid(fin["platt"][0] * z + fin["platt"][1]), v.rows["NEWS2"].astype(float)
    alert = V.apply(v, fin["platt"][0] * z + fin["platt"][1], fin["settings"]["0.5"], V.WORSE)[0]
    boots = list(M.resamples(v.pts["hosp"], V.BOOT))
    res = {"patients": int(len(v.days)), "septic": int((v.pts["onset"] >= 0).sum()), "patient_hours": int(len(v.y)), "share_of_hours": float(v.y.mean()),
           "curves": {"Version 1": curves(v.y, z), "NEWS2": curves(v.y, n2)}, "calibration": reliability(v, p, boots),
           "calibration_summary": M.calibration(v.y, p), "ranking": V.ranking(v, {"Version 1": z, "NEWS2": n2}, np.ones(len(v.days), bool))["A and B"], "groups": []}
    log("curves ready")
    first = np.unique(v.pid, return_index=True)[1]                                     # age and sex, the same in every hour of a stay
    age, sex = (np.asarray(v.X[first, I.COLUMNS.index(c)], float) for c in ("age", "sex"))
    groups = [("Age", name, (age >= a) & (age < b)) for a, b, name in AGES] + [("Sex", name, sex == k) for k, name in ((0, "Women"), (1, "Men"))]
    at = np.zeros(len(v.y), bool), np.zeros(len(v.y), bool)
    at[0][alert] = True
    at[1][usual_news2(v)] = True
    for kind, name, who in groups:
        d = Some(v, who)
        g = {"kind": kind, "group": name, "patients": int(who.sum()), "septic": int((d.pts["onset"] >= 0).sum())}
        if g["septic"] >= FEW:
            g["auroc"] = {k: r["auroc"] for k, r in V.ranking(d_with_hosp(d), {"Version 1": z[d.keep], "NEWS2": n2[d.keep]}, np.ones(len(d.days), bool))["A and B"].items()}
            m = measure(d, {"Version 1": np.flatnonzero(at[0][d.keep]), "NEWS2 at 5 or more": np.flatnonzero(at[1][d.keep])})
            g["alerts"] = {k: m[k] for k in ("Version 1", "NEWS2 at 5 or more")}
        res["groups"].append(g)
        log("%s, %s: done" % (kind, name))
    unknown = int((~np.isfinite(age)).sum()), int((~np.isin(sex, (0, 1))).sum())
    return dict(res, unknown={"age": unknown[0], "sex": unknown[1]})


def d_with_hosp(d):
    d.hosp = d.pts["hosp"][d.pid]
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ("built", "out", "results"):
        ap.add_argument("--" + k, required=True)
    a = ap.parse_args(argv)
    V.jsave(Path(a.results, "curves.json"), everything(a.built, a.out))


if __name__ == "__main__":
    main()
