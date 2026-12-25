"""Accounts, roles, the access record, encryption, extra live beds, baseline restart, model versions and table tests."""
import http.client
import json
import ssl
import threading
import time

import numpy as np
import pytest

from prodrome import access, outputs, server, vault
from prodrome.config import BASE_FEATURES
from prodrome.gateway import NOT_IN_KIT, Gateway, load_ensemble, load_policy
from prodrome.research import datacheck, engine as E, experiments as X, lab

PW = "a-long-test-password"


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_LAB", str(tmp_path / "lab"))
    monkeypatch.delenv("PRODROME_PASSPHRASE", raising=False)
    monkeypatch.setattr(server, "LIVE", tmp_path / "rec" / "gateway.jsonl")
    monkeypatch.setattr(server, "_live", server.LiveReader())
    monkeypatch.setattr(server, "_others", {})
    (tmp_path / "rec").mkdir()
    access._sessions.clear()
    access._fails.clear()
    access._seen.clear()


@pytest.fixture
def web():
    h = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=h.serve_forever, daemon=True).start()
    yield h
    h.shutdown()
    h.server_close()


def ask(h, path, body=None, cookie="", ctx=None):
    port = h.server_address[1]
    c = http.client.HTTPSConnection("127.0.0.1", port, timeout=60, context=ctx) if ctx else http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    head = {"Cookie": cookie}
    if body is not None:
        head["Content-Type"] = "application/json"
    c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), head)
    r = c.getresponse()
    data = r.read()
    out = r.status, (json.loads(data) if data and "json" in (r.getheader("Content-Type") or "") else data), r
    c.close()
    return out


def sign_in(h, name, ctx=None):
    code, _, r = ask(h, "/api/login", {"name": name, "password": PW}, ctx=ctx)
    assert code == 200
    return r.getheader("Set-Cookie")


# ------------------------------------------------------------------ accounts
def test_without_accounts_nothing_changes(web):
    assert ask(web, "/app")[0] == 200 and ask(web, "/api/health")[0] == 200


def test_every_page_and_request_needs_signing_in(web):
    access.add("boss", PW, "admin")
    for p in server.PAGES:
        if p not in server.Handler.OPEN:
            code, _, r = ask(web, p)
            assert code == 303 and r.getheader("Location") == "/login", p
    for p in list(server.Handler.GET) + list(server.Handler.QUERY) + ["/api/lab/security", "/api/lab/experiments"]:
        assert ask(web, p)[0] == 401, p
    for p in list(server.Handler.POST) + ["/api/lab/run", "/api/lab/delete_all"]:
        assert ask(web, p, {})[0] == 401, p
    assert ask(web, "/login")[0] == 200 and ask(web, "/app.css")[0] == 200
    assert ask(web, "/api/login", {"name": "boss", "password": "wrong"})[0] == 400
    set_cookie = sign_in(web, "boss")
    assert "HttpOnly" in set_cookie and "SameSite=Strict" in set_cookie
    cookie = set_cookie.split(";")[0]
    assert ask(web, "/api/health", cookie=cookie)[0] == 200
    assert ask(web, "/api/logout", {}, cookie)[0] == 200
    assert ask(web, "/api/health", cookie=cookie)[0] == 401


def test_roles_limit_what_people_can_do(web):
    access.add("boss", PW, "admin")
    for r in ("viewer", "care", "researcher"):
        access.add(r, PW, r)
    c = {n: sign_in(web, n).split(";")[0] for n in ("boss", "viewer", "care", "researcher")}
    assert ask(web, "/api/lab/note", {"title": "x"}, c["viewer"])[0] == 403
    assert ask(web, "/api/lab/note", {"title": "x"}, c["care"])[0] == 403
    assert ask(web, "/api/lab/note", {"title": "x"}, c["researcher"])[0] == 200
    assert ask(web, "/api/lab/delete_all", {"confirm": "delete"}, c["researcher"])[0] == 403
    assert ask(web, "/api/lab/baseline_reset", {}, c["researcher"])[0] == 403
    assert ask(web, "/api/lab/baseline_reset", {}, c["care"])[0] == 400          # allowed, but there is no live bed
    assert "people" not in ask(web, "/api/lab/security", cookie=c["viewer"])[1]
    s = ask(web, "/api/lab/security", cookie=c["boss"])[1]
    assert len(s["people"]) == 4 and any(e["what"] == "refused" and e["who"] == "viewer" for e in s["entries"])
    assert PW not in json.dumps(s) and "hash" not in s["people"][0]


