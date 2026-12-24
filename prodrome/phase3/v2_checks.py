"""Two checks added on 24 December 2026, AFTER the version 2 results were seen (VERSION2_PLAN.md, Changes). They change no choice.

  luck:     how many detections would have happened anyway, at every workload, and how many patients get any alarm
  explain:  do version 1's named readings really carry its risk? Same rule as section 6: at least 90% of ALERT hours

  python -m prodrome.phase3.v2_checks luck|explain --root <challenge2019> --built <version 1 folder> --out <version 2 folder> --results <folder>
"""
import argparse
import itertools
import json
import time
from pathlib import Path

import numpy as np

from .. import inputs as I
from . import luck as L, metrics as M, run as R, simple as S, v2 as V
from .store import ARMS, PIECE, Store, make_piece

SHOW = 0.9
HOURS = 4000                                                    # ALERT hours looked at, as for version 2


def version1_folds(d, out):
    """Out-of-fold scores of version 1 on the training patients, from the saved fits."""
    fold = S.folds(d.pts)
    O = V.OldFits(d, fold[d.pid], Path(out, "old_AB"))
    O.old = None                                                # every fit must already be there
    return O.oof(["version1"], "gbm", range(V.K), seeds=V.SEEDS), fold


def alert_rows(d, out, cv, rate):
    """{method: rows where a call is made} on the training folds, with the settings each fold got from the others."""
    s1, fold = version1_folds(d, out)
    n2, got = d.rows["NEWS2"].astype(float), {"Version 1": [], "NEWS2 tuned": []}
    for f in range(V.K):
        rest, mine = (fold != f)[d.pid], (fold == f)[d.pid]
        a, b = V.platt(s1[rest], d.y[rest])
        for name, key, z, worse in (("Version 1", "v1", a * s1 + b, V.WORSE), ("NEWS2 tuned", "news2", n2, 2)):
            at = V.apply(d, z, cv["settings_per_fold"][key][rate][f], worse)[0]
            got[name].append(at[mine[at]])
    return {k: np.sort(np.concatenate(v)) for k, v in got.items()}


def usual_news2(d):
    return np.flatnonzero(M.calls(d.pid, d.rows["NEWS2"], np.zeros(len(d.y), bool), V.NEWS2_LIMIT) == 1)


def measure(d, rows, n_boot=V.BOOT):
    """rows: {method: alert rows} -> caught, luck, the difference, and patients with any alarm, with intervals on the same patients."""
    pts, o = d.pts, d.pts["onset"]
    sick, boots, out, beyond, anyone = np.flatnonzero(o >= 0), list(M.resamples(pts["hosp"], n_boot)), {}, {}, {}
    ci = lambda f: {"value": float(f(np.ones(len(o)))), "ci95": M.interval([f(w) for w in boots])}
    part = lambda x, m: (lambda w: float((w * m) @ x / max((w * m).sum(), 1e-9)))
    mean = lambda x: (lambda w: float(w[sick] @ x / max(w[sick].sum(), 1e-9)))
    for name, at in rows.items():
        call = np.zeros(len(d.y), np.int8)
        call[at] = 1
        got, same = L.windows(d.rows, pts, call)
        same = np.nan_to_num(same)
        some, per_day = (np.bincount(d.pid[at], minlength=len(o)) > 0).astype(float), np.bincount(d.pid[at], minlength=len(o))
        never = o == M.NEVER
        beyond[name], anyone[name] = got - same, some
        out[name] = {"caught": ci(mean(got)), "same_hours_without_sepsis": ci(mean(same)), "beyond_luck": ci(mean(got - same)),
                     "calls_per_day": float(per_day[never].sum() / d.days[never].sum()),
                     "any_alarm": {"all patients": ci(part(some, np.ones(len(o)))), "without sepsis": ci(part(some, never)), "with sepsis": ci(part(some, o >= 0))},
                     "patients_with_any_alarm": int(some.sum()), "patients": int(len(o))}
    for a, b in itertools.combinations(rows, 2):
        out["%s minus %s" % (a, b)] = {"beyond_luck": ci(mean(beyond[a] - beyond[b])), "any_alarm": ci(part(anyone[a] - anyone[b], np.ones(len(o))))}
    return out


