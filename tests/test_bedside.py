"""The plain sentences on the bedside screen (prodrome/bedside.py), on small made-up records."""
import copy

import pytest

from prodrome import bedside
from prodrome.bedside import annotate, check_one_thing, last_good, normal_range, status_hours, usable

NORMAL = {"hr": 70.0, "resp_rate": 14.0, "spo2": 97.0, "t_core": 36.8, "t_periph": 32.0}
SD = {"hr": 5.0, "resp_rate": 1.0, "spo2": 1.0, "t_core": 0.2, "t_periph": 0.5}
GOOD = {"pulse": 0.9, "temp": 0.9, "breath": 0.9}


def record(t, status="ok", risk=0.05, z=None, sqi=None, **values):
    f = dict(NORMAL, **values)
    return {"t_hours": t, "status": status, "risk": risk, "features": f, "sqi": dict(GOOD, **(sqi or {})),
            "z": dict({k: 0.0 for k in NORMAL}, **(z or {})), "normal": dict(NORMAL), "sd": dict(SD)}


def what_changed(recs, i):
    return bedside.what_changed(recs, i)[0]


def ramp(hours, rate, **kw):
    """4 steady hours, then heart rate moving `rate` bpm per hour."""
    n = int((4 + hours) * 12) + 1
    up = [max(0.0, i / 12 - 4) * rate for i in range(n)]
    return [record(i / 12, hr=70 + u, z={"hr": u / 5}, **kw) for i, u in enumerate(up)]


def test_the_sentence_the_team_asked_for():
    recs = ramp(3, 6.5)                                                         # 89.5 now; normal is 60 to 80
    s = what_changed(recs, len(recs) - 1)
    assert s.startswith("Heart rate is 10 above this patient's normal and rising for ") and s.endswith(" hours.")
    assert bedside.what_changed(recs, len(recs) - 1)[1] == "Heart rate 10 above normal"


def test_falling_below_normal_and_units():
    recs = [record(i / 12, t_core=36.8 - i / 48) for i in range(49)]             # 35.8 now; normal is 36.4 to 37.2
    s = what_changed(recs, 48)
    assert "Temperature is 0.6 \u00b0C below this patient's normal and falling for" in s
    assert bedside.what_changed([record(0, spo2=94)], 0)[1] == "Oxygen 1 point below normal"


def test_steady_and_nothing_unusual():
    recs = [record(i / 12, hr=90) for i in range(40)]
    assert what_changed(recs, 39) == "Heart rate is 10 above this patient's normal and steady over the last hour."
    assert what_changed([record(i / 12) for i in range(40)], 39) == "No reading is outside this patient's normal."


def test_a_value_inside_the_range_is_never_called_above_or_below():
    for hr in range(60, 81):                                                    # up to 2 SD away, whatever the z-score says
        s, short = bedside.what_changed([record(i / 12, hr=hr, z={"hr": 1.9}) for i in range(12)], 11)
        assert "above" not in s + short and "below" not in s + short
    assert bedside.what_changed([record(0, hr=80.4)], 0)[1] == "Readings within normal"      # shown as 80
    assert bedside.what_changed([record(0, hr=80.6)], 0)[1] == "Heart rate 1 above normal"   # shown as 81


def test_missing_readings_are_never_called_normal():
    s, short = bedside.what_changed([record(0, sqi={"pulse": 0.1})], 0)
    assert short == "No heart rate or oxygen reading" and s.startswith("There is no heart rate or oxygen reading right now.")
    assert bedside.what_changed([record(0, sqi={"breath": 0.1})], 0)[1] == "No breathing reading"


def test_the_range_is_rounded_inward_and_oxygen_stops_at_100():
    assert normal_range(66.4, 6.2, "hr") == [54, 78]
    assert normal_range(98.2, 1.6, "spo2") == [95, 100]
    assert normal_range(36.94, .31, "t_core") == [36.4, 37.5]
    assert normal_range(60, 0, "hr") is None and normal_range(None, 1, "hr") is None


