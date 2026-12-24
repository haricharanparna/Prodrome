"""Phase 3 with simple models only, on one laptop (PHASE3_PLAN.md, change of 24 December 2026). Validation results only: this
file never opens the final test. Every step can be stopped and started again; finished work is skipped.

  python -m prodrome.phase3.simple trial --root <challenge2019> --out <folder>    everything on 300 training patients
  python -m prodrome.phase3.simple all   --root <challenge2019> --out <folder> --results <new results folder>

The results folder gets group results only: no patient, no patient ID.
"""
import argparse
import csv
import json
import tempfile
import time
from pathlib import Path

import numpy as np

from . import metrics as M, run as R
from .split import FOLDER, MAX_HOURS, read_part
from .store import ARMS, Store, _names, _save, build, make_piece, shuffled

FOLDS = 5
SHUFFLES, SHUFFLE_OK = 3, (0.45, 0.55)
TOO_GOOD_AUROC, TOO_GOOD_GAIN = 0.80, 0.20                      # above these: look for a mistake first
LOW_SBP = 100                                                   # the app's own rule (qSOFA)
FEW = 20                                                        # fewer REVIEWs followed by sepsis: too few to say
KINDS = ("gbm", "lr")


# ------------------------------------------------------------------ training
def train_all(out, tr, va, log=print):
    """Rule 1 on gradient boosting first, then everything else with the chosen baseline version."""
    for seed in R.SEEDS:
        for arm in ARMS:
            R.do_run(out, tr, va, "gbm", arm, "AB", seed, log)
    path = Path(out, "baseline.json")
    if not path.exists():
        found = R.choose_baseline(out, va, kind="gbm")
        _save(path, lambda f: f.write(json.dumps(found, indent=1, default=float).encode()))
    arm = json.loads(path.read_text())["arm"]
    log("rule 1, baseline: " + arm)
    for kind, a, sites in methods(arm):
        for seed in R.SEEDS if kind == "gbm" else (0,):
            R.do_run(out, tr, va, kind, a, sites, seed, log)
    return arm


def methods(arm):
    return list(dict.fromkeys([(k, a, "AB") for k in KINDS for a in (arm, "off")] +
                              [(k, arm, s) for k in KINDS for s in ("A", "AB_small")]))


def choose(out, va, log=print):
    """Every choice for the final test, from all validation patients. Written once; run.final() reads it."""
    path = Path(out, "choices.json")
    if path.exists():
        return json.loads(path.read_text())
    base = json.loads(Path(out, "baseline.json").read_text())
    arm, rows, pts = base["arm"], va.rows, va.patients
    auc = {k: float(M.Ranking(rows["y"], R.load_scores(out, k, arm, "AB").mean(0), rows["pid"])()[0]) for k in KINDS}
    best = max(auc, key=auc.get)
    chosen = {}
    for k, a, sites in methods(arm):
        mine = np.isin(pts["hosp"], ["A"] if sites == "A" else ["A", "B"])[rows["pid"]]      # a hospital-A model never sees B
        chosen["%s_%s_%s" % (k, a, sites)] = R.settings(rows, pts, R.load_scores(out, k, a, sites).mean(0), mine)
        log("alert settings chosen: %s %s %s" % (k, a, sites))
    news2 = M.summary(M.per_patient(rows, pts, M.calls(rows["pid"], rows["NEWS2"], np.zeros(len(rows["y"]), bool), R.NEWS2_LIMIT)))
    result = {"baseline": base, "model_test": {"network": "not trained, rule 2 not tested", "simple_auroc": auc},
              "primary": "%s_%s_AB" % (best, arm), "news2_validation": news2, "methods": chosen}
    _save(path, lambda f: f.write(json.dumps(result, indent=1, default=float).encode()))
    return json.loads(path.read_text())


# ------------------------------------------------------------------ validation patients judged by settings chosen without them
def folds(patients, k=FOLDS, seed=0):
    """A group per patient, drawn separately per hospital and septic, late or never."""
    rng, status = np.random.default_rng(seed), np.where(patients["onset"] >= 0, 0, patients["onset"])
    out = np.zeros(len(status), int)
    for h in np.unique(patients["hosp"]):
        for s in np.unique(status):
            m = np.flatnonzero((patients["hosp"] == h) & (status == s))
            out[rng.permutation(m)] = np.arange(len(m)) % k
    return out


