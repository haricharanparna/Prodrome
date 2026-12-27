"""The Raspberry Pi camera, with a pretend picamera2: exposure is fixed, and frames reach the tracker."""
import sys
import types

import numpy as np

from prodrome import camera
from prodrome.research import lab


class Fake:
    def __init__(self):
        self.controls, self.started = {}, False

    def create_video_configuration(self, **k):
        self.config = k
        return k

    def configure(self, c):
        assert c["main"] == {"size": (480, 270), "format": "RGB888"}

    def start(self):
        self.started = True

    def capture_metadata(self):
        return {"ExposureTime": 9000, "AnalogueGain": 2.0, "ColourGains": (1.5, 1.6)}

    def set_controls(self, c):
        self.controls.update(c)

    def capture_array(self, name):
        assert self.started and name == "main"
        return np.zeros((270, 480, 3), np.uint8)


def test_pi_camera_settles_then_stays_fixed(monkeypatch):
    monkeypatch.setitem(sys.modules, "picamera2", types.SimpleNamespace(Picamera2=Fake))
    c = camera.PiCamera(settle_s=0)
    assert c.isOpened() and c.read()[0] and c.read()[1].shape == (270, 480, 3)
    assert c.cam.controls == {"AeEnable": False, "AwbEnable": False, "ExposureTime": 9000, "AnalogueGain": 2.0, "ColourGains": (1.5, 1.6)}


def test_a_pi_knows_it_is_a_pi(tmp_path):
    (tmp_path / "model").write_text("Raspberry Pi 3 Model B Rev 1.2\0")
    assert lab.is_pi(tmp_path / "model") and not lab.is_pi(tmp_path / "none")