def test_every_request_that_changes_something_has_a_role():
    free = {"post simulate", "post investigate", "post command", "post check"}         # these only work something out
    reads = {"get backup"}                                                                       # a read, but it holds every note and experiment
    assert {r for r in lab.ROUTES if r.startswith("post ")} | reads == set(lab.NEEDS) | free


def test_passwords_sessions_and_the_last_admin(monkeypatch):
    with pytest.raises(ValueError):
        access.add("first", PW, "viewer")
    with pytest.raises(ValueError):
        access.add("boss", "short", "admin")
    access.add("boss", PW, "admin")
    assert PW not in (lab.folder() / "accounts.json").read_text()
    access.add("vi", PW, "viewer")
    with pytest.raises(ValueError):
        access.remove("boss")
    with pytest.raises(ValueError):
        access.add("boss", PW, "viewer")
    t = access.sign_in("boss", PW)
    now = time.time()
    monkeypatch.setattr(access.time, "time", lambda: now + access.IDLE_MIN * 60 + 5)
    w = access.who(t)
    assert w["idle"] and w["role"] == "viewer"                                   # still shows the bed, can't change anything
    access.touch(t)
    assert access.who(t)["role"] == "viewer"                                     # until they sign in again
    monkeypatch.setattr(access.time, "time", lambda: now + access.SESSION_H * 3600 + 5)
    assert access.who(t) is None
    monkeypatch.setattr(access.time, "time", lambda: now)
    t = access.sign_in("vi", PW)
    access.add("vi", PW + "2", "viewer")
    assert access.who(t) is None                                                 # a new password ends old sessions
    for _ in range(access.TRIES):
        with pytest.raises(ValueError, match="wrong"):
            access.sign_in("vi", "no")
    with pytest.raises(ValueError, match="Too many"):
        access.sign_in("vi", PW + "2")


def test_access_record_shows_a_change():
    for i in range(4):
        access.record("someone", "did thing %d" % i)
    assert access.verify() == {"ok": True, "lines": 4, "bad_line": None}
    p = lab.folder() / "access.jsonl"
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines[:1] + lines[2:]) + "\n")
    assert access.verify()["bad_line"] == 2
    p.write_text("\n".join([lines[0], lines[1].replace("someone", "nobody")] + lines[2:]) + "\n")
    assert access.verify()["bad_line"] == 2


def test_https_works_and_marks_cookies_secure(web):
    pytest.importorskip("cryptography")
    crt, key = access.certificate()
    web.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    web.tls.load_cert_chain(crt, key)
    ctx = ssl.create_default_context(cafile=crt)                                 # checks the certificate and the address
    access.add("boss", PW, "admin")
    assert "; Secure" in sign_in(web, "boss", ctx)
    assert ask(web, "/login", ctx=ctx)[0] == 200
    with pytest.raises((OSError, http.client.HTTPException)):
        ask(web, "/login")


# ------------------------------------------------------------------ encryption
def test_encryption_round_trip_and_wrong_passphrase(monkeypatch):
    pytest.importorskip("cryptography")
    lab.note({"title": "written before"})
    access.record("a", "before")
    monkeypatch.setenv("PRODROME_PASSPHRASE", "correct horse battery")
    lab.seal_old()
    lab.note({"title": "written after"})
    access.record("a", "after")
    for f in ("notebook.json", "access.jsonl"):
        assert "before" not in (lab.folder() / f).read_text() and "after" not in (lab.folder() / f).read_text()
    assert len(lab.notes()["entries"]) == 2 and access.verify()["ok"]
    monkeypatch.setenv("PRODROME_PASSPHRASE", "not the right one")
    with pytest.raises(vault.Locked):
        lab.notes()
    monkeypatch.delenv("PRODROME_PASSPHRASE")
    with pytest.raises(vault.Locked):
        lab.notes()


# ------------------------------------------------------------------ live beds
def feed(gw_or_sink, n, **kw):
    c = E.cohort(4242, 1, 24, sepsis_rate=0.0, kit=True)
    return [{f: float(c.X[0, t, i]) for i, f in enumerate(BASE_FEATURES) if f not in NOT_IN_KIT and np.isfinite(c.X[0, t, i])} for t in range(n)]


def sink(path, monkeypatch, n=30, start=0):
    s = outputs.ModelSink("results", str(path), period_s=300, simulated=True)
    q = {"pulse": 1.0, "temp": 1.0, "breath": 1.0}
    monkeypatch.setattr(s.gw, "ingest_window", lambda w: s.gw.ingest_features(w["f"], q))
    for f in feed(None, n)[start:]:
        s({"f": f, "received_at": time.time()})
    return s


