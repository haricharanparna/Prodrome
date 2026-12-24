"""Stage 1-2: signal quality, IMU-referenced motion cancellation, feature extraction."""
import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks, welch

from .config import FS_ECG, FS_PPG, FS_IMU, FS_CAM


def _band(x, fs, lo, hi, order=3):
    sos = butter(order, [lo, hi], btype="band", fs=fs, output="sos")
    return sosfiltfilt(sos, x)


# ------------------------------------------------------------ motion cancellation
def nlms_cancel(ppg, ref, taps=16, mu=0.1, eps=1e-6):
    """Normalised LMS: remove the part of `ppg` predictable from the accelerometer `ref`."""
    ppg = ppg - ppg.mean()
    ref = (ref - ref.mean()) / (ref.std() + eps)
    w = np.zeros(taps)
    out = np.zeros_like(ppg)
    for n in range(taps, len(ppg)):
        x = ref[n - taps:n][::-1]
        e = ppg[n] - w @ x
        w += mu * e * x / (x @ x + eps)
        out[n] = e
    return out


# ------------------------------------------------------------ heuristic quality
def _template_sqi(x, peaks, fs, half=0.25):
    h = int(half * fs)
    segs = [x[p - h:p + h] for p in peaks if p - h >= 0 and p + h <= len(x)]
    if len(segs) < 3:
        return 0.0
    segs = np.array(segs)
    tmpl = segs.mean(0)
    c = [np.corrcoef(s, tmpl)[0, 1] for s in segs]
    return float(np.clip(np.nanmean(c), 0, 1))


def ecg_rpeaks(ecg, fs=FS_ECG):
    f = _band(ecg, fs, 5, 20)
    e = f ** 2
    peaks, _ = find_peaks(e, distance=int(0.3 * fs), height=0.3 * np.percentile(e, 99))
    return peaks, f


def ecg_quality(ecg, fs=FS_ECG):
    peaks, f = ecg_rpeaks(ecg, fs)
    return _template_sqi(f, peaks, fs, 0.1), peaks


def ppg_peaks(f, fs=FS_PPG):
    amp = np.percentile(f, 95) - np.percentile(f, 5)
    peaks, _ = find_peaks(f, distance=int(0.3 * fs), prominence=0.4 * amp)
    return peaks[(peaks > fs) & (peaks < len(f) - fs)]   # skip filter/adaptation edges


def ppg_quality(ppg, fs=FS_PPG):
    f = _band(ppg, fs, 0.5, 5)
    peaks = ppg_peaks(f, fs)
    return _template_sqi(f, peaks, fs, 0.3), f


def ppg_resp_rate(ppg_f, fs=FS_PPG):
    """Breathing rate from the beat-to-beat amplitude of a band-passed PPG.
    Returns (breaths/min, confidence 0..1) or (None, 0)."""
    pk = ppg_peaks(ppg_f, fs)
    if len(pk) < 8:
        return None, 0.0
    t, amp = pk / fs, ppg_f[pk]
    tt = np.arange(t[0], t[-1], 0.25)                      # resample beat amplitudes at 4 Hz
    a = np.interp(tt, t, amp)
    a = (a - a.mean()) / (a.std() + 1e-9)
    f, pxx = welch(a, fs=4, nperseg=len(a), nfft=1024)
    m = (f >= 0.1) & (f <= 0.7)
    if not m.any():
        return None, 0.0
    i = np.argmax(pxx[m])
    fp = f[m][i]
    near = m & (np.abs(f - fp) <= 0.04)                    # share of breathing-band power near the peak
    conf = float(pxx[near].sum() / pxx[m].sum())
    return float(fp * 60), float(np.clip((conf - 0.2) / 0.4, 0, 1))


def ppg_resp_rate_fused(ppg_f, fs=FS_PPG, lo=0.2, hi=0.7):
    """Breathing rate from three ways breathing changes the pulse wave, combined:
    pulse height (AM), baseline wander (BW) and beat-to-beat timing (FM). Their spectra are
    multiplied, so only a rhythm present in all three wins. The 0.2 Hz (12/min) floor rejects slow
    blood-vessel tone swings; it was chosen on odd-numbered BIDMC patients and checked on even ones
    (see validate_bidmc.py). It cannot report breathing slower than 12/min.
    Returns (breaths/min, confidence 0..1) or (None, 0)."""
    pk = ppg_peaks(ppg_f, fs)
    if len(pk) < 8:
        return None, 0.0
    h = int(0.5 * fs)
    tr = np.array([max(p - h, 0) + int(np.argmin(ppg_f[max(p - h, 0):p])) if p > 0 else 0 for p in pk])
    t = pk / fs
    series = (ppg_f[pk] - ppg_f[tr], (ppg_f[pk] + ppg_f[tr]) / 2, np.r_[np.diff(t), np.diff(t)[-1]])
    tt = np.arange(t[0], t[-1], 0.25)
    if len(tt) < 16:
        return None, 0.0
    spec = None
    for v in series:
        a = np.interp(tt, t, v)
        a = (a - a.mean()) / (a.std() + 1e-9)
        f, pxx = welch(a, fs=4, nperseg=min(len(a), 128), nfft=1024)
        m = (f >= lo) & (f <= hi)
        q = pxx[m] / (pxx[m].sum() + 1e-12)
        spec = q if spec is None else spec * q
    f = f[m]
    spec = spec / (spec.sum() + 1e-12)
    i = int(np.argmax(spec))
    return float(f[i] * 60), float(spec[np.abs(f - f[i]) <= 0.04].sum())


