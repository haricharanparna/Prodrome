"""Synthetic data so the software can be built before hardware and dataset access exist.

Two levels:
  * simulate_cohort  - epoch-level (5-min) patch features for many patients, with sepsis
                       onsets, confounders, artifacts and skin-tone effects. Used to train/evaluate.
  * simulate_window  - raw 30 s ECG / PPG (red+IR) / IMU / temperature for one epoch.
                       Used to exercise signal quality, motion cancellation and feature extraction.

Nothing here is clinical data. Effect sizes are rough, literature-inspired guesses.
"""
from dataclasses import dataclass, field
import numpy as np

from .config import (EPOCHS_PER_HOUR, HORIZON_H, BASE_FEATURES, GROUPS,
                     FS_ECG, FS_PPG, FS_IMU, FS_CAM, FS_FACE, WINDOW_S, SQI_REJECT)


@dataclass
class Cohort:
    X: np.ndarray            # (P, T, n_base) measured features, NaN where signal quality rejected
    sqi: np.ndarray          # (P, T, 3) signal quality: pulse, temp, breath
    y: np.ndarray            # (P, T) 1 if onset within HORIZON_H, 0 otherwise, -1 = after onset (excluded)
    onset: np.ndarray        # (P,) onset epoch, -1 if never septic
    ward: dict               # spot checks every 4 h: hr, rr, sbp, spo2, temp, gcs, o2; labs every 12 h: lactate, wbc
    demo: dict               # age, sex (0/1), skin_tone (1-6), bmi, source, conditions and medications
    site: str = "A"
    meta: dict = field(default_factory=dict)
    fresh: np.ndarray = None # (P, T, n_base) True where X is a new reading, not one carried forward; None = all are

    @property
    def n_patients(self):
        return self.X.shape[0]

    def subset(self, idx):
        idx = np.asarray(idx)
        meta = {k: np.asarray(v)[idx] if np.ndim(v) and len(v) == self.n_patients else v for k, v in self.meta.items()}
        return Cohort(self.X[idx], self.sqi[idx], self.y[idx], self.onset[idx],
                      {k: v[idx] for k, v in self.ward.items()},
                      {k: v[idx] for k, v in self.demo.items()}, self.site, meta,
                      None if self.fresh is None else self.fresh[idx])


def _ar1(rng, shape, phi=0.9, sd=1.0):
    e = rng.normal(0, sd * np.sqrt(1 - phi ** 2), shape)
    out = np.empty(shape)
    out[..., 0] = rng.normal(0, sd, shape[:-1])
    for t in range(1, shape[-1]):
        out[..., t] = phi * out[..., t - 1] + e[..., t]
    return out


SOURCES = ["chest", "urinary", "abdominal", "skin"]
CONDITIONS = ["copd", "diabetes", "immunosuppressed", "recent_surgery"]
MEDS = ["beta_blocker", "antipyretic", "steroids"]


