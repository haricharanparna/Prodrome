"""Version 2: the shared inputs, "no recent reading", the alert settings, REVIEW, and a run that stops before the final test."""
import itertools
import json

import numpy as np
import pytest

pytest.importorskip("torch")
from prodrome import inputs as I                                                      # noqa: E402
from prodrome.datasets.challenge2019 import read_stay                                 # noqa: E402
from prodrome.phase3 import metrics as M, run as R, split as S, store as St, v2 as V, v2_checks as VC, v2_live as VL, v2_sensors as V9    # noqa: E402
import test_phase3                                                                    # noqa: E402

world = test_phase3.world                                                             # the same made-up patients

HOURS = np.arange(1.0, 31)


def stay(seed=0):
    rng = np.random.default_rng(seed)
    v = {"hr": 80 + rng.normal(0, 9, 30).round(), "rr": 16 + rng.normal(0, 3, 30).round(), "spo2": 97 - rng.integers(0, 5, 30), "temp": 37 + rng.normal(0, .5, 30).round(1)}
    keep = {k: rng.random(30) < (.25 if k == "temp" else .8) for k in v}
    return {k: (HOURS[keep[k]], v[k][keep[k]]) for k in v}


# ------------------------------------------------------------------ one input code
def test_training_past_patients_and_live_beds_get_the_same_inputs(world):
    st = St.Store(world[1], "train")
    V.build(str(world[0]), st, world[1] / "v2", "train", log=lambda m: None)
    trained = np.load(world[1] / "v2" / "train" / "X.npy")
    for p in range(5):
        s = read_stay(str(world[0] / ("training_set" + st.patients["hosp"][p]) / (st.patients["id"][p] + ".psv")))
        mine, live = np.flatnonzero(st.rows["pid"] == p), I.LiveReadings(s["age"], s["sex"])
        events, k = sorted((t, v, x) for v in I.VITALS for t, x in zip(*s["series"].get(v, ((), ())))), 0
        for i in mine:
            now = st.rows["hour"][i]
            while k < len(events) and events[k][0] <= now:                             # a live bed only has what has arrived
                live.add(events[k][1], events[k][0], events[k][2])
                k += 1
            past = I.inputs(s["series"], [now], s["age"], s["sex"])[0]
            assert np.array_equal(trained[i], past) and np.array_equal(past, live.inputs(now))


def test_a_later_reading_changes_nothing_earlier():
    r = stay()
    whole = I.inputs(r, HOURS, 60, 1)
    for n in (5, 14, 22):
        cut = {k: (t[t <= n], v[t <= n]) for k, (t, v) in r.items()}
        assert np.array_equal(I.inputs(cut, HOURS[:n], 60, 1), whole[:n])


def test_steady_five_minute_readings_look_like_the_same_hourly_ones():
    t = np.arange(1, 30 * 12) / 12
    fast = {k: (t, np.full(len(t), x)) for k, x in (("hr", 100.), ("rr", 24.), ("spo2", 94.), ("temp", 38.5))}
    slow = {k: (HOURS, np.full(30, x)) for k, x in (("hr", 100.), ("rr", 24.), ("spo2", 94.), ("temp", 38.5))}
    assert np.allclose(I.inputs(fast, [29.0]), I.inputs(slow, [29.0]))
    assert I.window(dict(fast, hr=(t, np.where(np.arange(len(t)) % 12 == 5, 250, 100.))), [29.0])[0, 0, 0] == 100      # one bad value in an hour


def test_the_inputs_mean_what_they_say():
    r = {"hr": (HOURS, 80 + HOURS), "rr": (HOURS, np.full(30, 16.)), "spo2": (HOURS, np.full(30, 98.)), "temp": ([4.], [38.])}
    x = dict(zip(I.COLUMNS, I.inputs(r, [20], 70, 1)[0]))
    assert (x["hr"], x["hr_change_3"], x["hr_change_12"], x["rr_change_6"], x["age"], x["sex"]) == (100, 3, 12, 0, 70, 1)
    assert x["temp"] == 37 and x["temp_hours_since"] == 16 and x["hr_range"] == 12 and x["points"] == 1      # an old temperature no longer counts
    assert len(I.COLUMNS) == I.inputs(r, [20]).shape[1] == len(set(I.COLUMNS))
    assert not set(I.columns(["base", "change", "variation", "combined", "person"])) & set(I.columns([I.NEVER_USED]))