# ------------------------------------------------------------ feature extraction
def _has(win, key, names=None):
    """Is this channel really present in the window (not flagged missing, not all zeros)?"""
    missing = set(win.get("missing") or [])
    if any(n in missing for n in (names or [key])):
        return False
    x = win.get(key)
    return x is not None and np.size(x) > 0 and bool(np.any(x))


def breath_from_trace(z, fs):
    """Breathing rate from a chest-movement trace (accelerometer or camera).
    Returns (breaths/min, regularity 0..1). Irregular 'breaths' usually mean body movement."""
    z = _band(z - np.mean(z), fs, 0.1, 0.8)
    amp = np.percentile(z, 95) - np.percentile(z, 5)
    bp, _ = find_peaks(z, distance=int(1.4 * fs), prominence=0.3 * amp)
    if len(bp) >= 4:
        ib = np.diff(bp)
        return float(60 * fs / np.median(ib)), float(np.clip(1 - (ib.std() / ib.mean() - 0.12) / 0.2, 0, 1))
    f, pxx = welch(z, fs=fs, nperseg=len(z), nfft=8 * len(z))
    m = (f >= 0.1) & (f <= 0.8)
    return float(f[m][np.argmax(pxx[m])] * 60), 0.0


def ppg_beat_intervals(ppg_f, fs=FS_PPG):
    """Beat-to-beat intervals (ms) from pulse peaks, refined between samples by parabolic
    interpolation so pulse-rate variability stays usable at 100 Hz."""
    pk = ppg_peaks(ppg_f, fs)
    pk = pk[(pk > 0) & (pk < len(ppg_f) - 1)]
    if len(pk) < 6:
        return np.zeros(0)
    a, b, c = ppg_f[pk - 1], ppg_f[pk], ppg_f[pk + 1]
    den = a - 2 * b + c
    off = np.where(np.abs(den) > 1e-12, 0.5 * (a - c) / den, 0.0)
    t = (pk + np.clip(off, -0.5, 0.5)) / fs * 1000
    ib = np.diff(t)
    return ib[(ib > 300) & (ib < 2000)]


def _hrv(rr_ms):
    return {"hr": float(60000 / rr_ms.mean()), "rmssd": float(np.sqrt(np.mean(np.diff(rr_ms) ** 2))),
            "sdnn": float(rr_ms.std())}


