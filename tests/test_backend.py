"""Live timing, one-board temperature, and the web server's handling of bad or hostile requests."""
import http.client
import json
import threading
import time
from pathlib import Path

import pytest

from prodrome.config import recordings_dir
from prodrome.outputs import EpochAggregator
from prodrome.protocol import quality_penalty
from prodrome.signals import extract_features
from prodrome.simulate import simulate_window

CH = ["ecg", "ppg_ir", "ppg_red", "acc_x", "acc_y", "acc_z", "t_core", "t_periph"]
GOOD = {"pulse": 1.0, "temp": 1.0, "breath": 1.0}


def wired(seed=0, missing=("ecg", "t_periph")):
    w = simulate_window(seed=seed)
    w.update(missing=list(missing), lost_packets=0, status=None, closed_by="wired",
             channel_loss={c: 1.0 if c in missing else 0.0 for c in CH})
    for c in missing:
        w[c] = w[c] * 0
    return w


# ------------------------------------------------------------------ sensors
def test_one_temperature_board_is_enough():
    w = wired()
    f, q = extract_features(w)
    assert q["temp"] * quality_penalty(w)["temp"] == 1.0
    assert "t_core" in f and "t_periph" not in f and "t_gradient" not in f


def test_missing_core_temperature_is_still_rejected():
    w = wired(missing=("t_core",))
    assert extract_features(w)[1]["temp"] * quality_penalty(w)["temp"] == 0.0


# ------------------------------------------------------------------ 30 s windows -> 5 min epochs
@pytest.mark.parametrize("step", [30.0, 30.2, 31.5])
def test_continuous_windows_keep_real_time(step):
    agg, epochs = EpochAggregator(30), 0
    n = int(3600 / step)
    for i in range(n):
        epochs += len(agg.add({"hr": 70.0}, GOOD, 1000 + step * i)[1])
    assert epochs in (11, 12)                                    # one hour, not ten


def test_epoch_uses_best_quality_window_per_sensor():
    agg, done = EpochAggregator(30), []
    for i in range(10):
        q = dict(GOOD, pulse=0.9 if i == 3 else 0.2)
        done += agg.add({"hr": 60.0 + i, "t_core": 36.0 + i / 10}, q, 30.0 * i)[1]
    (f, q), = done
    assert f["hr"] == 63 and q["pulse"] == 0.9 and f["t_core"] == pytest.approx(36.9)


def test_gap_becomes_empty_epochs_and_long_pause_restarts():
    agg = EpochAggregator(30)
    for i in range(10):
        agg.add({"hr": 70.0}, GOOD, 30.0 * i)
    restart, done = agg.add({"hr": 70.0}, GOOD, 1200.0)          # 15 minutes unplugged
    assert not restart and len(done) == 3 and all(q["pulse"] == 0 and not f for f, q in done)
    assert agg.add({"hr": 70.0}, GOOD, 1200.0 + 13 * 3600)[0]


# ------------------------------------------------------------------ server
if not Path("results/prodrome_ensemble.pt").exists():
    pytest.skip("train first", allow_module_level=True)
from prodrome import server as S                                 # noqa: E402


@pytest.fixture
def start():
    running = []

    def go(key=None):
        srv = S.Server(("127.0.0.1", 0), S.Handler)
        srv.key = key
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        running.append(srv)

        def ask(method, path, body=None, **headers):
            c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=60)
            c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
            r = c.getresponse()
            return r.status, r.read(), dict(r.getheaders())
        return ask
    yield go
    for srv in running:
        srv.shutdown()
        srv.server_close()


def test_bad_requests_get_400_not_a_crash(start):
    ask = start()
    for body in ("{bad", "[1]", '"x"', json.dumps({"name": "x" * 20000})):
        assert ask("POST", "/api/simulate", body)[0] == 400
    assert ask("GET", "/?x=1")[0] == 200 and ask("GET", "/nope")[0] == 404
    code, body, _ = ask("HEAD", "/")
    assert code == 200 and body == b""


def test_odd_values_fall_back_to_defaults():
    ov = S.overrides_from({"age": float("nan"), "copd": "false", "diabetes": "on"}, 36)
    assert ov["age"] == 60 and ov["copd"] is False and ov["diabetes"] is True


def test_internal_errors_are_not_leaked(start, monkeypatch):
    monkeypatch.setitem(S.Handler.POST, "/api/ward", lambda b: 1 / 0)
    code, body, _ = start()("POST", "/api/ward", "{}")
    assert code == 500 and b"division" not in body


def test_other_websites_are_refused(start):
    ask = start()
    assert ask("GET", "/api/live", Host="evil.example")[0] == 403
    assert ask("POST", "/api/ward", "{}", Origin="http://evil.example")[0] == 403