# ------------------------------------------------------------------ no calm OK
def test_missing_late_impossible_and_frozen_readings_are_never_a_calm_ok():
    good = {k: (HOURS, 90 + (HOURS % 3) if k == "hr" else np.full(30, x)) for k, x in (("hr", 0), ("rr", 16.), ("spo2", 98.), ("temp", 37.))}
    assert I.problems(good, 30) == {} and I.status("OK", {}) == "OK"
    cases = {"missing": dict(good, rr=(HOURS[:20], good["rr"][1][:20])), "impossible": dict(good, spo2=(HOURS, np.r_[good["spo2"][1][:-1], 4.])),
             "frozen": dict(good, hr=(HOURS, np.r_[good["hr"][1][:20], np.full(10, 88.)]))}
    for what, r in cases.items():
        p = I.problems(r, 30)
        assert list(p.values()) == [what] and I.status("OK", p) == "NO RECENT READING"
        assert I.status("ALERT", p) == "ALERT" and I.status("REVIEW", p) == "REVIEW"
    assert I.problems({}, 5) == {"hr": "missing", "rr": "missing", "spo2": "missing"}
    ahead = I.LiveReadings()
    ahead.add("hr", 9, 80)                                                              # a clock that runs ahead
    assert I.problems(ahead.at, 5)["hr"] == "missing" and ahead.inputs(5)[I.COLUMNS.index("hr")] == 80 == I.USUAL[0]
    x = I.inputs(cases["impossible"], [30])[0]
    assert x[I.COLUMNS.index("spo2")] == 98                                            # and the impossible value is not used


def test_an_explanation_names_what_really_raised_the_risk():
    score = lambda X: .1 * (X[:, I.COLUMNS.index("rr")] - 16) + .01 * (X[:, I.COLUMNS.index("hr")] - 80) - .5 * (X[:, I.COLUMNS.index("temp")] - 37)
    r = {"hr": (HOURS, np.full(30, 100.)), "rr": (HOURS, np.full(30, 30.)), "spo2": (HOURS, np.full(30, 98.)), "temp": (HOURS, np.full(30, 39.))}
    assert I.explain(score, I.window(r, [20])) == [["rr", "hr"]]                         # temperature lowered it here, oxygen did nothing


# ------------------------------------------------------------------ measures and alert settings
def small(onset=(20, -1, -1), hours=30, sbp=None):
    n = len(onset)
    d = V.Part.__new__(V.Part)
    d.pid, h = np.repeat(np.arange(n), hours), np.tile(np.arange(1, hours + 1), n)
    d.rows = {"pid": d.pid, "hour": h, "sbp": np.full(n * hours, np.nan) if sbp is None else sbp, "NEWS2": np.zeros(n * hours)}
    d.pts = {"onset": np.array(onset), "hosp": np.array(["A"] * n)}
    d.y, d.days = ((d.pts["onset"][d.pid] >= 0) & (h >= d.pts["onset"][d.pid] - 6)).astype(int), np.full(n, hours / 24)
    d.X, d.bad = np.zeros((n * hours, 1)), np.zeros((n * hours, 3), bool)
    return d


def test_the_fast_auroc_is_the_ordinary_one():
    rng = np.random.default_rng(1)
    pid, y, s = np.sort(rng.integers(0, 40, 900)), rng.integers(0, 2, 900), rng.integers(0, 30, 900).astype(float)
    f = V.Pairs(y, s, pid, 40)
    for w in (np.ones(40), rng.integers(0, 4, 40).astype(float)):
        assert f(w) == pytest.approx(M.Ranking(y, s, pid)(w)[0], abs=1e-6)


def test_hours_in_a_row_rising_and_quiet_time():
    pid, s = np.repeat([0, 1], [8, 3]), np.array([0, 2, 2, 0, 2, 2, 2, 2, 2, 2, 0.])
    assert V.in_a_row(pid, s >= 1).tolist() == [0, 1, 2, 0, 1, 2, 3, 4, 1, 2, 0]
    assert V.is_rising(pid, np.array([1, 1, 1, 2, 1, 0, 3, 9, 1, 1, 5.])).tolist() == [False] * 3 + [True, False, False, True, True] + [False] * 3
    k, z = np.arange(6), np.zeros(6, int)
    assert V.alerts(z, np.ones(6), k, 4, 1).tolist() == [0, 4]
    assert V.alerts(z, np.array([1, 1.5, 2, 2, 2, 2.]), k, 12, 1).tolist() == [0, 2]            # worse ends the quiet time