def crossfit(va, scores, log=print, only="AB"):
    """-> (risks, calls, settings per group). Everything chosen on 4 groups of patients is used on the fifth. only: choose
    on the patients of this hospital, so that the workload matches NEWS2's there."""
    rows, pts = va.rows, va.patients
    group, prob, call, used = folds(pts)[rows["pid"]], {}, {}, {n: [] for n in scores}
    for f in range(FOLDS):
        held = np.flatnonzero(group == f)
        part = {k: v[held] for k, v in rows.items()}
        c = {"methods": {}}
        for n in scores:
            mine = (group != f) & np.isin(pts["hosp"], list(only))[rows["pid"]] & ((pts["hosp"] == "A")[rows["pid"]] if n.endswith("_A") else True)
            c["methods"][n] = R.settings(rows, pts, scores[n], mine)
            used[n].append(c["methods"][n]["policy"])
        p, k = R.decide(part, c, {n: s[held] for n, s in scores.items()})
        for full, got in ((prob, p), (call, k)):
            for n, v in got.items():
                full.setdefault(n, np.zeros(len(group), v.dtype))[held] = v
        log("validation group %d of %d judged" % (f + 1, FOLDS))
    return prob, call, used


# ------------------------------------------------------------------ the blood pressure question (exploratory)
def review_calls(rows, pts, choice, logit):
    """The REVIEWs of the chosen settings, or of the best settings with 'I don't know' on, and which of the two."""
    p = 1 / (1 + np.exp(-(choice["platt"][0] * logit + choice["platt"][1])))
    unsure, pol = M.is_unsure(p, choice["unsure_limits"], rows["quality"]), choice["policy"]
    own = pol["use_unsure"]
    if not own:
        target = M.summary(M.per_patient(rows, pts, M.calls(rows["pid"], rows["NEWS2"], np.zeros(len(p), bool), R.NEWS2_LIMIT)))
        try:
            pol, _ = M.tune(rows, pts, p, unsure, target["workload_per_day"], use=(True,))
        except ValueError:
            return p, np.zeros(len(p), np.int8), own
    return p, M.calls(rows["pid"], p, unsure, pol["threshold"], pol["sustain"]), own


def balanced(yes, truth, w):
    right = [(w * m * (yes == t)).sum() / max((w * m).sum(), 1e-9) for t, m in ((True, truth), (False, ~truth))]
    return sum(right) / 2


def pressure(rows, pts, p, call, n_boot=1000):
    """Does that hour's blood pressure turn a REVIEW into the right answer? Measured as fixed in PHASE3_PLAN.md."""
    onset = pts["onset"][rows["pid"]]
    r = np.flatnonzero((call == 2) & (onset != -2))
    pid, sbp = rows["pid"][r], rows["sbp"][r]
    truth = (onset[r] >= 0) & (onset[r] - rows["hour"][r] <= M.WINDOW_H)
    out = {}
    for where, sites in (("A and B", "AB"), ("A", "A"), ("B", "B")):
        here = np.isin(pts["hosp"], list(sites))[pid]
        k = here & np.isfinite(sbp)
        yes, t, who, risk = sbp[k] <= LOW_SBP, truth[k], pid[k], p[r][k]
        res = {"reviews": int(here.sum()), "with_blood_pressure": int(k.sum()), "followed_by_sepsis": int(t.sum()),
               "too_few_vital_signs": int((rows["quality"][r][here] < 0.5).sum()), "patients": int(len(np.unique(who)))}
        if t.sum() >= FEW and (~t).any():
            alone = np.zeros(len(t), bool)
            alone[np.argsort(-risk, kind="stable")[:int(yes.sum())]] = True
            one = np.ones(len(t))
            draws = []
            for w in M.resamples(pts["hosp"], n_boot):
                w = w[who]
                a, b = balanced(yes, t, w), balanced(alone, t, w)
                draws.append((a, b, a - b, (w * (yes == t)).sum() / max(w.sum(), 1e-9)))
            value = balanced(yes, t, one), balanced(alone, t, one)
            for n, v, d in zip(("with", "without", "difference", "plain_accuracy"),
                               (*value, value[0] - value[1], (yes == t).mean()), np.transpose(draws)):
                res[n] = {"value": float(v), "ci95": M.interval(d)}
            res.update({"low_blood_pressure": int(yes.sum()), "caught_by_blood_pressure": float(yes[t].mean()),
                        "sepsis_if_low": float(t[yes].mean()) if yes.any() else None,
                        "sepsis_if_not_low": float(t[~yes].mean()) if (~yes).any() else None,
                        "always_keep_watching_accuracy": float((~t).mean()), "helps": bool(res["with"]["ci95"][0] > 0.5),
                        "adds_to_own_risk": bool(res["difference"]["ci95"][0] > 0)})
        else:
            res["answer"] = "too few to say"
        out[where] = res
    return out


