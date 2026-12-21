import numpy as np
import pandas as pd

from prodrome.signals import _band, ppg_resp_rate_fused
from prodrome.validate_bidmc import windows, summarise, report


def _ppg(fs=125, secs=60, hr=80, br=18, seed=0):
    t = np.arange(0, secs, 1 / fs)
    rng = np.random.default_rng(seed)
    breath = np.sin(2 * np.pi * br / 60 * t)
    phase = 2 * np.pi * np.cumsum(hr / 60 * (1 + 0.05 * breath)) / fs     # timing changes with breathing (FM)
    return (1 + 0.2 * breath) * (np.sin(phase) + 0.3 * np.sin(2 * phase)) + 0.2 * breath + 0.02 * rng.standard_normal(len(t))


def test_fused_breathing_rate_on_synthetic_ppg():
    for br in (14, 20, 28):
        f = _band(_ppg(br=br), 125, 0.5, 5)
        est, conf = ppg_resp_rate_fused(f, 125)
        assert abs(est - br) <= 1.5 and conf > 0.3


def test_bidmc_pipeline_on_fake_files(tmp_path):
    fs = 125
    for rec, (hr, br) in {"01": (70, 16), "02": (95, 24)}.items():
        ppg = _ppg(fs, 120, hr, br)
        resp = np.sin(2 * np.pi * br / 60 * np.arange(len(ppg)) / fs)
        pd.DataFrame({"Time [s]": np.arange(len(ppg)) / fs, " RESP": resp, " PLETH": ppg}).to_csv(
            tmp_path / f"bidmc_{rec}_Signals.csv", index=False)
        pd.DataFrame({"Time [s]": np.arange(120), " HR": hr, " PULSE": hr, " RESP": br, " SpO2": 97}).to_csv(
            tmp_path / f"bidmc_{rec}_Numerics.csv", index=False)
    df = windows(tmp_path)
    assert len(df) == 4
    S = summarise(df)
    assert S["pulse_all"]["mae"] < 2 and S["resp_chest_all"]["mae"] < 2 and S["resp_fused_all"]["mae"] < 2
    assert "BIDMC" in report(S, df)
