"""Real ICU records in the dashboard: only allowed patients open, and the numbers are right. Every record here is made up."""
import http.client
import json
import threading
from pathlib import Path

import pytest

from prodrome import records as R
from prodrome.phase3 import split

HEAD = "HR|O2Sat|Temp|SBP|Resp|FiO2|WBC|Age|Gender|ICULOS|SepsisLabel\n"


def psv(path, onset=None, hours=24, row=None):
    out = []
    for h in range(1, hours + 1):
        sick = bool(onset and h >= onset - 4)
        out.append((row or "%d|%d|37.0|%d|%d|NaN|8.0" % ((125, 91, 95, 26) if sick else (75, 98, 120, 15)))
                   + "|60|1|%d|%d" % (h, bool(onset and h >= onset - 6)))
    path.write_text(HEAD + "\n".join(out) + "\n")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Hospital A: 1 septic, 1 with few vital signs, 14 without sepsis. Hospital B: 1. Then 1 locked final-test patient."""
    root = tmp_path / "challenge2019"
    for h in "AB":
        (root / ("training_set" + h)).mkdir(parents=True)
    psv(root / "training_setA" / "p000001.psv", onset=20)
    psv(root / "training_setA" / "p000002.psv", row="130|NaN|NaN|80|NaN|NaN|NaN")
    never = ["p%06d" % i for i in range(3, 17)]
    for i in never:
        psv(root / "training_setA" / (i + ".psv"))
    psv(root / "training_setB" / "p100001.psv")
    psv(root / "training_setA" / "p000099.psv", onset=20)
    parts = {"train": ["p000001", "p000002", "p100001"] + never, "val": [], "final_test": ["p000099"]}
    lists = root / split.FOLDER
    lists.mkdir()
    for p, ids in parts.items():
        (lists / (p + ".txt")).write_text("\n".join(ids))
    rows = ["p000001,A,septic", "p100001,B,never", "p000099,A,septic"] + [i + ",A,never" for i in ["p000002"] + never]
    (lists / "survey.csv").write_text("id,hospital,status\n" + "\n".join(rows) + "\n")
    sums = tmp_path / "split.json"
    sums.write_text(json.dumps({"parts": {p: {"sha256": split.checksum(ids)} for p, ids in parts.items()}}))
    monkeypatch.setattr(split, "CHECKSUMS", sums)
    monkeypatch.setenv("PRODROME_DATA", str(tmp_path))
    R._cache.clear()
    yield root
    R._cache.clear()


def test_listing_filters_and_pages(world):
    a = R.listing("c2019")
    assert a["counts"] == {"septic": 1, "late": 0, "never": 16} and a["total"] == 17 and a["pages"] == 2
    b = R.listing("c2019", page=99)                                    # past the end: the last page
    assert b["page"] == 1 and len({r["id"] for r in a["records"] + b["records"]}) == 17
    assert [r["id"] for r in R.listing("c2019", outcome="septic")["records"]] == ["p000001"]
    assert [r["id"] for r in R.listing("c2019", hospital="B")["records"]] == ["p100001"]


def test_a_record_has_its_onset_readings_and_scores(world):
    r = R.record("c2019", "p000001")
    assert 19 <= r["onset"] <= 20 and r["outcome"] == "septic" and len(r["series"]["hr"]) == 24
    assert r["first_news2"] is not None and r["first_news2"] < r["onset"]
    assert "risk" not in r and "risk" not in R.listing("c2019")["records"][0]          # no Prodrome score for real patients


def test_no_score_from_too_few_vital_signs(world):
    r = R.record("c2019", "p000002")
    assert r["scores"] == [] and r["first_news2"] is None


@pytest.mark.parametrize("bad", ["p000099", "p999999", "", "../challenge2019/training_setA/p000099"])
def test_final_test_and_unknown_patients_never_open(world, bad):
    with pytest.raises(KeyError):
        R.record("c2019", bad)
    listed = {r["id"] for p in (0, 1) for r in R.listing("c2019", page=p)["records"]}
    assert "p000099" not in listed


@pytest.mark.parametrize("damage", ["changed", "missing", "overlap"])
def test_nothing_is_shown_unless_the_patient_lists_check_out(world, damage):
    lists = world / split.FOLDER
    if damage == "changed":
        (lists / "train.txt").write_text("p000001\np000099")
    elif damage == "missing":
        (lists / "final_test.txt").unlink()
    else:                                                               # checksums agree, but a locked patient is in training
        ids = ["p000001", "p000099"]
        (lists / "train.txt").write_text("\n".join(ids))
        info = json.loads(split.CHECKSUMS.read_text())
        info["parts"]["train"]["sha256"] = split.checksum(ids)
        split.CHECKSUMS.write_text(json.dumps(info))
    with pytest.raises(R.Unavailable):
        R.listing("c2019")


def test_missing_datasets_say_so(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_DATA", str(tmp_path / "nothing"))
    assert R.available() == {"c2019": False, "eicu": False}
    for source in ("c2019", "eicu", "other"):
        with pytest.raises(R.Unavailable):
            R.listing(source)


@pytest.fixture
def ask(monkeypatch):
    if not Path("results/prodrome_ensemble.pt").exists():
        pytest.skip("train first")
    from prodrome import server
    srv = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(path, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=60)
        c.request("GET", path, headers=headers or {})
        r = c.getresponse()
        body = r.read()
        return r.status, r.getheader("Content-Type"), body
    get.srv = srv
    yield get
    srv.shutdown()
    srv.server_close()


def test_the_web_api_serves_records_and_refuses_locked_ones(world, ask):
    code, _, body = ask("/api/records?source=c2019&outcome=septic")
    assert code == 200 and json.loads(body)["total"] == 1
    assert ask("/api/record?source=c2019&id=p000001")[0] == 200
    for q in ("id=p000099", "id=nope", "", "source=other&id=p000001"):
        assert ask("/api/record?" + q)[0] == 400
    assert ask("/api/records?page=abc")[0] in (200, 400)


def test_the_web_api_explains_missing_data(ask, tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_DATA", str(tmp_path / "nothing"))
    code, _, body = ask("/api/records")
    assert code == 200 and "isn't on this computer" in json.loads(body)["unavailable"]


def test_code_is_kept_by_the_browser_but_pages_and_answers_never_are(ask):
    def head(path, **h):
        c = http.client.HTTPConnection("127.0.0.1", ask.srv.server_address[1], timeout=60)
        c.request("GET", path, headers=h)
        r = c.getresponse()
        return r.status, r.getheader("Cache-Control"), r.getheader("ETag"), r.read()
    for path in ("/app.js", "/home/hand.bin", "/fonts/Archivo-Variable.woff2"):
        code, keep, tag, body = head(path)
        assert (code, keep) == (200, "no-cache") and tag and body
        assert head(path, **{"If-None-Match": tag}) == (304, "no-cache", tag, b"")
        assert head(path, **{"If-None-Match": '"old"'})[0] == 200                  # a new version is fetched at once
    for path in ("/", "/app", "/lab", "/si", "/about", "/api/team", "/team/hari", "/api/si/forest", "/login", "/api/status", "/api/live"):
        assert head(path)[1:3] == ("no-store", None), path


def test_status_and_page_files(ask):
    s = json.loads(ask("/api/status")[2])
    assert s["members"] >= 1 and s["uptime_s"] >= 0 and set(s["records"]) == {"c2019", "eicu"}
    assert s["trained_on"] == "simulated patients" and s["live"] in ("none", "stale", "on")
    for path, kind in (("/", "text/html"), ("/app", "text/html"), ("/home/home.js", "text/javascript"), ("/home/home.css", "text/css"), ("/home/hand.bin", "application/octet-stream"), ("/home/hand-phone.bin", "application/octet-stream"), ("/home/hand-solid.bin", "application/octet-stream"), ("/app.css", "text/css"), ("/app.js", "text/javascript")):
        code, ctype, body = ask(path)
        assert code == 200 and ctype.startswith(kind) and len(body) > 1000
    for path in ("/server.py", "/../server.py", "/ui/app.js", "/app.js/..", "/%2e%2e/server.py"):
        assert ask(path)[0] == 404


def test_other_devices_need_the_key_for_records_too(ask):
    ask.srv.key = "test-key"
    for path in ("/app.js", "/api/records", "/api/record?id=p000001", "/api/status"):
        assert ask(path)[0] == 401


def test_an_opened_demo_pack_never_hides_the_full_dataset(tmp_path, monkeypatch):
    home, project = tmp_path / "home", tmp_path / "project"
    monkeypatch.delenv("PRODROME_DATA", raising=False)
    monkeypatch.setattr(R.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(R, "PROJECT_DATA", project)
    usual = home / "prodrome-local" / "data" / "raw"
    assert R.data_dir() == usual
    (project / "challenge2019").mkdir(parents=True)
    assert R.data_dir() == project
    (usual / "ward_pack").mkdir(parents=True)
    assert R.data_dir() == project                       # the pack alone doesn't count
    (usual / "challenge2019").mkdir()
    assert R.data_dir() == usual


def test_a_slow_first_read_never_holds_up_the_other_dataset(monkeypatch, tmp_path):
    import threading
    go, seen = threading.Event(), []
    monkeypatch.setattr(R, "_cache", {})
    monkeypatch.setattr(R, "_early", threading.Event())
    monkeypatch.setattr(R, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(R, "available", lambda: {"c2019": True, "eicu": True})
    monkeypatch.setattr(R, "_challenge", lambda root: {"a": {}})
    monkeypatch.setattr(R, "_eicu", lambda root: (seen.append(1), go.wait(20), {"b": {}})[2])
    R.read_ahead("c2019")
    R.read_ahead("c2019")                                   # asked again: still one read
    got = []
    t = threading.Thread(target=lambda: got.append(R._rows("c2019")), daemon=True)
    t.start()
    t.join(5)
    assert got == [{"a": {}}]                               # answered while eICU was still being read
    go.set()
    assert R._rows("eicu") == {"b": {}} and seen == [1]
