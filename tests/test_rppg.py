"""Camera heart rate (rPPG) on synthetic data: no camera or OpenCV needed."""
import numpy as np
import pytest

from prodrome.rppg import pos, heart_rate, FacePulse, camera_heart_rate, skin_mask
from prodrome.simulate import simulate_window, SKIN_RGB
from prodrome.signals import extract_features
from prodrome.config import group_quality, FS_FACE


@pytest.mark.parametrize("hr", [50, 72, 95, 120])
def test_pos_recovers_heart_rate_light_skin(hr):
    ests = [camera_heart_rate(simulate_window(hr=hr, skin_tone=2, seed=s)) for s in range(5)]
    bpm = np.median([b for b, _ in ests])
    assert abs(bpm - hr) < 3
    assert np.median([q for _, q in ests]) >= 0.5


def test_pos_cancels_common_lighting_change():
    """A brightness change hitting all colour channels equally should not look like a pulse."""
    t = np.arange(30 * FS_FACE) / FS_FACE
    base = SKIN_RGB[2]
    pulse = 0.003 * np.sin(2 * np.pi * 1.2 * t)                                  # 72 bpm
    light = 0.05 * np.sin(2 * np.pi * 0.9 * t)                                   # big flicker at 54 bpm
    rgb = base * (1 + pulse[:, None] * np.array([0.33, 0.77, 0.53]) + light[:, None])
    bpm, q = heart_rate(pos(rgb, FS_FACE), FS_FACE)
    assert abs(bpm - 72) < 2


def test_quality_tracks_skin_tone_and_gate_keeps_good_readings():
    """Darker skin -> weaker signal -> lower quality; readings that pass the gate are accurate."""
    q_by_tone = {}
    kept_err = []
    for tone in (1, 3, 5, 6):
        r = [camera_heart_rate(simulate_window(hr=75, skin_tone=tone, seed=s)) for s in range(8)]
        q_by_tone[tone] = np.median([q for _, q in r])
        kept_err += [abs(b - 75) for b, q in r if q >= 0.5]
    assert q_by_tone[1] > q_by_tone[5] > q_by_tone[6]
    assert np.mean(np.array(kept_err) < 5) >= 0.95


def test_movement_lowers_quality():
    still = camera_heart_rate(simulate_window(hr=75, motion=0.0, seed=1))[1]
    moving = camera_heart_rate(simulate_window(hr=75, motion=0.3, seed=1))[1]
    assert moving < still


def _face_video(hr=70, tone=3, seconds=30, fps=FS_FACE, seed=0, h=120, w=160):
    rng = np.random.default_rng(seed)
    win = simulate_window(hr=hr, skin_tone=tone, seed=seed)
    trace = win["face_rgb"]
    frames, t = [], np.arange(int(seconds * fps)) / fps
    bg = np.array([40.0, 60.0, 90.0])                                            # blue-grey wall
    for k in range(len(t)):
        img = np.ones((h, w, 3)) * bg
        img[10:60, 55:105] = trace[k]                                            # the face
        img += rng.normal(0, 3, img.shape)
        frames.append(np.clip(img, 0, 255).astype(np.uint8))
    return frames, t


def test_face_pulse_from_frames():
    fp = FacePulse(detector=lambda f: (55, 10, 50, 50))                          # fixed face box
    frames, t = _face_video(hr=68)
    for f, tk in zip(frames, t):
        fp.add(f, tk)
    w = fp.window()
    assert w["face_seen"] == 1.0
    bpm, q = camera_heart_rate(w)
    assert abs(bpm - 68) < 3 and q >= 0.5


def test_face_lost_means_no_reading():
    fp = FacePulse(detector=lambda f: None)
    frames, t = _face_video(seconds=10)
    for f, tk in zip(frames, t):
        fp.add(f, tk)
    assert fp.window()["face_rgb"] is None


def test_skin_mask_accepts_all_skin_tones_rejects_wall():
    skins = SKIN_RGB.reshape(6, 1, 3)
    assert skin_mask(skins).all()
    assert not skin_mask(np.array([[[40, 60, 90]]], float)).any()


def test_camera_is_backup_heart_rate_when_pulse_board_is_off():
    win = simulate_window(hr=82, skin_tone=2, seed=3)
    win["missing"] = ["ecg", "acc_x", "acc_y", "acc_z", "ppg_ir", "ppg_red"]
    f, q = extract_features(win)
    assert f["hr_source"] == "camera" and abs(f["hr"] - 82) < 3
    assert "spo2" not in f and "rmssd" not in f                                 # camera gives HR only
    assert group_quality(q)["pulse"] >= 0.5


def test_pulse_board_preferred_and_cross_checked_against_camera():
    win = simulate_window(hr=82, skin_tone=2, seed=3)
    win["missing"] = ["ecg", "acc_x", "acc_y", "acc_z"]
    f, _ = extract_features(win)
    assert f["hr_source"] == "pulse"
    assert f["hr_agreement"] < 3                                                  # both sources agree


def test_bad_pulse_board_readings_are_dropped_not_passed_on():
    win = simulate_window(hr=82, skin_tone=2, motion=0.4, seed=3)
    win["missing"] = ["ecg", "acc_x", "acc_y", "acc_z"]
    f, q = extract_features(win)
    assert q["ppg"] < 0.5
    assert "spo2" not in f and "perf_index" not in f
