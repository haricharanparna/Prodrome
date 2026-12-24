"""Turn ICU stays (time series in hours from admission) into a Prodrome Cohort on the 5-minute grid.

A stay is a dict:
  id, subject (the person; one person can have several stays), age, sex (0 = F, 1 = M), race (text), hours (length of stay)
  series: {name: (times_h, values)} for any of
          hr, rr, spo2, temp, sbp, map, gcs, fio2, pao2, o2flow, lactate, wbc, platelets, bilirubin, creatinine
  antibiotics: [times_h], cultures: [times_h]
  label_series (optional): the original series for finding onset, if `series` was averaged per hour
  onset_h (optional): Sepsis-3 onset in hours, or None, when the dataset already labels it

What MIMIC/eICU can and cannot supply: heart rate, SpO2, breathing rate and core temperature
come from the bedside monitor; the pulse-board waveform measures (variability, perfusion,
pulse-amplitude variation), finger temperature and camera movement do not exist there, so
those inputs are left missing and the model's missing-sensor masks handle them.
"""
import numpy as np

from ..config import EPOCHS_PER_HOUR, HORIZON_H, BASE_FEATURES
from ..simulate import Cohort, CONDITIONS, MEDS
from .sepsis3 import sofa, suspicion_time, onset_time

MODEL_VARS = {"hr": "hr", "spo2": "spo2", "resp_rate": "rr", "t_core": "temp"}
NORMAL = {"hr": 75.0, "rr": 16.0, "sbp": 120.0, "spo2": 97.0, "temp": 37.0, "gcs": 15.0}


def sample(series, name, grid_h, carry_h):
    """Last value at or before each grid time, if no older than carry_h; else NaN."""
    return sample_fresh(series, name, grid_h, carry_h)[0]


def sample_fresh(series, name, grid_h, carry_h):
    """-> (values as in sample(), True where the value is a new reading rather than one carried forward)."""
    none = np.full(len(grid_h), np.nan), np.zeros(len(grid_h), bool)
    if name not in series:
        return none
    t, v = (np.asarray(a, float) for a in series[name])
    ok = np.isfinite(t) & np.isfinite(v)
    t, v = t[ok], v[ok]
    if len(t) == 0:
        return none
    o = np.argsort(t)
    t, v = t[o], v[o]
    i = np.searchsorted(t, grid_h, side="right") - 1
    out = np.where(i >= 0, v[np.clip(i, 0, None)], np.nan)
    age = grid_h - np.where(i >= 0, t[np.clip(i, 0, None)], -np.inf)
    out = np.where(age <= carry_h, out, np.nan)
    return out, np.isfinite(out) & (i != np.concatenate([[-1], i[:-1]]))


def assemble(stays, max_hours=72, min_hours=16, min_onset_h=4.0, site="real"):
    """-> Cohort. Stays shorter than min_hours, or septic within min_onset_h of admission (no time to
    warn), are dropped. Labels follow the simulator: 1 within HORIZON_H before onset, -1 after onset
    and after the stay ends."""
    T = int(max_hours * EPOCHS_PER_HOUR)
    grid = np.arange(T) / EPOCHS_PER_HOUR
    rows = []
    for st in stays:
        onset_h = _onset_hour(st, max_hours, min_hours)
        if eligible(st, onset_h, max_hours, min_hours, min_onset_h):
            rows.append((st, st["series"], float(st.get("hours", max_hours)), onset_h))
    P = len(rows)
    X = np.full((P, T, len(BASE_FEATURES)), np.nan)
    sqi = np.zeros((P, T, 3))
    y = np.zeros((P, T), int)
    fresh = np.zeros(X.shape, bool)
    onset = np.full(P, -1)
    ward = {k: np.zeros((P, T)) for k in ("hr", "rr", "sbp", "spo2", "temp", "gcs", "lactate", "wbc")}
    ward["o2"] = np.zeros((P, T), bool)
    demo = {"age": np.zeros(P), "sex": np.zeros(P, int), "skin_tone": np.zeros(P, int), "bmi": np.full(P, np.nan),
            "source": np.full(P, -1), "race": np.array([str(r[0].get("race", "unknown")) for r in rows], dtype=str)}
    demo.update({k: np.zeros(P, bool) for k in CONDITIONS + MEDS})
    ids = []
    for p, (st, s, hours, onset_h) in enumerate(rows):
        ids.append(str(st["id"]))
        inside = grid < min(hours, max_hours)
        for feat, var in MODEL_VARS.items():
            v, new = sample_fresh(s, var, grid, 1.0)
            X[p, :, BASE_FEATURES.index(feat)] = np.where(inside, v, np.nan)
            fresh[p, :, BASE_FEATURES.index(feat)] = new & inside
        hr, sp, rr, tc = (X[p, :, BASE_FEATURES.index(f)] for f in ("hr", "spo2", "resp_rate", "t_core"))
        sqi[p, :, 0] = (np.isfinite(hr) | np.isfinite(sp)).astype(float)
        sqi[p, :, 1] = np.isfinite(tc).astype(float)
        sqi[p, :, 2] = np.isfinite(rr).astype(float)
        for k in ("hr", "rr", "sbp", "spo2", "temp"):
            v = sample(s, k, grid, 4.0)
            ward[k][p] = np.where(np.isfinite(v), v, NORMAL[k])
        g = sample(s, "gcs", grid, 12.0)
        ward["gcs"][p] = np.where(np.isfinite(g), g, 15)
        ward["lactate"][p] = sample(s, "lactate", grid, 24.0)
        ward["wbc"][p] = sample(s, "wbc", grid, 24.0)
        fio2 = _fio2_pct(sample(s, "fio2", grid, 4.0))
        flow = sample(s, "o2flow", grid, 4.0)
        ward["o2"][p] = (np.nan_to_num(fio2) > 21.5) | (np.nan_to_num(flow) > 0)
        if onset_h is not None:
            k0 = int(round(onset_h * EPOCHS_PER_HOUR))
            onset[p] = k0
            y[p, max(0, k0 - HORIZON_H * EPOCHS_PER_HOUR):k0] = 1
            y[p, k0:] = -1
        y[p, ~inside | (grid < _first_vital(s))] = -1       # no labels before the record begins or after it ends
        demo["age"][p] = float(st.get("age", np.nan))
        demo["sex"][p] = int(st.get("sex", 0))
    meta = {"hours": max_hours, "stay_ids": np.array(ids), "source_db": site,
            "subject_ids": np.array(["%s:%s" % (site, r[0].get("subject", r[0]["id"])) for r in rows], dtype=str)}
    return Cohort(X, sqi, y, onset, ward, demo, site, meta, fresh)


