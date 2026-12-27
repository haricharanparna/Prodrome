"""Shared constants for Prodrome. One epoch = one 5-minute summary of the bedside signals.

Sensor set (wired Raspberry Pi bedside prototype):
  pulse board (MAX30102/30101 PPG)  -> heart rate, pulse-rate variability, SpO2, perfusion
  2 x TMP117 temperature            -> chest (core proxy) and fingertip temperature
  Raspberry Pi HQ camera            -> breathing (chest movement) and body movement
An ECG board or IMU can still be added: the code uses them when present.
"""

EPOCH_MIN = 5
EPOCHS_PER_HOUR = 60 // EPOCH_MIN
WINDOW_S = 30            # raw-signal window recorded per epoch
FS_ECG = 250
FS_PPG = 100
FS_IMU = 50
FS_CAM = 15              # camera frames per second used for breathing/movement
FS_FACE = 30             # camera frames per second used for heart rate (rPPG needs more)

HORIZON_H = 6            # label = "sepsis onset within the next 6 h"
SEQ_LEN = 12             # model looks at the last 12 epochs (1 h)

# Measured features, grouped by the sensor that provides them. Heart rate and its variability
# come from pulse peaks (from ECG instead if one is attached).
GROUPS = {
    "pulse": ["hr", "rmssd", "sdnn", "spo2", "perf_index", "pulse_amp_var"],
    "temp": ["t_core", "t_periph", "t_gradient"],
    "breath": ["resp_rate", "activity"],
}
BASE_FEATURES = [f for fs in GROUPS.values() for f in fs]

# Derived from the recent history of measured features (computed on the gateway, causal).
DERIVED = ["temp_trend", "rr_var", "rel_tachy"]
GROUPS["derived"] = list(DERIVED)

FEATURES = BASE_FEATURES + DERIVED          # base features come first everywhere
GROUP_NAMES = list(GROUPS)

# Raw-sensor quality keys (from signal extraction) that feed each model group.
# Pulse-board measures are dropped by signal extraction when the pulse board fails its check, so
# heart rate from ECG or the camera can still pass the "pulse" group on its own.
SENSOR_TO_GROUP = {"pulse": ["ppg", "ecg", "camera_hr"], "temp": ["temp"], "breath": ["camera", "imu", "ppg_resp"]}

# Direction in which each feature moves as sepsis develops (+1 up, -1 down, 0 either way).
SEPSIS_DIRECTION = {
    "hr": 1, "rmssd": -1, "sdnn": -1, "spo2": -1, "perf_index": -1, "pulse_amp_var": 1,
    "t_core": 0, "t_periph": -1, "t_gradient": 1, "resp_rate": 1, "activity": -1,
    "temp_trend": 0, "rr_var": 1, "rel_tachy": 1,
}

# Population priors (mean, sd) used to standardise and to seed personal baselines.
POP_PRIOR = {
    "hr": (78, 12), "rmssd": (32, 15), "sdnn": (45, 18), "spo2": (96.5, 1.8),
    "perf_index": (3.0, 1.5), "pulse_amp_var": (10, 4), "t_core": (36.9, 0.5),
    "t_periph": (33.0, 1.2), "t_gradient": (3.9, 1.2), "resp_rate": (16, 3),
    "activity": (0.05, 0.04),
    "temp_trend": (0.0, 0.3), "rr_var": (0.6, 0.6), "rel_tachy": (0.0, 8.0),
}

SQI_REJECT = 0.5         # group features below this quality are discarded


# Readings outside these limits can't be real, so they are treated as missing.
PLAUSIBLE = {"hr": (20, 300), "resp_rate": (3, 80), "spo2": (50, 100), "t_core": (25, 45), "t_periph": (10, 45)}


def plausible(x):
    """Measured features (..., n_base) with impossible values replaced by NaN."""
    import numpy as np
    x = np.array(x, dtype=float)
    for f, (lo, hi) in PLAUSIBLE.items():
        v = x[..., BASE_FEATURES.index(f)]
        with np.errstate(invalid="ignore"):
            x[..., BASE_FEATURES.index(f)] = np.where((v < lo) | (v > hi), np.nan, v)
    return x


def group_quality(sqi):
    """Map per-sensor quality (ppg, ecg, temp, camera, imu, ...) to model-group quality.
    A dict that already uses group names is returned unchanged. Best available source wins."""
    if sqi and all(k in GROUPS or k == "derived" for k in sqi):
        return dict(sqi)
    out = {}
    for g, srcs in SENSOR_TO_GROUP.items():
        vals = [sqi[s] for s in srcs if s in sqi and sqi[s] is not None]
        out[g] = max(vals) if vals else 0.0
    return out


# ----------------------------------------------------------------------------- settings file
def _load_settings():
    """Optional overrides from a JSON file: $PRODROME_SETTINGS, or prodrome_settings.json in the
    working folder. Only simple values that already exist here can be changed, e.g.
        {"HORIZON_H": 4, "SQI_REJECT": 0.6, "FS_FACE": 25}
    Changing sample rates or feature lists means retraining the model."""
    import json
    import os
    path = os.environ.get("PRODROME_SETTINGS") or ("prodrome_settings.json" if os.path.exists("prodrome_settings.json") else None)
    if not path:
        return {}
    with open(path) as fh:
        over = json.load(fh)
    g = globals()
    applied = {}
    for k, v in over.items():
        if k.startswith("_") or k not in g or callable(g[k]) or isinstance(g[k], (dict, list)):
            raise KeyError("unknown or non-editable setting %r in %s" % (k, path))
        if not isinstance(v, type(g[k])) and not (isinstance(g[k], float) and isinstance(v, int)):
            raise TypeError("setting %s must be %s" % (k, type(g[k]).__name__))
        g[k] = v
        applied[k] = v
    if "EPOCH_MIN" in applied:
        g["EPOCHS_PER_HOUR"] = 60 // g["EPOCH_MIN"]
    return applied


def recordings_dir():
    """Where recordings are saved and looked for: outside the project folder, so personal data can't be committed by
    accident. $PRODROME_RECORDINGS changes it."""
    import os
    return os.environ.get("PRODROME_RECORDINGS") or os.path.join(os.path.expanduser("~"), "prodrome-recordings")


SETTINGS_APPLIED = _load_settings()
