"""How the SI works (/si): what it shows is the real model, up to the chosen hour, and every page of the SI is there."""
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from prodrome import icu, museum, past_ward, records

UI = Path(__file__).parent.parent / "prodrome" / "ui"
SI, LAB = ((UI / f).read_text(encoding="utf-8") for f in ("si.js", "lab.js"))
PURE = SI[SI.index("/* pure:start"):SI.index("/* pure:end */")]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")


def node(code):
    names = next(x for x in LAB.splitlines() if x.startswith("const RN="))
    return json.loads(subprocess.run(["node", "-"], input=names + PURE + code, capture_output=True, text=True, encoding="utf-8", check=True).stdout)


@pytest.fixture(scope="module")
def beds():
    try:
        b = past_ward.state(24)["beds"]
    except records.Unavailable as e:
        pytest.skip(str(e))
    model = icu.load()
    if model is None or icu.version(icu.for_past(model)) != 4:
        pytest.skip("this computer doesn't have the SI's model file")
    return b


def test_the_trees_add_up_to_the_wards_own_risk(beds):
    seen = 0
    for hour in (3, 24, 40):
        for b in past_ward.state(hour)["beds"]:
            if not b.get("ai"):
                continue
            f = museum.forest(b["bed"], hour)
            assert abs(f["risk"] - b["risk"]) < 1e-9 and abs(icu.sigmoid(f["start"] + sum(f["push"])) - b["risk"]) < 1e-4
            assert f["level"] == b["level"] and len(f["push"]) == f["voters"] * sum(f["rounds"])
            seen += 1
    assert seen >= 8


def test_one_tree_gives_the_push_shown_in_the_cloud(beds):
    f = museum.forest("Bed 5", 24)
    for n in (0, 299, 300, 799, 800, 2345, len(f["push"]) - 1):
        t = museum.tree("Bed 5", 24, n)
        assert abs(t["nodes"][t["path"][-1]]["push"] - f["push"][n]) < 1e-6
        for a, b in zip(t["path"], t["path"][1:]):
            q = t["nodes"][a]
            assert b in (q["left"], q["right"])
    with pytest.raises(ValueError):
        museum.tree("Bed 5", 24, len(f["push"]))


def test_no_later_hour_and_no_patient_number_gets_out(beds):
    f, t = museum.forest("Bed 5", 24), museum.tree("Bed 5", 24, 7)
    path = str(next(b for b in past_ward._load() if b["bed"] == "Bed 5")["path"])
    assert Path(path).stem not in json.dumps(f) + json.dumps(t)
    for b in past_ward.state(72)["beds"]:                       # nothing once sepsis has begun or the record has ended
        if b["status"] in ("SEPSIS", "ENDED"):
            with pytest.raises(ValueError):
                museum.forest(b["bed"], 72)
    with pytest.raises(ValueError):
        museum.forest("Bed 9", 24)


@needs_node
def test_the_growing_risk_ends_at_the_answer(beds):
    f = museum.forest("Bed 5", 24)
    g = node("const F=%s; console.log(JSON.stringify(growth(F)))" % json.dumps({k: f[k] for k in ("push", "rounds", "start")}))
    assert len(g) == max(f["rounds"]) + 1 and abs(g[-1] - f["risk"]) < 1e-4 and abs(g[0] - icu.sigmoid(f["start"])) < 1e-9


@needs_node
def test_every_clue_has_a_plain_name():
    from prodrome.phase3.v4 import COLUMNS
    said = node("console.log(JSON.stringify(%s.map(clueOf)))" % json.dumps(COLUMNS))
    assert len({c["title"] for c in said}) == len(COLUMNS) and all(c["about"] and "undefined" not in c["title"] for c in said)


@needs_node
def test_the_line_you_draw_uses_the_wards_rule():
    rng, level = np.random.default_rng(4), 0.01
    risks = [list(map(float, np.clip(level * np.exp(np.cumsum(rng.normal(0, .5, 40))), 1e-4, .5))) for _ in range(60)]
    rule = {"threshold": math.log(level / (1 - level)), "hours_in_a_row": 2, "rising": False, "quiet_h": 12}
    want = []
    for r in risks:
        p = icu.Policy(rule)
        want.append([list(map(bool, p.step(h, math.log(x / (1 - x))))) for h, x in enumerate(r)])
    got = node("console.log(JSON.stringify(%s.map(r=>alertsOf(r,%r,{hours:2,quiet:12,worse:%r}).map(a=>[a.over,a.call]))))" % (json.dumps(risks), level, math.exp(icu.WORSE)))
    assert got == want and sum(c for r in want for _, c in r) > 60


def test_every_si_page_is_a_room_and_none_is_left_in_research():
    rooms = re.findall(r'\["(\w+)","[^"]+","[^"]+","[^"]+"\]', SI[SI.index("const ROOMS="):SI.index("Object.assign(KIND")])
    pages = re.findall(r"^P\.(\w+)=\{", SI, re.M)
    assert sorted(rooms) == sorted(pages) and len(set(rooms)) == 13
    steps = [re.findall(r"\w+", p) for p in re.findall(r"p:\[([^\]]+)\]", SI[SI.index("const STEPS="):SI.index("stepOf=")])]
    assert sorted(sum(steps, [])) == sorted(rooms) and len(steps) == 6                      # every page is in exactly one step
    assert not set(rooms) & set(re.findall(r"^P\.(\w+)=\{", LAB, re.M))
    menu = re.search(r"const MENU=(.*);", LAB).group(1)
    assert not any('"%s"' % r in menu for r in rooms) and 'href="/si"' in LAB
    live = (UI / "live.js").read_text(encoding="utf-8")
    assert set(re.findall(r'"(\w+)"', re.search(r"IN_SI=new Set\(\[(.*?)\]\)", live).group(1))) == set(rooms)      # links go to the right site
    assert 'id="siLink" href="/si"' in (UI / "index.html").read_text(encoding="utf-8")


def test_the_museum_has_no_sound_or_video_and_keeps_its_patient_in_the_tab():
    page = (UI / "si.html").read_text(encoding="utf-8")
    assert not re.search(r"<video|<audio|new Audio|AudioContext|autoplay", page + SI)
    assert 'localStorage' not in SI and re.findall(r'sessionStorage\.setItem\("([\w-]+)"', SI) == ["prodrome-si"]
    assert "FX.still()" in SI and "What it never does" in SI


def test_research_loads_without_the_si_page_parts():
    """Both pages load si.js. Whatever it does straight away must not need a part that only the SI page has."""
    lab, si = ((UI / f).read_text(encoding="utf-8") for f in ("lab.html", "si.html"))
    assert "si.js" in lab
    only = set(re.findall(r'id="(\w+)"', si)) - set(re.findall(r'id="(\w+)"', lab))
    assert "stops" in only
    for line in SI.splitlines():
        if line.startswith(("const showStop", "$(", "new ")):
            for i in only:
                assert '$("#%s"))' % i not in line or 'if($("#%s"))' % i in line, line[:80]