def luck(root, built, out, log=print):
    cv = json.loads(Path(out, "cv.json").read_text())
    d, v = V.Part(Store(built, "train"), Path(out, "train")), V.Part(Store(built, "val"), Path(out, "val"))
    val = json.loads(Path(out, "validation.json").read_text())
    res = {"training folds": {}, "validation": {}}
    z1 = version1_scores(out, R.table(v.st, "off", R.columns(d.st, "off")))
    fin = cv["final_settings"]
    for r in V.RATES:
        res["training folds"][r] = measure(d, dict(alert_rows(d, out, cv, r), **{"NEWS2 at 5 or more": usual_news2(d)}))
        there = {"Version 1": V.apply(v, fin["v1"]["platt"][0] * z1 + fin["v1"]["platt"][1], fin["v1"]["settings"][r], V.WORSE)[0],
                 "NEWS2 tuned": V.apply(v, v.rows["NEWS2"].astype(float), fin["news2"]["settings"][r], 2)[0], "NEWS2 at 5 or more": usual_news2(v)}
        res["validation"][r] = measure(v, there)
        for where, saved in (("training folds", cv), ("validation", val)):                      # the same alerts as in the results
            for name in ("Version 1", "NEWS2 tuned"):
                was = saved["alerts"]["A and B"]["%s at %s" % (name, r)]["caught"]["value"]
                if abs(res[where][r][name]["caught"]["value"] - was) > 1e-6:
                    raise SystemExit("%s, %s at %s: these aren't the alerts of the results" % (where, name, r))
        log("measured at %s" % r)
    return res


def version1_scores(out, X):
    import joblib
    return np.mean([m.decision_function(X) for m in joblib.load(Path(out, "model_AB", "old.joblib"))], 0)


def explain(root, built, out, log=print):
    """Put the usual value in place of a vital sign's readings, build version 1's inputs again with its own code, and see how the risk moves."""
    st = Store(built, "train")
    d, cols = V.Part(st, Path(out, "train")), R.columns(st, "off")
    cv = json.loads(Path(out, "cv.json").read_text())
    s1, _ = version1_folds(d, out)
    fin = cv["final_settings"]["v1"]
    at = V.apply(d, fin["platt"][0] * s1 + fin["platt"][1], fin["settings"]["0.5"], V.WORSE)[0]
    at = np.sort(at[np.random.default_rng(0).permutation(len(at))[:HOURS]])
    people = np.unique(d.pid[at])
    key = lambda pid, hour: pid.astype(np.int64) * 1000 + hour
    want = key(d.pid[at], d.rows["hour"][at])
    sets = [()] + [c for n in (1, 2, 3) for c in itertools.combinations(I.VITALS, n)] + [tuple(I.VITALS)]
    risk, usual = {c: np.full(len(at), np.nan) for c in sets}, dict(zip(I.VITALS, I.USUAL))
    for k in range(0, len(people), PIECE):
        who = people[k:k + PIECE]
        paths = [str(Path(root, "training_set" + st.patients["hosp"][p], st.patients["id"][p] + ".psv")) for p in who]
        for c in sets:
            index, X = make_piece(paths, {"off": ARMS["off"]}, usual={v: usual[v] for v in c})
            have = key(who[index["pid"]], index["hour"])
            order = np.argsort(have)
            mine = np.flatnonzero(np.isin(want, have))
            risk[c][mine] = version1_scores(out, X["off"][order[np.searchsorted(have[order], want[mine])]][:, cols])
        log("%d of %d patients" % (min(k + PIECE, len(people)), len(people)))
    full = risk[()]
    again = version1_scores(out, R.table(st, "off", cols)[at])
    if np.isnan(np.array(list(risk.values()))).any() or not np.allclose(full, again, atol=1e-5):
        raise SystemExit("the inputs built again aren't the ones the model was trained on")
    return judge(full, risk)


def judge(full, risk):
    names = [I.named({v: float(full[i] - risk[(v,)][i]) for v in I.VITALS}) for i in range(len(full))]
    pick = lambda n: tuple(v for v in I.VITALS if v in n)
    a = np.array([full[i] - risk[pick(n)][i] for i, n in enumerate(names)])
    b = np.array([full[i] - risk[tuple(v for v in I.VITALS if v not in n)][i] for i, n in enumerate(names)])
    right = (a > b) & np.array([len(n) > 0 for n in names])
    return {"alert_hours": len(full), "named_beat_unnamed": float(right.mean()), "median_fall_named": float(np.median(a)), "median_fall_unnamed": float(np.median(b)),
            "how_many_named": {str(k): int(sum(len(n) == k for n in names)) for k in range(4)},
            "first_named": {v: int(sum(bool(n) and n[0] == v for n in names)) for v in I.VITALS}, "shown": bool(right.mean() >= SHOW)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("check", choices=["luck", "explain"])
    for name in ("root", "built", "out", "results"):
        ap.add_argument("--" + name, required=True)
    a = ap.parse_args(argv)
    path = Path(a.results, {"luck": "luck_all.json", "explain": "explain_v1.json"}[a.check])
    if path.exists():
        raise SystemExit("%s is already there" % path)
    res = {"luck": luck, "explain": explain}[a.check](a.root, a.built, a.out, lambda m: print("%s  %s" % (time.strftime("%H:%M:%S"), m), flush=True))
    V.jsave(path, dict(res, status="added after the version 2 results were seen. Changes no choice. The final test has not been opened."))


if __name__ == "__main__":
    main()