def extract_features(win, cancel_motion=True):
    """Raw window -> (features, per-sensor quality). Every input is optional:
      pulse board (ppg_ir/ppg_red)  heart rate, pulse-rate variability, SpO2, perfusion
      temperatures (t_core/t_periph)
      camera chest trace ('chest', 'chest_fs', 'cam_activity')  breathing and movement
      ECG ('ecg') and accelerometer ('acc') are used when present (heart rate / breathing).
    Quality keys: ppg, ecg, temp, camera, imu, ppg_resp (map to model groups with config.group_quality)."""
    out, sqi = {}, {}
    have_ecg = _has(win, "ecg")
    have_imu = _has(win, "acc", ["acc_x", "acc_y", "acc_z"])
    have_cam = win.get("chest") is not None and not win.get("camera_missing")
    have_face = win.get("face_rgb") is not None and not win.get("camera_missing")
    have_ppg = _has(win, "ppg_ir", ["ppg_ir"]) and _has(win, "ppg_red", ["ppg_red"])

    # ---- movement and breathing from the accelerometer, if attached
    mag = None
    if have_imu:
        acc = win["acc"]
        mag = np.linalg.norm(acc, axis=1)
        hp = mag - np.convolve(mag, np.ones(FS_IMU) / FS_IMU, "same")
        imu_act = float(hp[FS_IMU:-FS_IMU].std())
        rr_imu, reg = breath_from_trace(acc[:, 2], FS_IMU)
        sqi["imu"] = float(np.clip(1 - imu_act / 0.3, 0, 1) * reg)
    # ---- movement and breathing from the camera, if attached
    if have_cam:
        cam_act = float(win.get("cam_activity", 0.0))
        rr_cam, reg = breath_from_trace(np.asarray(win["chest"], float), float(win.get("chest_fs", FS_CAM)))
        sqi["camera"] = float(np.clip(1 - cam_act / 0.3, 0, 1) * reg * win.get("camera_view", 1.0))
    if have_imu:
        out["activity"] = imu_act
    elif have_cam:
        out["activity"] = cam_act
    activity = out.get("activity", 0.0)

    # ---- ECG heart rate/variability, if attached
    ecg_hrv = None
    if have_ecg:
        q, peaks = ecg_quality(win["ecg"])
        sqi["ecg"] = q
        rr_ms = np.diff(peaks) / FS_ECG * 1000
        rr_ms = rr_ms[(rr_ms > 300) & (rr_ms < 2000)]
        if len(rr_ms) >= 5 and q >= 0.5:
            ecg_hrv = _hrv(rr_ms)

    # ---- pulse board
    raw_f = None
    if have_ppg:
        ir, red = win["ppg_ir"], win["ppg_red"]
        # adaptive motion cancellation needs an accelerometer reference
        if cancel_motion and have_imu and activity > 0.05:
            ref = np.interp(np.arange(len(ir)) / FS_PPG, np.arange(len(mag)) / FS_IMU, mag)
            ir_ac, red_ac = nlms_cancel(ir, ref), nlms_cancel(red, ref)
        else:
            ir_ac, red_ac = ir - ir.mean(), red - red.mean()
        q_ppg, ir_f = ppg_quality(ir_ac)
        red_f = _band(red_ac, FS_PPG, 0.5, 5)
        sqi["ppg"] = float(q_ppg * np.clip(1 - activity / 0.3, 0, 1))   # movement lowers optical trust
        ac = lambda s: np.percentile(s, 95) - np.percentile(s, 5)
        r_ir, r_red = ac(ir_f) / ir.mean(), ac(red_f) / red.mean()
        out["perf_index"] = float(r_ir * 100)
        out["spo2"] = float(np.clip(110 - 25 * (r_red / r_ir), 70, 100))
        # respiratory pulse-amplitude variation (un-cancelled pulse; spread-based, robust to one bad beat)
        raw_f = _band(ir - ir.mean(), FS_PPG, 0.5, 5)
        amps = raw_f[ppg_peaks(raw_f)]
        out["pulse_amp_var"] = float(amps.std() / amps.mean() * 100 * np.sqrt(2)) if len(amps) > 3 else np.nan

    # ---- camera heart rate (rPPG): backup source and cross-check
    cam_hr = None
    if have_face:
        from .rppg import camera_heart_rate
        cam_hr, q_cam_hr = camera_heart_rate(win)
        sqi["camera_hr"] = q_cam_hr
        if cam_hr is not None:
            out["hr_camera"] = cam_hr

    # ---- heart rate and variability: ECG if clean, else pulse board, else camera (no variability)
    ppg_ok = raw_f is not None and sqi.get("ppg", 0) >= 0.5
    if ecg_hrv is not None:
        out.update(ecg_hrv)
        out["hr_source"] = "ecg"
    elif ppg_ok:
        ib = ppg_beat_intervals(raw_f)
        if len(ib) >= 5:
            out.update(_hrv(ib))
            out["hr_source"] = "pulse"
    if "hr" not in out and cam_hr is not None and sqi.get("camera_hr", 0) >= 0.5:
        out["hr"], out["hr_source"] = cam_hr, "camera"
    if out.get("hr_source") in ("ecg", "pulse") and cam_hr is not None and sqi.get("camera_hr", 0) >= 0.5:
        out["hr_agreement"] = float(abs(out["hr"] - cam_hr))      # contact vs camera, bpm
    # pulse-board measures are only reported when its signal passed the quality check
    if raw_f is not None and not ppg_ok:
        for k in ("spo2", "perf_index", "pulse_amp_var"):
            out.pop(k, None)

    # ---- breathing: camera, then accelerometer, then pulse-derived
    if have_cam and sqi.get("camera", 0) >= 0.5:
        out["resp_rate"], out["resp_source"] = rr_cam, "camera"
    elif have_imu and sqi.get("imu", 0) >= 0.5:
        out["resp_rate"], out["resp_source"] = rr_imu, "imu"
    elif raw_f is not None and sqi.get("ppg", 0) >= 0.5:
        rr_ppg, conf = ppg_resp_rate(raw_f)
        if rr_ppg is not None and conf >= 0.5:
            out["resp_rate"], out["resp_source"] = rr_ppg, "pulse"
            sqi["ppg_resp"] = 0.6 * conf + 0.2
    if "resp_rate" not in out:                                  # keep the best guess, flagged by low quality
        if have_cam:
            out["resp_rate"] = rr_cam
        elif have_imu:
            out["resp_rate"] = rr_imu

    # ---- temperatures
    if _has(win, "t_core"):
        out["t_core"] = float(np.median(win["t_core"]))
    if _has(win, "t_periph"):
        out["t_periph"] = float(np.median(win["t_periph"]))
    if not 20 < out.get("t_periph", 0) < 40:                    # finger board is optional: absent or implausible
        out.pop("t_periph", None)
    sqi["temp"] = 1.0 if 30 < out.get("t_core", 0) < 43 else 0.0
    if sqi["temp"] and "t_periph" in out:
        out["t_gradient"] = out["t_core"] - out["t_periph"]
    return out, sqi
