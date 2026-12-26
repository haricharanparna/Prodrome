"""Version 4 at hospitals it has never seen (OUTSIDE_PLAN.md). Never opens the final test or the validation patients.

  python -m prodrome.phase3.outside swap --work <version 3 folder> --out <version 4 folder> --results <folder> --learn A|B
  python -m prodrome.phase3.outside setup --results <folder> --learn A|B          with a set-up period at the new hospital
  python -m prodrome.phase3.outside eicu --root <eICU demo> --results <folder>          eicu2: with the temperatures in the nurses' notes

The results folder gets group results only: no patient, no patient ID.
"""
import argparse
from pathlib import Path

import numpy as np

from .. import chart as C
from . import metrics as M, v2 as V, v3, v4

INNER, SEEDS, DRAWS = 3, (0, 1), 1000
# eICU's names for the blood tests version 4 reads. Same units as Challenge 2019, except FiO2 (a share, not a percentage).
LABS = {"WBC x 1000": "WBC", "platelets x 1000": "Platelets", "creatinine": "Creatinine", "BUN": "BUN", "total bilirubin": "Bilirubin_total", "lactate": "Lactate", "glucose": "Glucose",
        "bicarbonate": "HCO3", "pH": "pH", "paCO2": "PaCO2", "Hgb": "Hgb", "potassium": "Potassium", "FiO2": "FiO2", "AST (SGOT)": "AST", "alkaline phos.": "Alkalinephos",
        "Base Excess": "BaseExcess", "calcium": "Calcium", "chloride": "Chloride", "magnesium": "Magnesium", "phosphate": "Phosphate", "PTT": "PTT", "Hct": "Hct", "O2 Sat (%)": "SaO2",
        "direct bilirubin": "Bilirubin_direct", "troponin - I": "TroponinI", "fibrinogen": "Fibrinogen"}
SIGNS = {"heartrate": "HR", "respiration": "Resp", "sao2": "O2Sat", "temperature": "Temp", "systemicsystolic": "SBP", "systemicmean": "MAP", "systemicdiastolic": "DBP",
         "noninvasivesystolic": "SBP", "noninvasivemean": "MAP", "noninvasivediastolic": "DBP"}


def compare(d, people, risk, news, cuts, draws=DRAWS):
    """risk: {name: score}, news: NEWS2's score, cuts: {name: {workload: setting}} -> every number of one test."""
    at = {n: {r: V.apply(d, s, cuts[n][r], V.WORSE)[0] for r in ("0.5", "1.0")} for n, s in risk.items()}
    at["NEWS2"] = {"usual": v3.news2_usual(d)}
    if "NEWS2" in cuts:
        at["NEWS2"].update({r: V.apply(d, news, cuts["NEWS2"][r], 2)[0] for r in ("0.5", "1.0")})
    mine = {n: {r: a[people[d.pid[a]]] for r, a in by.items()} for n, by in at.items()}
    res, extra = {"alerts": {}, "differences": {}}, {}
    for n, by in mine.items():
        for r, a in by.items():
            res["alerts"].setdefault(n, {})[r], extra[n, r] = v3.one(d, a, people, draws)
    for r in ("0.5", "1.0"):
        for b in (r, "usual"):
            if ("NEWS2", b) in extra:
                res["differences"]["Version 4 at %s minus NEWS2 %s" % (r, b)] = v3.gain(d, extra["Version 4", r], extra["NEWS2", b], draws)
    s = {**risk, "NEWS2": news}
    pairs = [("Version 4", n) for n in s if n != "Version 4"]
    res["ranking"] = next(iter(V.ranking(d, s, people, draws, pairs).values()))
    m = people[d.pid]
    res["calibration"] = M.calibration(d.y[m], V.sigmoid(risk["Version 4"][m]))
    return res


