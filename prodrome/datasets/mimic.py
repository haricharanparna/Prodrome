"""MIMIC-IV (v2.x / v3.x) -> Prodrome Cohort.

Expected layout (as downloaded from PhysioNet):
  <root>/icu/icustays.csv.gz  <root>/icu/chartevents.csv.gz
  <root>/hosp/patients.csv.gz <root>/hosp/admissions.csv.gz <root>/hosp/labevents.csv.gz
  <root>/hosp/prescriptions.csv.gz <root>/hosp/microbiologyevents.csv.gz
NOT an independent hospital: MIMIC-IV and Challenge 2019 hospital A are both Beth Israel Deaconess, so patients may
overlap (DATA_RULES.md, 5).
We use the open MIMIC-IV demo (100 patients). Tables are read in chunks, keeping only the item ids below.
Item ids are MIMIC-IV's; check them against d_items / d_labitems for your version.
"""
import os
import re

import numpy as np

CHART_ITEMS = {
    220045: "hr", 220210: "rr", 224690: "rr", 220277: "spo2",
    223762: "temp", 223761: "temp_f",
    220179: "sbp", 220050: "sbp", 220181: "map", 220052: "map",
    220739: "gcs_eye", 223900: "gcs_verbal", 223901: "gcs_motor",
    223835: "fio2", 223834: "o2flow",
}
LAB_ITEMS = {50813: "lactate", 51301: "wbc", 51300: "wbc", 51265: "platelets", 50885: "bilirubin",
             50912: "creatinine", 50821: "pao2"}
ANTIBIOTIC = re.compile(
    r"cillin|cef|ceph|penem|mycin|floxacin|cycline|vancomycin|metronidazole|linezolid|daptomycin|"
    r"aztreonam|sulfamethoxazole|bactrim|colistin|polymyxin|tigecycline|nitrofurantoin|fosfomycin|"
    r"rifampin|clindamycin|tazobactam|sulbactam|clavulan", re.I)


RESULT_TIMED = ("lactate", "wbc")            # labs used as inputs (SIRS), not only to find onset


def _filed(drawn, filed):
    """When a lab result could first be known: when it was filed, never before the blood was drawn. NaN if unknown."""
    return np.where(np.isfinite(filed), np.maximum(drawn, filed), np.nan)


def _read(path, usecols, chunksize=None, filt=None):
    import pandas as pd
    if chunksize is None:
        df = pd.read_csv(path, usecols=usecols, low_memory=False)
        return df if filt is None else df[filt(df)]
    parts = []
    for ch in pd.read_csv(path, usecols=usecols, chunksize=chunksize, low_memory=False):
        parts.append(ch if filt is None else ch[filt(ch)])
    return pd.concat(parts) if parts else pd.DataFrame(columns=usecols)