def test_two_live_beds_linked_records_and_restart(monkeypatch):
    d = server.LIVE.parent
    a = sink(d / "gateway.jsonl", monkeypatch)
    b = sink(d / "gateway-2.jsonl", monkeypatch, 20)
    assert server.live_beds() == ["", "2"]
    assert len(server.live({"bed": "2"})["records"]) == 20 and len(server.live()["records"]) == 30
    with pytest.raises(server.BadRequest):
        server.live({"bed": "../../secret"})
    assert outputs.verify_chain(str(d / "gateway.jsonl"))["ok"]
    assert a.last["status"] != "warming up"
    assert server.reset_baseline("") == {"ok": True}
    f = feed(None, 32)
    a({"f": f[30], "received_at": time.time()})
    assert a.last["status"] == "warming up" and not (d / "gateway.jsonl.reset").exists()
    assert json.loads((d / "gateway.jsonl").read_text().splitlines()[-1])["baseline_reset"] is True
    assert b.last["status"] != "warming up"                                      # the other bed isn't touched
    a.last["status"] = "ALERT"
    (d / "gateway.jsonl.reset").write_text("x")
    a({"f": f[31], "received_at": time.time()})
    assert a.gw.since == 30                                                      # refused on ALERT
    for s in (a, b):
        s.out.close()
    lines = (d / "gateway.jsonl").read_text().splitlines()
    (d / "gateway.jsonl").write_text("\n".join(lines[:5] + lines[6:]) + "\n")
    assert outputs.verify_chain(str(d / "gateway.jsonl"))["bad_line"] == 6
    again = sink(d / "gateway-2.jsonl", monkeypatch, 3)                          # a restarted recorder carries the links on
    again.out.close()
    assert outputs.verify_chain(str(d / "gateway-2.jsonl")) == {"ok": True, "lines": 23, "bad_line": None, "older": 0}


def test_restarted_baseline_equals_a_fresh_one():
    ens, pol = load_ensemble("results/prodrome_ensemble.pt"), load_policy("results")
    f, q = feed(None, 60), {"pulse": 1.0, "temp": 1.0, "breath": 1.0}
    old, new = Gateway(ens, pol), Gateway(ens, pol)
    for x in f[:30]:
        old.ingest_features(x, q)
    old.reset_baseline()
    for x in f[30:]:
        r1, r2 = old.ingest_features(x, q), new.ingest_features(x, q)
        assert (r1.get("risk") is None) == (r2.get("risk") is None)
        if r1.get("risk") is not None:
            assert r1["risk"] == pytest.approx(r2["risk"], abs=1e-6)