def swap(work, out, learn, log=print):
    (d, X), home = v4._data(work, out, "train"), None
    home, away = d.pts["hosp"] == learn, d.pts["hosp"] != learn
    here, fold = home[d.pid], np.random.default_rng(0).permutation(len(home))[d.pid] % INNER
    s = np.zeros(len(d.y))
    for k in range(INNER):
        a, b = here & (fold != k), np.flatnonzero(here & (fold == k))
        usual = v4.usual_values(np.asarray(X[np.flatnonzero(a)[::4]]))
        s[b] = v4.scores([v4.train(X, d, a, 0, usual)], np.asarray(X[b]), usual)
        log("%s, inside fold %d done" % (learn, k + 1))
    fin = V.final_settings(d, s, home)
    usual, b = v4.usual_values(np.asarray(X[np.flatnonzero(here)[::4]])), np.flatnonzero(~here)
    s[b] = v4.scores([v4.train(X, d, here, seed, usual) for seed in SEEDS], np.asarray(X[b]), usual)
    news = d.rows["NEWS2"].astype(float)
    n2 = V.final_settings(d, news, home, V.whole_numbers, 2, False)["settings"]
    both = np.load(Path(out, "oof.npy")).astype(float)
    pb = V.platt(both, d.y)
    res = compare(d, away, {"Version 4": fin["platt"][0] * s + fin["platt"][1], "Version 4, learned from both": pb[0] * both + pb[1]}, news,
                  {"Version 4": fin["settings"], "Version 4, learned from both": V.final_settings(d, both, np.ones(len(home), bool))["settings"], "NEWS2": n2})
    return {"learned_from": learn, "tested_on": "B" if learn == "A" else "A", "patients": int(away.sum()), "septic": int((away & (d.pts["onset"] >= 0)).sum()), **res}


def setup(work, out, learn, log=print):
    """Test 3: a random third of the new hospital sets the alerts up, or also teaches the trees. The other two thirds are the test."""
    d, X = v4._data(work, out, "train")
    home, news = d.pts["hosp"] == learn, d.rows["NEWS2"].astype(float)
    part = np.random.default_rng(3).permutation(len(home)) % 9
    local, test = ~home & (part < 3), ~home & (part >= 3)
    usual_of = lambda m: v4.usual_values(np.asarray(X[np.flatnonzero(m[d.pid])[::4]]))

    def put(s, train, to, seeds):
        u, b = usual_of(train), np.flatnonzero(to[d.pid])
        s[b] = v4.scores([v4.train(X, d, train[d.pid], seed, u) for seed in seeds], np.asarray(X[b]), u)

    plain, taught = np.zeros(len(d.y)), np.zeros(len(d.y))
    put(plain, home, ~home, SEEDS)
    log("learned from %s" % learn)
    for k in range(3):
        put(taught, home | (local & (part != k)), local & (part == k), (0,))
    put(taught, home | local, test, SEEDS)
    log("taught")
    a, b = V.final_settings(d, plain, local), V.final_settings(d, taught, local)
    n2 = V.final_settings(d, news, local, V.whole_numbers, 2, False)["settings"]
    res = {}
    for name, s, fin in (("set up", plain, a), ("taught", taught, b)):
        res[name] = compare(d, test, {"Version 4": fin["platt"][0] * s + fin["platt"][1]}, news, {"Version 4": fin["settings"], "NEWS2": n2})
    gain = V.ranking(d, {"taught": taught, "set up": plain}, test, DRAWS, [("taught", "set up")])
    return {"learned_from": learn, "tested_on": "B" if learn == "A" else "A", "patients": int(test.sum()), "septic": int((test & (d.pts["onset"] >= 0)).sum()),
            "set_up_patients": int(local.sum()), "set_up_septic": int((local & (d.pts["onset"] >= 0)).sum()), "ways": res, "taught_minus_set_up": next(iter(gain.values()))["taught minus set up"]}


