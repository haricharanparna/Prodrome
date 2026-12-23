"""PhysioNet/CinC Challenge 2019 ("Early Prediction of Sepsis from Clinical Data"), open access.

About 40,000 ICU stays from two US hospitals (training_setA, training_setB), one pipe-separated
file per stay, one row per ICU hour. Licence: ODC Open Database License (credit the dataset;
derived databases must stay under the ODbL). No PhysioNet account is needed:

  https://physionet.org/content/challenge-2019/1.0.0/

Labels. The challenge marks SepsisLabel = 1 from 6 hours *before* Sepsis-3 onset onwards, so
onset is the first labelled hour + 6 h. A stay whose first row is already labelled had onset in
the first 6 hours: its exact time is unknown, so it is dropped (Prodrome could not have warned).

Time. Each row summarises one hour (the paper: "condensed into hourly bins", e.g. the median heart rate), so it can
only be known when that hour is over: its values are usable from ICULOS, the hours since ICU admission (1 for the
first hour). Onset is placed at the start of its hour, so warning time is never overstated.

What is missing compared with Prodrome's sensors: no pulse waveform (variability, perfusion),
no finger temperature, no camera, no skin tone. The model's missing-sensor masks handle the
absent inputs; the fairness audit can use age and sex only.
"""
import glob
import os

import numpy as np

COLUMNS = {"HR": "hr", "O2Sat": "spo2", "Temp": "temp", "SBP": "sbp", "MAP": "map", "Resp": "rr",
           "FiO2": "fio2", "Lactate": "lactate", "WBC": "wbc", "Platelets": "platelets",
           "Bilirubin_total": "bilirubin", "Creatinine": "creatinine"}
LABEL_LEAD_H = 6


def read_stay(path):
    """One .psv file -> stay dict for build.assemble (with onset_h given, not derived)."""
    with open(path, encoding="utf-8") as f:
        head = f.readline().strip().split("|")
        rows = [ln.strip().split("|") for ln in f if ln.strip()]
    if not rows:
        return None
    a = np.array([[np.nan if v in ("NaN", "") else float(v) for v in r] for r in rows])
    col = {h: a[:, i] for i, h in enumerate(head)}
    t = col["ICULOS"]                                       # end of each row's hour (hours since ICU admission)
    series = {}
    for src, name in COLUMNS.items():
        if src in col:
            ok = np.isfinite(col[src])
            if ok.any():
                series[name] = (t[ok], col[src][ok])
    lab = col.get("SepsisLabel", np.zeros(len(a)))
    hit = np.flatnonzero(lab > 0)
    if len(hit) == 0:
        onset_h = None
    elif hit[0] == 0:
        onset_h = 0.0                                       # onset within the first 6 h: dropped later
    else:
        onset_h = float(t[hit[0]] - 1 + LABEL_LEAD_H)     # start of the hour in which onset falls
    age = col["Age"][0] if "Age" in col else np.nan
    sex = int(col["Gender"][0]) if "Gender" in col and np.isfinite(col["Gender"][0]) else 0
    return {"id": os.path.splitext(os.path.basename(path))[0], "age": float(age), "sex": sex,
            "race": "unknown", "hours": float(t[-1]), "series": series, "onset_h": onset_h}


FULL_SIZE = 20000                                          # files per hospital in the real dataset


def locked_ids(root, n_files=FULL_SIZE):
    """Phase 3 final-test patients (PHASE3_PLAN.md, 2). Refuses to read the real dataset if their list is missing."""
    if os.path.exists(os.path.join(root, "phase3_split", "final_test.txt")):
        from ..phase3.split import check
        return set(check(root, "final_test"))
    if n_files >= FULL_SIZE:
        raise SystemExit("%s has no phase3_split folder, so the final test patients can't be kept apart. "
                         "Run python -m prodrome.phase3.split first (PHASE3_PLAN.md)" % root)
    return set()


def load_challenge(root, sets="AB", max_stays=None):
    """Stays from training_set{A,B} under root, in file order. Final-test patients are never read here."""
    stays = []
    for s in sets:
        files = sorted(glob.glob(os.path.join(root, "training_set%s" % s, "p*.psv")))
        if not files:
            raise FileNotFoundError("no .psv files in %s" % os.path.join(root, "training_set%s" % s))
        locked = locked_ids(root, len(files))
        for p in files:
            if os.path.splitext(os.path.basename(p))[0] in locked:
                continue
            st = read_stay(p)
            if st is not None:
                st["hospital"] = s
                stays.append(st)
            if max_stays and len(stays) >= max_stays:
                return stays
    return stays