def test_settings_stay_inside_the_workload_and_come_from_other_patients():
    d = small(onset=(20, 20, -1, -1, -1, -1))
    s = np.where((d.pts["onset"][d.pid] >= 0) & (d.rows["hour"] > 12), 3., 0.) + np.where((d.pid == 5), 5., 0.)      # patient 5 alarms all the time
    t = V.Table(d, s, [1.], 9)
    everyone, calm = np.ones(6, bool), np.arange(6) != 5
    a, b = t.choose(everyone, .5), t.choose(calm, 0.)
    assert t.leads[a][:2].min() > 0 and t.calls[a][2:].sum() / d.days[2:].sum() <= .5 and t.calls[b][2:5].sum() == 0
    assert t.choose(np.arange(6) == 5, .1) is None or t.calls[t.choose(np.arange(6) == 5, .1)][5] == 0


def test_a_review_asks_once_and_the_blood_pressure_decides():
    sbp = np.full(90, np.nan)
    sbp[11], sbp[30 + 10] = 92, 130                                                      # patient 0: low, an hour later. patient 1: fine
    d = small(sbp=sbp)
    s = np.full(90, -5.)
    s[10:14] = s[40:44] = s[70:74] = -1.                                                # middle zone for four hours each
    t = {"threshold": 0., "hours_in_a_row": 1, "rising": False, "quiet_h": 12}
    A, V_, B = V.zones(d, s, t, 1 / 2)
    assert (A.tolist(), V_.tolist(), B.tolist()) == ([], [10, 40, 70], [11])
    calls, lead = V.tally(d, B)
    assert lead.tolist() == [8, 0, 0] and V.zones(d, s, t, 1 / 2, ask=False)[2].size == 0
    s[12] = 1.                                                                         # over the threshold: an ALERT, whatever the pressure said
    assert V.zones(d, s, dict(t, quiet_h=4), 1 / 2)[0].tolist() == [12]


def test_only_a_clear_gain_replaces_version_1(monkeypatch):
    d = small()
    gain = {"gain": .02, "per_fold": [.02] * 5, "ci95": [.01, .03]}
    monkeypatch.setattr(V, "auroc_gain", lambda *a, **k: gain)
    got = lambda *lead: {r: {"lead": np.array([x, 0, 0])} for r, x in zip(V.RATES, lead)}
    cv = {"pfold": np.zeros(3, int), "people": np.ones(3, bool), "v1": None, "v2": None}
    pick = lambda a, b: V.choose_version(d, cv, {"v1": got(*a), "v2": got(*b)}, None)["version"]
    assert pick((0, 0, 1), (1, 1, 1)) == 2 and pick((1, 1, 1), (1, 1, 1)) == 1 and pick((1, 0, 0), (0, 1, 1)) == 1      # one workload far worse
    for bad in ({"gain": .009}, {"per_fold": [.02] * 3 + [-.01] * 2}, {"ci95": [-.001, .03]}):
        monkeypatch.setattr(V, "auroc_gain", lambda *a, bad=bad, **k: dict(gain, **bad))
        assert pick((0, 0, 1), (1, 1, 1)) == 1


# ------------------------------------------------------------------ the whole run
def test_the_run_uses_validation_once_and_never_the_final_test(world, tmp_path, monkeypatch):
    root, built = world
    monkeypatch.setattr(R, "GBM_TREES", 3)
    monkeypatch.setattr(V, "SEEDS", range(1))
    monkeypatch.setattr(V, "BOOT", 5)
    monkeypatch.setattr(V, "DRAWS", 2)
    monkeypatch.setattr(M, "resamples", lambda hosp, n, seed=0, real=M.resamples: real(hosp, 5, seed))
    log = root / "phase3_split" / "final_test_opened.log"
    before, said = log.read_text() if log.exists() else None, []
    for m in (V.Fits, V.OldFits):                                                      # nothing is ever trained on a scored fold
        real = m.scores
        monkeypatch.setattr(m, "scores", lambda self, g, k, s, out, real=real: (said.append(out), real(self, g, k, s, out))[1])
    r = V.everything(str(root), built, tmp_path, log=lambda m: said.append(m))
    assert said.count("opening the validation patients, once") == 1
    first = said.index("opening the validation patients, once")
    assert not any(isinstance(x, set) for x in said[first:])                             # every choice came before it
    assert (log.read_text() if log.exists() else None) == before and not (built / "final_test").exists()
    text = json.dumps(r, default=float)
    assert not any(i in text for p in S.PARTS for i in S.read_ids(root, p)) and "not final" in r["status"]
    assert all(I.NEVER_USED not in q["groups"] for q in r["cross_validation"]["recipes"].values())
    again = V.everything(str(root), built, tmp_path, log=lambda m: said.append(m))
    assert again["validation"] == r["validation"] and said.count("opening the validation patients, once") == 1
    sensor_check(root, built, tmp_path, r)
    live_models(root, built, tmp_path)
    later_checks(root, built, tmp_path)