def _onset_hour(st, max_hours=72, min_hours=16):
    """Onset in hours, or None. Uses the dataset's own Sepsis-3 onset where it gives one."""
    if "onset_h" in st:
        return st["onset_h"]
    hours = float(st.get("hours", max_hours))
    t_susp = suspicion_time(st.get("antibiotics", []), st.get("cultures", [])) if hours >= min_hours else None
    return None if t_susp is None else _find_onset(st, hours, t_susp)


def eligible(st, onset_h, max_hours=72, min_hours=16, min_onset_h=4.0):
    """Long enough, not septic on arrival, and with a vital sign to see before onset and within the hours we observe."""
    hours = float(st.get("hours", max_hours))
    if hours < min_hours or (onset_h is not None and onset_h < min_onset_h):
        return False
    return _first_vital(st["series"]) < min(hours, max_hours, np.inf if onset_h is None else onset_h)


def _first_vital(series):
    """Hour of the first usable vital sign the model reads (from hour 0 on), or infinity."""
    first = [np.asarray(t, float)[(np.asarray(t, float) >= 0) & np.isfinite(np.asarray(v, float))]
             for t, v in (series[k] for k in MODEL_VARS.values() if k in series)]
    return min((t.min() for t in first if len(t)), default=np.inf)


def _find_onset(st, hours, t_susp):
    """Sepsis-3 onset over the whole stay (not just the hours we observe), from the original measurements."""
    s = st.get("label_series", st["series"])
    grid = np.arange(int(np.ceil(hours * EPOCHS_PER_HOUR))) / EPOCHS_PER_HOUR
    total = sofa(pf_ratio=_pf(s, grid), platelets=sample(s, "platelets", grid, 24),
                 bilirubin=sample(s, "bilirubin", grid, 24), map_=sample(s, "map", grid, 4),
                 gcs=sample(s, "gcs", grid, 12), creatinine=sample(s, "creatinine", grid, 24), n=len(grid))
    return onset_time(grid, total, t_susp)


def _fio2_pct(f):
    f = np.asarray(f, float)
    return np.where(f <= 1.0, f * 100, f)                       # stored as fraction or percent


def _pf(series, grid):
    pao2 = sample(series, "pao2", grid, 6.0)
    fio2 = _fio2_pct(sample(series, "fio2", grid, 6.0)) / 100.0
    fio2 = np.where(np.isfinite(fio2) & (fio2 > 0), fio2, 0.21)       # 0 = not recorded
    return pao2 / fio2


def to_hourly(stays):
    """Average every measurement within each clock hour, so frequently charted data (eICU: every 5 min) looks
    like hourly data (Challenge 2019) to the model. An average is usable only once its hour is over, so it is
    timestamped at the END of the hour. Onset is still found from the original data."""
    for st in stays:
        st["label_series"] = dict(st["series"])
        for name, (t, v) in list(st["series"].items()):
            t, v = np.asarray(t, float), np.asarray(v, float)
            ok = np.isfinite(t) & np.isfinite(v)
            if not ok.any():
                continue
            h = np.floor(t[ok])
            u, inv = np.unique(h, return_inverse=True)
            st["series"][name] = (u + 1.0, np.bincount(inv, v[ok]) / np.bincount(inv))
    return stays
