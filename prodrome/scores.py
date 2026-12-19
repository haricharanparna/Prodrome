"""Clinical baselines from ward spot checks (every 4 h) and blood tests (every 12 h), as used in practice.

qSOFA   RR >= 22, SBP <= 100, altered mentation (GCS < 15)
SIRS    temp > 38 or < 36, HR > 90, RR > 20, WBC > 12 or < 4 (x10^9/L) - uses WBC when available
NEWS2   Royal College of Physicians 2017, including supplemental oxygen (+2) and SpO2 Scale 2
        for patients with hypercapnic respiratory failure (COPD), target 88-92%
Shock index = HR / SBP  (> 0.9 is commonly treated as concerning)
"""
import numpy as np


def qsofa(w):
    return (w["rr"] >= 22).astype(int) + (w["sbp"] <= 100) + (w["gcs"] < 15)


def sirs(w):
    s = ((w["temp"] > 38) | (w["temp"] < 36)).astype(int) + (w["hr"] > 90) + (w["rr"] > 20)
    if "wbc" in w:
        s = s + ((w["wbc"] > 12) | (w["wbc"] < 4))
    return s


def _bands(x, edges, pts):
    return np.select([x <= e for e in edges], pts[:-1], pts[-1])


def _spo2_scale2(spo2, on_o2):
    """NEWS2 SpO2 Scale 2: <=83:3, 84-85:2, 86-87:1, 88-92 (or >=93 on air):0,
    93-94 on O2:1, 95-96 on O2:2, >=97 on O2:3."""
    low = _bands(spo2, [83, 85, 87], [3, 2, 1, 0])
    high_o2 = _bands(spo2, [92, 94, 96], [0, 1, 2, 3])
    return np.where(spo2 <= 92, low, np.where(on_o2, high_o2, 0))


def news2(w, copd=False):
    rr = _bands(w["rr"], [8, 11, 20, 24], [3, 1, 0, 2, 3])
    on_o2 = np.asarray(w.get("o2", np.zeros_like(w["rr"])), bool)
    scale1 = _bands(w["spo2"], [91, 93, 95], [3, 2, 1, 0])
    spo2 = np.where(np.asarray(copd, bool), _spo2_scale2(w["spo2"], on_o2), scale1)
    air = np.where(on_o2, 2, 0)
    sbp = _bands(w["sbp"], [90, 100, 110, 219], [3, 2, 1, 0, 3])
    hr = _bands(w["hr"], [40, 50, 90, 110, 130], [3, 1, 0, 1, 2, 3])
    temp = _bands(w["temp"], [35.0, 36.0, 38.0, 39.0], [3, 1, 0, 1, 2])
    cons = np.where(w["gcs"] < 15, 3, 0)
    return rr + spo2 + air + sbp + hr + temp + cons


def shock_index(w):
    return np.asarray(w["hr"], float) / np.asarray(w["sbp"], float)


SCORES = {"qSOFA": qsofa, "SIRS": sirs, "NEWS2": news2}
