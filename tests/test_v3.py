"""Version 3's inputs and choices, and the demo pack. Made-up records only."""
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

from prodrome import chart as C, demo_pack, icu, past_ward, records
from prodrome.phase3 import v3

HEAD = [*C.VITALS, *C.TESTS, "Age", "Gender", "ICULOS", "SepsisLabel"]


def record(path, hours=30, seed=0, first=1):
    rng = np.random.default_rng(seed)
    mid = {"HR": 90, "Resp": 18, "O2Sat": 96, "Temp": 37, "SBP": 120, "MAP": 85, "DBP": 65}
    out = ["|".join(HEAD)]
    for h in range(first, first + hours):
        r = ["%.1f" % (mid[c] + rng.normal()) if rng.random() < .8 else "NaN" for c in C.VITALS]
        r += ["%.2f" % rng.uniform(1, 9) if rng.random() < .1 else "NaN" for _ in C.TESTS]
        out.append("|".join(r + ["61", "1", str(h), "0"]))
    Path(path).write_text("\n".join(out))


def test_an_input_never_uses_a_later_reading(tmp_path):
    for seed in range(8):
        record(tmp_path / "a.psv", seed=seed, first=1 + seed)
        chart, age = C.rows(tmp_path / "a.psv")
        hours = np.arange(1, len(chart["HR"]))
        X = C.features(chart, age, hours)
        for cut in (5, 14, 22):
            later = {k: np.where(np.arange(len(v)) > cut, 55.0, v) for k, v in chart.items()}
            assert np.array_equal(X[:cut], C.features(later, age, hours)[:cut], equal_nan=True)


def test_old_or_impossible_readings_are_not_used():
    n = 40
    chart = {c: np.full(n, np.nan) for c in (*C.VITALS, *C.TESTS)}
    chart["HR"][2], chart["Lactate"][2], chart["Lactate"][5] = 100, 2.0, 5.0
    X = C.features(chart, 60, np.arange(1, n))
    at = lambda name, h: X[h - 1, C.COLUMNS.index(name)]
    assert at("HR now", 2) == at("HR now", 10) == 100 and np.isnan(at("HR now", 11))      # 8 hours
    assert at("Lactate now", 4) == 2 and at("Lactate now", 29) == 5 and np.isnan(at("Lactate now", 30))      # 24 hours
    assert at("Lactate change", 5) == 3 and np.isnan(at("Lactate change", 4))
    assert C.RANGE["HR"] == (20, 300)


def test_the_model_is_never_told_when_or_where_a_patient_is():
    words = " ".join(C.COLUMNS)
    assert not any(w in words for w in ("ICULOS", "HospAdmTime", "Unit", "hosp"))
    X = np.array([[1, np.nan], [3, 5]], np.float32)
    assert np.isfinite(C.fill(X, np.array([9, 9], np.float32))).all()
    assert set(C.P) < set(C.L) and not any(C.COLUMNS[i].split(" ")[0] in C.TESTS for i in C.P)


def test_usual_values_work_for_every_set_of_inputs():
    X = np.arange(3 * len(C.COLUMNS), dtype=np.float32).reshape(3, -1)
    for cols in (C.P, C.L):
        m = C.usual_values(X[:, cols], cols)
        assert len(m) == len(cols) and all((v == 0) == ("change" in C.COLUMNS[i]) for i, v in zip(cols, m))


def test_a_worse_reading_never_lowers_the_risk():
    rng = np.random.default_rng(0)
    X = rng.normal(size=(3000, len(C.COLUMNS))).astype(np.float32)
    lac, plt = C.COLUMNS.index("Lactate now"), C.COLUMNS.index("Platelets now")
    y = (X[:, plt] - X[:, lac] + rng.normal(size=3000) > 1).astype(int)          # made-up data that point the wrong way
    m = v3.train(X, y, 0, np.zeros(len(C.COLUMNS), np.float32), C.WAYS)
    low, high = X[:200].copy(), X[:200].copy()
    high[:, lac] += 3
    assert (m.decision_function(high) >= m.decision_function(low)).all()
    high = X[:200].copy()
    high[:, plt] += 3
    assert (m.decision_function(high) <= m.decision_function(low)).all()
    assert C.WAYS[C.COLUMNS.index("MAP low")] == -1 and C.WAYS[C.COLUMNS.index("HR change6")] == 1 and C.WAYS[C.COLUMNS.index("age")] == 0