def test_no_change_is_claimed_without_readings():
    warm = [record(0, status="warming up", risk=None)]
    assert what_changed(warm, 0) == "Still learning this patient's normal."
    lost = [record(i / 12, status="NO SIGNAL - no sensor is giving a usable reading") for i in range(20)]
    assert "nothing new to compare" in what_changed(lost, 19)
    poor = [record(i / 12, hr=120, z={"hr": 5}, sqi={"pulse": 0.2, "temp": 0.2, "breath": 0.2}) for i in range(20)]
    assert what_changed(poor, 19)== "There is no good reading right now."


def test_a_rejected_value_is_no_reading():
    r = record(0, sqi={"pulse": 0.4})
    assert usable(r, "hr") is None and usable(r, "t_core") == 36.8
    r["features"]["t_core"] = float("nan")
    assert usable(r, "t_core") is None


def test_older_records_without_a_stored_normal_claim_nothing():
    recs = ramp(3, 6.5)
    for r in recs:
        del r["normal"]
    assert what_changed(recs, len(recs) - 1) == "This recording has no normal range to compare with."


def test_annotate_changes_nothing_else():
    recs = ramp(2, 5)
    before = copy.deepcopy(recs)
    annotate(recs)
    for a, b in zip(before, recs):
        b = dict(b)
        assert b.pop("changed") and b.pop("short") and b.pop("check") is None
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
        assert all(lo < hi for r in run["records"] for lo, hi in r["normal"].values())


def test_sentence_box_and_band_agree_on_every_simulated_reading(ward):
    """The box and the band compare the shown number with r["normal"]. The sentence must never say otherwise."""
    names, seen = {p[1]: p for p in bedside.PLAIN}, 0
    for _, run in ward.values():
        for r in run["records"]:
            assert len(r["short"].split()) <= 8
            if r["risk"] is None or not r["status"].startswith(("ok", "ALERT", "REVIEW")):
                continue
            boxed = {}
            for f, _, _, d, _ in bedside.PLAIN:
                v, (lo, hi) = r["f"].get(f), r["normal"][f]
                if v is not None and not lo <= bedside.shown(v, d) <= hi:
                    boxed[f] = "above" if bedside.shown(v, d) > hi else "below"
            said = next((n for n in names if r["changed"].startswith(n + " is ")), None)
            assert (said is not None) == bool(boxed), r["changed"]
            if said:
                assert boxed[names[said][0]] in r["changed"] and boxed[names[said][0]] in r["short"]
                seen += 1
    assert seen > 100


def test_the_demo_ward_opens_where_every_status_shows():
    pytest.importorskip("torch")
    from prodrome import server
    beds = server.ward({"seed": 11, "at": 25.84})["beds"]
    assert sorted(b["status"].split(" ")[0] for b in beds) == ["ALERT", "ALERT", "REVIEW", "ok", "ok", "ok"]
    for b in beds:
        assert b["t"] == pytest.approx(25.83, abs=.01) and (b["first_alert"] is None or b["first_alert"] <= b["t"])
        assert b["trace"][-1]["t"] == b["t"] and b["trace"][0]["t"] == pytest.approx(b["t"] - 12, abs=.1)
        assert b["trace"][-1]["f"]["hr"] == b["vitals"]["hr"]


def test_the_message_names_the_reading_furthest_from_normal(ward):
    recs = [record(i / 12, resp_rate=22, spo2=94.0) for i in range(12)]              # 22 and 94%: both outside
    assert bedside.what_changed(recs, 11)[1] == "Breathing 6 above normal"
    assert [bedside.points("resp_rate", x) for x in (8, 9, 12, 21, 25)] == [3, 1, 0, 2, 3]      # as in the NEWS2 chart
    assert [bedside.points("spo2", x) for x in (91, 92, 94, 96)] == [3, 2, 1, 0]
    assert [bedside.points("t_core", x) for x in (35.0, 36.0, 38.0, 39.0, 39.1)] == [3, 1, 0, 1, 2]
    from prodrome import server
    bed = next(b for b in server.ward({"seed": 11, "at": 25.84})["beds"] if b["bed"] == "Bed 5")
    assert bed["short"] == "Breathing 6 above normal" and "Breathing is 6 above" in bed["changed"]
