"""Camera heart rate (remote photoplethysmography, rPPG).

Each heartbeat changes the skin's colour very slightly as blood volume pulses. Averaging the
skin pixels of the face gives one RGB value per frame; the POS method (Wang, den Brinker,
Stuijk & de Haan, "Algorithmic principles of remote PPG", IEEE TBME 2017) projects those
colour changes onto a plane that cancels most lighting and motion effects, leaving the pulse.

Use in Prodrome
  * backup heart rate when the pulse board is off, unplugged or giving a poor signal
  * cross-check: pulse board and camera should agree when both are good
  It gives heart rate only. Beat-to-beat variability at 15 frames/s is too coarse.

Known limits (report them): accuracy falls with movement, poor or changing light, and darker skin
(less light returns from under the skin). The fairness audit should cover camera heart rate.

Privacy: only the average skin colour per frame is kept. No images are stored.

The maths is NumPy/SciPy only (Python 3.6 compatible). Face detection uses OpenCV if present;
without it a fixed face box (set FIXED_FACE) is used.
"""
import numpy as np
from scipy.signal import butter, sosfiltfilt, welch

from .config import FS_FACE, WINDOW_S

HR_BAND = (0.7, 3.0)                     # 42-180 beats/min
FIXED_FACE = (0.05, 0.40, 0.35, 0.65)    # fallback face box as fractions: top, bottom, left, right


# ----------------------------------------------------------------------------- POS
def pos(rgb, fs, win_s=1.6):
    """POS pulse signal from an (n, 3) array of mean R, G, B per frame."""
    rgb = np.asarray(rgb, float)
    n = len(rgb)
    l = max(2, int(round(win_s * fs)))
    h = np.zeros(n)
    P = np.array([[0.0, 1.0, -1.0], [-2.0, 1.0, 1.0]])
    for t in range(n - l + 1):
        C = rgb[t:t + l]
        mu = C.mean(0)
        if np.any(mu <= 0):
            continue
        S = (C / mu) @ P.T                              # (l, 2)
        s1, s2 = S[:, 0], S[:, 1]
        sd2 = s2.std()
        p = s1 + (s1.std() / sd2 if sd2 > 1e-12 else 0.0) * s2
        h[t:t + l] += p - p.mean()                     # overlap-add
    return h


def heart_rate(pulse, fs):
    """Spectral peak in 42-180 bpm with sub-bin refinement.
    Returns (bpm, quality 0..1) where quality reflects how much the peak stands out."""
    if len(pulse) < fs * 8 or not np.any(pulse):
        return None, 0.0
    sos = butter(3, HR_BAND, btype="band", fs=fs, output="sos")
    x = sosfiltfilt(sos, pulse - np.mean(pulse))
    f, pxx = welch(x, fs=fs, nperseg=min(len(x), int(fs * 12)), nfft=4096)
    m = (f >= HR_BAND[0]) & (f <= HR_BAND[1])
    fb, pb = f[m], pxx[m]
    if pb.sum() <= 0:
        return None, 0.0
    k = int(np.argmax(pb))
    fk = fb[k]
    if 0 < k < len(pb) - 1:                             # parabolic refinement of the peak
        a, b, c = np.log(pb[k - 1] + 1e-30), np.log(pb[k] + 1e-30), np.log(pb[k + 1] + 1e-30)
        den = a - 2 * b + c
        if abs(den) > 1e-12:
            fk += 0.5 * (a - c) / den * (fb[1] - fb[0])
    # SNR in the style of de Haan & Jeanne: power near the peak and its harmonic vs the rest
    near = (np.abs(fb - fk) <= 0.15) | (np.abs(fb - 2 * fk) <= 0.2)
    snr_db = 10 * np.log10(pb[near].sum() / max(pb[~near].sum(), 1e-30))
    quality = float(np.clip((snr_db + 4) / 8, 0, 1))  # ~ -4 dB -> 0, +4 dB -> 1
    return float(fk * 60), quality


# ----------------------------------------------------------------------------- face skin colour
def skin_mask(rgb):
    """Rough skin mask in YCrCb (works across skin tones better than RGB thresholds)."""
    r, g, b = rgb[..., 0].astype(float), rgb[..., 1].astype(float), rgb[..., 2].astype(float)
    y = 0.299 * r + 0.587 * g + 0.114 * b
    cr = (r - y) * 0.713 + 128
    cb = (b - y) * 0.564 + 128
    return (cr > 133) & (cr < 180) & (cb > 77) & (cb < 135) & (y > 30)


