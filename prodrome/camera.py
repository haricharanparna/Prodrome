"""Camera breathing, movement and heart rate (Raspberry Pi HQ camera on the Jetson's CSI port, or a USB webcam).
Heart rate from the face is in rppg.py; this file captures frames and tracks the chest.

How it works
  * The chest region of each frame is reduced to a vertical brightness profile (mean of each row).
  * Breathing lifts the chest a few pixels; the shift between profiles is found by FFT
    cross-correlation with sub-pixel refinement -> a chest-displacement trace.
  * Movement = how much the whole frame changes between frames.
The trace goes to the same breath counter as the accelerometer (signals.breath_from_trace).
Nothing is recorded or stored except these two numbers per frame: no images are kept.

Core maths is NumPy only (Python 3.6 compatible). OpenCV is needed only to grab frames.

Set-up: camera above or at the foot of the bed, chest in the lower-middle of the picture, steady
lighting. Use `python3 -m prodrome.camera --preview` once to save a snapshot with the chest box drawn.

HQ camera (IMX477) on JetPack 4 needs Arducam's IMX477 driver for Jetson Nano; a USB webcam works
without extra drivers (use --usb 0).
"""
import argparse
import sys
import threading
import time

import numpy as np

from .config import FS_CAM, FS_FACE, WINDOW_S

DEFAULT_ROI = (0.45, 0.90, 0.30, 0.70)       # chest box as fractions: top, bottom, left, right
ACTIVITY_SCALE = 0.6                         # maps mean frame change to the accelerometer-like 'g' scale; calibrate


def _profile(gray, roi):
    h, w = gray.shape
    y0, y1, x0, x1 = int(roi[0] * h), int(roi[1] * h), int(roi[2] * w), int(roi[3] * w)
    p = gray[y0:y1, x0:x1].astype(float).mean(axis=1)
    p -= p.mean()
    win = np.hanning(len(p))
    return p * win


def profile_shift(ref, cur):
    """Vertical shift (pixels, sub-pixel) of `cur` relative to `ref` via FFT cross-correlation."""
    n = len(ref)
    F = np.fft.rfft(cur, 2 * n) * np.conj(np.fft.rfft(ref, 2 * n))
    c = np.fft.irfft(F, 2 * n)
    c = np.concatenate([c[-(n - 1):], c[:n]])                    # lags -(n-1)..(n-1)
    k = int(np.argmax(c))
    if 0 < k < len(c) - 1:
        a, b, d = c[k - 1], c[k], c[k + 1]
        den = a - 2 * b + d
        off = 0.5 * (a - d) / den if abs(den) > 1e-12 else 0.0
    else:
        off = 0.0
    return (k - (n - 1)) + float(np.clip(off, -0.5, 0.5))


class ChestTracker:
    """Feed grayscale frames one by one; keeps only the per-frame displacement and movement."""

    def __init__(self, roi=DEFAULT_ROI):
        self.roi = roi
        self.reset()

    def reset(self):
        self.ref, self.prev = None, None
        self.t, self.disp, self.act = [], [], []

    def add(self, gray, t):
        gray = np.asarray(gray)
        if gray.ndim == 3:
            gray = gray.mean(axis=2)
        p = _profile(gray, self.roi)
        if self.ref is None:
            self.ref = p
        self.disp.append(profile_shift(self.ref, p))
        small = gray[::4, ::4].astype(float)
        self.act.append(0.0 if self.prev is None else float(np.mean(np.abs(small - self.prev))) / 255.0)
        self.prev = small
        self.t.append(t)

    def window(self, seconds=WINDOW_S, fs=FS_CAM, min_fps=5.0):
        """-> window parts for signals.extract_features: chest trace resampled to `fs`, movement, view quality."""
        n = len(self.t)
        if n < 2 or (self.t[-1] - self.t[0]) <= 0 or n / max(self.t[-1] - self.t[0], 1e-6) < min_fps:
            return {"chest": None, "camera_missing": True}
        t = np.asarray(self.t) - self.t[0]
        grid = np.arange(int(seconds * fs)) / fs
        grid = grid[grid <= t[-1]]
        chest = np.interp(grid, t, np.asarray(self.disp))
        act = np.asarray(self.act[1:])
        cam_activity = float(np.std(act) + np.mean(act)) * ACTIVITY_SCALE
        coverage = float(np.clip(t[-1] / seconds, 0, 1))
        return {"chest": chest, "chest_fs": fs, "cam_activity": cam_activity, "camera_view": coverage,
                "camera_missing": False}


