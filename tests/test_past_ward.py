"""The six real patients in the Ward: who is picked, and that nothing from the future is ever sent. Made-up records only."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from prodrome import past_ward, records

JS = Path(past_ward.__file__).parent / "ui" / "replay.js"


def survey():
    rows = [{"id": "x%04d" % i, "hospital": "AB"[i % 2], "status": s, "last_h": h} for i, (s, h) in enumerate(
        [("septic", 5), ("septic", 30), ("never", 10), ("never", 40), ("late", 72), ("excluded", 0)] * 20)]
    return rows, [r["id"] for r in rows if int(r["id"][1:]) % 5]


def test_picking_is_fixed_and_only_uses_validation():
    rows, val = survey()
    six = past_ward.pick(rows, val)
    assert six == past_ward.pick(rows[::-1], val[::-1])
    assert sorted(r["status"] for r in six) == ["never"] * 3 + ["septic"] * 3 and len({r["id"] for r in six}) == 6
    assert all(r["id"] in val and r["last_h"] >= (12 if r["status"] == "septic" else 24) for r in six)


def test_locked_or_overlapping_lists_are_refused(tmp_path, monkeypatch):
    (tmp_path / "challenge2019" / "training_setA").mkdir(parents=True)
    monkeypatch.setattr(past_ward, "data_dir", lambda: tmp_path)
    with pytest.raises(records.Unavailable):                 # no checked lists
        past_ward.chosen()
    monkeypatch.setattr("prodrome.phase3.split.check", lambda root, part: ["a", "b"] if part != "train" else ["c"])
    with pytest.raises(records.Unavailable, match="overlap"):
        past_ward.chosen()


def stay(hours=30, seed=0, onset=None):
    rng = np.random.default_rng(seed)
    t = np.arange(1, hours + 1, dtype=float)
    s = {k: (t[keep], v[keep]) for k, v in {"hr": rng.normal(95, 15, hours), "rr": rng.normal(22, 5, hours), "spo2": rng.normal(94, 3, hours),
         "temp": rng.normal(37.5, 1, hours), "sbp": rng.normal(110, 20, hours)}.items() for keep in [rng.random(hours) < .7]}
    return {"id": "secret%d" % seed, "age": 60.0, "sex": 1, "hours": float(hours), "series": s, "onset_h": onset}


def test_an_hour_never_depends_on_later_readings():
    for seed in range(20):
        full = stay(seed=seed)
        whole = past_ward.follow(full)
        for cut in (3, 11, 20):
            short = dict(full, hours=float(cut), series={k: (t[t <= cut], v[t <= cut]) for k, (t, v) in full["series"].items()})
            assert past_ward.follow(short) == whole[:cut]


@pytest.fixture
def ward(monkeypatch):
    beds = [{"bed": "Bed %d" % (i + 1), "age": 60.0, "sex": 1, "onset": 20.0 if i == 0 else None, "hours": past_ward.follow(stay(20 + 5 * i, i))} for i in range(6)]
    beds[0]["hours"] = past_ward.follow(stay(40, 9))
    monkeypatch.setattr(past_ward, "_load", lambda: beds)
    return beds


def test_answer_stops_at_the_hour_and_hides_a_later_onset(ward):
    for hour in (1, 12, 19, 20, 50):
        s = past_ward.state(hour)
        assert s["source"] == "NEWS2" and len(s["beds"]) == 6
        for b in s["beds"]:
            assert max(b["t"]) <= hour and all(len(v) == len(b["t"]) for v in b["f"].values())
        first = next(b for b in s["beds"] if b["bed"] == "Bed 1")
        assert first["onset"] == (20.0 if hour >= 20 else None)
        assert "septic" not in json.dumps(s) and "secret" not in json.dumps(s) and "id" not in s["beds"][0]


def test_near_equal_beds_keep_their_places():
    beds = [{"hours": [{"status": "CHECK", "score": s} for s in scores]} for scores in ((5, 5, 5, 6), (5, 6, 7, 6), (6, 5, 5, 6))]
    beds[2]["hours"][3] = {"status": "URGENT", "score": 7}
    assert [past_ward.order(beds, h) for h in (1, 2, 3, 4)] == [[0, 1, 2], [0, 1, 2], [1, 0, 2], [2, 1, 0]]


def test_missing_readings_never_look_calm():
    s = stay(12)
    s["series"] = {k: (np.arange(1., 13), np.full(12, v)) for k, v in (("hr", 70.), ("spo2", 98.), ("temp", 37.), ("sbp", 120.))}
    s["series"]["rr"] = (np.array([1., 2.]), np.array([15., 15.]))
    rows = past_ward.follow(s)
    assert rows[3]["status"] == "OK" and rows[4]["status"] == "SENSOR"
    assert past_ward.say(rows[4]) == "No breathing recorded for 3 hours."      # an old record has no sensor to check
    del s["series"]["rr"]
    assert past_ward.say(past_ward.follow(s)[0]) == "No breathing recorded yet."


def test_status_follows_news2():
    def at(**v):
        base = dict({"hr": 70., "rr": 16., "spo2": 98., "temp": 37., "sbp": 120.}, **v)
        return past_ward.follow({"hours": 1.0, "series": {k: (np.array([1.]), np.array([x])) for k, x in base.items()}})[0]
    assert at()["status"] == "OK" and past_ward.say(at()) == "Keep watching."
    assert at(rr=26.)["status"] == "CHECK" and past_ward.say(at(rr=26.)) == "Ask a clinician to check soon: fast breathing."
    r = at(rr=26., hr=135., sbp=95.)
    assert r["score"] == 8 and r["status"] == "URGENT" and past_ward.say(r).startswith("Get a clinician now: fast")
    for k, (lo, hi) in past_ward.USUAL.items():                 # the band is exactly where NEWS2 gives no points
        step = .1 if k == "temp" else 1
        assert not past_ward.points(k, lo) and not past_ward.points(k, hi) and past_ward.points(k, round(lo - step, 1))
        assert k == "spo2" or past_ward.points(k, round(hi + step, 1))


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_page_logic():
    block = re.search(r"/\* pure:start.*?\*/(.*?)/\* pure:end \*/", JS.read_text(encoding="utf-8"), re.S).group(1)
    out = subprocess.run(["node", "-e", block + """
      const b=(...s)=>s.map(status=>({status}));
      console.log(JSON.stringify([headline(b("URGENT","URGENT","CHECK")),headline(b("URGENT")),headline(b("CHECK","OK")),headline(b("SENSOR","OK")),headline(b("SENSOR","OK"),true),headline(b("WAITING","WAITING")),headline(b("OK")),
        pieces([1,2,3,4,5],[7,8,null,9,9]), tip(pieces([1,2],[10,20]),1.5), tip(pieces([1,2,3],[10,null,20]),2.5), heldAt([1,2,3],[5,null,null],3,2), heldAt([1,2,3],[5,null,null],3,1), heldAt([1],[null],1,2)]))"""],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["2 patients need help now.", "1 patient needs help now.", "1 patient needs a check soon.", "1 patient has no recent reading.", "1 sensor needs a check.", "Waiting for the first readings.",
                               "No warnings right now.", [[[1, 7], [2, 8]], [[4, 9], [5, 9]]], [1.5, 15], [1, 10], [5, 2], [None, 2], [None, None]]


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_who_fills_the_screen_and_why():
    block = re.search(r"/\* pure:start.*?\*/(.*?)/\* pure:end \*/", JS.read_text(encoding="utf-8"), re.S).group(1)
    out = subprocess.run(["node", "-e", block + """
      const b=(...s)=>s.map((status,i)=>({status,bed:i+1})), c=(...s)=>centreOf(b(...s),2);
      console.log(JSON.stringify([c("URGENT","URGENT","URGENT","CHECK"),c("URGENT","CHECK"),c("OK","CHECK","CHECK","SENSOR"),c("SENSOR","OK"),c("OK","ENDED","WAITING"),
        centreOf([{status:"OK",bed:1},{status:"OK",bed:2,look:true}],2),
        [worse("OK","URGENT"),worse("CHECK","URGENT"),worse("OK","SENSOR"),worse("URGENT","CHECK"),worse("SENSOR","OK"),worse("ENDED","OK")],
        climb([1,2,3],[20,24,34],1,4), climb([1,2,3],[96,null,88],-1,2), climb([1,2,3],[28,23,27],1,4), climb([1,2],[20,34],0,4), climb([1,9],[20,34],1,4), climb([1,2],[20,22],1,4)]))"""],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [[1, 2], [1], [2], [1], [], [2],      # a third urgent patient waits at the edge, with the red line above
                               [True, True, True, False, False, False],
                               {"from": 20, "t0": 1, "t1": 3, "hours": 2, "up": True}, {"from": 96, "t0": 1, "t1": 3, "hours": 2, "up": False},
                               None, None, None, None]                # never "up from 23" when it was 28 before that


def test_the_ward_never_hides_a_patient_or_an_urgent_one():
    js, page = JS.read_text(encoding="utf-8"), (JS.parent / "index.html").read_text(encoding="utf-8")
    assert "showLeft" not in js + page and "gone" not in re.search(r"function layout\(\).*?\n}", js, re.S).group(0)      # ended records stay on screen
    assert "seq.forEach(b=>{ if(!rowOf(b.bed)) box.append(makeBed(b)); })" in js and 'id="nowHead"' in page      # every bed gets a tile
    assert "$(\"#announce\").textContent=text" in js and "NEWS2" in js


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_live_beds_use_the_same_board():
    app = (JS.parent / "app.js").read_text(encoding="utf-8")
    pure = re.search(r"/\* pure:start.*?\*/(.*?)/\* pure:end \*/", app, re.S).group(1)
    own = JS.read_text(encoding="utf-8")
    state = own[own.index("function simState(){"):own.index("function useBoard") if own.index("function useBoard") > own.index("function simState(){") else own.index("const rangeOf")]
    maps = re.search(r"const SIMKEY = .*", own).group(0)
    bed = lambda name, status, short, **v: {"bed": name, "t": 20., "status": status, "short": short, "changed": short + ".", "risk": .5, "news2": 3, "age": 60, "sex": "M", "conditions": [], "last_good": {"pulse": 0},
        "vitals": dict({"hr": 70, "resp_rate": 16, "spo2": 97, "t_core": 36.8}, **v), "normal": {"hr": [60, 80], "resp_rate": [12, 20], "spo2": [94, 99], "t_core": [36, 37.5]},
        "check": {"kind": "bp"} if status.startswith("REVIEW") else None, "first_alert": None, "trace": [{"t": 20., "f": dict({"hr": 70, "resp_rate": 16, "spo2": 97, "t_core": 36.8}, **v), "normal": {}}]}
    beds = [bed("Bed 1", "ALERT", "Breathing 5 above normal", resp_rate=25), bed("Bed 2", "REVIEW - x", "Heart rate 5 above normal", hr=85), bed("Bed 3", "ok", "No heart rate reading", hr=None), bed("Bed 4", "ok", "Readings within normal")]
    out = subprocess.run(["node", "-e", pure + maps + state + "\nconst RR={sim:{cur:null}}, beds=%s, S={ward:{beds}}, wardBeds=()=>beds; console.log(JSON.stringify(simState().beds.map(b=>[b.status,b.word,b.main,b.say])))" % json.dumps(beds)],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [
        ["URGENT", "ALERT", "rr", "Get a clinician now: breathing 5 above normal."], ["CHECK", "REVIEW", "hr", "Not sure. Take a blood pressure."],
        ["SENSOR", "CHECK SENSOR", "hr", "Check the pulse sensor: no reading."], ["OK", "OK", json.loads(out.stdout)[3][2], "Keep watching."]]


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_top_line_counts_checks_and_names_sepsis():
    block = re.search(r"/\* pure:start.*?\*/(.*?)/\* pure:end \*/", JS.read_text(encoding="utf-8"), re.S).group(1)
    out = subprocess.run(["node", "-e", block + """
      const o={status:"OK",bed:"Bed 1"}, n={status:"NEWS2",bed:"Bed 2"}, u={status:"URGENT",bed:"Bed 3"}, s={status:"SEPSIS",bed:"Bed 6",say:"Sepsis began at hour 23. Prodrome missed it."};
      console.log(JSON.stringify([headline([o,n]),headline([u,n]),headline([s,n,o]),headline([s,o]),centreOf([o,n],2),centreOf([n,u],2),centreOf([u,s],2),worse("OK","NEWS2"),worse("NEWS2","URGENT"),worse("URGENT","SEPSIS")]))"""],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["1 patient needs a check.", "1 patient needs help now. 1 more needs a check.", "Sepsis began in Bed 6, missed by Prodrome. 1 more needs a check.",
                               "Sepsis began in Bed 6, missed by Prodrome.", ["Bed 2"], ["Bed 3"], ["Bed 3", "Bed 6"], True, True, True]


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_slider_marks_stop_at_the_hour_on_screen():
    own = JS.read_text(encoding="utf-8")
    f = own[own.index("function eventsOf(j)"):own.index("function paintMarks()")]
    out = subprocess.run(["node", "-e", f + """
      const j={hour:20,beds:[{bed:"Bed 1",status:"SEPSIS",say:"x",alerts:[5,30],onset:20,checks:[3]},{bed:"Bed 2",status:"OK",alerts:[],onset:null,checks:[]}]}; console.log(JSON.stringify(eventsOf(j).map(e=>[e.t,e.kind])))"""],
                         capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == [[3, "NEWS2"], [5, "ALERT"], [20, "SEPSIS"]]


def test_tools_never_hide_a_bed_on_the_board():
    tools = (JS.parent / "tools.js").read_text(encoding="utf-8")
    assert "R.cur" in tools and "fetch(" not in tools and "getJSON" not in tools                    # only the hour on screen
    assert "#stage" not in tools and "#beds" not in tools and "layout" not in tools


def test_the_page_never_shows_two_different_risks():
    r = {"points": {"hr": 0}, "o2": 0, "score": 0, "risk": .01549999, "level": .014, "status": "OK", "missing": []}
    assert "risk is %.1f%%" % (100 * round(r["risk"], 4)) in past_ward.why(r)


def test_the_server_reads_the_patients_early_and_survives_without_them(monkeypatch):
    from prodrome import server
    asked = []
    monkeypatch.setattr(past_ward, "state", lambda h: asked.append(h) or (_ for _ in ()).throw(past_ward.Unavailable("not here")))
    server._warm()
    assert asked == [past_ward.START_H]


def test_the_list_shows_only_what_the_record_holds_up_to_now():
    """When a warning was raised and the small risk line come from the bed's own record: never a later hour, never a filled gap."""
    import json, subprocess
    from pathlib import Path
    js = (Path(__file__).parent.parent / "prodrome" / "ui" / "replay.js").read_text(encoding="utf-8")
    part = js[js.index("function whenOf"):js.index("function paintRows(first)")]
    out = subprocess.run(["node", "-e", "const R={hour:12};" + part + """
      const b=(x)=>({status:"URGENT",alerts:[3,10,15],checks:[4],t:[9,10,11,12],risks:[.002,null,.02,.03],risk:.03,level:.0099,...x});
      console.log(JSON.stringify([whenOf(b()),whenOf(b({status:"NEWS2"})),whenOf(b({status:"OK"})),whenOf(b({alerts:[]})),riskLine(b()),riskLine(b({risks:[null,null,null,.03]})),riskLine(b({risk:.002}))]))"""],
        capture_output=True, text=True, check=True).stdout
    a = json.loads(out)
    assert a[:4] == ["Raised at hour 10", "Raised at hour 4", "", ""]
    assert a[4].split('<path d="M')[1].split('"')[0].count("L") == 2 and "rl over" in a[4] and "NaN" not in a[4]
    assert a[5] == "" and "over" not in a[6]