def face_regions(box):
    """Forehead and cheeks inside a face box (x, y, w, h): where the pulse signal is strongest."""
    x, y, w, h = box
    return [(int(x + 0.30 * w), int(y + 0.08 * h), int(0.40 * w), int(0.17 * h)),      # forehead
            (int(x + 0.15 * w), int(y + 0.50 * h), int(0.25 * w), int(0.22 * h)),      # left cheek
            (int(x + 0.60 * w), int(y + 0.50 * h), int(0.25 * w), int(0.22 * h))]      # right cheek


class FaceDetector:
    """OpenCV Haar cascade when available, re-run about once a second; otherwise a fixed box."""

    def __init__(self, every=15):
        self.every = every
        self.n = 0
        self.box = None
        self.cascade = None
        try:
            import cv2
            path = getattr(getattr(cv2, "data", None), "haarcascades", "") + "haarcascade_frontalface_default.xml"
            for p in (path, "/usr/share/opencv4/haarcascades/haarcascade_frontalface_default.xml",
                      "/usr/share/opencv/haarcascades/haarcascade_frontalface_default.xml"):
                c = cv2.CascadeClassifier(p)
                if not c.empty():
                    self.cascade, self.cv2 = c, cv2
                    break
        except ImportError:
            pass

    def __call__(self, frame_rgb):
        h, w = frame_rgb.shape[:2]
        if self.cascade is None:
            t, b, l, r = FIXED_FACE
            return (int(l * w), int(t * h), int((r - l) * w), int((b - t) * h))
        if self.box is None or self.n % self.every == 0:
            gray = self.cv2.cvtColor(frame_rgb, self.cv2.COLOR_RGB2GRAY)
            faces = self.cascade.detectMultiScale(gray, 1.2, 5, minSize=(40, 40))
            if len(faces):
                new = max(faces, key=lambda f: f[2] * f[3])
                # smooth the box so it doesn't jitter frame to frame
                self.box = new if self.box is None else tuple(int(0.7 * a + 0.3 * b) for a, b in zip(self.box, new))
            elif self.n % (self.every * 3) == 0:
                self.box = None                          # lost the face for ~3 s
        self.n += 1
        return self.box


class FacePulse:
    """Feed RGB frames; keeps only the mean skin colour per frame. window() -> heart rate."""

    def __init__(self, detector=None):
        self.detect = detector if detector is not None else FaceDetector()
        self.reset()

    def reset(self):
        self.t, self.rgb, self.seen = [], [], []

    def add(self, frame_rgb, t):
        frame_rgb = np.asarray(frame_rgb)
        box = self.detect(frame_rgb)
        self.t.append(t)
        if box is None:
            self.rgb.append([np.nan] * 3)
            self.seen.append(False)
            return
        px = []
        for (x, y, w, h) in face_regions(box):
            patch = frame_rgb[max(0, y):y + h, max(0, x):x + w].reshape(-1, 3)
            if len(patch):
                m = skin_mask(patch)
                px.append(patch[m] if m.sum() > 0.3 * len(patch) else patch)
        if not px:
            self.rgb.append([np.nan] * 3)
            self.seen.append(False)
            return
        self.rgb.append(np.concatenate(px).astype(float).mean(0))
        self.seen.append(True)

    def window(self, fs=FS_FACE):
        """-> {'face_rgb': (n,3) resampled trace, 'face_fs', 'face_seen'} for signals.extract_features."""
        if len(self.t) < 2:
            return {"face_rgb": None, "face_seen": 0.0}
        t = np.asarray(self.t) - self.t[0]
        rgb = np.asarray(self.rgb, float)
        ok = ~np.isnan(rgb).any(1)
        seen = float(ok.mean())
        if ok.sum() < fs * 8:
            return {"face_rgb": None, "face_seen": seen}
        grid = np.arange(0, t[-1], 1.0 / fs)
        tr = np.stack([np.interp(grid, t[ok], rgb[ok, k]) for k in range(3)], -1)
        return {"face_rgb": tr, "face_fs": fs, "face_seen": seen}


def camera_heart_rate(win):
    """From a window dict with 'face_rgb' -> (bpm, quality) or (None, 0). Quality is scaled down
    when the face was out of view for part of the window or the person was moving."""
    rgb = win.get("face_rgb")
    if rgb is None:
        return None, 0.0
    fs = float(win.get("face_fs", FS_FACE))
    bpm, q = heart_rate(pos(rgb, fs), fs)
    if bpm is None:
        return None, 0.0
    q *= float(np.clip(win.get("face_seen", 1.0), 0, 1))
    q *= float(np.clip(1 - win.get("cam_activity", 0.0) / 0.3, 0, 1))
    return bpm, q
