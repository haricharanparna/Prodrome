"""The live bed: the encrypted link, the model that fits the sensors, typed readings, and what goes wrong at a bedside.
Models here are tiny stand-ins, not trained on anyone."""
import time

import numpy as np
import pytest

from prodrome import icu, inputs as I, link
from prodrome.live_bed import LiveBed, Refused, model_for

KIT = ["camera", "imu", "t_core"]


class Hot:
    """Risk rises with heart rate: 0 on the log-odds scale at 100 bpm."""

    def decision_function(self, X):
        hr = X[:, 0] if X.shape[1] else np.zeros(len(X))
        return (np.nan_to_num(hr, nan=75) - 100) / 10


def bundle():
    cols = I.columns(["base", "change"])
    recipe = {"groups": ["base", "change"], "kind": "gbm", "platt": {"gbm": [1.0, 0.0]}}
    one = lambda gone: {"gone": gone, "recipe": recipe, "models": {"gbm": [Hot()]}, "columns": cols, "platt": [1.0, 0.0], "reasons": True,
                        "setting": {"threshold": 0.0, "hours_in_a_row": 1, "rising": False, "quiet_h": 8}}
    return {"live": {"heart rate and breathing": one(("spo2", "temp")), "heart rate, breathing and temperature": one(("spo2",)),
                     "heart rate, breathing and oxygen": one(("temp",)), icu.ALL_FOUR: one(())}, "label": icu.LABEL}


@pytest.fixture
def bed(tmp_path):
    b = LiveBed(tmp_path / "rec" / "live_bed.jsonl", bundle(), clock=lambda: b.t)
    b.t = 1000000.0
    b.n = 0
    return b


def feed(b, hours, hr=75.0, rr=15.0, spo2=None, skin=34.0, sensors=KIT, session="s1", simulated=False, wobble=0.4):
    for _ in range(int(round(hours * 12))):
        b.t += 300
        b.receive({"session": session, "now_s": b.n * 300.0, "sensors": sensors, "simulated": simulated,
                   "readings": [{"n": b.n, "t_s": b.n * 300.0, "hr": hr and hr + wobble * (b.n % 3), "rr": rr, "spo2": spo2, "skin": skin}]})
        b.n += 1
    return b.page()["records"][-1]


def test_every_combination_has_its_own_model():
    assert model_for({"hr", "rr"}) == "heart rate and breathing"
    assert model_for({"hr", "rr", "temp"}) == "heart rate, breathing and temperature"
    assert model_for({"hr", "rr", "spo2"}) == "heart rate, breathing and oxygen"
    assert model_for({"hr", "rr", "spo2", "temp"}) == icu.ALL_FOUR
    assert model_for({"hr", "spo2", "temp"}) is None and model_for({"rr"}) is None


def test_the_first_hour_gives_no_risk_and_missing_is_said_out_loud(bed):
    assert feed(bed, 0.5)["status"] == "warming up"
    r = feed(bed, 1)
    assert r["status"] == "ok" and r["model"] == "heart rate and breathing"
    assert r["lacks"] == ["Oxygen not measured", "Temperature not measured"] and "Oxygen not measured" in r["changed"]
    assert r["f"]["spo2"] is None and set(r["f"]["none"]) == {"spo2", "t_core"}                 # never a normal 98%, never the skin's 34 °C


def test_chest_skin_counts_only_after_a_thermometer(bed):
    feed(bed, 2)
    bed.type_in("temp", 36.8)
    r = feed(bed, 1.2, skin=35.0)
    assert r["model"] == "heart rate, breathing and temperature" and r["f"]["t_core"] == pytest.approx(37.8)      # one degree warmer than when it was compared
    assert "Temperature not measured" not in r["lacks"]
    assert feed(bed, 8.2)["model"] == "heart rate and breathing"                                 # the comparison is 8 hours old


def test_a_high_temperature_is_said_in_fahrenheit(bed):
    feed(bed, 2)
    bed.type_in("temp", 39.0)
    assert "Temperature 102.2 °F, above usual" in feed(bed, 0.2)["changed"]


def test_typed_oxygen_counts_for_two_hours(bed):
    feed(bed, 2)
    bed.type_in("spo2", 91, minutes_ago=30)
    r = bed.page()["records"][-1]
    assert r["model"] == "heart rate, breathing and oxygen" and r["f"]["spo2"] == 91 and r["lacks"] == ["Temperature not measured"]
    assert feed(bed, 1.4)["model"] == "heart rate, breathing and oxygen"
    r = feed(bed, 0.3)
    assert r["model"] == "heart rate and breathing" and "Oxygen not measured" in r["lacks"]


@pytest.mark.parametrize("vital,value,ago", [("spo2", 20, 0), ("spo2", 130, 0), ("temp", 98.6, 0), ("temp", "x", 0), ("spo2", 95, -5),
                                             ("spo2", 95, 300), ("hr", 70, 0), ("temp", float("nan"), 0)])