def test_short_reasons_in_the_list_keep_their_meaning():
    import json, subprocess
    from pathlib import Path
    js = (Path(__file__).parent.parent / "prodrome" / "ui" / "replay.js").read_text(encoding="utf-8")
    line = next(x for x in js.splitlines() if x.startswith("const shortWhy"))
    said = ["The risk comes mostly from temperature.", "Urea raised the risk most.", "Fast breathing. Up from 22 in 6 hours.", "The risk is high, but the last breathing reading is 3 hours old.",
            "Prodrome missed it: its last ALERT was 23 hours earlier, too early to count.", ""]
    out = subprocess.run(["node", "-e", line + "\nconsole.log(JSON.stringify(" + json.dumps(said) + ".map(shortWhy)))"], capture_output=True, text=True, check=True).stdout
    assert json.loads(out) == ["Mostly temperature.", "Mostly urea.", "Fast breathing.", "The risk is high.", "Prodrome missed it.", ""]


def test_the_pages_scripts_load_together():
    """The browser shares one set of names between all of a page's files. A name used twice stops a whole file, or silently replaces a function."""
    import re, subprocess
    from pathlib import Path
    ui = Path(__file__).parent.parent / "prodrome" / "ui"
    for page in ("index.html", "lab.html", "si.html"):
        files = re.findall(r'<script src="([\w.]+)"', (ui / page).read_text(encoding="utf-8"))
        code = {f: (ui / f).read_text(encoding="utf-8") for f in files}
        r = subprocess.run(["node", "--check", "-"], input="\n".join(code.values()), capture_output=True, text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr[:500]
        made = [n for s in code.values() for n in re.findall(r"^(?:async )?function (\w+)", s, re.M)]
        assert len(made) == len(set(made)), sorted(n for n in set(made) if made.count(n) > 1)


def test_the_list_sorts_by_score_and_the_two_scores_are_compared_from_the_record():
    import json, subprocess
    from pathlib import Path
    js = (Path(__file__).parent.parent / "prodrome" / "ui" / "replay.js").read_text(encoding="utf-8")
    pick = lambda start: next(x for x in js.splitlines() if x.startswith(start))
    say = js[js.index("function compareSay"):js.index("function paintScores")]
    out = subprocess.run(["node", "-e", "const R={hour:12};" + pick("const orderOf") + pick("const pointsOf") + say + """
      const beds=[{bed:"Bed 1",status:"OK",score:4,risk:.004},{bed:"Bed 2",status:"URGENT",score:3,risk:.03},{bed:"Bed 3",status:"ENDED",score:9,risk:null},{bed:"Bed 4",status:"OK",score:null,risk:.001},{bed:"Bed 5",status:"SEPSIS",score:7,risk:.2}];
      const c=x=>compareSay({status:"OK",t:[10,11,12,13],scores:[3,5,4,9],score:4,risk:.02,level:.01,alerts:[],...x},5);
      console.log(JSON.stringify([orderOf(beds,"bed"),orderOf(beds,"news2"),orderOf(beds,"risk"),pointsOf({score:5,points:{hr:0,rr:3,spo2:0}}),pointsOf({score:4,points:{hr:1,rr:3}}),
        c({}),c({alerts:[11],score:6}),c({alerts:[13],scores:[1,1,1,9],risk:.001,score:1}),c({status:"SEPSIS",alerts:[11],risk:null})]))"""], capture_output=True, text=True, check=True).stdout
    a = json.loads(out)
    assert a[0] == ["Bed 1", "Bed 2", "Bed 3", "Bed 4", "Bed 5"]
    assert a[1] == ["Bed 5", "Bed 1", "Bed 2", "Bed 3", "Bed 4"] and a[2] == ["Bed 2", "Bed 1", "Bed 4", "Bed 3", "Bed 5"]      # no score goes last
    assert a[3] == [["rr", 3], ["o2", 2]] and a[4] == [["rr", 3], ["hr", 1]]
    assert a[5] == "Only the SI is over its line now. NEWS2 first reached 5 at hour 11. The SI has raised no ALERT."
    assert a[6] == "Both are over their lines now. The SI first raised an ALERT at hour 11. NEWS2 first reached 5 at hour 11."
    assert a[7] == "Both are under their lines now. Neither has called for help so far."                                       # nothing from a later hour
    assert a[8].startswith("The SI first raised")
