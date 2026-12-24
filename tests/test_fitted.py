"""A bed without some sensors (e.g. no pulse board, so no oxygen) must say "not fitted", never "check the sensor",
while a sensor that was connected and then failed must still be reported."""
import json

import pytest

from prodrome import bedside as B
from prodrome.jetson_sensors import run_simulated
from prodrome.signals import extract_features
from test_ui_logic import js, needs_node

KIT = ["camera", "imu", "t_core"]                       # camera, motion and one temperature board: no pulse board


def rec(sensors=KIT, t=2.0, status="ok", **gone):
    f = {"hr": 70.0, "resp_rate": 14.0, "t_core": 36.8, "spo2": None}
    f.update(gone)
    normal, sd = {"hr": 70, "resp_rate": 14, "t_core": 36.8, "spo2": 97}, {"hr": 3, "resp_rate": 1, "t_core": .2, "spo2": 1}
    r = {"features": f, "sqi": {"pulse": 1, "temp": 1, "breath": 1}, "t_hours": t, "status": status, "risk": .1, "normal": normal, "sd": sd}
    if sensors:
        r["sensors"] = sensors
    return r


def test_what_each_kit_cannot_measure():
    assert B.not_fitted(rec()) == ["spo2"]
    assert B.not_fitted(rec(KIT + ["ppg"])) == []
    assert B.not_fitted(rec(["t_core"])) == ["hr", "spo2", "resp_rate"]
    assert B.normal_ranges(rec())["spo2"] is None and B.normal_ranges(rec())["hr"]      # no made-up normal for it
    assert B.not_fitted(rec(None)) == []                 # older recordings don't say, so nothing is assumed


def test_missing_oxygen_is_only_a_problem_with_a_pulse_board():
    assert B.what_changed([rec()], 0)[1] == "Readings within normal"
    assert "oxygen" in B.what_changed([rec(KIT + ["ppg"])], 0)[1]
    assert "oxygen" in B.what_changed([rec(None)], 0)[1]
    assert "breathing" in B.what_changed([rec(resp_rate=None)], 0)[1]        # fitted, then failed: still reported


def test_review_never_asks_about_a_sensor_the_bed_does_not_have():
    recs = [rec(t=k / 12.0, hr=None, status="REVIEW - x (poor signal quality)") for k in range(13)]
    c = B.check_one_thing(recs, 12)
    assert c["sensor"] == "breath" and "camera" in c["ask"]                  # the camera gives heart rate here
    no_cam = [rec(["imu", "ppg", "t_core"], t=k / 12.0, resp_rate=None, spo2=97.0, status="REVIEW - x (poor signal quality)") for k in range(13)]
    assert "motion sensor" in B.check_one_thing(no_cam, 12)["ask"]
    assert set(B.last_good([rec(["camera"], t_core=None)])) == {"pulse", "breath"}


@needs_node
def test_page_says_not_fitted_and_still_flags_failures():
    f = '{hr:70,resp_rate:14,t_core:36.8,spo2:null,none:["spo2"]}'
    assert js("[silent('ok',%s),face('ok',%s),missing(%s,'spo2'),missing(%s,'hr')]" % (f, f, f, f)) == [None, "ok", "not fitted", "no reading"]
    assert js("silent('ok',{...%s,hr:null})[0]" % f) == "Check the camera"
    assert js("silent('ok',{...%s,t_core:null})[0]" % f) == "Check the temperature sensors"
    assert js("face('ok',{hr:70,resp_rate:14,t_core:36.8,spo2:null})") == "GONE"


@pytest.mark.parametrize("board", [False, True])
def test_simulated_kit_gives_what_the_real_one_would(board):
    got = []
    run_simulated([lambda w: got.append(extract_features(w)[0])], hours=.5, pulse_board=board, sleep=lambda s: None)
    assert len(got) == 6 and all(("spo2" in f) is board and "t_periph" not in f for f in got)
    assert all(f["t_core"] > 30 and f["resp_rate"] > 5 for f in got)
    assert any(f.get("hr") for f in got)


def test_live_bed_carries_its_sensors(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    from prodrome import server
    from prodrome.outputs import build_outputs
    monkeypatch.setattr(server, "LIVE", tmp_path / "gateway.jsonl")
    run_simulated(build_outputs(["model"], str(tmp_path), simulated=True, sensors=KIT), hours=1.5, sleep=lambda s: None)
    j = server.live()
    assert j["info"]["sensors"] == KIT and j["info"]["simulated"] is True
    assert j["records"][-1]["f"]["none"] == ["spo2"] and server.status()["sensors"] == KIT
    assert not any("oxygen" in r["changed"].lower() for r in j["records"])
    from prodrome.gateway import load_policy
    assert j["policy"] == load_policy("results", KIT).to_dict()      # the page shows the settings really in use
    json.dumps(j)


def test_blank_first_readings_do_not_stop_the_simulator():
    import numpy as np
    from prodrome.simulate import fill_gaps
    X = np.array([[np.nan, 1.0], [2.0, np.nan], [np.nan, 3.0]])
    assert fill_gaps(X).tolist() == [[2.0, 1.0], [2.0, 1.0], [2.0, 3.0]]
    got = []
    run_simulated([got.append], hours=.2, seed=106, septic=True, sleep=lambda s: None)      # used to crash on a blank first hour
    assert len(got) == 2


def test_only_the_small_kit_gets_its_own_alert_settings(tmp_path):
    pytest.importorskip("torch")
    import shutil
    from prodrome.gateway import KIT_POLICY, load_policy
    normal, kit = load_policy("results"), load_policy("results", KIT)
    assert kit.threshold < normal.threshold and load_policy("results", ["camera", "t_core"]) == kit
    for s in (None, KIT + ["ppg"], KIT + ["ecg"], KIT + ["t_periph"], ["camera", "imu"], ["t_core", "imu"]):
        assert load_policy("results", s) == normal
    for f in ("results.json", KIT_POLICY):
        shutil.copy("results/" + f, str(tmp_path))
    (tmp_path / "prodrome_ensemble.pt").write_bytes(b"a retrained model")
    assert load_policy(str(tmp_path), KIT) == normal         # tuned for another model: not used
    r = json.load(open("results/" + KIT_POLICY))
    assert r["tuned_on_seed"] not in [t["seed"] for t in r["test"]]
    assert all(t["kit_settings"]["false_alarms_per_patient_day"] <= .3 for t in r["test"])
