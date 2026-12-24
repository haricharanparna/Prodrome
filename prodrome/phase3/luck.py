"""How many detections would have happened anyway? Added on 24 December 2026, AFTER the validation results were seen. It
describes them and changes no choice.

A method that alerts often will sometimes alert before sepsis by luck. For each sepsis patient this looks at the same hours
(the 12 before their onset) in every patient of the same hospital who never got sepsis and was still being watched, and
counts how many had an ALERT then.

  python -m prodrome.phase3.luck <built folder> <results folder>
"""
import json
import sys
from pathlib import Path

import numpy as np

from . import metrics as M, run as R, simple as S
from .store import Store


def windows(rows, pts, call):
    """-> per sepsis patient: ALERT in the 12 hours before onset, and the share of never-septic patients with one in the same hours."""
    n, H = len(pts["onset"]), int(rows["hour"].max()) + 2
    hits, last = np.zeros((n, H), int), np.zeros(n, int)
    np.add.at(hits, (rows["pid"], rows["hour"]), call == 1)
    np.maximum.at(last, rows["pid"], rows["hour"])
    before = np.concatenate([np.zeros((n, 1), int), np.cumsum(hits, 1)], 1)                   # ALERTs before hour h
    who = np.flatnonzero(pts["onset"] >= 0)
    got, same = np.zeros(len(who)), np.zeros(len(who))
    for i, p in enumerate(who):
        o = int(pts["onset"][p])
        any_ = before[:, min(o, H)] > before[:, max(o - M.WINDOW_H, 0)]
        pool = (pts["onset"] == M.NEVER) & (pts["hosp"] == pts["hosp"][p]) & (last >= o - 1)
        got[i], same[i] = any_[p], any_[pool].mean()
    return got, same


def measure(built, folder, n_boot=1000):
    va = Store(built, "val")
    primary = json.loads(Path(folder, "results.json").read_text())["chosen_for_the_final_test"]["primary"]
    _, call, _ = S.crossfit(va, {primary: R.load_scores(built, *primary.split("_", 2)).mean(0)}, log=lambda *_: None)
    rows, pts = va.rows, va.patients
    hosp, rng, out, extra = pts["hosp"][pts["onset"] >= 0], np.random.default_rng(0), {}, {}
    draws = [np.concatenate([rng.choice(np.flatnonzero(hosp == h), (hosp == h).sum()) for h in np.unique(hosp)]) for _ in range(n_boot)]
    ci = lambda v: {"value": float(v.mean()), "ci95": M.interval([v[d].mean() for d in draws])}
    onset = pts["onset"][rows["pid"]]
    for name, key in (("Prodrome", primary), ("NEWS2", "NEWS2")):
        got, same = windows(rows, pts, call[key])
        extra[name] = got - same
        alert = (call[key] == 1) & (onset != -2)
        true = alert & (onset >= 0) & (onset > rows["hour"]) & (onset - rows["hour"] <= M.WINDOW_H)
        out[name] = {"detected": ci(got), "same_hours_without_sepsis": ci(same), "beyond_luck": ci(got - same),
                     "alerts": int(alert.sum()), "alerts_followed_by_sepsis_within_12h": int(true.sum())}
    out["Prodrome beyond NEWS2"] = ci(extra["Prodrome"] - extra["NEWS2"])
    Path(folder, "luck.json").write_text(json.dumps(out, indent=1))
    return out


if __name__ == "__main__":
    print(json.dumps(measure(sys.argv[1], sys.argv[2]), indent=1))