def test_network_mode_needs_the_key(start):
    ask = start(key="s3cret")
    assert ask("GET", "/api/live")[0] == 401 and ask("GET", "/?key=wrong")[0] == 401
    assert ask("POST", "/api/ward", "{}")[0] == 401
    code, _, h = ask("GET", "/?key=s3cret")
    assert code == 303 and "HttpOnly" in h["Set-Cookie"]
    assert ask("GET", "/api/live", Cookie=h["Set-Cookie"].split(";")[0])[0] == 200


def test_malformed_host_is_refused_cleanly(start):
    assert start()("GET", "/", Host="[")[0] == 400


@pytest.mark.parametrize("key", ["my key;12345", "k\u00e9ys-are-fun", "short", ""])
def test_unusable_access_keys_are_refused_at_start(key):
    with pytest.raises(SystemExit) as e:                         # these used to start, then lock everyone out
        S.main(["--host", "0.0.0.0", "--key", key])
    assert e.value.code == 2


def test_recordings_are_saved_outside_the_project_by_default(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.delenv("PRODROME_RECORDINGS", raising=False)
    assert root not in [Path(recordings_dir()).resolve()] + list(Path(recordings_dir()).resolve().parents)
    monkeypatch.setenv("PRODROME_RECORDINGS", str(tmp_path / "rec"))
    from prodrome.outputs import build_outputs
    for s in build_outputs(["record", "features"]):
        for v in vars(s).values():
            if hasattr(v, "close"):
                v.close()
    assert (tmp_path / "rec" / "features.jsonl").exists()


def test_live_flag_works_without_a_file_name(monkeypatch):
    class Fake:
        def __init__(self, *a): pass
        def serve_forever(self): pass
    monkeypatch.setattr(S, "Server", Fake)
    monkeypatch.setattr(S, "LIVE", S.LIVE)
    S.main(["--live"])
    assert S.LIVE == Path(recordings_dir()) / "gateway.jsonl"


def test_repeat_simulation_is_cached_and_identical():
    b = {"scenario": "sepsis", "hours": 16, "seed": 5}
    a = S.simulate(b)
    n = len(S._cache)
    t = time.time()
    assert S.simulate(b) == a and time.time() - t < 0.2 and len(S._cache) == n


def test_opening_a_ward_bed_reuses_its_simulation():
    bed = json.loads(json.dumps(S._clean(S.ward({"hours": 16}))))["beds"][0]
    n = len(S._cache)
    S.simulate(bed["params"])
    assert len(S._cache) == n


def rec(epoch, t, **kw):
    return json.dumps(dict({"epoch": epoch, "t_hours": epoch / 12, "features": {"hr": 70}, "sqi": {}, "z": {},
                            "cusum": 0, "status": "ok", "risk": 0.01, "received_at": t}, **kw)) + "\n"


def test_live_feed_follows_file_and_flags_lost_signal(tmp_path, monkeypatch):
    f, now = tmp_path / "gateway.jsonl", time.time()
    monkeypatch.setattr(S, "LIVE", f)
    assert S.live()["records"] == []
    f.write_text(rec(0, now - 330) + rec(1, now - 30))
    assert len(S.live()["records"]) == 2 and S.live()["info"]["stale"] is False
    with open(str(f), "a") as fh:
        fh.write(rec(2, now, partial=True) + rec(2, now)[:20])   # a line still being written
    r = S.live()["records"]
    assert len(r) == 3
    f.write_text(rec(0, now - 5000) + rec(1, now - 4700))        # shorter file; nothing for over an hour
    out = S.live()
    assert len(out["records"]) == 2 and out["info"]["stale"] is True
    with open(str(f), "a") as fh:
        fh.write(rec(0, now, partial=True))                      # recorder restarted
    assert len(S.live()["records"]) == 1


def test_model_clock_matches_real_time(tmp_path):
    from prodrome.outputs import ModelSink
    out = tmp_path / "g.jsonl"
    s = ModelSink("results", str(out), period_s=30)
    for i in range(20):                                          # ten minutes of 30 s windows
        s(dict(wired(i), received_at=1000 + 30.0 * i))
    lines = [json.loads(x) for x in out.read_text().splitlines()]
    assert s.gw.epoch == 2 and len(lines) == 20 and sum(not x.get("partial") for x in lines) == 2


def test_deeply_nested_json_is_refused_cleanly_and_the_server_carries_on(start):
    ask = start()
    for path in ("/api/simulate", "/api/lab/check", "/api/lab/restore"):
        assert ask("POST", path, "[" * 20000)[0] == 400, path
    assert ask("GET", "/app")[0] == 200


def test_pages_tell_the_browser_to_stay_on_this_computer(start):
    ask = start()
    for path in ("/", "/app", "/lab", "/si", "/about", "/login"):
        policy = ask("GET", path)[2]["Content-Security-Policy"]
        assert "default-src 'self'" in policy and "connect-src 'self'" in policy and "http" not in policy, path