# ----------------------------------------------------------------------------- live capture
def gst_csi(sensor_id=0, w=1280, h=720, fps=30, out_w=480, out_h=270):
    """GStreamer pipeline for a CSI camera on Jetson (needs the camera's driver installed).
    Colour frames (BGR), downscaled on the GPU; exposure and white balance should stay steady for rPPG."""
    return ("nvarguscamerasrc sensor-id=%d wbmode=0 aelock=true awblock=true ! "
            "video/x-raw(memory:NVMM),width=%d,height=%d,framerate=%d/1 ! "
            "nvvidconv ! video/x-raw,width=%d,height=%d,format=BGRx ! videoconvert ! video/x-raw,format=BGR ! "
            "appsink drop=1 max-buffers=1" % (sensor_id, w, h, fps, out_w, out_h))


class CameraSource:
    """Background thread that grabs colour frames during each recording window and feeds them to
    the ChestTracker (breathing, movement) and FacePulse (heart rate). Keeps no images."""

    def __init__(self, usb=None, sensor_id=0, roi=DEFAULT_ROI, fps=FS_FACE, heart_rate=True):
        import cv2
        self.cv2 = cv2
        self.cap = cv2.VideoCapture(usb) if usb is not None else cv2.VideoCapture(gst_csi(sensor_id), cv2.CAP_GSTREAMER)
        if usb is not None:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
            self.cap.set(cv2.CAP_PROP_FPS, fps)
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)      # manual exposure where the webcam allows it
        self.tracker = ChestTracker(roi)
        from .rppg import FacePulse
        self.face = FacePulse() if heart_rate else None
        self.period = 1.0 / fps
        self.running = False
        self.thread = None

    def ok(self):
        if not self.cap.isOpened():
            return False
        good, _ = self.cap.read()
        return bool(good)

    def _loop(self):
        nxt = time.monotonic()
        while self.running:
            good, frame = self.cap.read()
            now = time.monotonic()
            if good and now >= nxt:
                self.tracker.add(frame, now)
                if self.face is not None:
                    self.face.add(frame[..., ::-1], now)      # BGR -> RGB
                nxt = now + self.period

    def start(self):
        self.tracker.reset()
        if self.face is not None:
            self.face.reset()
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def stop(self, seconds=WINDOW_S):
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
        w = self.tracker.window(seconds)
        if self.face is not None:
            w.update(self.face.window())
        return w

    def snapshot(self, path, roi=DEFAULT_ROI):
        good, frame = self.cap.read()
        if not good:
            return False
        h, w = frame.shape[:2]
        p1 = (int(roi[2] * w), int(roi[0] * h))
        p2 = (int(roi[3] * w), int(roi[1] * h))
        self.cv2.rectangle(frame, p1, p2, 255, 2)
        return bool(self.cv2.imwrite(path, frame))


def main(argv=None):
    from .signals import breath_from_trace
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--usb", type=int, help="USB webcam index instead of the CSI camera")
    ap.add_argument("--preview", action="store_true", help="save camera_check.jpg with the chest box drawn, then exit")
    ap.add_argument("--seconds", type=float, default=30)
    a = ap.parse_args(argv)
    cam = CameraSource(usb=a.usb)
    if not cam.ok():
        sys.exit("Camera did not open. CSI: is the IMX477 driver installed? USB: try --usb 0.")
    if a.preview:
        import os
        from .config import recordings_dir
        os.makedirs(recordings_dir(), exist_ok=True)              # it shows a person: keep it out of the project
        shot = os.path.join(recordings_dir(), "camera_check.jpg")
        print("saved " + shot if cam.snapshot(shot) else "could not grab a frame")
        return
    print("measuring for %.0f s; breathe normally and keep still..." % a.seconds)
    cam.start()
    time.sleep(a.seconds)
    w = cam.stop(a.seconds)
    if w["camera_missing"]:
        sys.exit("too few frames captured")
    from .rppg import camera_heart_rate
    rr, reg = breath_from_trace(w["chest"], w["chest_fs"])
    hr, q = camera_heart_rate(w)
    print("breathing %.1f /min (regularity %.2f), movement %.3f, %d frames" % (rr, reg, w["cam_activity"], len(cam.tracker.t)))
    print("heart rate %s (quality %.2f, face visible %.0f%% of frames)" % (
        "%.0f bpm" % hr if hr else "--", q, 100 * w.get("face_seen", 0)))


if __name__ == "__main__":
    main()
