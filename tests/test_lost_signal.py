"""Losing every sensor must never look like "ok", and a long run must not grow in memory."""
import json

import numpy as np
import pytest

pytest.importorskip("torch")
from prodrome.alerting import AlertPolicy                            # noqa: E402
from prodrome.config import EPOCHS_PER_HOUR                          # noqa: E402
from prodrome.gateway import Gateway, NO_SIGNAL                      # noqa: E402

FEATS = {"hr": 70.0, "spo2": 97.0, "t_core": 36.9, "resp_rate": 15.0, "activity": 0.02}
GOOD, BAD = {"pulse": 1.0, "temp": 1.0, "breath": 1.0}, {"pulse": 0.0, "temp": 0.0, "breath": 0.0}


class Ens:
    """Stands in for the model with a fixed risk, so only the gateway's own logic is tested."""

    def __init__(self, risk=0.01, abstain=False):
        self.risk, self.abstain = risk, abstain

    def predict(self, xs, **kw):
        n = len(xs["glob"])
        return {"risk": np.full(n, self.risk), "spread": np.zeros(n), "pred_set": np.array(["neg"] * n),
                "abstain": np.full(n, self.abstain), "reason": np.array([""] * n),
                "progression": np.tile([.01, .01, .01, .01, .01, .95], (n, 1))}

    def raw(self, xs, drop=None):
        return np.zeros(len(xs["glob"])), None

    prob_from_logit = staticmethod(lambda x: x)


def test_all_sensors_lost_is_no_signal_then_recovers():
    gw = Gateway(Ens(), AlertPolicy(0.5))
    st = [gw.ingest_features(FEATS, GOOD)["status"] for _ in range(14)]
    assert st[0] == "warming up" and st[-1] == "ok"
    lost = gw.ingest_features({}, BAD)                               # temperature trend is still computable here
    assert lost["features"]["temp_trend"] is not None and lost["status"] == NO_SIGNAL
    assert lost["progression"]["summary"] == "no current readings"
    assert gw.ingest_features(FEATS, BAD)["status"] == NO_SIGNAL      # readings that fail their quality check
    assert gw.ingest_features(FEATS, dict(BAD, temp=1.0))["status"] == "ok"        # one good sensor is a signal


def test_no_signal_while_learning_and_in_batch_mode():
    assert Gateway(Ens(), AlertPolicy(0.5)).ingest_features({}, BAD)["status"] == NO_SIGNAL
    gw = Gateway(Ens(), AlertPolicy(0.5), defer=True)
    recs = [gw.ingest_features(FEATS, GOOD) for _ in range(14)] + [gw.ingest_features({}, BAD)]
    gw.finalize()
    assert [r["status"] for r in recs[-2:]] == ["ok", NO_SIGNAL]


def test_lost_sensors_do_not_hide_an_alert_or_review():
    for ens, want in ((Ens(0.9), "ALERT"), (Ens(0.9, abstain=True), "REVIEW")):
        gw = Gateway(ens, AlertPolicy(0.5))
        for _ in range(14):
            gw.ingest_features(FEATS, GOOD)
        assert gw.ingest_features({}, BAD)["status"].startswith(want)


def test_gateway_memory_is_bounded():
    gw = Gateway(Ens(), AlertPolicy(0.5))
    held = lambda: sum(len(v) for v in vars(gw).values() if hasattr(v, "__len__") and not isinstance(v, dict))
    for _ in range(14 * EPOCHS_PER_HOUR):
        gw.ingest_features(FEATS, GOOD)
    n = held()
    for _ in range(10 * EPOCHS_PER_HOUR):
        gw.ingest_features(FEATS, GOOD)
    assert held() == n


def test_no_signal_shows_within_90_seconds_when_recording_continuously(tmp_path):
    from pathlib import Path
    if not Path("results/prodrome_ensemble.pt").exists():
        pytest.skip("train first")
    from prodrome.outputs import ModelSink
    from prodrome.simulate import simulate_window
    good = dict(simulate_window(seed=1), lost_packets=0, missing=[])
    dead = {"received_at": 0, "missing": ["ecg", "ppg_ir", "ppg_red", "acc_x", "acc_y", "acc_z", "t_core", "t_periph"],
            "camera_missing": True, "chest": None}
    s = ModelSink("results", str(tmp_path / "g.jsonl"), period_s=30)
    for i in range(20):                                              # sensors fail at t = 360 s, inside a 5-minute epoch
        s(dict(good if i < 12 or i >= 18 else dead, received_at=30.0 * i))
    st = [json.loads(x)["status"] for x in (tmp_path / "g.jsonl").read_text().splitlines()]
    assert st[12] == "warming up" and st[13] == NO_SIGNAL             # one bad window is tolerated, the second is not
    # last good reading at 330 s, flagged at 390 s; the dashboard refreshes every 15 s
    assert 30.0 * 13 - 30.0 * 11 + 15 <= 90


def test_a_simulated_patch_is_marked_simulated(tmp_path, monkeypatch):
    from pathlib import Path
    if not Path("results/prodrome_ensemble.pt").exists():
        pytest.skip("train first")
    from prodrome import server
    from prodrome.outputs import build_outputs
    from prodrome.simulate import simulate_window
    monkeypatch.setattr(server, "LIVE", tmp_path / "gateway.jsonl")
    for simulated in (True, False):
        sink, = build_outputs(["model"], str(tmp_path), simulated=simulated)
        sink(dict(simulate_window(seed=1), received_at=1000.0))
        sink.out.close()
        assert server.live()["info"]["simulated"] is simulated
    assert "simulated" not in json.loads((tmp_path / "gateway.jsonl").read_text().splitlines()[-1])


@pytest.mark.parametrize("status, css", [("ok", "ok"), ("warming up", "ok"), ("ALERT", "alert"), ("REVIEW - x", "unsure"),
                                         (NO_SIGNAL, "unsure"), ("something new", "unsure")])
def test_static_dashboard_shows_unknown_status_as_a_warning(tmp_path, status, css):
    from prodrome.dashboard import render
    from prodrome.simulate import simulate_window
    from prodrome.signals import extract_features
    gw = Gateway(Ens(), AlertPolicy(0.5))
    feats = extract_features(simulate_window(seed=1))[0]
    recs = [gw.ingest_features(feats, GOOD) for _ in range(14)]
    recs[-1]["status"] = status
    render(recs, {"onset_hours": None, "age": 60, "skin_tone": 3}, 0.5, tmp_path / "d.html")
    assert '<span class="status %s">' % css in (tmp_path / "d.html").read_text(encoding="utf-8")