# ------------------------------------------------------------------ checks for earlier mistakes
def shuffled_labels(out, tr, va, arm, log=print):
    """Validation AUROC after training on labels shuffled between rows. Anything but about 0.5 means the answer leaks."""
    path = Path(out, "shuffled.json")
    got = json.loads(path.read_text()) if path.exists() else []
    if len(got) < SHUFFLES:
        cols = R.columns(tr, arm)
        X, V = R.table(tr, arm, cols), R.table(va, arm, cols)
        for seed in range(len(got), SHUFFLES):
            y = np.random.default_rng([7, seed]).permutation(tr.rows["y"])
            s = R.boosting(R.GBM_LEAVES[0], seed).fit(X, y).decision_function(V)
            got.append(float(M.Ranking(va.rows["y"], s, va.rows["pid"])()[0]))
            _save(path, lambda f: f.write(json.dumps(got).encode()))
            log("shuffled labels %d: validation AUROC %.3f" % (seed + 1, got[-1]))
    return {"auroc": got, "passed": all(SHUFFLE_OK[0] <= a <= SHUFFLE_OK[1] for a in got)}


def cut_short(root, ids, tmp, arms=ARMS):
    """Cuts real records short and compares every input and score before the cut. -> how many patient-hours were the same."""
    where, rng, same = {i: h for h in "AB" for i in _names(root, h)}, np.random.default_rng(0), 0
    for i in ids:
        path = Path(root, "training_set" + where[i], i + ".psv")
        lines = path.read_text().splitlines()
        hours = [int(float(x.split("|")[lines[0].split("|").index("ICULOS")])) for x in lines[1:]]
        whole, X = make_piece([str(path)], arms)
        first = int(whole["hour"].min())
        stops = [n for n, h in enumerate(hours) if max(17, first + 3) <= h < min(hours[-1], MAX_HOURS)]
        if not stops:
            continue
        n = int(rng.choice(stops))
        d = Path(tmp, "training_set" + where[i])
        d.mkdir(exist_ok=True)
        (d / path.name).write_text("\n".join(lines[:n + 2]) + "\n")
        part, Y = make_piece([str(d / path.name)], arms)
        a, b = (np.flatnonzero(np.isin(u["hour"], v["hour"])) for u, v in ((whole, part), (part, whole)))
        for k in ("hour", "quality", "sbp", "NEWS2", "qSOFA", "SIRS"):
            if not np.array_equal(whole[k][a], part[k][b], equal_nan=True):
                raise SystemExit("a value in %s changed when later hours were removed: the future leaks in" % k)
        for arm in arms:
            if not np.array_equal(X[arm][a], Y[arm][b]):
                raise SystemExit("an input (%s) changed when later hours were removed: the future leaks in" % arm)
        same += len(a)
    return same


def too_good(res, primary):
    m = res["methods"]
    gain = m[primary]["detected"]["value"] - m["NEWS2"]["detected"]["value"]
    return m[primary]["auroc"]["value"] > TOO_GOOD_AUROC or gain > TOO_GOOD_GAIN


