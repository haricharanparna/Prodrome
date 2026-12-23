"""The plain sentences on the bedside screen (prodrome/bedside.py), on small made-up records."""
import copy

import pytest

from prodrome.bedside import annotate, check_one_thing, last_good, status_hours, usable, what_changed

NORMAL = {"hr": 70.0, "resp_rate": 14.0, "spo2": 97.0, "t_core": 36.8, "t_periph": 32.0}
GOOD = {"pulse": 0.9, "temp": 0.9, "breath": 0.9}


def record(t, status="ok", risk=0.05, z=None, sqi=None, **values):
    f = dict(NORMAL, **values)
    return {"t_hours": t, "status": status, "risk": risk, "features": f, "sqi": dict(GOOD, **(sqi or {})),
            "z": dict({k: 0.0 for k in NORMAL}, **(z or {})), "normal": dict(NORMAL)}


def ramp(hours, rate, **kw):
    """4 steady hours, then heart rate moving `rate` bpm per hour."""
    n = int((4 + hours) * 12) + 1
    up = [max(0.0, i / 12 - 4) * rate for i in range(n)]
    return [record(i / 12, hr=70 + u, z={"hr": u / 5}, **kw) for i, u in enumerate(up)]


def test_the_sentence_the_team_asked_for():
    recs = ramp(3, 6.5)
    s = what_changed(recs, len(recs) - 1)
    assert s.startswith("Heart rate is 18 above this patient's normal and rising for ") and s.endswith(" hours.")


def test_falling_below_normal_and_units():
    recs = [record(i / 12, t_core=36.8 - i / 48, z={"t_core": -i / 10}) for i in range(49)]
    s = what_changed(recs, 48)
    assert "Body temperature is 0.9 °C below this patient's normal and falling for" in s


def test_steady_and_nothing_unusual():
    recs = [record(i / 12, hr=90, z={"hr": 3}) for i in range(40)]
    assert what_changed(recs, 39) == "Heart rate is 20 above this patient's normal and steady over the last hour."
    assert what_changed([record(i / 12) for i in range(40)], 39) == "No main vital sign is far from this patient's normal."


def test_one_odd_reading_does_not_decide_the_sentence():
    recs = [record(i / 12) for i in range(40)]
    recs[-1] = record(39 / 12, hr=100, z={"hr": 6})
    assert "Heart rate" not in what_changed(recs, 39)


def test_no_change_is_claimed_without_readings():
    warm = [record(0, status="warming up", risk=None)]
    assert what_changed(warm, 0) == "Still learning this patient's normal."
    lost = [record(i / 12, status="NO SIGNAL - no sensor is giving a usable reading") for i in range(20)]
    assert "nothing new to compare" in what_changed(lost, 19)
    poor = [record(i / 12, hr=120, z={"hr": 5}, sqi={"pulse": 0.2, "temp": 0.2, "breath": 0.2}) for i in range(20)]
    assert what_changed(poor, 19).startswith("Too few good readings")


def test_a_rejected_value_is_no_reading():
    r = record(0, sqi={"pulse": 0.4})
    assert usable(r, "hr") is None and usable(r, "t_core") == 36.8
    r["features"]["t_core"] = float("nan")
    assert usable(r, "t_core") is None


def test_older_records_without_a_stored_normal_still_get_a_sentence():
    recs = ramp(3, 6.5)
    for r in recs:
        del r["normal"]
    assert what_changed(recs, len(recs) - 1).startswith("Heart rate is above this patient's normal and rising")


def test_annotate_changes_nothing_else():
    recs = ramp(2, 5)
    before = copy.deepcopy(recs)
    annotate(recs)
    for a, b in zip(before, recs):
        b = dict(b)
        assert b.pop("changed") and b.pop("check") is None
        assert a == b


def review(reason):
    return "REVIEW - risk elevated but uncertain (%s)" % reason


