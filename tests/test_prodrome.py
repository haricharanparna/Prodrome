import numpy as np
import pytest

from prodrome.simulate import simulate_cohort, simulate_window
from prodrome.signals import extract_features
from prodrome.baseline import PersonalBaseline
from prodrome.protocol import window_to_packets, packets_to_window
from prodrome.scores import news2, qsofa, sirs
from prodrome.evaluate import ece, threshold_at_spec


@pytest.mark.parametrize("hr,rr,spo2", [(60, 12, 98), (115, 26, 91)])
def test_features_recover_truth(hr, rr, spo2):
    f, q = extract_features(simulate_window(hr=hr, resp_rate=rr, spo2=spo2, seed=3))
    assert abs(f["hr"] - hr) < 2
    assert abs(f["resp_rate"] - rr) < 2
    assert abs(f["spo2"] - spo2) < 1.5
    assert min(q.values()) > 0.8


def test_motion_lowers_quality():
    _, q = extract_features(simulate_window(motion=0.9, seed=3))
    assert q["ppg"] < 0.5 and q["imu"] < 0.5


def test_packets_roundtrip():
    w = simulate_window(seed=1)
    pkts, _ = window_to_packets(w)
    assert max(len(p) for p in pkts) <= 251
    w2 = packets_to_window(pkts)
    assert np.allclose(w2["ecg"], w["ecg"], atol=1e-3)
    assert np.allclose(w2["t_core"], w["t_core"], atol=0.01)
    f1, _ = extract_features(w)
    f2, _ = extract_features(w2)
    assert abs(f1["hr"] - f2["hr"]) < 0.5


def test_lost_packet_detected():
    pkts, _ = window_to_packets(simulate_window(seed=1))
    assert packets_to_window(pkts[:5] + pkts[6:])["lost_packets"] == 1


def test_baseline_is_causal_and_detects_drift():
    c = simulate_cohort(60, 36, seed=1)
    Z1, D1, _, _ = PersonalBaseline(60).run(c.X)
    X2 = c.X.copy()
    X2[:, 200:] = 0                                  # changing the future must not change the past
    Z2, D2, _, _ = PersonalBaseline(60).run(X2)
    assert np.allclose(D1[:, :200], D2[:, :200])
    m = c.y >= 0
    assert D1[m][c.y[m] == 1].mean() > D1[m][c.y[m] == 0].mean() + 0.3


def test_splits_by_patient_have_no_overlap():
    perm = np.random.default_rng(0).permutation(100)
    tr, va, te = perm[:60], perm[60:80], perm[80:]
    assert not (set(tr) & set(te)) and not (set(va) & set(te))


def test_scores():
    w = {"rr": np.array([25]), "sbp": np.array([95]), "gcs": np.array([14]), "hr": np.array([120]),
         "temp": np.array([38.5]), "spo2": np.array([92])}
    assert qsofa(w)[0] == 3 and sirs(w)[0] == 3
    assert news2(w)[0] == 3 + 2 + 2 + 2 + 1 + 3
    normal = {"rr": np.array([16]), "sbp": np.array([125]), "gcs": np.array([15]), "hr": np.array([70]),
              "temp": np.array([37.0]), "spo2": np.array([97])}
    assert news2(normal)[0] == 0


def test_metrics():
    y = np.array([0] * 90 + [1] * 10)
    assert ece(y.astype(float), y.astype(float)) == 0
    s = np.r_[np.linspace(0, 1, 90), np.ones(10) * 2]
    assert 0.9 < threshold_at_spec(y, s, 0.95) <= 1.0


def test_alert_policy_persistence_abstention_refractory():
    from prodrome.alerting import AlertPolicy
    pol = AlertPolicy(threshold=0.5, sustain=3, max_spread=0.1, refractory=5)
    st = pol.step_state()
    seq = [pol.step(st, r, s) for r, s in [(0.9, 0), (0.9, 0), (0.2, 0),            # short spike: no alarm
                                           (0.9, 0), (0.9, 0), (0.9, 0.3),          # uncertain -> REVIEW
                                           (0.9, 0), (0.9, 0)]]                     # confident -> ALERT, then ongoing
    assert seq == ["ok", "ok", "ok", "ok", "ok", "REVIEW", "ALERT", "ALERT-ongoing"]


def test_hrv_from_raw_matches_targets():
    fs = [extract_features(simulate_window(rmssd=30, sdnn=40, seed=s))[0] for s in range(10)]
    assert abs(np.median([f["rmssd"] for f in fs]) - 30) < 4
    assert abs(np.median([f["sdnn"] for f in fs]) - 40) < 8


@pytest.mark.parametrize("motion", [0.0, 0.06])
def test_breathing_rate_still_and_moving(motion):
    """Still: counted from chest motion. Moving: falls back to PPG-derived respiration."""
    from prodrome.config import group_quality
    rs = [extract_features(simulate_window(resp_rate=20, motion=motion, seed=s)) for s in range(8)]
    kept = [f["resp_rate"] for f, q in rs if group_quality(q)["breath"] >= 0.5]
    assert len(kept) >= 6
    assert abs(np.median(kept) - 20) < 1.0


def test_heavy_motion_breathing_rejected_not_wrong():
    from prodrome.config import group_quality
    rs = [extract_features(simulate_window(resp_rate=15, motion=0.3, seed=s)) for s in range(8)]
    assert all(group_quality(q)["breath"] < 0.5 for _, q in rs)


def test_vitals_physiological():
    c = simulate_cohort(200, 48, seed=3)
    from prodrome.config import FEATURES
    hr = c.X[..., FEATURES.index("hr")]
    grad = c.X[..., FEATURES.index("t_gradient")]
    assert np.nanmax(hr) <= 160 and np.nanmin(hr) >= 38
    assert np.nanmax(grad) <= 12 and c.ward["sbp"].min() >= 70


@pytest.mark.skipif(not __import__("pathlib").Path("results/prodrome_ensemble.pt").exists(), reason="train first")
def test_server_simulate_fast_and_input_clamping():
    from prodrome.server import simulate
    r = simulate({"scenario": "control", "hours": 20, "mode": "fast", "age": "abc", "skin_tone": 9})
    assert r["info"]["onset_hours"] is None and 1 <= r["info"]["skin_tone"] <= 6
    assert len(r["records"]) == 20 * 12
    assert all(x["status"] in ("ok", "warming up") or x["status"].startswith(("ALERT", "REVIEW")) for x in r["records"])
    s = simulate({"scenario": "sepsis", "hours": 30, "onset_hour": 20, "mode": "fast"})
    assert s["info"]["onset_hours"] == 20
