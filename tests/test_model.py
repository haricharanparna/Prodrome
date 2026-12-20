"""The AI model's newer parts: long memory, progression head, pretraining, group-calibrated
uncertainty, live/offline consistency, settings file, ONNX export, live dashboard endpoint."""
import importlib.util
import json

import numpy as np
import pytest
import torch

from prodrome.simulate import simulate_cohort
from prodrome.model import (build_inputs, make_sequences, progression_targets, ProdromeTransformer, ProdromeEnsemble,
                            pretrain, train_model, progression_summary, PROG_EDGES, H_LONG, cdf_to_bands,
                            median_onset_hours)
from prodrome.config import BASE_FEATURES, EPOCHS_PER_HOUR


@pytest.fixture(scope="module")
def small():
    c = simulate_cohort(30, 24, seed=5)
    pg, gl, r1h = build_inputs(c)
    xs, y, idx, pr = make_sequences(pg, gl, c.y, 4, r1h=r1h, prog=progression_targets(c.onset, c.y.shape[1]))
    return c, xs, y, idx, pr


def test_progression_targets_with_censoring():
    T = 40 * EPOCHS_PER_HOUR
    tg = progression_targets(np.array([30 * EPOCHS_PER_HOUR, -1]), T)
    at = lambda h: int(h * EPOCHS_PER_HOUR)
    assert list(tg[0, at(29)]) == [1, 1, 1, 1, 1]              # onset in 1 h: within every horizon
    assert list(tg[0, at(27)]) == [0, 1, 1, 1, 1]              # onset in 3 h
    assert list(tg[0, at(20)]) == [0, 0, 0, 1, 1]              # onset in 10 h
    assert list(tg[0, at(1)]) == [0, 0, 0, 0, 0]               # onset in 29 h: beyond 24 h
    assert list(tg[1, at(10)]) == [0, 0, 0, 0, 0]              # never septic, record covers 24 h ahead
    assert list(tg[1, at(30)]) == [0, 0, 0, -1, -1]            # record ends in 10 h: 12/24 h unknown


def test_survival_curve_never_decreases_and_converts_to_bands():
    m = ProdromeTransformer().eval()
    from prodrome.edge import example_inputs
    with torch.no_grad():
        _, cum = m.forward_all(example_inputs(16))
    assert (cum[:, 1:] >= cum[:, :-1] - 1e-6).all()
    bands = cdf_to_bands(torch.sigmoid(cum).numpy())
    assert bands.shape == (16, 6) and np.allclose(bands.sum(1), 1, atol=1e-5) and (bands >= 0).all()


def test_median_onset_time():
    assert abs(median_onset_hours([0.25, 0.5, 0.1, 0.05, 0.05, 0.05]) - 3.0) < 1e-9   # 50% reached at 3 h
    assert median_onset_hours([0.05, 0.05, 0.05, 0.05, 0.05, 0.75]) is None          # not within 24 h


def test_history_tokens_are_causal_and_masked_before_admission(small):
    c, xs, y, idx, pr = small
    h = xs["hist"]
    assert h.shape[1:] == (H_LONG, len(BASE_FEATURES) + 3 + 2)
    early = idx[:, 1] < EPOCHS_PER_HOUR * 2                                        # less than 2 h of data
    assert (h[torch.tensor(early)][:, 1:, -1] == 0).all()                          # older hours flagged missing


def test_live_gateway_builds_exactly_the_training_inputs():
    from prodrome.gateway import Gateway
    from prodrome.alerting import AlertPolicy
    c = simulate_cohort(1, 30, seed=9, overrides={"septic": True})
    pg, gl, r1h = build_inputs(c)
    xs, y, idx = make_sequences(pg, gl, c.y, 1, r1h=r1h)
    ens = ProdromeEnsemble([ProdromeTransformer().eval()])
    ens.q = {"all": {0: .5, 1: .5}}
    gw = Gateway(ens, AlertPolicy(0.5), defer=True)
    for t in range(c.X.shape[1]):
        feats = {f: float(c.X[0, t, i]) for i, f in enumerate(BASE_FEATURES) if np.isfinite(c.X[0, t, i])}
        gw.ingest_features(feats, dict(zip(["pulse", "temp", "breath"], c.sqi[0, t].astype(float))))
    live = {rec["epoch"]: x for rec, x, _, _ in gw.pending}
    diffs = [float((xs[k][j] - live[t][k][0]).abs().max()) for j, (_, t) in enumerate(idx) if t in live for k in xs]
    assert len(diffs) > 100 and max(diffs) == 0.0


