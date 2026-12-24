import json

import numpy as np
import pytest

from prodrome.config import BASE_FEATURES, EPOCHS_PER_HOUR
from prodrome import replay as R


def _rec(path, n=10, t0=1767225600.0):
    with open(path, "w") as f:
        for i in range(n):
            f.write(json.dumps({"t": t0 + 30 * i, "features": {"hr": 70 + i, "resp_rate": 14, "t_core": 36.8,
                                "not_a_feature": 1, "spo2": None}, "sqi": {"pulse": .9, "temp": 1, "breath": .8}}) + "\n")
        f.write(json.dumps({"t": t0 + 30 * n, "features": {"spo2": 97}, "sqi": {}}) + "\n")   # no vital sign: skipped


def test_load_windows_filters_and_time_range(tmp_path):
    p = tmp_path / "features.jsonl"
    _rec(p)
    w = R.load_windows(str(p))
    assert len(w) == 10 and set(w[0][0]) == {"hr", "resp_rate", "t_core"}
    assert len(R.load_windows(str(p), t_from=1767225600 + 30 * 5)) == 5
    assert len(R.load_windows(str(p), t_from="2025-12-01 00:00:00", t_to=1767225600 + 30 * 2)) == 3


def test_bootstrap_uses_only_real_windows_in_blocks():
    wins = [({"hr": float(i)}, {}) for i in range(10)]
    stay = R.bootstrap_stay(wins, 100, np.random.default_rng(0), block=6)
    hr = [f["hr"] for f, _ in stay]
    assert len(stay) == 100 and set(hr) <= set(range(10))
    assert sum((b - a) % 10 == 1 for a, b in zip(hr, hr[1:])) > 60      # mostly consecutive runs


def test_inject_changes_only_measured_features():
    delta = np.zeros((2, len(BASE_FEATURES)))
    delta[:, BASE_FEATURES.index("hr")] = 10
    delta[:, BASE_FEATURES.index("spo2")] = -3
    out = R.inject([({"hr": 70.0}, {}), ({"hr": 71.0}, {})], delta)
    assert [f["hr"] for f, _ in out] == [80.0, 81.0] and "spo2" not in out[0][0]


def test_deterioration_starts_near_onset_and_raises_heart_rate():
    d, onset_h = R.deterioration(hours=30, onset_h=20, severity=1.0, seed=3)
    hr = d[:, BASE_FEATURES.index("hr")]
    assert abs(onset_h - 20) < 3
    assert np.all(hr[:int((onset_h - 12) * EPOCHS_PER_HOUR)] == 0)
    assert hr[int(onset_h * EPOCHS_PER_HOUR):].max() > 5


def test_scoring_alerts_and_h8_summary():
    st = ["ok"] * 10 + ["ALERT"] * 3 + ["ok"] * 5 + ["ALERT"] * 2 + ["REVIEW - x"] + ["ok"]
    recs = [{"t_hours": i * 0.5, "status": s} for i, s in enumerate(st)]
    assert R.alert_starts(recs) == [5.0, 9.0]
    s = R.score_trial(recs, onset_h=8.0, window_h=3)
    assert s["first_alert_h"] == 5.0 and s["warning_h"] == 3.0 and s["false_alarms_before"] == 0
    out = {"trials": [dict(s, severity=1, hypothermic=False), dict(R.score_trial(recs, 30.0, 3), severity=1, hypothermic=False)],
           "controls": [{"false_alarms": 0, "reviews": 2, "days": 1.0}]}
    sm = R.summarise(out)
    assert sm["warned_2h_share"] == 0.5 and sm["H8_pass"] is False and sm["false_alarms_per_day"] == 0
    assert "NOT MET" in R.report(dict(out, summary=sm, hours=24), "x.jsonl", 10, "results")


def test_too_little_recording_is_refused():
    with pytest.raises(ValueError):
        R.replay([({"hr": 70.0}, {})] * 3, None, None)