def simulate_cohort(n_patients=300, hours=48, sepsis_rate=0.3, seed=0, site="A",
                    age_mean=62, dark_skin_frac=0.25, noise_scale=1.0, overrides=None):
    """overrides: optional dict applied to every patient, e.g. from the app's details form:
    age, sex (0=F,1=M), skin_tone (1-6), weight_kg, height_cm, resting_hr,
    conditions: copd, diabetes, immunosuppressed, recent_surgery (bools)
    medications: beta_blocker, antipyretic, steroids (bools)
    scenario: septic (bool), source ('chest'|'urinary'|'abdominal'|'skin'), onset_hour, severity (0.5-1.1), hypothermic."""
    ov = overrides or {}
    rng = np.random.default_rng(seed)
    P, T = n_patients, hours * EPOCHS_PER_HOUR
    t_h = np.arange(T) / EPOCHS_PER_HOUR

    age = np.clip(rng.normal(age_mean, 17, P), 18, 98)
    sex = rng.integers(0, 2, P)
    tone = np.where(rng.random(P) < dark_skin_frac, rng.integers(5, 7, P), rng.integers(1, 5, P))
    height = np.where(sex == 1, rng.normal(176, 7, P), rng.normal(163, 7, P))
    bmi = np.clip(rng.lognormal(np.log(27), 0.18, P), 16, 55)
    flags = {"copd": rng.random(P) < 0.12, "diabetes": rng.random(P) < 0.25,
             "immunosuppressed": rng.random(P) < 0.10, "recent_surgery": rng.random(P) < 0.25,
             "beta_blocker": rng.random(P) < 0.12, "antipyretic": rng.random(P) < 0.20,
             "steroids": rng.random(P) < 0.08}
    if "age" in ov: age[:] = ov["age"]
    if "sex" in ov: sex[:] = ov["sex"]
    if "skin_tone" in ov: tone[:] = ov["skin_tone"]
    if "height_cm" in ov: height[:] = ov["height_cm"]
    if "weight_kg" in ov: bmi[:] = ov["weight_kg"] / (height / 100) ** 2
    for k in flags:
        if k in ov: flags[k][:] = bool(ov[k])
    copd, diab, immuno, surg = (flags[k] for k in CONDITIONS)
    beta_blocker, antipyr, steroids = (flags[k] for k in MEDS)
    obese = bmi >= 30

    # personal baselines
    base = {
        "hr": rng.normal(76, 10, P), "rmssd": rng.lognormal(np.log(30), 0.4, P),
        "rr": rng.normal(15, 2, P), "t_core": rng.normal(36.9, 0.25, P),
        "t_periph": rng.normal(33.2, 0.9, P), "spo2": np.clip(rng.normal(97, 1.0, P), 92, 100),
        "pi": rng.lognormal(np.log(3), 0.35, P), "pav": rng.normal(9, 2, P),
        "sbp": rng.normal(126, 15, P), "act": rng.lognormal(np.log(0.05), 0.3, P),
        "wbc": rng.normal(7.5, 1.8, P),
    }
    base["hr"][beta_blocker] -= 12
    base["hr"][obese] += 4
    base["pi"][obese] *= 0.85
    base["t_periph"][obese] -= 0.3
    base["rmssd"] *= np.exp(-(age - 50) / 80)            # HRV falls with age
    base["rmssd"][diab] *= 0.7                           # autonomic neuropathy
    base["spo2"][copd] = np.clip(rng.normal(92.5, 1.5, copd.sum()), 88, 96)
    base["rr"][copd] += 3
    base["wbc"][steroids] += 3
    if "resting_hr" in ov: base["hr"][:] = ov["resting_hr"]          # measured resting HR already includes meds

    # sepsis trajectory: drift starts `lead` hours before onset, ~0.75 at onset, levels off ~1.15
    septic = rng.random(P) < sepsis_rate
    if "septic" in ov: septic[:] = bool(ov["septic"])
    onset = np.full(P, -1)
    onset[septic] = rng.integers(12 * EPOCHS_PER_HOUR, T - 2 * EPOCHS_PER_HOUR, septic.sum())
    lead = rng.uniform(3, 10, P) * EPOCHS_PER_HOUR * np.where(immuno, 0.7, 1.0)
    sev = rng.uniform(0.5, 1.1, P)
    if "onset_hour" in ov and septic.any():
        onset[septic] = int(np.clip(ov["onset_hour"] * EPOCHS_PER_HOUR, 6 * EPOCHS_PER_HOUR, T - 1))
    if "severity" in ov: sev[:] = ov["severity"]
    if "lead_h" in ov: lead[:] = ov["lead_h"] * EPOCHS_PER_HOUR             # how fast sepsis develops
    source = np.where(septic, rng.choice(len(SOURCES), P, p=[0.35, 0.30, 0.20, 0.15]), -1)
    if "source" in ov and ov["source"] in SOURCES: source[septic] = SOURCES.index(ov["source"])
    hypothermic = rng.random(P) < 0.2
    if "hypothermic" in ov: hypothermic[:] = bool(ov["hypothermic"])
    r = np.zeros((P, T))
    for p in np.where(septic)[0]:
        start = onset[p] - lead[p]
        x = np.clip((np.arange(T) - start) / lead[p], 0, None)
        r[p] = 1.15 * (1 - np.exp(-1.4 * x ** 1.5))
    r *= sev[:, None]
    since = np.arange(T)[None, :] - onset[:, None]                          # epochs since onset
    if ov.get("course") == "recovery":                                      # gets better from 2 h after onset
        r *= np.where(septic[:, None], np.exp(-np.clip(since - 2 * EPOCHS_PER_HOUR, 0, None) / (4.0 * EPOCHS_PER_HOUR)), 1.0)
    elif ov.get("course") == "intermittent":                                # comes and goes every 3 hours
        r *= np.where((np.arange(T) // (3 * EPOCHS_PER_HOUR)) % 2 == 0, 1.0, 0.35)
    other = np.zeros((P, T))                                                # getting worse without sepsis (like blood loss)
    if "other_hour" in ov:
        x = np.clip((np.arange(T) - (ov["other_hour"] - 5) * EPOCHS_PER_HOUR) / (5.0 * EPOCHS_PER_HOUR), 0, None)
        other[:] = 1.15 * (1 - np.exp(-1.4 * x ** 1.5)) * sev[:, None]

    # how strongly each sign responds, per patient
    fever_damp = (np.where(age > 75, 0.5, 1.0) * np.where(immuno, 0.5, 1.0) * np.where(steroids, 0.7, 1.0)
                  * np.where(antipyr, 0.4, 1.0))
    fever_resp = np.where(hypothermic, -0.8, 1.3 * np.where(source == 1, 1.2, 1.0) * fever_damp)
    hr_resp = np.where(beta_blocker, 0.4, 1.0) * np.where(source == 2, 1.15, 1.0)
    lung = np.where(source == 0, 1.6, 1.0) * np.where(copd, 1.2, 1.0)      # chest source / COPD: breathing & SpO2 hit harder
    perf = np.where(source == 2, 1.2, 1.0)

    # confounders: circadian, stress/pain episodes, non-infectious fever, post-op recovery
    night = (np.cos(2 * np.pi * (t_h - 3) / 24) + 1) / 2   # peaks at 03:00
    stress = np.zeros((P, T))
    for p in range(P):
        for _ in range(rng.integers(1, 5) + (3 if surg[p] else 0)):
            s0, dur = rng.integers(0, T), rng.integers(6, 18)
            stress[p, s0:s0 + dur] = rng.uniform(0.5, 1.5)
    fever = np.zeros((P, T))
    for p in np.where(rng.random(P) < 0.15)[0]:
        s0, dur = rng.integers(0, T), rng.integers(24, 72)
        fever[p, s0:s0 + dur] = 1.0
    for p in np.where(surg & (rng.random(P) < 0.5))[0]:                  # post-operative fever, first day
        fever[p, :24 * EPOCHS_PER_HOUR] = np.maximum(fever[p, :24 * EPOCHS_PER_HOUR], 0.7)
    fever *= np.where(antipyr, 0.4, 1.0)[:, None]

    n = noise_scale
    R, L = r * hr_resp[:, None], r * lung[:, None]
    hr = base["hr"][:, None] + 25 * R - 6 * night + 15 * stress + 10 * fever + _ar1(rng, (P, T), sd=3 * n)
    rmssd = base["rmssd"][:, None] * np.exp(-0.6 * r - 0.3 * stress + 0.15 * night + _ar1(rng, (P, T), sd=0.12 * n))
    sdnn = rmssd * 1.35 * np.exp(_ar1(rng, (P, T), sd=0.08 * n))
    rr = base["rr"][:, None] + 7 * L + 4 * stress + 2 * fever - 1.5 * night + _ar1(rng, (P, T), sd=1.0 * n)
    rr += 2.5 * r * rng.normal(0, 1, (P, T))                                # breathing gets irregular
    t_core = base["t_core"][:, None] + fever_resp[:, None] * r + 1.0 * fever + _ar1(rng, (P, T), phi=0.97, sd=0.1 * n)
    t_periph = base["t_periph"][:, None] - 2.5 * r * perf[:, None] + 0.5 * night - 0.5 * stress + _ar1(rng, (P, T), phi=0.97, sd=0.4 * n)
    spo2 = base["spo2"][:, None] - 2.5 * L + _ar1(rng, (P, T), sd=0.6 * n)
    pi = base["pi"][:, None] * np.exp(-0.7 * r * perf[:, None] - 0.2 * stress + _ar1(rng, (P, T), sd=0.15 * n))
    pav = base["pav"][:, None] + 8 * r + _ar1(rng, (P, T), sd=1.5 * n)
    act = base["act"][:, None] * np.exp(-0.5 * r - 1.0 * night + 1.2 * stress + _ar1(rng, (P, T), phi=0.7, sd=0.4))
    sbp = base["sbp"][:, None] - 25 * r + 8 * stress + _ar1(rng, (P, T), sd=5)
    gcs = np.where(r > 0.9, 14, 15) - (r > 1.15)

    if "other_hour" in ov:
        hr, rr, sbp = hr + 24 * other, rr + 4 * other, sbp - 28 * other
        pi, act = pi * np.exp(-0.6 * other), act * np.exp(-0.3 * other)

    # physiological limits (adult ward patients; extreme values would already be an ICU transfer)
    hr = np.clip(hr, 38, 160)
    rmssd, sdnn = np.clip(rmssd, 3, 150), np.clip(sdnn, 4, 200)
    rr = np.clip(rr, 6, 40)
    t_core = np.clip(t_core, 34.5, 41.0)
    t_periph = np.clip(np.minimum(t_periph, t_core - 0.3), 26.0, 36.5)
    spo2 = np.clip(spo2, 80, 100)
    pi = np.clip(pi, 0.1, 15)
    pav = np.clip(pav, 2, 35)
    sbp = np.clip(sbp, 70, 200)

    # optical sensor: darker skin -> lower PPG SNR and SpO2 over-estimation (occult hypoxaemia)
    tone_c = (tone - 1)[:, None]
    spo2_meas = np.clip(spo2 + 0.35 * tone_c + rng.normal(0, 0.4 + 0.08 * tone_c, (P, T)), 70, 100)
    pi_meas = pi * np.exp(rng.normal(0, 0.05 + 0.03 * tone_c, (P, T)))

    feats = {"hr": hr, "rmssd": rmssd, "sdnn": sdnn, "spo2": spo2_meas, "perf_index": pi_meas,
             "pulse_amp_var": pav, "t_core": t_core, "t_periph": t_periph,
             "t_gradient": t_core - t_periph, "resp_rate": rr.copy(), "activity": act}
    X = np.stack([feats[f] for f in BASE_FEATURES], -1)

    # signal quality per model group (pulse board, temperature boards, camera)
    motion = np.clip(act / 0.15, 0, 3)
    q_pulse = 1 - 0.25 * motion - 0.06 * tone_c + rng.normal(0, 0.12, (P, T))
    q_temp = 1 - 0.03 * motion + rng.normal(0, 0.05, (P, T))
    q_cam = 1 - 0.15 * motion + rng.normal(0, 0.08, (P, T))
    for p in range(P):                                                     # out of camera view (turned, sitting up)
        for _ in range(rng.integers(1, 4)):
            s0 = rng.integers(0, T)
            q_cam[p, s0:s0 + rng.integers(2, 10)] = 0.0
    glitch = rng.random((P, T)) < 0.005                                    # loose wire / bus error
    q_pulse[glitch] = 0.0
    q_pulse, q_temp, q_cam = (np.clip(q, 0, 1) for q in (q_pulse, q_temp, q_cam))
    # breathing falls back to the pulse sensor when the camera can't see the chest
    cam_ok, pulse_ok = q_cam >= SQI_REJECT, q_pulse >= SQI_REJECT
    q_breath = np.where(cam_ok, q_cam, np.where(pulse_ok, 0.6, 0.0))
    sqi = np.stack([q_pulse, q_temp, q_breath], -1)

    col = {f: BASE_FEATURES.index(f) for f in BASE_FEATURES}
    for f in GROUPS["pulse"]:
        X[..., col[f]][~pulse_ok] = np.nan
    for f in GROUPS["temp"]:
        X[..., col[f]][q_temp < SQI_REJECT] = np.nan
    fallback = ~cam_ok & pulse_ok
    X[..., col["resp_rate"]] = np.where(fallback, X[..., col["resp_rate"]] + rng.normal(0, 1.2, (P, T)),
                                        X[..., col["resp_rate"]])
    X[..., col["resp_rate"]][~cam_ok & ~pulse_ok] = np.nan
    X[..., col["activity"]][~cam_ok] = np.nan

    # labels
    y = np.zeros((P, T), dtype=int)
    for p in np.where(septic)[0]:
        y[p, max(0, onset[p] - HORIZON_H * EPOCHS_PER_HOUR):onset[p]] = 1
        y[p, onset[p]:] = -1

    # ward spot checks every 4 h (what NEWS2/qSOFA see in practice) and blood tests every 12 h
    idx = (np.arange(T) // (4 * EPOCHS_PER_HOUR)) * (4 * EPOCHS_PER_HOUR)
    on_o2 = spo2[:, idx] < np.where(copd, 88, 92)[:, None]
    ward = {"hr": hr[:, idx], "rr": np.round(rr[:, idx]), "sbp": sbp[:, idx],
            "spo2": np.round(np.clip(spo2[:, idx] + 3 * on_o2, 70, 100)), "temp": t_core[:, idx],
            "gcs": gcs[:, idx], "o2": on_o2}
    lab_i = (np.arange(T) // (12 * EPOCHS_PER_HOUR)) * (12 * EPOCHS_PER_HOUR)
    leukopenic = rng.random(P) < 0.15
    wbc_shift = np.where(leukopenic, -4.0, 7.0)[:, None] * r
    ward["lactate"] = np.clip(1.0 + 2.6 * r[:, lab_i] ** 1.2 + rng.normal(0, 0.25, (P, T))[:, lab_i] + 0.3 * stress[:, lab_i], 0.4, 12)
    ward["wbc"] = np.clip(base["wbc"][:, None] + wbc_shift[:, lab_i] + rng.normal(0, 0.8, (P, T))[:, lab_i], 1, 40)

    demo = {"age": age, "sex": sex, "skin_tone": tone, "bmi": bmi, "source": source}
    demo.update({k: v for k, v in flags.items()})
    return Cohort(X, sqi, y, onset, ward, demo, site,
                  {"hours": hours, "seed": seed, "stress": stress, "fever": fever, "spo2_true": spo2, "hr_true": hr})


# ---------------------------------------------------------------- raw waveform level
SKIN_RGB = np.array([[233, 196, 170], [222, 178, 145], [198, 150, 112],
                     [160, 112, 78], [118, 80, 55], [78, 52, 38]], float)   # Fitzpatrick I-VI, rough
PULSE_RGB = np.array([0.33, 0.77, 0.53])                                   # relative pulse strength by channel


def _face_trace(t, beats, skin_tone, move, rng):
    """Mean facial skin colour per camera frame: pulse (strongest in green, weaker on darker
    skin because melanin absorbs more light), lighting flicker, movement and sensor noise."""
    pulse = np.zeros_like(t)
    for b in beats:
        tt = t - b - 0.25
        m = (tt > 0) & (tt < 1.5)
        pulse[m] += (tt[m] / 0.15) * np.exp(1 - tt[m] / 0.15)
    pulse -= pulse.mean()
    amp = 0.0035 * max(0.4, 1 - 0.1 * (skin_tone - 1))                     # relative colour change per beat
    base = SKIN_RGB[int(np.clip(skin_tone, 1, 6)) - 1]
    light = 0.004 * np.sin(2 * np.pi * 0.05 * t + rng.uniform(0, 6.3)) + 0.002 * rng.normal(size=t.size)
    mv = np.convolve(move, np.ones(3) / 3, "same")
    rgb = base * (1 + amp * pulse[:, None] * PULSE_RGB / max(pulse.std(), 1e-9) * 0.6
                  + light[:, None] + 0.6 * mv[:, None] * np.array([1.0, 0.85, 0.7]))
    return rgb + rng.normal(0, 0.12, rgb.shape)

def fill_gaps(X):
    """In place: each blank reading (time, feature) takes the last one before it, or the first one after it at the start.
    simulate_window needs a number for every vital sign, and a cohort leaves some out on purpose."""
    for t in range(1, len(X)):
        X[t] = np.where(np.isnan(X[t]), X[t - 1], X[t])
    for t in range(len(X) - 2, -1, -1):
        X[t] = np.where(np.isnan(X[t]), X[t + 1], X[t])
    return X


def simulate_window(hr=75, rmssd=30, sdnn=None, resp_rate=15, perf_index=3.0, spo2=97, pulse_amp_var=10,
                    t_core=36.9, t_periph=33.0, motion=0.0, skin_tone=2, seed=None):
    """One 30 s window of raw patch signals. `motion` ~ accelerometer activity (g); 0 = still, ~1 = heavy."""
    rng = np.random.default_rng(seed)
    # beat times with HRV = slow AR(1) wander (sets SDNN) + beat-to-beat jitter (sets RMSSD).
    # RMSSD^2 = 2*sj^2 + 2(1-phi)*ss^2 and SDNN^2 = sj^2 + ss^2  ->  solve for sj, ss.
    sdnn = rmssd * 1.35 if sdnn is None else sdnn
    phi = 0.8
    a, b = (rmssd / 1000) ** 2 / 2, (sdnn / 1000) ** 2
    sj2 = max((a - (1 - phi) * b) / phi, (rmssd / 1000) ** 2 / 8)
    ss = np.sqrt(max(b - sj2, 0))
    mean_rr = 60.0 / hr
    n_beats = int(WINDOW_S / mean_rr) + 3
    slow = np.zeros(n_beats)
    slow[0] = rng.normal(0, ss)
    for k in range(1, n_beats):
        slow[k] = phi * slow[k - 1] + rng.normal(0, ss * np.sqrt(1 - phi ** 2))
    rr_s = mean_rr + slow + rng.normal(0, np.sqrt(sj2), n_beats)
    beats = np.cumsum(rr_s) - rr_s[0] * rng.random()
    beats = beats[(beats > 0) & (beats < WINDOW_S)]

    t_e = np.arange(WINDOW_S * FS_ECG) / FS_ECG
    ecg = np.zeros_like(t_e)
    for b in beats:                                               # draw each beat only near its R peak
        i0, i1 = max(0, int((b - 0.1) * FS_ECG)), min(t_e.size, int((b + 0.45) * FS_ECG))
        tt = t_e[i0:i1] - b
        ecg[i0:i1] += (np.exp(-(tt / 0.012) ** 2)                           # R
                       - 0.15 * np.exp(-((tt + 0.03) / 0.01) ** 2)          # Q
                       + 0.25 * np.exp(-((tt - 0.25) / 0.05) ** 2))         # T
    ecg += 0.1 * np.sin(2 * np.pi * resp_rate / 60 * t_e) + rng.normal(0, 0.03, t_e.size)

    t_i = np.arange(WINDOW_S * FS_IMU) / FS_IMU
    breath = np.sin(2 * np.pi * resp_rate / 60 * t_i)
    move = motion * np.convolve(rng.normal(0, 1, t_i.size), np.ones(10) / 10, "same") * 3
    acc = np.stack([0.02 * rng.normal(size=t_i.size) + move * 0.5,
                    0.02 * rng.normal(size=t_i.size) + move * 0.3,
                    1.0 + 0.01 * breath + move + 0.002 * rng.normal(size=t_i.size)], -1)

    t_p = np.arange(WINDOW_S * FS_PPG) / FS_PPG
    pulse = np.zeros_like(t_p)
    for b in beats:                                               # pulse shape decays within ~1.5 s
        i0, i1 = max(0, int((b + 0.2) * FS_PPG)), min(t_p.size, int((b + 1.7) * FS_PPG))
        tt = t_p[i0:i1] - b - 0.2
        tt = tt[tt > 0]
        pulse[i1 - tt.size:i1] += (tt / 0.12) * np.exp(1 - tt / 0.12)
    pulse *= 1 + pulse_amp_var / 100 * np.sin(2 * np.pi * resp_rate / 60 * t_p)
    R = (110 - spo2) / 25 * (1 - 0.012 * (skin_tone - 1))           # melanin bias on red channel
    dc_ir, dc_red = 1.0, 0.8
    ac_ir = perf_index / 100 * dc_ir
    noise_sd = 0.0005 * (1 + 0.3 * (skin_tone - 1))
    acc_mag = np.interp(t_p, t_i, np.linalg.norm(acc, axis=1) - 1.0)
    art = 0.02 * acc_mag
    ppg_ir = dc_ir + ac_ir * pulse + art + rng.normal(0, noise_sd, t_p.size)
    ppg_red = dc_red + R * ac_ir * dc_red * pulse + 0.8 * art + rng.normal(0, noise_sd, t_p.size)

    # camera view of the chest: vertical displacement (pixels) of the chest region, 15 fps.
    # Breathing moves it a few pixels; body movement adds large irregular shifts.
    t_c = np.arange(WINDOW_S * FS_CAM) / FS_CAM
    phase = 2 * np.pi * resp_rate / 60 * t_c + rng.uniform(0, 2 * np.pi)
    chest = 2.0 * np.sin(phase) + 0.15 * rng.normal(size=t_c.size)
    chest += np.interp(t_c, t_i, move) * 40.0
    cam_activity = float(np.std(np.interp(t_c, t_i, move)) + 0.005 * rng.random())   # ~ same scale as IMU activity (g)

    # camera view of the face: mean skin colour per frame (what rppg.FacePulse keeps)
    t_f = np.arange(WINDOW_S * FS_FACE) / FS_FACE
    face_rgb = _face_trace(t_f, beats, skin_tone, np.interp(t_f, t_i, move), rng)

    return {"ecg": ecg, "ppg_ir": ppg_ir, "ppg_red": ppg_red, "acc": acc,
            "chest": chest, "chest_fs": FS_CAM, "cam_activity": cam_activity,
            "face_rgb": face_rgb, "face_fs": FS_FACE, "face_seen": 1.0,
            "t_core": np.full(WINDOW_S, t_core) + rng.normal(0, 0.02, WINDOW_S),
            "t_periph": np.full(WINDOW_S, t_periph) + rng.normal(0, 0.05, WINDOW_S),
            "truth": {"hr": hr, "rmssd": rmssd, "resp_rate": resp_rate, "spo2": spo2,
                      "perf_index": perf_index, "beats": beats}}
