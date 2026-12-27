"""The research pages: runs, saved experiments, safety rules and reports."""
import json
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pytest

from prodrome import server
from prodrome.config import BASE_FEATURES, plausible
from prodrome.research import cli, datacheck, engine as E, experiments as X, lab

ROOT = Path(__file__).resolve().parents[1]
SMALL = {"patients": 20, "hours": 24, "interval": 30, "boot": 50, "seed": 8100}


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_LAB", str(tmp_path / "lab"))


def finish(j, limit=240):
    end = time.time() + limit
    while time.time() < end:
        s = next(q for q in lab.jobs()["jobs"] if q["id"] == j["id"])
        if s["state"] not in ("waiting", "running"):
            return s
        time.sleep(.1)
    raise AssertionError("the run took too long")


@pytest.fixture(scope="module")
def web():
    h = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=h.serve_forever, daemon=True).start()
    yield "http://127.0.0.1:%d" % h.server_port
    h.shutdown()


def call(url, body=None):
    r = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r) as f:
            return f.status, f.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def test_pages_and_requests(web):
    for p in ("/lab", "/lab.js", "/lab.css"):
        assert call(web + p)[0] == 200
    code, t = call(web + "/api/lab/overview")
    assert code == 200 and len(json.loads(t)["network"]["parameters"]) == 3
    code, t = call(web + "/api/lab/command", {})
    beds = json.loads(t)["beds"]
    assert code == 200 and len([b for b in beds if not b["live"]]) == 6
    assert call(web + "/api/lab/nothing")[0] == 400
    assert call(web + "/api/lab/experiment?id=../../etc")[0] == 400
    assert call(web + "/api/lab/check", {"text": "x" * 20000})[0] == 400          # over the usual limit, but read and refused with a reason


def test_ground_truth_is_not_an_input(monkeypatch):
    """The same readings with a different true sepsis hour must give exactly the same model inputs and answers."""
    st = server._load()
    ov = {"septic": True, "onset_hour": 18}
    a, ia, ka = E.run_patient(st["ens"], st["policy"], 24, 5, ov)
    real = E.simulate_cohort

    def lied_to(*x, **k):
        c = real(*x, **k)
        c.onset[:] = 12 * 6
        return c
    monkeypatch.setattr(E, "simulate_cohort", lied_to)
    b, ib, kb = E.run_patient(st["ens"], st["policy"], 24, 5, ov)
    assert ia["onset_hours"] != ib["onset_hours"]
    assert all(np.array_equal(ka["xs"][k], kb["xs"][k], equal_nan=True) for k in ka["xs"])
    assert [r["status"] for r in a] == [r["status"] for r in b]


def test_seeds_used_for_training_are_refused():
    for s in E.USED_SEEDS:
        with pytest.raises(lab.Problem):
            lab.clean_config({"seed": s})


def test_experiment_saves_and_reproduces():
    s = finish(lab.run({"kind": "compare", "name": "Small", "config": dict(SMALL, models=["prodrome", "news2", "logistic"], ablations=["no_temp"])}))
    assert s["state"] == "done", s["message"]
    e = lab.load(s["result"])
    m = e["results"]["models"]
    assert set(m) == {"prodrome", "news2", "logistic"} and e["versions"]["model"]
    v = m["prodrome"]["metrics"]["auroc"]
    assert v[1] <= v[0] <= v[2]
    assert finish(lab.run({"kind": "reproduce", "id": e["id"]}))["state"] == "done"
    assert lab.load(e["id"])["reproduced"][-1]["same"]
    before = lab.load(e["id"])["results"]
    lab.edit({"id": e["id"], "name": "Renamed", "results": {}, "config": {}})
    after = lab.load(e["id"])
    assert after["name"] == "Renamed" and after["results"] == before and after["history"][0]["before"] == "Small"
    assert "Practice patients made by computer" in lab.report({"id": e["id"]})["markdown"]
    d = cli.export(e["id"], lab.folder() / "out")
    assert (d / "metrics.csv").read_text().startswith("method,")
    lab.delete({"id": e["id"]})
    with pytest.raises(lab.Problem):
        lab.load(e["id"])


def test_a_run_can_be_stopped():
    j = lab.run({"kind": "stress", "config": dict(SMALL, stress=["missing", "noise"])})
    lab.stop(j)
    assert finish(j)["state"] == "stopped" and not lab.listing()["experiments"]


@pytest.mark.parametrize("kind", ["fairness", "drift", "montecarlo", "stress"])
def test_other_runs(kind):
    cfg = dict(SMALL, stress=["missing"], age_mean=80, variability=2)
    s = finish(lab.run({"kind": kind, "config": cfg, "scenario": {"trajectory": "rapid", "onset_hour": 12, "hours": 24}}))
    assert s["state"] == "done", s["message"]
    e = lab.load(s["result"])
    assert e["kind"] == kind and lab.report({"id": e["id"]})["markdown"]
    if kind == "drift":
        assert "retrain" in e["results"]["advice"].lower() or not e["results"]["worse"]


