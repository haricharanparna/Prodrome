"""The dashboard's status logic, run in Node on the exact code the page uses (skipped if Node isn't installed)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "prodrome" / "ui"
HTML = "".join((UI / f).read_text(encoding="utf-8") for f in ("index.html", "app.js"))
PURE = HTML[HTML.index("/* pure:start"):HTML.index("/* pure:end */")]
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not installed")


def js(expr, more=""):
    out = subprocess.run(["node", "-e", PURE + more + "\nprocess.stdout.write(JSON.stringify(%s))" % expr],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    assert out.returncode == 0, out.stderr.decode("utf-8", "replace")
    return json.loads(out.stdout.decode("utf-8"))


@needs_node
def test_only_the_exact_ok_status_is_ok():
    known = ["ok", "warming up", "ALERT", "ALERT-ongoing", "REVIEW - x", "NO SIGNAL - x"]
    assert js("%s.map(kind)" % json.dumps(known)) == ["ok", "warm", "ALERT", "ALERT", "REVIEW", "LOST"]
    odd = ["", None, "OK", "okay", "pending", "sensor fault", 0, {"a": 1}]
    assert js("%s.map(kind)" % json.dumps(odd)) == ["UNKNOWN"] * len(odd)
    assert js("kind(undefined)") == "UNKNOWN"
    assert js("['LOST','UNKNOWN'].map(kcls)") == ["REVIEW", "REVIEW"]             # warning colour, not green
    assert "OK" not in js("['LOST','UNKNOWN'].map(k=>KTEXT[k])")


@needs_node
def test_dashboard_knows_the_gateways_no_signal_status():
    pytest.importorskip("torch")
    from prodrome.gateway import NO_SIGNAL
    assert js("kind(%s)" % json.dumps(NO_SIGNAL)) == "LOST"


@needs_node
def test_a_stopped_feed_is_never_ok_and_keeps_an_alert():
    assert js("['ok','warming up','REVIEW - x','ALERT'].map(s=>nowKind(s,true))") == ["LOST", "LOST", "LOST", "ALERT"]
    assert js("nowKind('ok',false)") == "ok"


@needs_node
def test_time_step_with_one_record():
    assert js("stepH([{t:0}])") == pytest.approx(1 / 12)
    assert js("stepH([{t:0},{t:0}])") == pytest.approx(1 / 12)
    assert js("stepH([{t:0},{t:0.5}])") == 0.5
    outside = HTML.replace(PURE, "")
    assert not re.search(r"(recs|records)\[1\]\??\.t", outside), "use stepH(): a new live bed has one record"


@needs_node
@pytest.mark.parametrize("state, simulated", [
    ({"patientTab": True, "isLive": True}, False),                                # real sensors, patient page
    ({"patientTab": True, "isLive": True, "liveSimulated": True}, True),          # prodrome-receive --simulate
    ({"patientTab": True, "isLive": False, "hasLive": True}, False),              # a past patient is open
    ({"wardTab": True}, False),
    ({}, False),                                                                  # Evidence, Settings: real past patients
])
def test_simulated_data_label(state, simulated):
    text = js("dataLabel(%s)" % json.dumps(state))
    assert ("demo data" in text) is simulated and "not for clinical use" in text
    assert "not a medical device" in text and "sensors not validated" in text and "Research prototype" in text
    assert ("demo data" in js("dataBadge(%s)[0]" % json.dumps(state))) is simulated
    if not state.get("isLive"):
        assert "real, de-identified records of past ICU patients" in text


@needs_node
def test_blood_pressure_uses_the_qsofa_cutoff():
    assert [js("bpAdvice(%s).level" % v) for v in (60, 100, "'100'", 101, 140)] == ["now", "now", "now", "watch", "watch"]
    assert js("bpAdvice(100).text") == "Get a clinician now"
    assert js("bpAdvice(120).text") == "Keep watching, recheck in 30 minutes"
    for bad in ("''", "null", "undefined", "'abc'", 0, 12, 1200, "NaN"):
        assert js("bpAdvice(%s).level" % bad) == "bad"


@needs_node
def test_a_blood_pressure_never_softens_an_alert():
    for v in (90, 130):
        assert js("bpNow('ALERT',[{t:1,v:%d}],1.1)" % v) is None
    assert js("bpNow('REVIEW',[{t:1,v:130}],1.1).level") == "watch"
    assert js("bpNow('REVIEW',[{t:1,v:130}],1.5).level") == "due"                # 30 minutes are up
    assert js("bpNow('REVIEW',[{t:1,v:130}],0.5)") is None                       # replay moved back before the reading
    assert js("bpNow('ok',[{t:1,v:130}],1.1)") is None                           # no extra reassurance either
    assert js("['ok','REVIEW','LOST'].map(k=>bpNow(k,[{t:1,v:95}],9).level)") == ["now"] * 3        # low stays until rechecked
    assert js("bpNow('REVIEW',[{t:1,v:95},{t:2,v:125}],2.1).level") == "watch"


@needs_node
def test_the_blood_pressure_rule_is_labelled_and_leaves_status_and_risk_alone():
    assert "prototype rule, not yet tested" in HTML.lower()
    part = HTML[HTML.index("function renderCheck("):HTML.index("/* check:end */")]
    assert not re.search(r"\.(risk|status|spread)\s*=[^=]", part)


@needs_node
def test_a_recent_alert_is_not_talked_down_by_a_normal_blood_pressure():
    assert js("bpNow('REVIEW',[{t:5,v:130}],5.1,4.5).level") == "now"
    assert "ALERT at 4.5 h" in js("bpNow('REVIEW',[{t:5,v:130}],5.1,4.5).text")
    assert js("bpNow('REVIEW',[{t:9,v:130}],9.1,4.5).level") == "watch"


@needs_node
def test_distance_from_normal_is_said_in_words_and_never_hides_a_missing_reading():
    assert js("[[70,0.4],[70,-1.6],[70,3],[70,-9]].map(a=>vsNormal(...a))") == ["within normal", "within normal", "above normal", "well below normal"]
    assert js("[vsNormal(70,3,0),vsNormal(70,1.9,1)]") == ["within normal", "above normal"]      # a vital sign's range decides, not its z-score
    assert js("[vsNormal(null,0),vsNormal(70,null),pct(null),pct(0.531)]") == ["no reading", "no reading", "\u2013", "53%"]


@needs_node
def test_a_high_risk_is_never_called_low():
    assert js("riskText(0.97,0.13,[])").startswith("The risk is raised.")
    assert js("riskText(0.5,0.13,['temperature'])") == "The risk is raised. It comes mostly from temperature."
    assert js("riskText(0.01,0.13,['temperature'])") == "The risk is below the alert level."
    assert "The risk is low" not in HTML


def test_a_bed_opens_at_the_moment_the_ward_shows():
    part = HTML[HTML.index("function openRun("):HTML.index("/* ---------------- time / replay */")]
    assert "at==null?j.records.length-1:" in part and "r.t<=at" in part and "play(true)" not in part


def test_ok_is_never_described_as_healthy():
    assert "Nothing unusual" not in HTML and "No warning right now" in HTML


def test_folded_sections_open_when_something_links_to_them():
    for part in ("vitals", "obs"):
        assert re.search(rf'<details class="more" id="{part}">', HTML), part
    for part in ("careMore", "scores", "about", "sysCard"):
        assert re.search(rf'<details class="part sec" id="{part}">', HTML), part
    for part in ("why", "compare", "alerts", "records"):                          # always open now
        assert re.search(rf'<div class="part line" id="{part}">', HTML), part
    for part in ("medlog", "handover"):                                           # beside the checklist, always open
        assert '<section class="part" id="%s">' % part in HTML
    assert 'fold?.tagName==="DETAILS") fold.open=true' in HTML


@needs_node
def test_ward_order_puts_who_needs_attention_first():
    beds = [{"bed": b, "status": s, "risk": r, "first_alert": f, "last_good": {"pulse": 0}} for b, s, r, f in [
        ("calm", "ok", 0.01, None), ("learning", "warming up", None, None), ("had alert", "ok", 0.01, 3), ("alert low", "ALERT", 0.5, 2),
        ("lost", "NO SIGNAL - x", 0.1, None), ("review", "REVIEW - x (y)", 0.3, None), ("alert high", "ALERT", 0.9, 2), ("odd", "???", 0.0, None)]]
    order = js("wardOrder(%s).map(b=>b.bed)" % json.dumps(beds))
    assert order == ["alert high", "alert low", "review", "odd", "lost", "had alert", "calm", "learning"]
    beds[0]["stale"] = True                                                     # a stopped feed is a problem, not a calm bed
    assert js("wardOrder(%s).map(b=>b.bed)" % json.dumps(beds)).index("calm") < 6
    assert js("wardOrder(%s)[0].bed" % json.dumps([dict(beds[3], stale=True), beds[5]])) == "alert low"


@needs_node
def test_a_missing_vital_says_no_reading():
    assert js("[null,undefined,NaN].map(v=>reading(v,0))") == ["no reading"] * 3
    assert js("sdText(null,0)") == "no reading" and js("sdText(72,1.24)") == "▲ 1.2 SD"
    assert js("reading(0,0)") == "0"


@needs_node
def test_time_since_last_good_reading_text():
    assert js("lastGood({pulse:0,temp:5,breath:0},0)") == ["just now", []]
    assert js("lastGood({pulse:0,temp:0,breath:40},0)") == ["just now", ["Breathing (camera): 40 min ago"]]
    assert js("lastGood({pulse:0,temp:0,breath:null},600)")[0] == "10 min ago"
    assert js("lastGood({pulse:0,temp:0,breath:null},0)")[1] == ["Breathing (camera): none yet"]
    assert js("lastGood({pulse:150,temp:180,breath:200},0)")[0] == "2.5 h ago"
    assert js("lastGood({pulse:null,temp:null,breath:null},0)")[0] == "none yet"


@needs_node
def test_real_records_are_labelled_as_real_and_without_a_prodrome_risk():
    at = "{wardTab:true, realRecords:%s}"
    text = js("dataLabel(%s)" % (at % "true"))
    assert "real, de-identified" in text and "not live" in text and "risk is not shown" in text and "simulated" not in text
    assert js("dataBadge(%s)[0]" % (at % "true")) == "real ICU records"
    assert "not a medical device" in js("dataLabel(%s)" % (at % "false"))


def test_motion_can_be_turned_off():
    css = (UI / "app.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion:reduce" in css and "html[data-motion=reduce]" in css
    assert "!document.startViewTransition" in HTML                                # older browsers just switch pages


def _light(value):
    r, g, b = (int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return sum(k * (c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4) for k, c in ((.2126, r), (.7152, g), (.0722, b)))


def _ratio(a, b):
    hi, lo = sorted((_light(a), _light(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def _tokens(css, start):
    block = css[css.index(start):]
    return dict(re.findall(r"--(\w+):(#[0-9a-f]{6})\b", block[:block.index("}")]))


def _themes():
    css = (UI / "app.css").read_text(encoding="utf-8")
    light, dark = _tokens(css, ":root{--bg"), _tokens(css, ":root[data-theme=dark]{")
    assert dark == _tokens(css, ":root:not([data-theme=light]){")                 # black by choice, or by the computer's setting
    return css, light, dict(light, **dark)


def test_text_colours_are_readable_in_both_themes():
    css, light, dark = _themes()
    cb = _tokens(css, "html[data-cb=on]:root{")
    assert cb["alert"] != light["alert"] and cb["review"] != light["review"]
    page = ("bg", "card", "cardh", "tred", "tamb", "tint", "soft")
    for base in (light, dark):
        for extra in ({}, cb):
            t = dict(base, **extra)
            pairs = [(a, b) for a in ("ink", "mute", "red") for b in page]
            pairs += [(a, b) for a in ("chr", "crr", "cox", "ctp", "cbp") for b in page]        # each reading's number, on any card
            pairs += [("onalert", "alert"), ("onreview", "review"), ("onbtn", "btn"), ("onai", "ai"), ("aidim", "ai"), ("onaibtn", "aibtn"), ("hot", "bg")]
            for a, b in pairs:
                assert _ratio(t[a], t[b]) >= 4.5, (a, b, t[a], t[b])
            assert _ratio(t["aiover"], t["ai"]) >= 3 and _ratio(t["aifill"], t["aitrack"]) >= 3


def test_every_colour_is_named_once_for_white_and_once_for_black():
    css, light, dark = _themes()
    rules = css[css.index("/* ---------- the bed's lines on their way"):]
    assert set(re.findall(r"#[0-9a-fA-F]{3,8}\b", rules)) <= {"#000", "#fff", "#ffffff", "#000000b3"}     # on solid red or amber, and the tour's white box
    assert {k for k in light if light[k] == dark[k]} <= {"alert", "onalert", "review", "onreview", "alertline"}
    assert light["bg"] == "#ffffff" and light["red"] != light["alert"]                  # headings are red text; a red block is only ever ALERT
    assert "background:var(--red)" not in css


def test_the_graphs_use_the_same_colours_as_the_page():
    css, light, dark = _themes()
    names = {"bg": "bg", "ink": "ink", "dim": "mute", "hot": "hot", "hr": "chr", "breath": "crr", "spo2": "cox", "temp": "ctp", "sbp": "cbp"}
    for const, t in (("DAY", light), ("NIGHT", dark)):
        m = dict(re.findall(r"(\w+):\"(#[0-9a-f]{6})\"", re.search(r"const %s = \{.*" % const, HTML).group(0)))
        assert {k: m[k] for k in names} == {k: t[v] for k, v in names.items()}
        assert len({m[k] for k in ("hr", "breath", "spo2", "temp", "sbp")}) == 5
        for start in (":root{--bg", "html[data-cb=on]:root{"):                    # event lines are shapes, so 3:1
            assert _ratio(_tokens(css, start)["alertline"], m["bg"]) >= 3


def test_alert_and_review_differ_in_brightness_for_colour_blind_readers():
    css = (UI / "app.css").read_text(encoding="utf-8")
    for start in (":root{--bg", "html[data-cb=on]:root{"):
        t = _tokens(css, start)
        assert _ratio(t["alert"], t["review"]) >= 3


def test_the_app_never_fills_a_bed_with_an_invented_patient():
    page = (UI / "index.html").read_text(encoding="utf-8")
    assert page.index('id="dataLabel"') > page.index("</main>")                   # outside the tabs, so all five show it
    assert not re.search(r"simulated|practice patient|made-up", page, re.I)
    assert "/api/simulate" not in HTML and "/api/ward" not in HTML                # the pages can't even ask for one
    replay = (UI / "replay.js").read_text(encoding="utf-8")
    start = replay[replay.index("async function startWard("):replay.index('addEventListener("DOMContentLoaded",boot)')]
    assert "/api/simulate" not in replay and "catch" in start and "No patient records" in start
    assert '"Demo live bed"' in HTML                                         # a pretend sensor kit is still named for what it is


def test_the_page_asks_nothing_from_the_internet():
    css = (UI / "app.css").read_text(encoding="utf-8")
    page = (UI / "index.html").read_text(encoding="utf-8")
    fonts = re.findall(r"url\((.*?)\)", css)
    assert len(fonts) == 3 and all((UI / f).is_file() for f in fonts)
    assert not re.search(r"(src|<link[^>]*href)=\"https?:", page) and "@import" not in css
    assert not re.search(r"fetch\([\"'`]https?:", HTML)
    server = (UI.parent / "server.py").read_text(encoding="utf-8")
    assert all(Path(f).name in server for f in fonts)
    for licence in ("OFL.txt", "OFL-Archivo.txt"):
        assert "SIL OPEN FONT LICENSE" in (UI / "fonts" / licence).read_text(encoding="utf-8").upper()


@needs_node
def test_a_box_means_outside_the_range_the_server_sent():
    assert js("[53.6,53.4,78.4,78.6,null].map(v=>outside(v,[54,78]))") == [0, -1, 0, 1, 0]
    assert js("[outside(200,null),outside(37.54,[36.4,37.5],1),outside(37.56,[36.4,37.5],1)]") == [0, 0, 1]
    assert "2*n[1]" not in HTML and "normalRange" not in HTML                     # the page never works out a range itself


@needs_node
def test_low_oxygen_on_an_ok_bed_asks_for_a_check():
    n = "[94,99]"
    assert js("lowOxygen('ok',91,%s,false)" % n) == "Check the oxygen reading. 91% is 3 points below this patient's normal."
    assert js("lowOxygen('ok',91,[86,97],false)") == "Check the oxygen reading. 91% is low."       # low for anyone
    assert js("lowOxygen('ok',90,[86,94],true)") is None                          # usual for this patient with COPD
    assert js("lowOxygen('ok',83,[78,90],true)") == "Check the oxygen reading. 83% is low."
    assert js("[lowOxygen('ok',97,%s),lowOxygen('ok',null,%s),lowOxygen('ALERT',80,%s)]" % (n, n, n)) == [None] * 3


@needs_node
def test_a_strip_says_one_line_of_eight_words_at_most():
    lines = js(
        "(()=>{ const out=[]; for(const k of ['ALERT','REVIEW','LOST','UNKNOWN','ok','warm']) for(const first_alert of [null,11.7]) for(const stale of [true,false])"
        " for(const check of [null,{kind:'bp'},{kind:'sensor',sensor:'temp'}]) for(const low of [null,'x']) for(const late of [[],['Breathing (camera): 40 min ago']])"
        " for(const short of ['Oxygen 2 points below normal','Readings within normal']) out.push(stripLine({short,vitals:{hr:70,resp_rate:14,t_core:37,spo2:88},first_alert,check,stale},k,low,late)); return out; })()")
    assert len(lines) > 200 and all(line and len(line.split()) <= 8 for line in lines)
    assert js("stripLine({short:'x',check:{kind:'bp'}},'REVIEW')") == "Take a blood pressure"
    assert js("stripLine({short:'x',vitals:{hr:70,resp_rate:14,t_core:37,spo2:91.2},first_alert:3},'ok','low')") == "Oxygen 91% is low: check it"


def test_the_demo_checklist_never_says_hours_overdue():
    part = HTML[HTML.index("function bundleSince("):HTML.index("setInterval(()=>{ if(tabNow()")]
    assert "careNow()-fa:CARE().opened" in part and "opened:null" in HTML
    assert "h ago" not in HTML[HTML.index("function renderBundleBar("):HTML.index("/* ---------------- tabs */")]


def test_evidence_shows_false_alarms_and_the_full_comparison_stays_on_its_page():
    page = (UI / "index.html").read_text(encoding="utf-8")
    assert page.index('id="kpis"') < page.index('id="fairness"') < page.index('id="limits"') < page.index('id="evMarks"')     # results first, then what it can't do, always open
    part = HTML[HTML.index("async function renderSoFar("):HTML.index("when sepsis might start (Why)")]
    assert "/api/lab/real" in part and "This isn't the final test." in part and "one final test" in part and 'row("False alarms"' in part and "The final test page has every comparison" in part
    assert "NEWS2 clearly ${t} more than the SI" in (UI / "lab.js").read_text(encoding="utf-8")
    assert "same_hours_without_sepsis" in part and "beyond_luck" in part           # a catch is never shown without the luck beside it


@needs_node
def test_event_labels_never_overlap_each_other_or_a_line():
    check = """(()=>{ let bad=0, n=0, short=0; for(const w of [360,820]) for(let a=16;a<w-16;a+=w/23) for(let b=16;b<w-16;b+=w/29) for(let c=16;c<w-16;c+=w/19){
      let it=[{x:a,w:92},{x:b,w:100},{x:c,w:104}], p=placeLabels(it,w); n++;
      if(!p){ short++; it=[{x:a,w:46},{x:b,w:56},{x:c,w:50}]; p=placeLabels(it,w); if(!p){ bad++; continue; } }
      const box=p.map((q,i)=>q.side>0?[it[i].x+7,it[i].x+7+it[i].w]:[it[i].x-7-it[i].w,it[i].x-7]);
      for(let i=0;i<3;i++){ if(box[i][0]<0||box[i][1]>w) bad++; for(let j=0;j<3;j++) if(i!==j){
        if(p[i].level===p[j].level&&box[i][0]<box[j][1]&&box[j][0]<box[i][1]) bad++;
        if(p[j].level<=p[i].level&&it[j].x>box[i][0]&&it[j].x<box[i][1]) bad++; } } } return [bad,n,short]; })()"""
    bad, n, short = js(check)
    assert n > 10000 and bad == 0 and short < n / 100                             # the short words are a rare fallback
    assert [q["side"] for q in js("placeLabels([{x:180,w:92},{x:184,w:100}],360)")] == [-1, 1]      # close lines keep their order


@needs_node
def test_an_ok_bed_with_no_reading_says_which_sensor_to_check():
    full = "{hr:70,spo2:97,resp_rate:14,t_core:36.8}"
    assert js("[silent('ok',%s),face('ok',%s)]" % (full, full)) == [None, "ok"]
    for gone, words in (("hr", "Check the pulse sensor"), ("spo2", "Check the pulse sensor"), ("resp_rate", "Check the camera"),
                        ("t_core", "Check the temperature sensors")):
        f = "{...%s,%s:null}" % (full, gone)
        assert js("KTEXT[face('ok',%s)]" % f) == "CHECK SENSOR"
        line = js("stripLine({short:'Readings within normal',vitals:%s,first_alert:3},'ok',null,[])" % f)
        assert line == words + ": no reading" and len(line.split()) <= 8
        assert js("face('ALERT',%s)" % f) == "ALERT" and js("face('REVIEW',%s)" % f) == "REVIEW"      # never softens a warning
    beds = "[{status:'ok',vitals:%s},{status:'ok',vitals:{...%s,hr:null}},{status:'REVIEW',vitals:%s}]" % (full, full, full)
    assert js("wardOrder(%s).map(b=>face(kind(b.status),b.vitals))" % beds) == ["REVIEW", "GONE", "ok"]


STAY = ("(()=>{ const s=[]; for(let i=0;i<=360;i++){ const t=i/12; s.push({t, risk:.5, status:t<14.3?'ok':t>20&&t<20.2?'REVIEW - x':'ALERT',"
        " prog:{summary:'97% chance of onset within 6 h; risk steady'}}); } return s; })()")


@needs_node
def test_a_long_alert_says_how_long_it_has_lasted_instead_of_a_forecast():
    at = "outlook(%s,Math.round(%s*12),kind(%s[Math.round(%s*12)].status))"
    say = lambda t: js(at % (STAY, t, STAY, t))
    assert "within 6 h" in say(14.5)                                              # a new alert still gives the forecast
    assert say(18) == "It has been alerting for 3.7 h without a break."
    for t in (15.5, 20.1, 20.3, 25.8, 30):
        assert "within" not in say(t) and "chance" not in say(t)
    body = HTML[HTML.index("const outlook"):HTML.index("// Alert history at a moment")]
    assert "onset_hours" not in body and "info" not in body                       # the simulated onset never decides it


@needs_node
def test_alert_history_uses_nothing_after_the_chosen_time():
    cut = js("pastEvents(%s,Math.round(18*12))" % STAY)
    assert len(cut) == 1 and cut[0]["going"] and cut[0]["t1"] == pytest.approx(18) and cut[0]["t1"] - cut[0]["t0"] == pytest.approx(3.67, abs=.01)
    assert cut == js("pastEvents(%s.slice(0,18*12+1),18*12)" % STAY)                 # the same as if the later records didn't exist
    assert [e["k"] for e in js("pastEvents(%s,300)" % STAY)] == ["ALERT", "REVIEW", "ALERT"]
    assert js("pastEvents(%s,12)" % STAY) == []
    part = HTML[HTML.index("function renderAlerts("):HTML.index('$$("#fbar button")')]
    assert "pastEvents(recs,S.now)" in part and "began<=now" in part and "spans(" not in part


def test_real_patient_counts_explain_the_ones_in_between():
    assert 'id="recLate"' in HTML and "The other ${c.late" in HTML and "after the hours shown here" in HTML


def test_the_page_never_hides_the_browsers_own_functions():
    """A top-level function called `history` once replaced window.history, and the ward stopped loading."""
    code = (UI / "app.js").read_text(encoding="utf-8")
    names = set(re.findall(r"^(?:async )?(?:function|const|let|var)\*? ([A-Za-z_$][\w$]*)", code, re.M))
    taken = {"history", "location", "document", "window", "navigator", "screen", "event", "name", "status", "top", "parent", "self", "origin",
             "fetch", "open", "close", "stop", "print", "find", "focus", "blur", "scroll", "alert", "confirm", "prompt", "performance", "crypto"}
    assert len(names) > 80 and not names & taken, names & taken


@needs_node
def test_evidence_claims_nothing_until_a_result_is_approved():
    code = HTML[HTML.index("/* evidence:start"):HTML.index("/* evidence:end */")]
    waiting = js("evidenceView(null)", code)
    assert waiting["groups"] == [{"k": "wait", "name": "Waiting", "n": 14933, "range": "", "note": "No result yet"}]
    assert "not opened yet" in waiting["head"] and "caught 1" not in waiting["head"].lower()
    plan = (UI.parents[1] / "docs" / "plans" / "PHASE3_PLAN.md").read_text(encoding="utf-8")
    assert "14,933" in plan                                                       # the locked patients, counted in the plan
    done = js("evidenceView({caught:{n:3,range:'a'},missed:{n:2},false_alarm:{n:5},quiet:{n:7},compare:'c',source:'s'})", code)
    assert done["head"] == "Prodrome caught 3 of 5 sepsis patients." and [g["n"] for g in done["groups"]] == [3, 2, 5, 7]


@needs_node
def test_care_shows_the_first_step_still_to_do():
    code = HTML[HTML.index("/* step:start"):HTML.index("/* step:end */")]
    steps = "[{id:'a'},{id:'b'},{id:'c',cond:'fluids'},{id:'d'}]"
    def step(done, skip, need="{}"):
        found = js(f"nextStep({steps},{{done:{done},skip:{skip}}},{need})", code)
        return found and found["id"]
    assert step("{}", "{}") == "a" and step("{a:0}", "{}") == "b"                  # done at hour 0 still counts as done
    assert step("{a:1}", "{b:true}") == "d" and step("{a:1,b:1}", "{}", "{fluids:true}") == "c"
    assert step("{a:1,b:1,d:1}", "{}") is None


def test_care_says_past_patients_are_for_practice():
    assert "For practice only. This is a past patient, so nothing you do here changes their care." in HTML
    assert "Practice only: a real past patient, replayed. ${byAI()" in HTML


def test_the_server_only_shows_an_approved_result(tmp_path):
    from prodrome.server import evidence
    f = tmp_path / "evidence.json"
    assert evidence(f) is None
    for text, shown in [("not json", False), ('{"caught": {"n": 1}}', False), ('{"approved": "yes"}', False), ('{"approved": true}', True)]:
        f.write_text(text, encoding="utf-8")
        assert (evidence(f) is not None) == shown, text


def test_every_bed_keeps_its_place_and_urgent_ones_are_named_at_the_top():
    replay = (UI / "replay.js").read_text(encoding="utf-8")
    rows = replay[replay.index("function paintRows("):replay.index("/* The large panel")]
    assert "a.bed<b.bed?-1:1" in rows and "box.append(makeBed(b))" in rows and "insertBefore" not in rows
    assert "headOf(j.beds)" in rows and "R.centre=centreOf(j.beds,2)" in rows          # the count at the top, and the panel opens on the most urgent bed


@needs_node
@pytest.mark.parametrize("saved, theme", [(None, "light"), ({"v": 3, "theme": "dark"}, "light"), ({"theme": "auto"}, "light"),
                                          ({"v": 4, "theme": "dark"}, "dark"), ({"v": 4, "theme": "auto"}, "auto")])
def test_every_page_starts_white_and_black_stays_a_choice(saved, theme):
    app = (UI / "app.js").read_text(encoding="utf-8")
    part = app[app.index("const SET_DEF = "):]
    part = part[:part.index("\n", part.index("try{ const old=JSON.parse(localStorage"))]
    store = "const localStorage={getItem:()=>%s};\n" % json.dumps(None if saved is None else json.dumps(saved))
    assert js("SET.theme", store + part) == theme


def test_shared_script_only_finds_and_sorts():
    live = (UI / "live.js").read_text(encoding="utf-8")
    assert not re.search(r"fetch\(|https?:|localStorage|XMLHttpRequest", live)       # it can't read, send or change patient data
    for page in ("index.html", "lab.html", "si.html", "about.html"):
        p = (UI / page).read_text(encoding="utf-8")
        assert '<script src="live.js"></script>' in p and 'id="findBtn"' in p
    assert '"/live.js"' in (UI.parent / "server.py").read_text(encoding="utf-8")


@needs_node
def test_the_news2_advice_follows_the_published_chart():
    replay = (UI / "replay.js").read_text(encoding="utf-8")
    f = replay[replay.index("function newsBand(b)"):]
    f = f[:f.index("\n")]
    said = js("[[0,0],[2,1],[3,3],[4,2],[5,3],[6,2],[7,2],[12,3]].map(([score,most])=>newsBand({score,points:{hr:most}})[0])", f)
    assert said == ["Low", "Low", "Low-med", "Low", "Medium", "Medium", "High", "High"]


@needs_node
def test_the_large_panel_shows_your_bed_or_the_most_urgent_one():
    replay = (UI / "replay.js").read_text(encoding="utf-8")
    f = replay[replay.index("function focusOf()"):]
    f = f[:f.index("\n")]
    beds = "cur:{beds:[{bed:'Bed 2'},{bed:'Bed 1'},{bed:'Bed 3'}]}"
    shown = lambda more: js("focusOf()", "const R={%s,%s};\n" % (beds, more) + f)
    assert shown("centre:['Bed 3']") == "Bed 3" and shown("centre:[]") == "Bed 1"
    assert shown("centre:['Bed 3'],sel:'Bed 2'") == "Bed 2"                              # your choice stays
    assert shown("centre:['Bed 3'],sel:'Bed 9'") == "Bed 3"                              # a bed that left is not kept
    assert shown("centre:['Bed 3','Bed 1'],foc:'Bed 1'") == "Bed 1"                      # it doesn't jump while its bed is still urgent


def test_every_id_is_used_once():
    """Two elements with one id left "What has happened so far" blank: the list was written into a hidden page instead."""
    for page in ("index.html", "lab.html", "si.html", "about.html", "login.html"):
        ids = re.findall(r'\bid="([^"$]+)"', (UI / page).read_text(encoding="utf-8"))
        assert len(ids) == len(set(ids)), [i for i in ids if ids.count(i) > 1]


def test_the_large_panel_always_lists_every_reading():
    """A missing reading is named as missing. It is never left out or called normal."""
    replay = (UI / "replay.js").read_text(encoding="utf-8")
    f = replay[replay.index("function paintFocus("):replay.index("const MUNIT")]
    assert "R.keys.map(k=>`<div class=\"mrow\"" in f and '"no reading"' in f and "normal" not in f.lower()


def test_every_page_script_can_be_read_by_a_browser():
    if not shutil.which("node"):
        pytest.skip("needs Node.js")
    for f in sorted(UI.glob("*.js")):
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, "%s: %s" % (f.name, r.stderr[:300])


def test_evidence_shows_both_settings_and_never_mixes_them():
    js, page = (UI / "app.js").read_text(encoding="utf-8"), (UI / "index.html").read_text(encoding="utf-8")
    pairs = js[js.index("const PAIRS="):js.index("const pair=n=>")]
    assert "The Ward's setting" in pairs and '["NEWS2 tuned"]' in pairs and "About one call a day" in pairs
    assert "including the main question we set first" in js and "This was our main question" in (UI / "lab.js").read_text(encoding="utf-8")      # every result stays on its own page
    assert page.index('id="evCrowd"') < page.index('id="pairs"') < page.index('id="kpis"') and "gap)+row(" in js


def test_the_back_button_returns_to_the_last_page_of_the_app():
    js = (UI / "app.js").read_text(encoding="utf-8")
    show = js[js.index("function showTab(id){"):js.index("function swap(")]
    assert "before=tabNow()" in show and show.index("before=tabNow()") < show.index("s.hidden = s.id!==tab") and '"pushState":"replaceState"' in show


def test_a_lost_connection_is_said_and_old_readings_are_never_shown_as_a_new_hour():
    js, page = (UI / "replay.js").read_text(encoding="utf-8"), (UI / "index.html").read_text(encoding="utf-8")
    lost = js[js.index("function lost(h){"):js.index("function setHour(j){")]
    assert "runPlay(false)" in lost and '$("#hour").value=R.hour' in lost and "This is still" in lost and "askHour(h)" in lost
    assert 'id="lost" role="alert" hidden' in page and '$("#lost").hidden=true' in js[js.index("function setHour(j){"):]


def test_every_us_fact_names_its_source_and_shows_in_the_ward_and_research():
    live, lab, page = ((UI / f).read_text(encoding="utf-8") for f in ("us.js", "lab.js", "index.html"))
    block = live[live.index("const FROM={"):live.index("window.usFacts")]
    sources, facts = block.split("const US={")
    known = set(re.findall(r"(\w+):\[", sources))
    found = dict(re.findall(r'(\w+):\["[^"]+","[^"]+","(\w+)"\]', facts))
    assert len(found) == 12 and set(found.values()) <= known and all(u.startswith("https://") for u in re.findall(r'","(http[^"]+)"', sources))
    used = " ".join(re.findall(r'usFacts\("([^"]+)"\)', live + lab) + re.findall(r'\["[^"]+","([a-z ]+)"\]', lab[lab.index("Sepsis in the United States"):][:400])).split()
    assert set(used) == set(found) and 'id="usBox"' in page


def test_the_kit_prices_on_the_hardware_page_match_the_parts_list_and_add_up():
    lab, plan = (UI / "lab.js").read_text(encoding="utf-8"), (UI.parents[1] / "docs" / "HARDWARE_PLAN.md").read_text(encoding="utf-8")
    kit = [float(p) for p in re.findall(r'"\$([\d.]+)"', lab[lab.index("const KIT=["):lab.index("const KITPIC")])]
    rows = [float(p) for p in re.findall(r"\| \$([\d.]+) \|\n", plan.split("**Shopping list**")[1].split("**Total**")[0])]
    assert kit == rows[:3] and f"${sum(kit):.2f}" in lab and round(sum(rows[:4])) == 79 and "about $79" in lab
    assert f"**~${sum(rows):.0f}**" in plan