def test_encrypted_live_bed(monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setenv("PRODROME_PASSPHRASE", "correct horse battery")
    s = sink(server.LIVE, monkeypatch, 15)
    s.out.close()
    assert "risk" not in server.LIVE.read_text()
    assert len(server.live()["records"]) == 15 and outputs.verify_chain(str(server.LIVE))["ok"]
    monkeypatch.delenv("PRODROME_PASSPHRASE")
    monkeypatch.setattr(server, "_live", server.LiveReader())
    assert server.live()["records"] == [] and server.status()["live"] == "locked"


def test_paired_bed_is_encrypted_and_viewers_cannot_type(web, tmp_path, monkeypatch):
    from prodrome.live_bed import LiveBed
    for name, role in (("boss", "admin"), ("nurse", "care"), ("guest", "viewer")):
        access.add(name, PW, role)
    typed = {"vital": "spo2", "value": 97, "minutes_ago": 0}
    assert ask(web, "/api/typed", typed, sign_in(web, "guest"))[0] == 403
    assert ask(web, "/api/typed", typed, sign_in(web, "nurse"))[0] == 400            # allowed, but there is no live bed
    pytest.importorskip("cryptography")
    monkeypatch.setenv("PRODROME_PASSPHRASE", "correct horse battery")
    p, msg = tmp_path / "paired" / "live_bed.jsonl", {"session": "s1", "now_s": 0.0, "sensors": ["camera"], "simulated": False,
                                                      "readings": [{"n": 0, "t_s": 0.0, "hr": 75.0, "rr": 15.0}]}
    LiveBed(p, {}).receive(msg)
    assert "readings" not in p.read_text() and LiveBed(p, {}).start is not None
    with open(str(p), "a") as f:
        f.write(p.read_text()[:40])                                                 # cut short by a crash
    assert LiveBed(p, {}).start is not None
    monkeypatch.delenv("PRODROME_PASSPHRASE")
    with pytest.raises(vault.Locked):
        LiveBed(p, {})


def test_cutoff_with_equal_scores():
    y, p = np.array([0] * 90 + [1] * 10), np.array([.1] * 90 + [.9] * 10)
    assert datacheck._cutoff(y, p) == .9
    assert (datacheck._cutoff(y, np.full(100, .5)) > .5)


def test_raw_recordings_are_encrypted_and_can_be_opened(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setenv("PRODROME_PASSPHRASE", "correct horse battery")
    d = tmp_path / "raw"
    key = outputs.RAW_KEYS[0]
    s = outputs.RecordSink(str(d))
    s({"received_at": time.time(), key: np.arange(50.0)})
    s.index.close()
    f = next(d.glob("*.sealed"))
    assert not list(d.glob("*.npz")) and b"PK" != f.read_bytes()[:2] and "received_at" not in (d / "index.jsonl").read_text()
    access.main(["unlock", str(f)])
    assert np.array_equal(np.load(str(f)[:-7])[key], np.arange(50.0))
    from prodrome import study
    line = {"t": 1.0, "features": {"hr": 70}, "sqi": {}, "lost_packets": 0}
    (d / "features.jsonl").write_text(vault.seal(json.dumps(line)) + "\n")
    assert study.load_features(str(d / "features.jsonl"))[0]["features"]["hr"] == 70


def test_accounts_from_the_page(web, monkeypatch):
    first = {"name": "boss", "role": "admin", "password": PW}
    monkeypatch.setitem(server._state, "network", True)
    assert ask(web, "/api/lab/account", first)[0] == 400                         # a stranger on the network can't claim it
    monkeypatch.setitem(server._state, "network", False)
    assert ask(web, "/api/lab/account", first)[0] == 200
    assert ask(web, "/api/lab/account", first)[0] == 401
    boss = sign_in(web, "boss").split(";")[0]
    assert ask(web, "/api/lab/account", {"name": "rita", "role": "researcher", "password": PW}, boss)[0] == 200
    rita = sign_in(web, "rita").split(";")[0]
    assert ask(web, "/api/lab/account", {"name": "rita", "role": "admin", "password": PW}, rita)[0] == 403
    assert ask(web, "/api/lab/run", {"kind": "train"}, rita)[0] == 403
    assert ask(web, "/api/lab/account", {"name": "boss", "remove": True}, boss)[0] == 400
    assert ask(web, "/api/lab/account", {"name": "rita", "remove": True}, boss)[0] == 200
    assert ask(web, "/api/health", cookie=rita)[0] == 401
    assert PW not in json.dumps(access.entries())


def test_live_beds_are_checked_by_themselves(monkeypatch):
    s = sink(server.LIVE, monkeypatch, 100)
    s.out.close()
    monkeypatch.setattr(lab, "_drifts", {})
    monkeypatch.setattr(X, "live_drift", lambda f, s=None: {"rows": [{"name": "Heart rate", "flag": True}], "flagged": 1, "advice": ""})
    lab.watch_live()
    lab.watch_live()
    assert sum("looks unusual" in e["what"] for e in lab.read_log()) == 1
    assert lab.command({"at": 20})["beds"][-1]["drift"] == ["Heart rate"]


def test_live_drift_flags_strange_readings():
    camera = [{k: v for k, v in x.items() if k not in X.PULSE_BOARD} for x in feed(None, 144)]
    assert not {r["feature"] for r in X.live_drift(camera, ["camera", "t_core"])["rows"]} & set(X.PULSE_BOARD)
    ok = X.live_drift(feed(None, 144))
    odd = [dict(x, hr=170.0) for x in feed(None, 144)]
    bad = X.live_drift(odd)
    assert next(r for r in bad["rows"] if r["feature"] == "hr")["flag"] and bad["flagged"] >= ok["flagged"]


# ------------------------------------------------------------------ versions, keeping, tables
def test_model_versions_and_going_back(monkeypatch):
    server._load()
    start = server.RESULTS
    monkeypatch.setattr(lab, "_home_results", [None])
    m = lab.model_save({"note": "the first"})
    i = m["in_use"]
    assert m["saved"]
    assert lab.model_use({"id": i})["in_use"] == i and server.RESULTS != start
    assert lab.model_use({"id": "start"})["started_with"] and server.RESULTS == start
    with open(str(lab._models() / i / "results.json"), "a") as f:
        f.write(" ")
    with open(str(lab._models() / i / "prodrome_ensemble.pt"), "ab") as f:
        f.write(b"x")
    with pytest.raises(lab.Problem):
        lab.model_use({"id": i})
    for bad in ("../results", "", "0" * 16):
        with pytest.raises(lab.Problem):
            lab.model_use({"id": bad})


def test_nothing_is_deleted_until_someone_chooses():
    import os
    d = lab.folder() / "experiments"
    d.mkdir(exist_ok=True)
    for n, days in (("old", 40), ("new", 1)):
        (d / (n + ".json")).write_text("{}")
        os.utime(str(d / (n + ".json")), (time.time() - days * 86400,) * 2)
    assert lab.expire() == 0
    assert lab.set_retention({"experiments": 30, "live": 0}) == {"would_delete": 1} and (d / "old.json").exists()
    assert lab.set_retention({"experiments": 30, "live": 0, "confirm": True}) == {"deleted": 1}
    assert not (d / "old.json").exists() and (d / "new.json").exists()


def table(n=80, name="label"):
    rng, rows = np.random.default_rng(1), []
    for p in range(n):
        sick = p % 3 == 0
        for t in range(12):
            on = sick and t >= 5
            rows.append({"patient": "p%d" % p, "hour": t, "hr": 80 + 30 * on + rng.normal(0, 6), "resp_rate": 16 + 6 * on + rng.normal(0, 2),
                         "spo2": 97 - 2 * on, "temp": 36.9 + on, name: int(on)})
    return list(rows[0]), rows


def test_table_gets_simple_models_only_and_challenge_files_are_refused():
    cols, rows = table()
    r = datacheck.evaluate(cols, rows)
    assert [m["label"] for m in r["models"]] == ["NEWS2, from these vital signs only", "Logistic regression", "Gradient boosting"]
    assert r["models"][1]["metrics"]["auroc"][0] > .85 and sum(r["patients"].values()) == 80
    assert all(m["metrics"]["specificity"][0] > .8 for m in r["models"])
    with pytest.raises(ValueError, match="locked"):
        datacheck.evaluate(cols + ["ICULOS"], rows)
    with pytest.raises(ValueError, match="locked"):
        datacheck.evaluate(*table(name="SepsisLabel"))
    with pytest.raises(ValueError, match="40"):
        datacheck.evaluate(*table(20))


def test_parquet_from_the_page():
    pd = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    import base64
    import io
    cols, rows = table(4)
    f = io.BytesIO()
    pd.DataFrame(rows).to_parquet(f)
    assert lab.check({"format": "parquet", "text": base64.b64encode(f.getvalue()).decode()})["patients"] == 4
    with pytest.raises(lab.Problem):
        lab.check({"format": "parquet", "text": "bm90IHBhcnF1ZXQ="})


def test_power_reading(tmp_path):
    assert lab.power(str(tmp_path / "none")) is None
    p = tmp_path / "bus" / "i2c" / "drivers" / "ina3221x" / "6-0040" / "iio:device0"
    if __import__("os").name == "nt":                                            # Windows can't have ":" in a name
        p = tmp_path / "class" / "hwmon" / "hwmon0"
        p.mkdir(parents=True)
        (p / "power1_input").write_text("4200000")
    else:
        p.mkdir(parents=True)
        (p / "in_power0_input").write_text("4200")
    assert lab.power(str(tmp_path)) == 4200


def test_removed_ingredients_are_really_gone():
    c = E.cohort(4243, 4, 24, kit=True)
    xs = E.windows(c, 12, 6)[0]
    assert float(X._without(xs, "no_pulse")["pulse"].abs().sum()) == 0 and float(xs["pulse"].abs().sum()) > 0
    from prodrome.research.lab import clean_config
    assert clean_config({"ablations": ["no_personal"]}, "retrain")["patients"] == 80


def test_encryption_can_be_first_used_by_many_requests_at_once(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    from concurrent.futures import ThreadPoolExecutor
    from prodrome import vault
    monkeypatch.setenv("PRODROME_LAB", str(tmp_path))
    monkeypatch.setenv("PRODROME_PASSPHRASE", "a long test passphrase")
    monkeypatch.setattr(vault, "_keys", {})
    with ThreadPoolExecutor(12) as pool:
        lines = list(pool.map(vault.seal, ["reading %d" % i for i in range(12)]))
    assert all(vault.sealed(x) for x in lines)
