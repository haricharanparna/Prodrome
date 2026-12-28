"""The AI's own part of the page (ui/ai.js) and the answers behind it: every number shown must be the model's."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from prodrome import icu, inputs, past_ward, server
from prodrome.phase3 import store

ROOT = Path(__file__).resolve().parent.parent
UI = ROOT / "prodrome" / "ui"
AI = (UI / "ai.js").read_text(encoding="utf-8")
HTML = (UI / "index.html").read_text(encoding="utf-8")
REPLAY = (UI / "replay.js").read_text(encoding="utf-8")


class Fake:
    """Stands in for one of the five models."""

    def __init__(self, k):
        self.k = k

    def decision_function(self, X):
        return X.sum(1) + self.k


def fake_piece(paths, arms, usual=None, change=None):
    x = np.array([[3.0], [4.0], [5.0], [6.0]])
    if usual:
        x = x - {"hr": 2, "rr": 1, "spo2": 0, "temp": -1}[next(iter(usual))]
    for k, (hour, v) in (change or {}).items():
        x[hour - 1] = v
    return {"pid": np.array([0, 0, 1, 1]), "hour": np.array([1, 2, 1, 2])}, {"off": x}


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setattr(store, "make_piece", fake_piece)
    return {"models": [Fake(k) for k in range(5)], "cols": np.array([0]), "platt": (1.0, -8.0), "setting": {}, "reasons": True}


def test_the_risk_is_the_average_of_the_five_votes_for_each_patient(model):
    a, b = icu.past_details(["a", "b"], model)
    assert a[0] == {1: -3.0, 2: -2.0} and b[0] == {1: -1.0, 2: 0.0}
    votes = a[2][1]["votes"]
    assert len(votes) == 5 and np.mean([np.log(v / (1 - v)) for v in votes]) == pytest.approx(-3.0)


def test_without_a_raised_reading_the_risk_is_what_the_model_says(model):
    z, why, more = icu.past_details(["a", "b"], model)[0]
    assert why[1] == ["hr", "rr"] and more[1]["usual"]["hr"] == pytest.approx(icu.sigmoid(-5.0))
    assert more[1]["usual"]["temp"] > icu.sigmoid(z[1])           # a reading can lower the risk too


def test_no_reasons_are_sent_if_they_did_not_pass_the_check(model):
    z, why, more = icu.past_details(["a", "b"], dict(model, reasons=False))[0]
    assert why == {} and more[1]["usual"] == {}


def test_trying_a_reading_changes_that_hour_only(tmp_path):
    f = tmp_path / "training_setA" / "p1.psv"
    f.parent.mkdir()
    head = "HR|O2Sat|Temp|SBP|MAP|DBP|Resp|Age|Gender|ICULOS|SepsisLabel"
    f.write_text("\n".join([head] + ["80|97|37|120|80|60|16|60|1|%d|0" % h for h in range(1, 31)]))
    arms = {"off": store.ARMS["off"]}
    index, X = store.make_piece([str(f)], arms)
    _, Y = store.make_piece([str(f)], arms, change={"hr": (20, 150.0)})
    before = index["hour"] < 20
    assert (X["off"][before] == Y["off"][before]).all() and (X["off"][index["hour"] == 20] != Y["off"][index["hour"] == 20]).any()


def test_try_it_refuses_what_it_cannot_answer(monkeypatch):
    bed = {"bed": "Bed 1", "path": "x", "hours": [{"ai": {"votes": []}, "level": .01}, {"ai": None, "level": .01}]}
    monkeypatch.setattr(past_ward, "_load", lambda: [bed])
    monkeypatch.setattr(icu, "load", lambda: {"past": {}})
    monkeypatch.setattr(icu, "what_if", lambda path, m, hour, change: (.02, [.02] * 5))
    assert past_ward.what_if("Bed 1", 1, {"hr": 120.0})["risk"] == .02
    assert "path" not in past_ward.what_if("Bed 1", 1, {})
    for args in (("Bed 9", 1, {}), ("Bed 1", 2, {}), ("Bed 1", 3, {}), ("Bed 1", 1, {"sbp": 90}), ("Bed 1", 1, {"hr": 900})):
        with pytest.raises(ValueError):
            past_ward.what_if(*args)
    with pytest.raises(server.BadRequest):
        server.what_if({"bed": "Bed 9"})
    got = server.what_if({"bed": "Bed 1", "hour": "1", "temp": "39.5"})      # as the page asks it
    assert got["bed"] == "Bed 1" and got["change"] == {"temp": 39.5}


def test_the_page_offers_the_readings_the_model_uses():
    assert re.findall(r'"(\w+)"', re.search(r"AIREADS = \[(.*?)\]", AI)[1]) == list(inputs.VITALS) == list(past_ward.TRY)[:4]
    assert set(re.findall(r"(\w+):\[\"", AI)) == set(past_ward.TESTS)            # a name and a unit for every blood test the server can send
    for k, lo, hi in re.findall(r"(\w+):\[([\d.]+),([\d.]+),", re.search(r"TRYR = \{(.*?)\}", AI)[1]):
        assert past_ward.TRY[k][0] <= float(lo) < float(hi) <= past_ward.TRY[k][1]


def test_the_patient_counts_are_the_published_ones():
    n = json.loads((ROOT / "results/v2_validation" / "results.json").read_text())["patients"]
    how = HTML[HTML.index('id="aiHow"'):HTML.index('id="tools"')]
    assert "{:,}".format(n["training"]) in how and "{:,}".format(n["training"]) in REPLAY
    assert "%d of them got sepsis" % n["training_septic"] in how
    assert "misses some patients" in how and "false alarms" in how and "never picks a treatment" in how


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_words_match_the_numbers():
    pure = AI[AI.index("/* pure:start"):AI.index("/* pure:end */")]
    js = pure + """
      const b={risk:.02,level:.014,ai:{usual:{hr:.01,rr:.02,spo2:.025,temp:.0195},votes:[.013,.014,.02]}};
      const calm={risk:.005,level:.014,ai:{usual:{hr:.006,rr:.005,spo2:.005,temp:.005},votes:[]}};
      console.log(JSON.stringify([trendOf([.01,.01,.01,.013]),trendOf([.013,.01,.01,.01]),trendOf([.01,.01,.01,.011]),trendOf([.01]),
        movesOf(b).map(m=>m.k),movesOf(b).map(m=>moveSay(m.times)),votesOver(b.ai.votes,b.level),verdictOf({...b,status:"URGENT"},k=>k),verdictOf(calm,k=>k),
        readCount([{f:{hr:[1,null,3],rr:[null,null,2]}}],["hr","rr"]),verdictOf({...b,status:"NEWS2"},k=>k),justOver({...calm,status:"OK"})]));"""
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
    assert out[:4] == ["rising", "falling", "steady", ""]
    assert out[4][0] == "hr" and out[5][0] == "Raises the risk 2.0 times" and "Lowers the risk a little" in out[5] and "Almost no effect" in out[5]
    assert out[6] == 2 and out[7] == "The SI is raising an ALERT. hr raises the risk most." and out[8] == "Below the level where the SI alerts."
    assert out[9] == 3
    assert out[10].startswith("The risk just passed the alert level.") and "is raising" not in out[10] and out[11] is False      # one hour over isn't an ALERT yet
    setting = json.loads((ROOT / "results/final" / "choices.json").read_text(encoding="utf-8"))["settings"]["Version 4"]["0.5"]
    assert setting["hours_in_a_row"] == 2                                      # "if it stays there next hour"


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_almost_no_effect_line_names_only_readings_that_exist():
    line = next(x for x in AI.splitlines() if x.startswith("const restSay ="))
    js = line + 'console.log(JSON.stringify([restSay(["AST","Clotting time (PTT)","Blood pH"],3),restSay(["Oxygen"],5),restSay([],1),restSay([],0)]))'
    out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
    assert out == ["Almost no effect: AST, clotting time (PTT), blood pH.", "Almost no effect: oxygen. No recent result for 4 others.", "No recent result for 1 other.", ""]