def test_only_a_review_asks_for_a_check():
    for s in ("ok", "ALERT", "warming up", "NO SIGNAL - no sensor is giving a usable reading"):
        assert check_one_thing([record(0, status=s)], 0) is None


@pytest.mark.parametrize("group, word", [("pulse", "pulse sensor"), ("temp", "temperature sensors"), ("breath", "camera")])
def test_poor_or_missing_signal_asks_to_fix_that_sensor(group, word):
    recs = [record(i / 12, sqi={group: 0.1}) for i in range(12)] + [record(1, status=review("poor signal quality"), sqi={group: 0.1})]
    c = check_one_thing(recs, 12)
    assert c["kind"] == "sensor" and c["sensor"] == group and word in c["ask"]
    recs[-1]["status"] = review("model uncertain")                      # missing sensor, whatever reason the model gives
    assert check_one_thing(recs, 12)["sensor"] == group


def test_a_good_signal_asks_for_a_blood_pressure():
    for reason in ("model uncertain", "ensemble members disagree", "something new"):
        recs = [record(i / 12) for i in range(12)] + [record(1, status=review(reason), sqi={"pulse": 0.1})]    # one bad reading
        c = check_one_thing(recs, 12)
        assert c["kind"] == "bp" and "blood pressure" in c["ask"] and c["why"]


def test_time_since_each_sensors_last_good_reading():
    recs = [record(i / 12) for i in range(12)] + [record(1 + i / 12, sqi={"pulse": 0.1}) for i in range(6)]
    assert last_good(recs) == {"pulse": 30, "temp": 0, "breath": 0}
    assert last_good([record(0, sqi={"breath": 0})])["breath"] is None


def test_how_long_the_status_has_lasted():
    recs = [record(i / 12) for i in range(12)] + [record(1 + i / 12, status="ALERT") for i in range(13)]
    assert status_hours(recs) == pytest.approx(1.0) and status_hours(recs[:1]) == 0


@pytest.fixture(scope="module")
def ward():
    pytest.importorskip("torch")
    from prodrome import server
    return {b["bed"]: (b, server.simulate(b["params"])) for b in server.ward({"seed": 11})["beds"]}


def test_bed_4_still_alerts_before_onset(ward):
    bed, run = ward["Bed 4"]
    assert bed["status"] == "ALERT" and bed["first_alert"] == pytest.approx(14.33, abs=0.05)
    assert run["info"]["onset_hours"] == pytest.approx(17.6, abs=0.1)


def test_ward_beds_carry_what_the_priority_list_shows(ward):
    for bed, _ in ward.values():
        assert bed["changed"].endswith(".") and set(bed["last_good"]) == {"pulse", "temp", "breath"}
        assert bed["status_hours"] >= 0 and (bed["check"] is not None) == bed["status"].startswith("REVIEW")


def test_every_review_and_only_a_review_has_a_check(ward):
    checks = [(r["status"].startswith("REVIEW"), r["check"] is not None) for _, run in ward.values() for r in run["records"]]
    assert any(a for a, _ in checks) and all(a == b for a, b in checks)


def test_every_simulated_record_has_a_sentence_and_a_rejected_value_is_not_shown(ward):
    for _, run in ward.values():
        for r in run["records"]:
            assert r["changed"].endswith(".") and "nan" not in r["changed"].lower()
            assert all(r["f"].get(k) is None for k in ("hr", "spo2") if (r["sqi"].get("pulse") or 0) < 0.5)


def test_the_demo_uses_only_sensors_in_the_parts_list(ward):
    for _, run in ward.values():
        assert run["records"] and all(r["f"].get("t_periph") is None and r["f"].get("t_gradient") is None for r in run["records"])


def test_every_record_carries_this_patients_normal_range(ward):
    for bed, run in ward.values():
        assert set(bed["normal"]) == {"hr", "resp_rate", "spo2", "t_core"}
        assert all(sd > 0 for r in run["records"] for _, sd in r["normal"].values())