def test_impossible_or_future_typed_readings_are_refused(bed, vital, value, ago):
    feed(bed, 1.5)
    with pytest.raises(Refused):
        bed.type_in(vital, value, ago)
    assert bed.page()["info"]["typed"] == []


def test_changing_the_model_never_ends_an_alert(bed):
    feed(bed, 2)
    assert feed(bed, 1, hr=120)["status"] == "ALERT"
    bed.models["live"]["heart rate, breathing and oxygen"]["setting"] = dict(bed.models["live"][icu.ALL_FOUR]["setting"], threshold=99.0)
    bed.type_in("spo2", 97)
    r = bed.page()["records"][-1]
    assert r["model"] == "heart rate, breathing and oxygen" and r["status"] == "ALERT"
    assert feed(bed, 1, hr=75)["status"] == "ok"                                               # the model that raised it says it is over


def test_an_unplugged_camera_never_looks_calm(bed):
    feed(bed, 2)
    r = feed(bed, 0.5, hr=None, rr=None)
    assert r["f"]["hr"] is None and "hr" not in r["f"]["none"] and r["trouble"]["hr"] == "silent"  # the page says to check the camera
    r = feed(bed, 2, hr=None, rr=None)
    assert r["status"].startswith("NO SIGNAL") and r["risk"] is None


def test_an_alert_survives_lost_readings(bed):
    feed(bed, 2)
    feed(bed, 1, hr=120)
    assert feed(bed, 3, hr=None, rr=None)["status"] == "ALERT"


def test_frozen_readings_are_noticed(bed):
    r = feed(bed, 7, hr=71.0, rr=13.0, wobble=0)
    assert r["trouble"].get("hr") == "frozen" and r["f"]["hr"] is None and "stuck" in r["stuck"]


def test_a_silent_link_is_stale(bed):
    feed(bed, 2)
    assert not bed.page()["info"]["stale"]
    bed.t += 16 * 60
    assert bed.page()["info"]["stale"]


def test_a_laptop_restart_loses_nothing(bed):
    feed(bed, 2)
    bed.type_in("temp", 36.9)
    feed(bed, 0.5)
    again = LiveBed(bed.path, bundle(), clock=lambda: bed.t)
    a, b = bed.page(), again.page()
    assert [r["risk"] for r in a["records"]] == [r["risk"] for r in b["records"]] and a["info"]["typed"] == b["info"]["typed"]


def test_a_cut_off_line_is_skipped(bed):
    feed(bed, 2)
    with open(str(bed.path), "a") as f:
        f.write('{"rx": 1, "ses')
    assert len(LiveBed(bed.path, bundle(), clock=lambda: bed.t).page()["records"]) == len(bed.page()["records"])


def test_the_same_reading_twice_counts_once_and_a_pi_restart_carries_on(bed):
    feed(bed, 2)
    n = len(bed.at["hr"])
    m = {"session": "s1", "now_s": 6900.0, "sensors": KIT, "simulated": False, "readings": [{"n": 23, "t_s": 6900.0, "hr": 180.0, "rr": 15, "spo2": None, "skin": None}]}
    bed.receive(m)
    assert len(bed.at["hr"]) == n
    before, bed.n = bed.now, 0
    r = feed(bed, 0.5, session="s2")
    assert r["status"] == "ok" and before < bed.now < before + 0.7


def test_readings_kept_while_the_wifi_was_down_get_their_own_times(bed):
    feed(bed, 1.5)
    bed.t += 3600
    late = [{"n": 18 + k, "t_s": 5400.0 + 300 * k, "hr": 80, "rr": 15, "spo2": None, "skin": None} for k in range(12)]
    bed.receive({"session": "s1", "now_s": 5400.0 + 3300, "sensors": KIT, "simulated": False, "readings": late})
    t = np.array([x for x, _ in bed.at["hr"]])
    assert np.all(np.diff(t) > 0) and np.allclose(np.diff(t[-12:]), 1 / 12, atol=1e-3)


def test_simulated_and_real_readings_never_share_a_bed(bed):
    feed(bed, 2, simulated=True)
    assert bed.page()["info"]["simulated"]
    bed.n = 0
    feed(bed, 0.2, session="s2")
    assert not bed.page()["info"]["simulated"] and bed.now < 0.5


@pytest.mark.parametrize("bad", [{}, {"session": 1}, {"session": "s", "now_s": 0, "sensors": [], "simulated": False, "readings": [{"n": 0, "t_s": 999, "hr": 1}]}])
def test_bad_messages_change_nothing(bed, bad):
    feed(bed, 1.5)
    n = len(bed.at["hr"])
    with pytest.raises((ValueError, KeyError, TypeError)):
        bed.receive(bad)
    assert len(bed.at["hr"]) == n