# ------------------------------------------------------------------ the eICU demo
class Outside:
    """eICU stays, laid out as the functions of v2 and v3 expect them."""

    def __init__(self, root, stays=None, log=print, warm=None):
        from ..config import EPOCHS_PER_HOUR as H
        from ..datasets.build import assemble, to_hourly
        from ..datasets.eicu import load_eicu
        from ..evaluate import eval_onset
        from ..scores import news2
        from .split import MAX_HOURS
        stays = stays or load_eicu(str(root), log=log, abx_only=True)
        for st in stays if warm else ():
            for t, v in warm.get(int(st["id"]), ()):
                old = st["series"].get("temp", ((), ()))
                st["series"]["temp"] = (np.append(old[0], t), np.append(old[1], v))
        c = assemble(to_hourly(stays), max_hours=MAX_HOURS, site="eicu")
        first = np.zeros(c.n_patients, bool)
        first[np.unique(c.meta["subject_ids"], return_index=True)[1]] = True                       # one stay for each person
        p, t = np.array([(p, t) for p in np.flatnonzero(first) for t in range(H, c.y.shape[1], H) if c.y[p, t] >= 0]).T
        keep, self.pid = np.unique(p, return_inverse=True)
        on = eval_onset(c)[keep]
        self.pts = {"onset": np.where(on >= 0, on // H, on), "hosp": np.full(len(keep), "E"), "id": c.meta["stay_ids"][keep]}
        self.y, ward = c.y[p, t].astype(np.int8), {k: v[p, t] for k, v in c.ward.items()}
        self.full = news2(ward).astype(float)
        self.rows = {"pid": self.pid, "hour": t // H, "y": self.y, "NEWS2": news2(dict(ward, gcs=np.full(len(p), 15.0))).astype(float)}
        self.days, self.age = np.bincount(self.pid) / 24, c.demo["age"][keep]


def temperatures(root):
    """{stay: [(hour, degrees C)]} from the nurses' notes, at the time they were written down (OUTSIDE_PLAN.md, Changes)."""
    from ..datasets.mimic import _read
    n = "nursingchart"
    q = _read(str(Path(root, "nurseCharting.csv.gz")), ["patientunitstayid", n + "offset", n + "entryoffset", n + "celltypevalname", n + "value"], 2_000_000,
              lambda d: d[n + "celltypevalname"] == "Temperature (C)")
    out, v = {}, np.array([float(x) if str(x).replace(".", "", 1).isdigit() else np.nan for x in q[n + "value"]])
    for i, t, x in zip(q["patientunitstayid"], np.maximum(q[n + "offset"], q[n + "entryoffset"]) / 60, v):
        if C.RANGE["Temp"][0] <= x <= C.RANGE["Temp"][1]:
            out.setdefault(int(i), []).append((float(t), float(x)))
    return out


def add_temperatures(files, warm, hours=72):
    """Only where the monitor has none in that hour."""
    for i, f in files.items():
        by = {}
        for t, x in warm.get(i, ()):
            by.setdefault(int(np.floor(t)) + 1, []).append(x)
        for h, x in by.items():
            if 1 <= h <= hours and np.isnan(f["Temp"][h]):
                f["Temp"][h] = np.mean(x)
    return files


def charts(root, ids, hours=72):
    """{stay: {column: values by hour}}: vital signs averaged within the hour, the last blood test filed by the end of it."""
    from ..datasets.mimic import _filed, _read
    ids, out = {int(i) for i in ids}, {}
    for i in ids:
        out[i] = {c: np.full(hours + 1, np.nan) for c in (*C.VITALS, *C.TESTS, *v4.OTHER)}
    mine = lambda d: d["patientunitstayid"].isin(ids)
    for f, invasive in (("vitalAperiodic.csv.gz", False), ("vitalPeriodic.csv.gz", True)):               # an arterial line replaces the cuff where there is one
        cols = [c for c in SIGNS if c.startswith("noninvasive") != invasive]
        q = _read(str(Path(root, f)), ["patientunitstayid", "observationoffset", *cols], 2_000_000, mine)
        q["h"] = np.floor(q["observationoffset"] / 60).astype(int) + 1
        q = q[(q["h"] >= 1) & (q["h"] <= hours)]
        for c in cols:
            lo, hi = C.RANGE[SIGNS[c]]
            g = q.loc[q[c].between(lo, hi)].groupby(["patientunitstayid", "h"])[c].mean()
            for (i, h), v in g.items():
                out[i][SIGNS[c]][h] = v
    q = _read(str(Path(root, "lab.csv.gz")), ["patientunitstayid", "labresultoffset", "labresultrevisedoffset", "labname", "labresult"], 2_000_000, lambda d: mine(d) & d["labname"].isin(list(LABS)))
    q["t"] = _filed(q["labresultoffset"].to_numpy(float), q["labresultrevisedoffset"].to_numpy(float)) / 60
    q["h"] = np.maximum(np.ceil(q["t"]), 1)
    q = q[np.isfinite(q["t"]) & np.isfinite(q["labresult"]) & (q["h"] <= hours) & (q["t"] > -24)].sort_values("t", kind="stable")
    for i, n, h, v in zip(q["patientunitstayid"], q["labname"], q["h"].astype(int), q["labresult"]):
        out[i][LABS[n]][h] = v / 100 if n == "FiO2" and v > 1 else v
    return out


def eicu(root, log=print, nurses=False):
    import joblib
    from .. import icu
    b = joblib.load(icu.model_file())["chart"]
    assert b["version"] == 4
    warm = temperatures(root) if nurses else {}
    d = Outside(root, log=log, warm=warm)
    files = add_temperatures(charts(root, d.pts["id"]), warm)
    X = np.concatenate([v4.features(files[int(i)], d.age[p], d.rows["hour"][d.pid == p]) for p, i in enumerate(d.pts["id"])])
    everyone = np.ones(len(d.pts["onset"]), bool)
    res = compare(d, everyone, {"Version 4": v4.risk(b, X)}, d.rows["NEWS2"], {"Version 4": {"0.5": b["setting"], "1.0": b["setting"]}})
    for part in (res["alerts"]["Version 4"], res["differences"]):                                        # the app holds one setting only
        for k in [k for k in part if "1.0" in k]:
            del part[k]
    res["NEWS2 with consciousness"] = next(iter(V.ranking(d, {"Version 4": v4.risk(b, X), "NEWS2": d.full}, everyone, DRAWS, [("Version 4", "NEWS2")]).values()))
    known = np.isfinite(X)
    res["known"] = {c: float(known[:, v4.COLUMNS.index(c + " now")].mean()) for c in (*C.VITALS, *C.TESTS)}
    return {"tested_on": "eICU demo", "patients": len(everyone), "septic": int((d.pts["onset"] >= 0).sum()), **res}


def verdict(q):
    return "better" if q["ci95"][0] > 0 else "worse" if q["ci95"][1] < 0 else "not clear"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("swap", "setup", "eicu", "eicu2"))
    ap.add_argument("--work", default="data/v3_work")
    ap.add_argument("--out", default="data/v4_work")
    ap.add_argument("--root", default="data/eicu-demo")
    ap.add_argument("--learn", choices=("A", "B"))
    ap.add_argument("--results", required=True)
    a = ap.parse_args(argv)
    log = lambda s: print(s, flush=True)
    f = Path(a.results, a.step + ("_" + a.learn if a.step in ("swap", "setup") else "") + ".json")
    if f.exists():
        raise SystemExit("%s: this test has already been run" % f)
    if a.step in ("swap", "setup"):
        res = {"swap": swap, "setup": setup}[a.step](a.work, a.out, a.learn, log)
    else:
        res = eicu(a.root, log, a.step == "eicu2")
    if a.step == "setup":
        res["verdict"] = {w: {r: verdict(q["differences"]["Version 4 at %s minus NEWS2 %s" % (r, r)]) for r in ("0.5", "1.0")} for w, q in res["ways"].items()}
    else:
        res["verdict"] = verdict(res["ranking"]["Version 4 minus NEWS2"]["auroc"])
    f.parent.mkdir(parents=True, exist_ok=True)
    V.jsave(f, res)
    log("%s: %s" % (f.name, res["verdict"]))


if __name__ == "__main__":
    main()
