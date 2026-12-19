"""Camera breathing/movement on synthetic video (no camera or OpenCV needed)."""
import numpy as np
import pytest

from prodrome.camera import ChestTracker, profile_shift
from prodrome.signals import breath_from_trace, extract_features
from prodrome.simulate import simulate_window


def _video(rr=15.0, seconds=30, fps=15, breath_px=2.0, move=0.0, noise=2.0, seed=0, h=180, w=320):
    """Textured 'chest' that rises and falls with breathing; `move` adds whole-body shifts."""
    rng = np.random.default_rng(seed)
    rows = np.arange(h * 3)
    texture = 120 + 40 * np.sin(rows / 7.0) + 25 * np.sin(rows / 2.3) + rng.normal(0, 8, rows.size)
    frames, t = [], np.arange(int(seconds * fps)) / fps
    shake = np.cumsum(rng.normal(0, move, t.size)) if move else np.zeros(t.size)
    for k, tk in enumerate(t):
        y = h + breath_px * np.sin(2 * np.pi * rr / 60 * tk) + shake[k]
        prof = np.interp(np.arange(h) + y, rows, texture)
        img = np.repeat(prof[:, None], w, 1) + rng.normal(0, noise, (h, w))
        frames.append(np.clip(img, 0, 255).astype(np.uint8))
    return frames, t


def test_profile_shift_subpixel():
    x = np.sin(np.arange(200) / 6.0) * np.hanning(200)
    shifted = np.interp(np.arange(200) - 1.4, np.arange(200), x)
    assert abs(profile_shift(x, shifted) - 1.4) < 0.15


@pytest.mark.parametrize("rr", [10, 16, 24])
def test_breathing_rate_from_video(rr):
    tr = ChestTracker()
    frames, t = _video(rr=rr)
    for f, tk in zip(frames, t):
        tr.add(f, tk)
    w = tr.window()
    est, reg = breath_from_trace(w["chest"], w["chest_fs"])
    assert abs(est - rr) < 1.0 and reg > 0.5
    assert w["cam_activity"] < 0.05 and w["camera_view"] > 0.95


def test_movement_is_detected_and_breathing_rejected():
    tr = ChestTracker()
    frames, t = _video(rr=15, move=3.0)
    for f, tk in zip(frames, t):
        tr.add(f, tk)
    w = tr.window()
    still = ChestTracker()
    for f, tk in zip(*_video(rr=15)):
        still.add(f, tk)
    assert w["cam_activity"] > 3 * still.window()["cam_activity"]
    win = dict(simulate_window(seed=1), missing=["ecg", "acc_x", "acc_y", "acc_z"])
    win.update(w)
    _, q = extract_features(win)
    assert q["camera"] < 0.5                       # moving: camera breathing not trusted


def test_too_few_frames_means_missing():
    tr = ChestTracker()
    frames, t = _video(seconds=2, fps=2)
    for f, tk in zip(frames, t):
        tr.add(f, tk)
    assert tr.window()["camera_missing"]
