"""The final test (FINAL_TEST_PLAN.md): version 4 on the locked patients, once. Every setting is read from results_final/choices.json, fixed before.

  python -m prodrome.phase3.last fix                                      writes choices.json, from the app's model and the training patients
  python -m prodrome.phase3.last rehearse --work <new folder>             the same code on the validation patients: must give their published numbers
  python -m prodrome.phase3.last run --work <new folder> --open-final-test       once

The results folder gets group results only: no patient, no patient ID.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from . import metrics as M, v2 as V, v3, v4
from .store import ARMS, build

ROOT = Path(__file__).resolve().parents[2]
RESULTS, OLD = ROOT / "results_final", ROOT / "results_v4_validation"
V4, N = "Version 4", "NEWS2"
PAIRS = {"main": ("NEWS2", "usual"), "extra 2": ("0.5", "0.5"), "extra 3": ("NEWS2", "NEWS2")}                    # version 4's setting, NEWS2's setting


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fix(work, out):
    import joblib
    f, m, t = RESULTS / "choices.json", joblib.load(Path(out, "model.joblib")), v3.Data(work, "train")
    if f.exists():
        raise SystemExit("the choices are already fixed")
    n2 = V.final_settings(t, t.rows["NEWS2"].astype(float), np.ones(len(t.pts["onset"]), bool), V.whole_numbers, 2, False)["settings"]
    f.parent.mkdir(exist_ok=True)
    V.jsave(f, {"model": V4, "model_sha256": sha(Path(out, "model.joblib")), "settings": {V4: m["settings"], N: n2}, "news2_usual": V.NEWS2_LIMIT})


def answer(calls, caught):
    """Rule 3 of PHASE3_PLAN.md. calls: (version 4, NEWS2 at 5 or more); caught: {where: difference}."""
    if calls[0] > 1.1 * calls[1]:
        return "not answered: version 4's workload was more than 10% above NEWS2's"
    lo, hi = caught["A and B"]["ci95"]
    if lo > 0:
        return "version 4 catches more sepsis patients than NEWS2" + ("" if min(caught[h]["value"] for h in "AB") >= 0 else ", but not at both hospitals")
    return "NEWS2 catches more sepsis patients than version 4" if hi < 0 else "no clear difference"


def measure(part, root, work, out, opened=False, log=print):
    import joblib
    c, f = json.loads((RESULTS / "choices.json").read_text()), Path(out, "model.joblib")
    if sha(f) != c["model_sha256"]:
        raise SystemExit("this isn't the model the plan fixed")
    m = joblib.load(f)
    if m["settings"] != c["settings"][V4]:
        raise SystemExit("the settings have changed since the plan was fixed")
    build(root, work, part, {"off": ARMS["off"]}, opened, log=log)
    if not Path(work, part, "chart.npy").exists():
        v3.inputs(root, work, part, log)
    if not Path(work, part, "x.npy").exists():
        v4.inputs(work, part, work, root, workers=2)
    log("inputs ready")
    d, X = v4._data(work, work, part)
    s = {V4: v4.risk(m, X), N: d.rows["NEWS2"].astype(float)}
    at = {n: {r: V.apply(d, s[n], c["settings"][n][r], w)[0] for r in V.RATES} for n, w in ((V4, V.WORSE), (N, 2))}
    at[N]["usual"] = v3.news2_usual(d)
    res, luck = v3.report(d, at, s, pairs=[(V4, N)])
    log("alerts and ranking ready")
    everyone = np.ones(len(d.pts["onset"]), bool)
    got = {n + " " + r: dict(zip(("calls", "lead"), V.tally(d, a))) for n, by in at.items() for r, a in by.items()}
    o = V.outcome(d, got, everyone, pairs=[("%s %s" % (V4, a), "%s %s" % (N, b)) for a, b in PAIRS.values()])
    res["differences"] = {k: {"caught": {w: o[w]["%s %s minus %s %s" % (V4, a, N, b)] for w in o}, "beyond_luck": v3.gain(d, luck[V4, a], luck[N, b])} for k, (a, b) in PAIRS.items()}
    res["by_hospital"] = {w: {k: o[w][k] for k in ("septic", "never", V4 + " NEWS2", N + " usual")} for w in o}
    res["median_warning_h"] = {k: o["A and B"][k]["median_warning_h"] for k in got}
    calls = [res["alerts"][n][r]["calls_per_day"] for n, r in ((V4, "NEWS2"), (N, "usual"))]
    res["answer"] = answer(calls, res["differences"]["main"]["caught"])
    res["calibration"] = M.calibration(d.y, V.sigmoid(s[V4]))
    on, rang = d.pts["onset"], got[V4 + " 0.5"]
    res["marks"] = {"caught": int(((on >= 0) & (rang["lead"] > 0)).sum()), "missed": int(((on >= 0) & (rang["lead"] == 0)).sum()),
                    "false_alarm": int(((on == M.NEVER) & (rang["calls"] > 0)).sum()), "quiet": int(((on == M.NEVER) & (rang["calls"] == 0)).sum()),
                    "late_left_out": int(((on < 0) & (on != M.NEVER)).sum())}
    res.update(patients=len(on), septic=int((on >= 0).sum()), patient_hours=len(d.y), date=time.strftime("%Y-%m-%d"))
    return res, d, s, at


def rehearse(root, work, out, log=print):
    """Validation patients again, through every step. Nothing new is learned: the numbers must be the ones already published."""
    res, d, s, at = measure("val", root, work, out, log=log)
    old = json.loads((OLD / "validation.json").read_text())
    bad = []

    def same(a, b, path):
        if isinstance(a, dict):
            for k in a:
                if k in b:
                    same(a[k], b[k], path + [k])
        elif isinstance(a, list):
            for i, (x, y) in enumerate(zip(a, b)):
                same(x, y, path + [str(i)])
        elif abs(a - b) > 1e-9 and not (a != a and b != b):
            bad.append("/".join(path))
    now = json.loads(json.dumps({k: res[k] for k in ("alerts", "ranking")}, default=float))
    for n in (V4, N):
        same(now["alerts"][n], old["alerts"][n], [n])
        same(now["ranking"]["A and B"][n], old["ranking"]["A and B"][n], [n, "ranking"])
    log("rehearsal: %s" % ("every number matches the published validation results" if not bad else "DIFFERENT: %s" % bad[:10]))
    log("wording: %s; marks: %s" % (res["answer"], res["marks"]))
    v3.pages(d, {V4: s[V4]}, at, Path(work))
    log("pages ready")
    return not bad


def run(root, work, out, open_final_test=False, log=print):
    f = RESULTS / "final.json"
    if f.exists():
        raise SystemExit("the final test has already been run")
    if open_final_test is not True:
        raise PermissionError("the final test is locked: --open-final-test, once, after both team members agree")
    res, d, s, at = measure("final_test", root, work, out, True, log)
    V.jsave(f, res)
    v3.pages(d, {V4: s[V4]}, at, RESULTS)
    (RESULTS / "luck_all.json").write_text((RESULTS / "luck_all.json").read_text().replace('"validation"', '"final_test"', 1))
    log("final test: " + res["answer"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("fix", "rehearse", "run"))
    ap.add_argument("--root", default="data/challenge2019")
    ap.add_argument("--work", default="data/v3_work")
    ap.add_argument("--out", default="data/v4_work")
    ap.add_argument("--open-final-test", action="store_true")
    a = ap.parse_args(argv)
    log = lambda s: print(time.strftime("%H:%M:%S ") + str(s), flush=True)
    if a.step == "fix":
        fix(a.work, a.out)
    elif a.step == "rehearse":
        raise SystemExit(0 if rehearse(a.root, a.work, a.out, log) else 1)
    else:
        run(a.root, a.work, a.out, a.open_final_test, log)


if __name__ == "__main__":
    main()