def sensor_check(root, built, out, r):
    """Section 9b, for whichever version was chosen: no training, no new settings, and only the erased sensor is missing."""
    with pytest.raises(SystemExit, match="comes after"):
        V9.run(str(root), built, out / "nothing_here", log=lambda m: None)
    saved = json.loads((out / "validation.json").read_text())
    ids = {i for p in S.PARTS for i in S.read_ids(root, p)}
    for version in (1, 2):
        V.jsave(out / "validation.json", dict(saved, confirm=dict(saved["confirm"], version=version)))
        models = {f: f.read_bytes() for f in (out / "model_AB").iterdir()}
        got = V9.run(str(root), built, out, log=lambda m: None)                        # stops if the full version changed at all
        assert got["version"] == version and set(got["differences"]["A and B"]) == {"%s at %s" % (n, q) for n in V9.TESTS for q in V.RATES}
        assert models == {f: f.read_bytes() for f in (out / "model_AB").iterdir()} and not any(i in json.dumps(got) for i in ids)
    st = St.Store(built, "val")
    X, all_of_it = V9.new_inputs(str(root), st, ("temp",)), np.load(out / "val" / "X.npy")
    assert np.array_equal(V9.new_inputs(str(root), st, ()), all_of_it)
    t = I.COLUMNS.index("temp")
    assert (X[:, t] == I.USUAL[3]).all() and np.array_equal(X[:, :3], all_of_it[:, :3]) and (all_of_it[:, t] != I.USUAL[3]).any()
    bad = V9.trouble(str(root), st)
    assert np.array_equal(bad.any(1), np.load(out / "val" / "bad.npy").any(1))          # the same rule as the live status


def live_models(root, built, out):
    """Section 9c: the erased readings can't reach the smaller models, and nothing about the chosen version changes."""
    ids = {i for p in S.PARTS for i in S.read_ids(root, p)}
    kept = {f: f.read_bytes() for f in list((out / "model_AB").iterdir()) + [out / "cv.json"]}
    got = VL.run(str(root), built, out, log=lambda m: None)
    assert got["recipe_from_version"] == 2 and got["label"] == VL.LABEL and set(got["settings"]) == set(VL.LIVE) == set(got["explanations"])
    assert set(VL.LIVE) | {V9.FULL, "NEWS2"} <= set(got["ranking"]["A and B"]) and not any(i in json.dumps(got) for i in ids)
    assert kept == {f: f.read_bytes() for f in kept}
    st = St.Store(built, "val")
    v = V.Part(st, out / "val")
    for gone in VL.LIVE.values():
        X = VL.table(v, gone)
        assert np.array_equal(X, V9.new_inputs(str(root), st, gone))                    # the same inputs as from the records themselves
        left = {I.COLUMNS[k] for k in VL.varying(X)}
        assert not left & {c for g in gone for c in I.COLUMNS if c.startswith(g)} and {"hr", "rr"} <= left


def later_checks(root, built, out):
    """The luck check gives the same detections as the results, and version 1's rebuilt inputs are the ones it was trained on."""
    got = VC.luck(str(root), built, out, log=lambda m: None)                            # stops if a detection differs from the results
    for part in got.values():
        for r in part.values():
            for x in (r["Version 1"], r["NEWS2 tuned"], r["NEWS2 at 5 or more"]):
                assert np.isclose(x["beyond_luck"]["value"], x["caught"]["value"] - x["same_hours_without_sepsis"]["value"])
                assert 0 <= x["patients_with_any_alarm"] <= x["patients"]
    why = VC.explain(str(root), built, out, log=lambda m: None)                         # stops if the inputs differ
    assert why["shown"] == (why["named_beat_unnamed"] >= .9) and sum(why["how_many_named"].values()) == why["alert_hours"] > 0


def test_a_named_reading_must_carry_more_risk_than_the_rest():
    full, none = np.array([2.0, 2.0]), np.zeros(2)
    risk = {c: none for n in range(5) for c in itertools.combinations(I.VITALS, n)}
    risk[()] = full
    risk[("hr",)], risk[("rr",)] = np.array([1.0, 1.9]), np.array([1.5, 1.8])
    risk[("spo2",)] = risk[("temp",)] = np.array([2.1, 2.1])                            # these two only lower it
    risk[("spo2", "temp")] = np.array([2.2, -1.0])                                      # second hour: the unnamed pair carries more
    got = VC.judge(full, risk)
    assert got["named_beat_unnamed"] == .5 and not got["shown"] and got["how_many_named"]["2"] == 2
