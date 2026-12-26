"""Version 4: inputs from the past only, and a worse blood test can never lower the risk. Made-up records only."""
import numpy as np
import pytest

from prodrome import chart as C, icu, past_ward
from prodrome.phase3 import v4


def record(path, seed=0, hours=60):
    rng = np.random.default_rng(seed)
    mid = {"HR": 90, "Resp": 18, "O2Sat": 96, "Temp": 37, "SBP": 120, "MAP": 85, "DBP": 65}
    tests = [*C.TESTS, *v4.OTHER]
    out = ["|".join([*mid, *tests, "Age", "Gender", "ICULOS", "SepsisLabel"])]
    for h in range(1, hours + 1):
        r = ["%.1f" % (m + rng.normal()) if rng.random() < .8 else "NaN" for m in mid.values()] + ["%.2f" % rng.uniform(1, 9) if rng.random() < .1 else "NaN" for _ in tests]
        out.append("|".join(r + ["61", "1", str(h), "0"]))
    path.write_text("\n".join(out))
    return path


class Data:
    """2,000 made-up patient-hours in which a high lactate goes with less sepsis: the trees must refuse to learn that."""

    def __init__(self):
        rng = np.random.default_rng(1)
        n = 4000
        self.X = v4.derive(np.abs(rng.normal(3, 1, (n, len(v4.COLUMNS)))).astype(np.float32))
        lac = self.X[:, v4.COLUMNS.index("Lactate now")]
        self.y = (rng.normal(size=n) - lac > -2).astype(np.int8)
        self.pid, self.rows, self.pts = np.arange(n), {"hour": np.full(n, 10)}, {"onset": np.where(self.y == 1, 14, -1)}


@pytest.fixture(scope="module")
def model():
    d = Data()
    usual = v4.usual_values(d.X)
    small = [dict(k, trees=30) for k in v4.KINDS]
    keep, v4.KINDS = v4.KINDS, tuple(small)
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):      # small data: many threads only wait for each other
        ms = [v4.train(d.X, d, np.ones(len(d.y), bool), s, usual) for s in (0, 1)]
    v4.KINDS = keep
    return {"version": 4, "models": ms, "usual": usual, "every": usual, "platt": (1.0, 0.0), "reasons": True, "setting": {"threshold": 0.0, "hours_in_a_row": 1, "rising": False, "quiet_h": 8}}


def test_no_input_uses_a_later_reading(tmp_path):
    for seed in range(4):
        chart, age = v4.rows(record(tmp_path / "a.psv", seed))
        hours = np.arange(1, 61)
        X = v4.features(chart, age, hours)
        assert X.shape == (60, len(v4.COLUMNS))
        for cut in (4, 25, 50):
            later = {k: np.where(np.arange(len(v)) > cut, 55.0, v) for k, v in chart.items()}
            assert np.array_equal(X[:cut], v4.features(later, age, hours)[:cut], equal_nan=True)


def test_a_worse_blood_test_never_lowers_the_risk(tmp_path, model):
    f = record(tmp_path / "a.psv", 3)
    chart, age = v4.rows(f)
    for name, worse in (("lactate", 9), ("creatinine", 9), ("urea", 90), ("bilirubin", 12), ("platelets", -9), ("bicarbonate", -9), ("ast", 900), ("calcium", -9)):
        before = -1e9
        for step in np.linspace(0, 1, 7):
            changed = {k: v.copy() for k, v in chart.items()}
            changed[v4.KEYS[name][0]][40] = 10 + step * worse
            risk = v4.scores(model["models"], v4.features(changed, age, [40]), model["usual"])[0]
            assert risk >= before - 1e-9, name
            before = risk


def test_every_blood_test_has_a_direction_or_none_on_purpose():
    ways = dict(zip(v4.COLUMNS, v4.WAYS["tests"]))
    assert ways["Lactate now"] == ways["Lactate change"] == ways["Lactate worst48"] == ways["organ points"] == 1 and ways["Platelets worst48"] == -1
    assert ways["HR now"] == ways["Temp spread12"] == ways["WBC now"] == 0
    assert not any(w in " ".join(v4.COLUMNS) for w in ("ICULOS", "HospAdmTime", "Unit1", "SepsisLabel"))


def test_the_app_can_use_version_4(tmp_path, model, monkeypatch):
    f = record(tmp_path / "p1.psv", 5)
    from prodrome.phase3 import store
    monkeypatch.setattr(store, "make_piece", lambda paths, arms, **k: ({"pid": np.zeros(60, int), "hour": np.arange(1, 61)}, None))
    assert icu.version(model) == 4 and set(past_ward.TESTS) < set(icu.reads(model)) and {"ast", "sbp", "hr"} < set(icu.reads(model))
    z, named, more = icu.past_details([f], model)[0]
    assert len(z) == 60 and all(len(n) <= 4 for n in named.values()) and len(more[30]["votes"]) == 2
    low, high = (icu.what_if(f, model, 40, {"lactate": v})[0] for v in (0.5, 15.0))
    assert high >= low
    assert set(icu.tests_on_file([f], model)[0][60]) <= set(past_ward.TESTS) | {"map"}


def test_making_a_reading_usual_updates_what_follows_from_it():
    X = np.full((1, len(v4.COLUMNS)), 5.0, np.float32)
    usual = np.ones(len(v4.COLUMNS), np.float32)
    at = v4.COLUMNS.index("organ points")
    assert v4.without(v4.derive(X), usual, ["creatinine", "bilirubin"])[0, at] < v4.derive(X)[0, at]
