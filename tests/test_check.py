"""The Sepsis check page: its points match the app's NEWS2, and the rule never talks someone out of getting help."""
import itertools
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from prodrome.scores import news2

UI = Path(__file__).resolve().parents[1] / "prodrome" / "ui"
JS = (UI / "check.js").read_text(encoding="utf-8")
HTML = (UI / "check.html").read_text(encoding="utf-8")
NONE = dict.fromkeys(("confused", "breath", "skin", "pain", "cold", "pulse"), False)


def run(cases):
    if not shutil.which("node"):
        pytest.skip("Node isn't installed")
    rule = JS[JS.index("/* rule:start */"):JS.index("/* rule:end */")]
    code = rule + "\nconst c=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(c.map(x=>sepsisCheck(...x))));"
    return json.loads(subprocess.run(["node", "-e", code], input=json.dumps(cases), capture_output=True, text=True, check=True).stdout)


def test_points_match_the_apps_news2():
    rows = list(itertools.product((40, 41, 50, 51, 90, 91, 110, 111, 130, 131), (8, 9, 11, 12, 20, 21, 24, 25), (91, 92, 93, 94, 95, 96), (35.0, 35.1, 36.0, 36.1, 38.0, 38.1, 39.0, 39.1), (90, 91, 100, 101, 110, 111, 219, 220)))[::7]
    got = [r["total"] for r in run([[dict(zip(("hr", "rr", "ox", "tc", "bp"), r)), NONE, False, True] for r in rows])]
    a = np.array(rows, float)
    want = news2({"hr": a[:, 0], "rr": a[:, 1], "spo2": a[:, 2], "temp": a[:, 3], "sbp": a[:, 4], "gcs": np.full(len(a), 15)})
    assert got == want.tolist()


def test_the_advice_is_careful():
    well = {"hr": 70, "rr": 14, "ox": 98, "tc": 37}
    say = lambda **k: dict(NONE, **k)
    cases = {"well": [well, NONE, False, True], "few": [{"hr": 70}, NONE, False, True], "confused": [well, say(confused=True), False, True], "breath": [{}, say(breath=True), False, False],
             "low oxygen": [{"ox": 90}, NONE, False, False], "fever and pulse with infection": [well, say(cold=True, pulse=True), True, True], "fever with infection": [well, say(cold=True), True, True],
             "infection only": [well, NONE, True, True], "five points": [{"hr": 115, "rr": 22, "tc": 38.5}, NONE, False, True], "child with a fever": [{"tc": 39}, NONE, False, False], "one very odd reading": [{"hr": 140, "rr": 14, "ox": 98}, NONE, False, True]}
    got = {k: r["level"] for k, r in zip(cases, run(list(cases.values())))}
    assert got == {"well": "none", "few": "few", "confused": "now", "breath": "now", "low oxygen": "now", "fever and pulse with infection": "now", "fever with infection": "soon",
                   "infection only": "low", "five points": "now", "child with a fever": "soon", "one very odd reading": "soon"}


def test_more_warning_signs_never_lower_the_advice():
    order = ["few", "none", "low", "soon", "now"]
    base = [{"hr": 95, "rr": 14, "ox": 97, "tc": 37}, NONE, False, True]
    start = order.index(run([base])[0]["level"])
    combos = [[base[0], dict(NONE, **dict.fromkeys(c, True)), inf, True] for n in (1, 2, 3) for c in itertools.combinations(NONE, n) for inf in (False, True)]
    assert all(order.index(r["level"]) >= start for r in run(combos))


def test_the_page_says_what_it_is():
    from prodrome import server
    assert server.PAGES["/check"][0] == "check.html"
    for words in ("Call 911", "Not a medical device", "can't tell you if you have sepsis", "not our SI", "hasn't been tested on patients", "It isn't saved or sent"):
        assert words in HTML, words
    assert JS.count("get medical help") + JS.count("emergency room") >= 5 and "doesn't rule out sepsis" in JS
    assert "fetch(" not in JS and "setItem" not in JS                                   # nothing typed here leaves the page
    for f in ("index.html", "about.html", "si.html"):
        assert 'id="checkLink" href="/check"' in (UI / f).read_text(encoding="utf-8")
    assert 'href="/check"' in (UI / "lab.js").read_text(encoding="utf-8")
