"""Turn ICU stays (time series in hours from admission) into a Prodrome Cohort on the 5-minute grid.

A stay is a dict:
  id, age, sex (0 = F, 1 = M), race (text), hours (length of stay)
  series: {name: (times_h, values)} for any of
          hr, rr, spo2, temp, sbp, map, gcs, fio2, pao2, o2flow, lactate, wbc, platelets, bilirubin, creatinine
  antibiotics: [times_h], cultures: [times_h]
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
    if name not in series:
        return np.full(len(grid_h), np.nan)
    t, v = (np.asarray(a, float) for a in series[name])
    ok = np.isfinite(t) & np.isfinite(v)
    t, v = t[ok], v[ok]
    if len(t) == 0:
        return np.full(len(grid_h), np.nan)
    o = np.argsort(t)
    t, v = t[o], v[o]
    i = np.searchsorted(t, grid_h, side="right") - 1
    out = np.where(i >= 0, v[np.clip(i, 0, None)], np.nan)
    age = grid_h - np.where(i >= 0, t[np.clip(i, 0, None)], -np.inf)
    return np.where(age <= carry_h, out, np.nan)


def assemble(stays, max_hours=72, min_hours=16, min_onset_h=4.0, site="real"):
    """-> Cohort. Stays shorter than min_hours, or septic within min_onset_h of admission (no time to
    warn), are dropped. Labels follow the simulator: 1 within HORIZON_H before onset, -1 after onset
    and after the stay ends."""
    T = int(max_hours * EPOCHS_PER_HOUR)
    grid = np.arange(T) / EPOCHS_PER_HOUR
    rows = []
    for st in stays:
        hours = float(st.get("hours", max_hours))
        if hours < min_hours:
            continue
        s = st["series"]
        sofa_t = sofa(pf_ratio=_pf(s, grid), platelets=sample(s, "platelets", grid, 24),
                      bilirubin=sample(s, "bilirubin", grid, 24), map_=sample(s, "map", grid, 4),
                      gcs=sample(s, "gcs", grid, 12), creatinine=sample(s, "creatinine", grid, 24), n=T)
        if "onset_h" in st:                                  # dataset gives its own Sepsis-3 onset
            onset_h = st["onset_h"]
        else:
            t_susp = suspicion_time(st.get("antibiotics", []), st.get("cultures", []))
            onset_h = onset_time(grid, sofa_t, t_susp)
        if onset_h is not None and onset_h < min_onset_h:
            continue
        rows.append((st, s, hours, onset_h))
    P = len(rows)
    X = np.full((P, T, len(BASE_FEATURES)), np.nan)
    sqi = np.zeros((P, T, 3))
    y = np.zeros((P, T), int)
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
            X[p, :, BASE_FEATURES.index(feat)] = np.where(inside, sample(s, var, grid, 1.0), np.nan)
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
        y[p, ~inside] = -1
        if onset_h is not None:
            k0 = int(round(onset_h * EPOCHS_PER_HOUR))
            onset[p] = k0
            y[p, max(0, k0 - HORIZON_H * EPOCHS_PER_HOUR):k0] = 1
            y[p, k0:] = -1
        demo["age"][p] = float(st.get("age", np.nan))
        demo["sex"][p] = int(st.get("sex", 0))
    meta = {"hours": max_hours, "stay_ids": np.array(ids), "source_db": site}
    return Cohort(X, sqi, y, onset, ward, demo, site, meta)


def _fio2_pct(f):
    f = np.asarray(f, float)
    return np.where(f <= 1.0, f * 100, f)                       # stored as fraction or percent


def _pf(series, grid):
    pao2 = sample(series, "pao2", grid, 6.0)
    fio2 = _fio2_pct(sample(series, "fio2", grid, 6.0)) / 100.0
    fio2 = np.where(np.isfinite(fio2), fio2, 0.21)
    return pao2 / fio2


def to_hourly(stays):
    """Average every measurement within each clock hour, timestamped at the hour start (row i = hour i),
    so frequently charted data (eICU: every 5 min) looks like hourly data (Challenge 2019) to the model."""
    for st in stays:
        for name, (t, v) in list(st["series"].items()):
            t, v = np.asarray(t, float), np.asarray(v, float)
            ok = np.isfinite(t) & np.isfinite(v)
            if not ok.any():
                continue
            h = np.floor(t[ok])
            u, inv = np.unique(h, return_inverse=True)
            st["series"][name] = (u, np.bincount(inv, v[ok]) / np.bincount(inv))
    return stays
