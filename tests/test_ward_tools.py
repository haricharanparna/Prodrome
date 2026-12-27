"""The Ward's blood tests, "Mark as seen" and the compare view."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).parent.parent / "prodrome" / "ui"
AI, REPLAY, TOOLS, CSS = ((UI / f).read_text(encoding="utf-8") for f in ("ai.js", "replay.js", "tools.js", "app.css"))


def run(code):
    if not shutil.which("node"):
        pytest.skip("Node isn't installed")
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def test_a_result_is_marked_by_the_number_on_screen():
    lab = AI[AI.index("const LAB ="):AI.index("const labText")]
    got = run(lab + """const m={sex:1},w={sex:0}; console.log(JSON.stringify([labOut("lactate",2.04,m),labOut("lactate",2.06,m),labOut("platelets",149,m),labOut("wbc",7,m),
      labOut("haemoglobin",13,m),labOut("haemoglobin",13,w),labOut("fio2",.5,m),labOut("troponin",9,m),Object.entries(LABUSUAL).filter(([k,[a,b]])=>!LAB[k]||a>=b)]))""")
    assert got == [0, 1, -1, 0, -1, 0, 0, 0, []]          # no simple range, no mark


def test_seen_belongs_to_one_warning_and_never_changes_it():
    code = REPLAY[REPLAY.index("const raisedOf"):REPLAY.index("function whenOf")]
    got = run("const R={hour:12,ack:{A:{t:10,at:12}}};" + code + """const b={bed:"A",status:"URGENT",alerts:[10]}, out=[seenAt(b)]; R.hour=11; out.push(seenAt(b)); R.hour=20; out.push(seenAt(b));
      b.alerts=[10,18]; out.push(seenAt(b)); b.status="OK"; out.push(raisedOf(b)); console.log(JSON.stringify(out))""")
    assert got == [12, None, 12, None, None]              # not before it was pressed, and not for a newer warning
    mark = REPLAY[REPLAY.index("function markSeen"):]
    assert "status=" not in mark[:mark.index("\n")] and "localStorage" not in mark[:mark.index("\n")]


def test_compare_rows_share_no_style_with_another_page():
    names = set(re.findall(r'class="(\w+)(?: h)?"', TOOLS[TOOLS.index("function compare"):]))
    assert names == {"hint", "crow"}
    assert not re.search(r"(?<!#cmp )\.crow\b", CSS)       # .cl was also used by a chart, which piled every row in one place


def test_a_change_needs_two_readings_far_enough_apart():
    code = next(x for x in REPLAY.splitlines() if x.startswith("const moved"))
    got = run(code + """const t=[1,2,3,4,5,6,7,8]; console.log(JSON.stringify([moved(t,[60,61,62,70,71,72,73,80],8),moved(t,[60,null,null,null,null,null,null,80],8),
      moved(t,[60,null,null,null,null,70,null,null],8),moved(t,[60,61,62,70,71,72,73,80],5),moved(t,[null,null,null,null,null,null,null,80],8),moved([],[],8)]))""")
    assert got == [[10, 4], None, [10, 5], [11, 4], None, None]        # too old, a late reading, and never a later hour


def test_the_chart_can_look_further_back_and_marks_each_alert():
    page = (UI / "index.html").read_text(encoding="utf-8")
    assert re.findall(r'data-h="(\d+)"', page[page.index('id="fSpan"'):page.index("</div>", page.index('id="fSpan"'))]) == ["6", "12", "24", "72"]
    assert "Red line: ALERT raised" in REPLAY and 'id="nextUnseen"' in page
    assert "b.alerts||[]) if(t>=t0&&t<=T)" in REPLAY         # only alerts already raised at the hour on screen


def test_larger_text_changes_the_layout_like_a_narrower_screen():
    """At a large text size the SI column used to run off the side of the Ward, because the layout rules only knew the real screen."""
    fx = (UI / "fx.js").read_text(encoding="utf-8")
    code = next(x for x in fx.splitlines() if x.strip().startswith("const scaleQuery"))
    got = run(code + """console.log(JSON.stringify([scaleQuery("(max-width: 880px)",1.3), scaleQuery("(min-width:1101px) and (max-height:880px)",1.15), scaleQuery("(prefers-reduced-motion: reduce)",1.3)]))""")
    assert got == ["(max-width: 1144px)", "(min-width:1266.15px) and (max-height:1012px)", "(prefers-reduced-motion: reduce)"]
    for name in ("app.js", "about.js", "lab.js"):
        assert "FX.fit(" in (UI / name).read_text(encoding="utf-8")


def test_the_ward_leads_with_prodrome_and_still_says_when_a_check_is_from_news2():
    line = next(x for x in REPLAY.splitlines() if x.startswith("const lineSay"))
    say = REPLAY[REPLAY.index("function proSay"):REPLAY.index("function whenOf")]
    got = run(line + say + """const b=(status,alerts)=>({status,alerts}); console.log(JSON.stringify([lineSay({risk:.004,level:.01}),lineSay({risk:.0102,level:.01}),lineSay({risk:.026,level:.01}),
      proSay(b("URGENT",[25,28,40]),30),proSay(b("URGENT",[30]),30),proSay(b("OK",[]),30),proSay(b("NEWS2",[]),30),proSay(b("NEWS2",[3]),30)]))""")
    assert got[:3] == ["under alert line", "at alert line", "2.6× alert line"]
    assert got[3:6] == ["First ALERT at hour 25, 5 hours ago. 2 ALERTs so far.", "First ALERT at hour 30, now.", "No ALERT so far. The SI checks again every hour."]
    assert all("This check comes from NEWS2" in x for x in got[6:])
    assert 'classList.toggle("led",byAI())' in REPLAY           # without the SI, NEWS2 keeps its column