# ------------------------------------------------------------------ everything
def everything(root, out, log=print):
    """Train, choose, check, and measure on validation patients. -> group results only."""
    tr, va = Store(out, "train"), Store(out, "val")
    if set(tr.patients["id"]) & set(va.patients["id"]):
        raise SystemExit("a patient is in both training and validation")
    arm = train_all(out, tr, va, log)
    c = choose(out, va, log)
    shuffle = shuffled_labels(out, tr, va, arm, log)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        same = cut_short(root, list(tr.patients["id"][:40]), tmp)
    log("records cut short: %d patient-hours, all unchanged" % same)
    scores = {"%s_%s_%s" % m: R.load_scores(out, *m).mean(0) for m in methods(arm)}
    prob, call, used = crossfit(va, scores, log)
    log("measuring, 1,000 resamples")
    held_out = R.evaluate(va, c, scores, decided=(prob, call), rematch=False)
    one = {c["primary"]: scores[c["primary"]]}
    each = {h: R.evaluate(va, c, one, decided=crossfit(va, one, log, h)[:2], rematch=False)[h] for h in "AB"}
    log("same, with settings chosen on the same patients")
    same_patients = R.evaluate(va, c, scores, rematch=False)
    s = {a: R.load_scores(out, "gbm", a, "AB") for a in ARMS}
    by_site = {h: {a + " vs off": R.compare(va, s[a], s["off"], sites=h) for a in ("current", "wide", "open6")} for h in "AB"}
    p, reviews, own = review_calls(va.rows, va.patients, c["methods"][c["primary"]], scores[c["primary"]])
    bp = dict(pressure(va.rows, va.patients, p, reviews), chosen_settings_have_reviews=bool(own))
    return {"status": "validation results, not final results. The final test has not been opened.",
            "date": time.strftime("%Y-%m-%d"), "patients": {"training": len(tr.patients["id"]), "validation": len(va.patients["id"])},
            "patient_hours": {"training": len(tr.rows["y"]), "validation": len(va.rows["y"])},
            "checks": {"shuffled_labels": shuffle, "records_cut_short_hours_unchanged": same,
                       "looks_too_good": bool(too_good(held_out["A and B"], c["primary"]))},
            "chosen_for_the_final_test": c, "baseline_by_hospital": by_site, "settings_per_group": used,
            "held_out": held_out, "workload_matched_in_each_hospital": each,
            "settings_chosen_on_the_same_patients": same_patients, "blood_pressure": bp}


def trial(root, out, log=print):
    """The whole thing on 300 training patients, half of them standing in for validation. 60 are septic, so that every step
    has something to work on. Its results mean nothing."""
    ids = shuffled(read_part(root, "train"))
    with open(Path(root, FOLDER, "survey.csv"), newline="") as f:
        kind = {r["id"]: (r["hospital"], r["status"] == "septic") for r in csv.DictReader(f)}
    some = [i for h in "AB" for septic, n in ((True, 30), (False, 120)) for i in [i for i in ids if kind[i] == (h, septic)][:n]]
    for part, some in (("train", some[::2]), ("val", some[1::2])):
        build(root, out, part, ids=some, log=log)
    return everything(root, out, log)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["trial", "all"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True, help="work folder outside Git and OneDrive")
    ap.add_argument("--results", help="all: a new folder for the group results")
    a = ap.parse_args(argv)
    t0, log = time.time(), lambda m: print("%s  %s  [%.1f GB at most]" % (time.strftime("%H:%M:%S"), m, R.peak_memory_gb()), flush=True)
    if a.step == "all":
        if not a.results:
            ap.error("--results is needed")
        if Path(a.results, "results.json").exists():
            raise SystemExit("%s already has results: use a new folder" % a.results)
        for part in ("train", "val"):
            build(a.root, a.out, part, log=log)
    res = trial(a.root, a.out, log) if a.step == "trial" else everything(a.root, a.out, log)
    text = json.dumps(res, indent=1, default=float)
    where = Path(a.results if a.step == "all" else a.out)
    where.mkdir(parents=True, exist_ok=True)
    _save(where / "results.json", lambda f: f.write(text.encode()))
    log("done in %.0f minutes: %s" % ((time.time() - t0) / 60, where / "results.json"))


if __name__ == "__main__":
    main()