def test_training_with_progression_and_pretraining(small):
    c, xs, y, idx, pr = small
    pre = pretrain(xs, epochs=1)
    m = train_model(xs, y, epochs=1, prog=pr, init=pre)
    logit, plog = m.forward_all({k: v[:5] for k, v in xs.items()})
    assert logit.shape == (5,) and plog.shape == (5, len(PROG_EDGES))
    loss = ProdromeTransformer().pretrain_loss({k: v[:64] for k, v in xs.items()})
    assert float(loss) > 0


def test_group_conformal_thresholds_and_fallback(small):
    c, xs, y, idx, pr = small
    ens = ProdromeEnsemble([train_model(xs, y, epochs=1)])
    groups = np.array(["I-II" if i % 2 else "V-VI" for i in range(len(y))], dtype=object)
    ens.calibrate(xs, y.numpy(), groups=groups, min_patients=1, min_per_class=5)
    assert {"all", "I-II", "V-VI"} <= set(ens.q)
    ens.calibrate(xs, y.numpy(), groups=groups, min_per_class=10 ** 6)               # too little data -> pooled only
    assert set(ens.q) == {"all"}
    # many windows but few PATIENTS must not count as enough evidence
    pid = idx[:, 0]
    n_sep = len(np.unique(pid[y.numpy() == 1]))
    ens.calibrate(xs, y.numpy(), groups=groups, patients=pid, min_patients=n_sep + 1, min_per_class=5)
    assert set(ens.q) == {"all"} and not any(v["own_thresholds"] for v in ens.group_support.values())
    ens.calibrate(xs, y.numpy(), groups=groups, patients=pid, min_patients=1, min_per_class=5)
    assert all(v["own_thresholds"] for v in ens.group_support.values())
    r = ens.predict(xs, groups=groups, progression=True)
    assert r["progression"].shape == (len(y), 6) and np.allclose(r["progression"].sum(1), 1, atol=1e-5)


def test_progression_summary():
    s = progression_summary([0.5, 0.2, 0.1, 0.1, 0.05, 0.05])
    assert s["band"] == "under 2 h" and abs(s["p_within_6h"] - 0.8) < 1e-9 and abs(s["median_h"] - 2.0) < 1e-9


def test_settings_file_overrides(tmp_path, monkeypatch):
    import prodrome.config as cfg
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"SQI_REJECT": 0.6}))
    monkeypatch.setenv("PRODROME_SETTINGS", str(f))
    old = cfg.SQI_REJECT
    try:
        assert cfg._load_settings() == {"SQI_REJECT": 0.6} and cfg.SQI_REJECT == 0.6
        f.write_text(json.dumps({"NOT_A_SETTING": 1}))
        with pytest.raises(KeyError):
            cfg._load_settings()
    finally:
        cfg.SQI_REJECT = old


@pytest.mark.skipif(importlib.util.find_spec("onnxruntime") is None, reason="onnxruntime not installed")
def test_onnx_export_matches_pytorch(tmp_path):
    from prodrome.edge import export, check
    m = ProdromeTransformer(d=16, layers=1).eval()
    path = export(m, str(tmp_path / "m.onnx"))
    assert check(m, path) < 1e-4


def test_live_endpoint_reads_latest_session(tmp_path, monkeypatch):
    pytest.importorskip("sklearn")
    import prodrome.server as srv
    if not (srv.RESULTS / "results.json").exists():
        pytest.skip("no trained model")
    log = tmp_path / "gateway.jsonl"
    rec = lambda e, risk: {"epoch": e, "t_hours": e / 12, "features": {"hr": 80}, "sqi": {}, "z": {}, "cusum": 0,
                           "risk": risk, "spread": 0.01, "status": "ok", "received_at": 1000 + e}
    lines = [rec(0, None), rec(1, 0.1), rec(0, None), rec(1, 0.2), rec(2, 0.3)]          # two sessions
    log.write_text("\n".join(json.dumps(x) for x in lines) + "\n{partial")
    monkeypatch.setattr(srv, "LIVE", log)
    out = srv.live()
    assert len(out["records"]) == 3 and out["records"][-1]["risk"] == 0.3 and out["info"]["live"]