def load_mimic_iv(root, max_stays=None, max_hours=72, chunksize=2_000_000, log=print):
    """-> (stays list for build.assemble). Adult ICU stays; first ICU stay per admission."""
    import pandas as pd
    p = lambda *a: os.path.join(root, *a)
    st = _read(p("icu", "icustays.csv.gz"), ["subject_id", "hadm_id", "stay_id", "intime", "outtime"])
    st = st.sort_values("intime").drop_duplicates("hadm_id")
    pts = _read(p("hosp", "patients.csv.gz"), ["subject_id", "gender", "anchor_age"])
    adm = _read(p("hosp", "admissions.csv.gz"), ["hadm_id", "race"])
    st = st.merge(pts, on="subject_id").merge(adm, on="hadm_id", how="left")
    st = st[st["anchor_age"] >= 18]
    if max_stays:
        st = st.head(max_stays)
    st["intime"], st["outtime"] = pd.to_datetime(st["intime"]), pd.to_datetime(st["outtime"])
    stay_ids, hadm_ids = set(st["stay_id"]), set(st["hadm_id"])
    log("MIMIC-IV: %d ICU stays" % len(st))

    ce = _read(p("icu", "chartevents.csv.gz"), ["stay_id", "charttime", "itemid", "valuenum"], chunksize,
               lambda d: d["itemid"].isin(list(CHART_ITEMS)) & d["stay_id"].isin(stay_ids))
    log("chartevents: %d rows kept" % len(ce))
    le = _read(p("hosp", "labevents.csv.gz"), ["hadm_id", "charttime", "storetime", "itemid", "valuenum"], chunksize,
               lambda d: d["itemid"].isin(list(LAB_ITEMS)) & d["hadm_id"].isin(hadm_ids))
    log("labevents: %d rows kept" % len(le))
    rx = _read(p("hosp", "prescriptions.csv.gz"), ["hadm_id", "starttime", "drug"], chunksize,
               lambda d: d["hadm_id"].isin(hadm_ids) & d["drug"].astype(str).str.contains(ANTIBIOTIC))
    mb = _read(p("hosp", "microbiologyevents.csv.gz"), ["hadm_id", "chartdate", "charttime"], chunksize,
               lambda d: d["hadm_id"].isin(hadm_ids))
    for df, cols in ((ce, ["charttime"]), (le, ["charttime", "storetime"]), (rx, ["starttime"]), (mb, ["chartdate", "charttime"])):
        for c in cols:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    mb["t"] = mb["charttime"].fillna(mb["chartdate"])

    ce_g = dict(tuple(ce.groupby("stay_id")))
    le_g = dict(tuple(le.groupby("hadm_id")))
    rx_g = dict(tuple(rx.groupby("hadm_id")))
    mb_g = dict(tuple(mb.groupby("hadm_id")))
    stays = []
    for r in st.itertuples():
        hrs = lambda ts: ((ts - r.intime).dt.total_seconds() / 3600.0).to_numpy()
        series = {}
        c = ce_g.get(r.stay_id)
        if c is not None:
            for item, name in CHART_ITEMS.items():
                m = c["itemid"] == item
                if m.any():
                    t, v = hrs(c.loc[m, "charttime"]), c.loc[m, "valuenum"].to_numpy(float)
                    if name == "temp_f":
                        name, v = "temp", (v - 32) / 1.8
                    _add(series, name, t, v)
            if all(k in series for k in ("gcs_eye", "gcs_verbal", "gcs_motor")):
                series["gcs"] = _gcs_total(series)
        lab = le_g.get(r.hadm_id)
        if lab is not None:
            for item, name in LAB_ITEMS.items():
                m = lab["itemid"] == item
                if m.any():
                    t = hrs(lab.loc[m, "charttime"])
                    if name in RESULT_TIMED:                 # inputs: not before the result was filed
                        t = _filed(t, hrs(lab.loc[m, "storetime"]))
                    _add(series, name, t, lab.loc[m, "valuenum"].to_numpy(float))
        abx = rx_g.get(r.hadm_id)
        cul = mb_g.get(r.hadm_id)
        stays.append({"id": int(r.stay_id), "subject": str(r.subject_id), "age": float(r.anchor_age), "sex": int(r.gender == "M"),
                      "race": str(r.race), "hours": (r.outtime - r.intime).total_seconds() / 3600.0,
                      "series": series,
                      "antibiotics": [] if abx is None else list(hrs(abx["starttime"].dropna())),
                      "cultures": [] if cul is None else list(hrs(cul["t"].dropna()))})
    return stays


def _add(series, name, t, v):
    if name in series:
        t0, v0 = series[name]
        series[name] = (np.concatenate([t0, t]), np.concatenate([v0, v]))
    else:
        series[name] = (np.asarray(t, float), np.asarray(v, float))


def _gcs_total(series):
    """Sum eye + verbal + motor charted at the same time."""
    out_t, out_v = [], []
    e, v, m = (dict(zip(np.round(series[k][0], 4), series[k][1])) for k in ("gcs_eye", "gcs_verbal", "gcs_motor"))
    for t in sorted(set(e) & set(v) & set(m)):
        out_t.append(t)
        out_v.append(e[t] + v[t] + m[t])
    return np.asarray(out_t, float), np.asarray(out_v, float)