def test_every_row_before_sepsis_is_kept_when_thinning():
    y = (np.arange(3000) % 50 == 0).astype(int)
    use, w = v3.thin(y, 0)
    assert set(np.flatnonzero(y)) <= set(use) and set(w[y[use] == 1]) == {1.0}
    assert abs(w.sum() - len(y)) < 300


def test_validation_is_run_only_once(tmp_path):
    (tmp_path / "validation.json").write_text("{}")
    with pytest.raises(SystemExit, match="already"):
        v3.validate(tmp_path, tmp_path)


# ------------------------------------------------------------------ the demo pack
@pytest.fixture
def pack(tmp_path, monkeypatch):
    here = tmp_path / "here"
    six = [{"id": "p%06d" % (700 + i), "hospital": "AB"[i % 2]} for i in range(6)]
    for i, r in enumerate(six):
        (here / ("training_set" + r["hospital"])).mkdir(parents=True, exist_ok=True)
        record(here / ("training_set" + r["hospital"]) / (r["id"] + ".psv"), seed=i)
    (here / "icu_models.joblib").write_bytes(b"model")
    monkeypatch.setenv("PRODROME_ICU_MODELS", str(here / "icu_models.joblib"))
    monkeypatch.setattr(past_ward, "chosen", lambda: (here, six))
    f = demo_pack.make(tmp_path / "pack.zip")
    monkeypatch.undo()
    monkeypatch.setenv("PRODROME_DATA", str(tmp_path / "there" / "data"))
    monkeypatch.setenv("PRODROME_ICU_MODELS", str(tmp_path / "there" / "m.joblib"))
    return f


def test_a_pack_opens_the_same_ward_without_patient_numbers(pack):
    with zipfile.ZipFile(str(pack)) as z:
        assert not any("p0007" in n for n in z.namelist()) and b"p0007" not in z.read("ward.json")
    with pytest.raises(records.Unavailable):
        past_ward.chosen()
    demo_pack.open_pack(pack)
    root, six = past_ward.chosen()
    assert [r["hospital"] for r in six] == list("ABABAB") and all((root / ("training_set" + r["hospital"]) / (r["id"] + ".psv")).exists() for r in six)
    assert icu.model_file().read_bytes() == b"model"
    with pytest.raises(SystemExit, match="already open"):
        demo_pack.open_pack(pack)


def test_a_file_that_is_not_a_pack_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_DATA", str(tmp_path / "data"))
    with zipfile.ZipFile(str(tmp_path / "x.zip"), "w") as z:
        z.writestr("ward.json", json.dumps({"beds": [], "sklearn": "1"}))
        z.writestr("../../evil.py", "x")
    with pytest.raises(SystemExit, match="isn't a Prodrome demo pack"):
        demo_pack.open_pack(tmp_path / "x.zip")
    assert not (tmp_path / "data").exists()


def test_a_pack_is_never_saved_inside_the_project():
    if not (Path(__file__).parent.parent / ".git").exists():
        pytest.skip("not a checkout")
    try:
        past_ward.chosen()
    except records.Unavailable:
        pytest.skip("no records here")
    with pytest.raises(SystemExit, match="outside the project|no SI file"):
        demo_pack.make(Path(__file__).parent / "never.zip")


# ------------------------------------------------------------------ version 3 inside the app
class Fake:
    """Stands in for one of the five models: the risk follows lactate and heart rate."""

    def __init__(self, k):
        self.k = k

    def decision_function(self, X):
        return X[:, C.COLUMNS.index("Lactate now")] + X[:, C.COLUMNS.index("HR now")] / 50 + self.k / 10


@pytest.fixture
def model():
    every = np.full(len(C.COLUMNS), 1.0, np.float32)
    every[C.COLUMNS.index("HR now")] = 80
    return {"models": [Fake(k) for k in range(5)], "cols": np.array(C.L), "usual": every, "every": every, "platt": (1.0, -8.0), "reasons": True,
            "setting": {"threshold": 0.0, "hours_in_a_row": 1, "rising": False, "quiet_h": 8}}