def test_psi_sees_a_shift_and_ignores_none():
    r = np.random.RandomState(0)
    a = r.normal(0, 1, 4000)
    assert X.psi(a, r.normal(0, 1, 4000)) < .05 < .25 < X.psi(a, r.normal(1, 1, 4000))


def test_explanation_adds_up():
    b = {"trajectory": "rapid", "onset_hour": 18, "hours": 24, "seed": 7}
    r = lab.investigate(dict(b, t=17))
    assert abs(r["nothing"] + sum(s["value"] for s in r["shapley"]) - r["risk"]) < 1e-3
    assert "Slow drift score" in [s["name"] for s in r["shapley"]]


def test_missing_sensor_never_hides_a_bed():
    beds = lab.command({"at": 20})["beds"]
    assert len(beds) >= 6
    beds = lab.command({})["beds"]
    ward = {b["bed"]: b for b in server.ward({"at": 25.8334})["beds"]}
    lost = [b for b in beds if b["missing"]]
    assert lost and not any(b["status"] == "ok" for b in lost)
    assert all(b["vitals"] == ward[b["bed"]]["vitals"] for b in beds if not b["live"])        # the same numbers as the Ward page


def test_impossible_readings_are_dropped():
    """The bedside gateway itself must not use, or show, a value that can't be real."""
    st = server._load()
    gw = E.Gateway(st["ens"], st["policy"])
    out = json.dumps(server._clean(gw.ingest_features({"hr": 900.0, "spo2": 97.0, "t_core": 5.0, "resp_rate": 16.0}, {"pulse": 1.0, "temp": 1.0, "breath": 1.0})), default=str)
    assert "900" not in out and "97.0" in out
    x = np.full(len(BASE_FEATURES), 97.0)
    x[BASE_FEATURES.index("hr")] = 900.0
    y = plausible(x)
    assert np.isnan(y[BASE_FEATURES.index("hr")]) and y[BASE_FEATURES.index("spo2")] == 97.0


def test_table_check():
    t = "stay,hour,HR,SpO2,Temp\n" + "\n".join("a,%d,%s,%s,37.0" % (i, 80 + i if i != 3 else 900, 97 if i != 5 else "bad") for i in range(12))
    r = datacheck.check(*datacheck.read_table(t, "csv"))
    assert r["rows"] == 12 and r["patients"] == 1
    v = {q["name"]: q for q in r["variables"]}
    assert v["hr"]["impossible"] == 1 and v["spo2"]["not_numbers"] == 1
    json.dumps(server._clean(r))
    with pytest.raises(ValueError):
        datacheck.check(*datacheck.read_table("", "csv"))


def test_every_report_opens():
    for k in lab.REPORTS:
        assert len(lab.report({"kind": k})["markdown"]) > 10


def test_notebook_and_delete_all():
    n = lab.note({"title": "First try", "negative": "It failed"})
    assert lab.notes()["entries"][0]["id"] == n["id"] and "It failed" in lab.report({"kind": "notebook"})["markdown"]
    with pytest.raises(lab.Problem):
        lab.delete_all({})
    lab.delete_all({"confirm": "delete"})
    assert not lab.notes()["entries"] and not lab.read_log()


def test_no_first_or_only_claims():
    t = json.dumps(lab.CONTENT).lower() + (ROOT / "prodrome" / "ui" / "lab.js").read_text(encoding="utf-8").lower()
    assert "we are the first" not in t and "world's first" not in t and "the only system" not in t


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")
def test_page_logic():
    s = (ROOT / "prodrome" / "ui" / "lab.js").read_text(encoding="utf-8")
    pure = s[s.index("/* pure:start"):s.index("/* pure:end */")]
    js = pure + """
const b=(bed,status,missing=[])=>({bed,status,missing,risk:.1,rising:0});
console.log(JSON.stringify({order:sortBeds([b("a","ok"),b("b","REVIEW"),b("c","ok",["hr"]),b("d","ALERT"),b("e","odd")],"urgent").map(x=>x.bed),
 kind:kindOf("something new"),safe:md("# <img src=x onerror=1>\\n[x](javascript:alert(1))"),v:[verdict([.1,.02,.2]),verdict([.1,-.02,.2]),verdict([-.1,-.2,-.05])],none:pct(null)}))"""
    r = json.loads(subprocess.run(["node", "-e", js], stdout=subprocess.PIPE, check=True).stdout.decode())
    assert r["order"] == ["d", "b", "e", "c", "a"] and r["kind"] == "CHECK STATUS"
    assert "<img" not in r["safe"] and "javascript:" not in r["safe"]
    assert r["v"] == ["Prodrome clearly better", "no clear difference", "Prodrome clearly worse"] and r["none"] == "not measured"
