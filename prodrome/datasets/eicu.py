"""eICU Collaborative Research Database (v2.0) -> Prodrome Cohort.

Expected layout: <root>/patient.csv.gz, vitalPeriodic.csv.gz, vitalAperiodic.csv.gz, lab.csv.gz,
medication.csv.gz, microLab.csv.gz, nurseCharting.csv.gz, respiratoryCharting.csv.gz.
eICU times are minutes from unit admission ("offset"). vitalPeriodic is 5-minute data, which
matches Prodrome's grid. We use the open eICU demo.

LABELS: eICU USES ANTIBIOTICS ONLY where no culture is recorded (abx_only), a weaker Sepsis-3 label than the
other datasets have. Lab results used as inputs are timed by when they were filed (labresultrevisedoffset).
"""
import os
import re

import numpy as np

from .mimic import ANTIBIOTIC, RESULT_TIMED, _add, _filed

LABS = {"lactate": "lactate", "WBC x 1000": "wbc", "platelets x 1000": "platelets",
        "total bilirubin": "bilirubin", "creatinine": "creatinine", "paO2": "pao2"}
PERIODIC = {"heartrate": "hr", "respiration": "rr", "sao2": "spo2", "temperature": "temp",
            "systemicsystolic": "sbp", "systemicmean": "map"}
APERIODIC = {"noninvasivesystolic": "sbp", "noninvasivemean": "map"}


def _age(a):
    a = str(a).strip()
    if a.startswith(">"):
        return 90.0
    try:
        return float(a)
    except ValueError:
        return np.nan


def load_eicu(root, max_stays=None, chunksize=2_000_000, log=print, abx_only=False):
    """abx_only: eICU's microLab table lists cultures for few hospitals, so the culture + antibiotic rule
    rarely fires. With abx_only, a stay with antibiotics but no culture record counts as suspected infection
    from its first antibiotic (a weaker, commonly used eICU proxy; it also catches some prophylaxis)."""
    from .mimic import _read
    p = lambda f: os.path.join(root, f)
    pt = _read(p("patient.csv.gz"), ["patientunitstayid", "uniquepid", "age", "gender", "ethnicity", "unitdischargeoffset"])
    pt["age_n"] = pt["age"].map(_age)
    pt = pt[pt["age_n"] >= 18]
    if max_stays:
        pt = pt.head(max_stays)
    ids = set(pt["patientunitstayid"])
    keep = lambda d: d["patientunitstayid"].isin(ids)
    log("eICU: %d unit stays" % len(pt))
    vp = _read(p("vitalPeriodic.csv.gz"), ["patientunitstayid", "observationoffset"] + list(PERIODIC), chunksize, keep)
    va = _read(p("vitalAperiodic.csv.gz"), ["patientunitstayid", "observationoffset"] + list(APERIODIC), chunksize, keep)
    lab = _read(p("lab.csv.gz"), ["patientunitstayid", "labresultoffset", "labresultrevisedoffset",
                                 "labname", "labresult"], chunksize,
                lambda d: keep(d) & d["labname"].isin(list(LABS)))
    med = _read(p("medication.csv.gz"), ["patientunitstayid", "drugstartoffset", "drugname"], chunksize,
                lambda d: keep(d) & d["drugname"].astype(str).str.contains(ANTIBIOTIC))
    mic = _read(p("microLab.csv.gz"), ["patientunitstayid", "culturetakenoffset"], chunksize, keep)
    nc = _read(p("nurseCharting.csv.gz"), ["patientunitstayid", "nursingchartoffset", "nursingchartcelltypevalname",
                                           "nursingchartvalue"], chunksize,
               lambda d: keep(d) & (d["nursingchartcelltypevalname"] == "GCS Total"))
    rc = _read(p("respiratoryCharting.csv.gz"), ["patientunitstayid", "respchartoffset", "respchartvaluelabel",
                                                 "respchartvalue"], chunksize,
               lambda d: keep(d) & d["respchartvaluelabel"].astype(str).str.fullmatch(r"FiO2", flags=re.I))

    def G(df):
        """{stay: {column: values}} in file order. Plain arrays: thousands of small pandas tables take several times longer."""
        df = df.sort_values("patientunitstayid", kind="stable")
        got, first = np.unique(df["patientunitstayid"].to_numpy(), return_index=True)
        cols = {c: np.split(df[c].to_numpy(), first[1:]) for c in df.columns}
        return {int(s): {c: v[i] for c, v in cols.items()} for i, s in enumerate(got)}
    vp_g, va_g, lab_g, med_g, mic_g, nc_g, rc_g = map(G, (vp, va, lab, med, mic, nc, rc))
    stays = []
    for r in pt.itertuples():
        sid = r.patientunitstayid
        series = {}
        h = lambda mins: np.asarray(mins, float) / 60.0
        if sid in vp_g:
            d = vp_g[sid]
            for col, name in PERIODIC.items():
                _add(series, name, h(d["observationoffset"]), d[col].astype(float))
        if sid in va_g:
            d = va_g[sid]
            for col, name in APERIODIC.items():
                _add(series, name, h(d["observationoffset"]), d[col].astype(float))
        if sid in lab_g:
            d = lab_g[sid]
            for labname, name in LABS.items():
                m = d["labname"] == labname
                if m.any():
                    t = h(d["labresultoffset"][m])
                    if name in RESULT_TIMED:                 # inputs: not before the result was filed
                        t = _filed(t, h(d["labresultrevisedoffset"][m]))
                    _add(series, name, t, d["labresult"][m].astype(float))
        if sid in nc_g:
            d = nc_g[sid]
            _add(series, "gcs", h(d["nursingchartoffset"]), np.asarray(
                [float(v) if str(v).replace(".", "", 1).isdigit() else np.nan for v in d["nursingchartvalue"]]))
        if sid in rc_g:
            d = rc_g[sid]
            vals = [float(str(v).strip("%")) if str(v).strip("%").replace(".", "", 1).isdigit() else np.nan
                    for v in d["respchartvalue"]]
            _add(series, "fio2", h(d["respchartoffset"]), np.asarray(vals))
        stays.append({"id": int(sid), "subject": str(r.uniquepid), "age": float(r.age_n), "sex": int(str(r.gender) == "Male"),
                      "race": str(r.ethnicity), "hours": float(r.unitdischargeoffset) / 60.0, "series": series,
                      "antibiotics": list(h(med_g[sid]["drugstartoffset"])) if sid in med_g else [],
                      "cultures": list(h(mic_g[sid]["culturetakenoffset"])) if sid in mic_g else []})
    if abx_only:
        n = 0
        for st in stays:
            if st["antibiotics"] and not st["cultures"]:
                st["cultures"] = [min(st["antibiotics"])]
                n += 1
        log("abx_only: %d stays use first antibiotic as suspected-infection time" % n)
    return stays