@pytest.fixture
def psv(tmp_path):
    folder = tmp_path / "training_setA"
    folder.mkdir()
    out = ["|".join(HEAD)]
    for h in range(1, 31):
        test = {10: "9.0", 20: "2.0"}.get(h, "NaN")
        out.append("|".join(["100", "16", "97", "37", "120", "85", "65"] + [test if c == "Lactate" else "NaN" for c in C.TESTS] + ["61", "1", str(h), "0"]))
    f = folder / "p1.psv"
    f.write_text("\n".join(out))
    return f


def test_the_app_uses_version_3_if_it_is_there_and_names_a_blood_test(model, psv):
    assert icu.for_past({"past": 1}) == 1 and icu.for_past({"past": 1, "chart": 3}) == 3
    assert icu.version(model) == 3 and icu.version({"cols": []}) == 1 and set(icu.reads(model)) == set(C.READS)
    z, named, more = icu.past_details([psv], model)[0]
    assert named[12][0] == "lactate" and named[5][0] == "hr"
    assert z[9] < z[10] and more[12]["usual"]["lactate"] < icu.sigmoid(z[12]) and len(more[12]["votes"]) == 5
    risk, _ = icu.what_if(psv, model, 12, {"lactate": 1.0})
    assert risk < icu.sigmoid(z[12]) and icu.what_if(psv, model, 12, {})[0] == pytest.approx(icu.sigmoid(z[12]))


def test_a_blood_test_is_never_shown_before_it_was_taken(model, psv):
    t = icu.tests_on_file([psv], model)[0]
    assert "lactate" not in t[9] and t[10]["lactate"] == (9.0, 0, None) and t[13]["lactate"] == (9.0, 3, None) and t[21]["lactate"] == (2.0, 1, 9.0)
    assert icu.tests_on_file([psv], {"cols": []}) == [{}]


def test_the_ward_says_which_test_raised_the_risk(model, psv, monkeypatch):
    from prodrome.datasets.challenge2019 import read_stay
    stay = read_stay(str(psv))
    rows = past_ward.follow(stay)
    z, named, more = icu.past_details([psv], model)[0]
    for r in rows:
        r["tests"] = icu.tests_on_file([psv], model)[0].get(r["t"], {})
    rows = past_ward.judge(rows, stay, z, named, model["setting"], True)
    for r in rows:
        r["ai"] = more.get(r["t"])
    r = rows[11]
    assert r["status"] == "URGENT" and r["named"][0] == "lactate" and r["main"] in past_ward.VITALS
    assert past_ward.say(r) == "Get a clinician now: lactate raised the risk most." and "lactate" in past_ward.why(r)
    bed = {"bed": "Bed 1", "age": 61.0, "sex": 1, "onset": None, "hours": rows, "path": psv}
    monkeypatch.setattr(past_ward, "_load", lambda: [bed])
    monkeypatch.setattr(icu, "load", lambda: {"past": {}, "chart": model})
    s = past_ward.state(12)
    assert s["ai"]["version"] == 3 and "lactate" in s["ai"]["try"] and s["beds"][0]["tests"]["lactate"][0] == 9.0 and "p1" not in json.dumps(s, default=str)
    assert set(past_ward.state(9)["beds"][0]["tests"]) == {"map"}
    assert past_ward.what_if("Bed 1", 12, {"lactate": 1.0})["risk"] < s["beds"][0]["risk"]
    with pytest.raises(ValueError):
        past_ward.what_if("Bed 1", 12, {"glucose": 100})      # not offered on the page


def test_a_mean_pressure_counts_as_a_blood_pressure(model, psv):
    chart, _ = C.rows(psv)
    t = C.results(chart, [5])[5]
    assert t["map"] == (85.0, 0, 85.0) and "map" not in past_ward.TESTS
    stay = {"hours": 5.0, "series": {"hr": (np.arange(1.0, 6), np.full(5, 100.0))}}
    rows = past_ward.follow(stay)
    for r in rows:
        r["tests"] = {"map": (60.0, 0, None)}
    r = past_ward.judge(rows, stay, {h: 1.0 for h in range(1, 6)}, {h: ["sbp"] for h in range(1, 6)}, model["setting"], True)[4]
    assert r["named"] == ["sbp"] and past_ward.say(r) == "Get a clinician now: the risk comes mostly from blood pressure."