# ------------------------------------------------------------------ the link
@pytest.fixture
def linked(tmp_path):
    bed = LiveBed(tmp_path / "live_bed.jsonl", bundle())
    try:
        srv, code = link.receiver(bed, str(tmp_path / "keys"), host="127.0.0.1", port=0)
    except SystemExit as e:
        pytest.skip(str(e))
    yield bed, srv.server_address[1], code.split("."), tmp_path
    srv.shutdown()
    srv.server_close()


BODY = {"session": "a", "now_s": 0.0, "sensors": KIT, "simulated": True, "readings": [{"n": 0, "t_s": 0.0, "hr": 70, "rr": 14, "spo2": None, "skin": 34}]}


def test_the_link_needs_the_code_and_the_right_laptop(linked):
    bed, port, (secret, finger), _ = linked
    assert link.post("127.0.0.1", port, secret, finger, BODY) == 200 and len(bed.at["hr"]) == 1
    assert link.post("127.0.0.1", port, "wrong", finger, BODY) == 401
    assert link.post("127.0.0.1", port, secret, finger, {"x": 1}) == 400
    with pytest.raises(ValueError):                                                              # another computer pretending to be the laptop
        link.post("127.0.0.1", port, secret, "0" * 64, BODY)
    assert len(bed.at["hr"]) == 1


def test_nothing_is_readable_without_encryption(linked):
    import http.client
    c = http.client.HTTPConnection("127.0.0.1", linked[1], timeout=3)
    with pytest.raises((OSError, http.client.HTTPException)):
        c.request("POST", "/readings", b"{}")
        c.getresponse()


def test_pretend_pi_with_everything_going_wrong(linked, monkeypatch):
    """Unplugged sensor, bad signal, lost Wi-Fi and a restart, through the real link. Every reading is marked simulated."""
    from prodrome.pi_sensors import main
    bed, port, code, tmp = linked
    pair = tmp / "pair"
    pair.write_text(".".join(code))
    monkeypatch.setattr(time, "sleep", lambda s: None)
    real = link.post
    monkeypatch.setattr(link.SendSink.__init__, "__defaults__", tuple(real if d is real else d for d in link.SendSink.__init__.__defaults__))
    main(["--simulate", "--sink", "send", "--laptop", "127.0.0.1:%d" % port, "--pair", str(pair), "--hours", "9", "--speed", "1e9",
          "--fault", "no-temp:2-3", "--fault", "bad-camera:4-4.5", "--fault", "no-wifi:5-6", "--fault", "restart:7"])
    p = bed.page()
    assert p["info"]["simulated"] and p["info"]["sensors"] == sorted(KIT)
    skin = np.array(bed.at["skin"])
    assert np.isnan(skin[(skin[:, 0] > 2.01) & (skin[:, 0] < 2.95), 1]).all()                    # unplugged: missing, not a number
    rr = np.array(bed.at["rr"])
    assert np.isnan(rr[(rr[:, 0] > 4.01) & (rr[:, 0] < 4.45), 1]).mean() >= 0.5                  # noise is mostly thrown away
    assert ((rr[:, 0] > 5.01) & (rr[:, 0] < 5.95)).sum() >= 10                                   # sent after the Wi-Fi came back
    assert np.all(np.diff(rr[:, 0]) > 0) and 8.5 < bed.now < 9.5 and len(bed.seen) == 2           # one clock across the restart
    assert all("Oxygen not measured" in r["lacks"] for r in p["records"])
    text = bed.path.read_text()
    assert "face_rgb" not in text and "chest" not in text                                        # vital signs only


# ------------------------------------------------------------------ why the live bed uses no personal baseline
def test_the_old_baseline_never_learns_a_resting_heart_rate_of_52():
    """A healthy, fit person. The simulated-data model's baseline keeps calling 52 low, however long it watches."""
    from prodrome.baseline import PersonalBaseline
    from prodrome.config import FEATURES
    b, x = PersonalBaseline(1), np.full((1, len(FEATURES)), np.nan)
    k = FEATURES.index("hr")
    x[0, k] = 52.0
    before = b.mu[0, k]
    for _ in range(12 * 48):
        z = b.step(x)[0][0, k]
    assert z < -2.5 and b.mu[0, k] == before and b.learned[0, k] == 0                             # two days, and nothing learned


def test_a_steady_52_is_ordinary_on_the_new_live_bed(bed):
    r = feed(bed, 3, hr=52.0)
    assert r["status"] == "ok" and r["short"] == "Readings in the usual range"


def test_one_line_for_every_five_minutes(bed):
    feed(bed, 3)
    assert len(bed.page()["records"]) == 36


def test_openssl_is_found_outside_git_bash(monkeypatch, tmp_path):
    (tmp_path / "Git" / "cmd").mkdir(parents=True)
    (tmp_path / "Git" / "usr" / "bin").mkdir(parents=True)
    (tmp_path / "Git" / "usr" / "bin" / "openssl.exe").write_text("")
    monkeypatch.setattr(link.shutil, "which", lambda n: str(tmp_path / "Git" / "cmd" / "git.exe") if n == "git" else None)
    assert link.find_openssl().endswith("openssl.exe")
