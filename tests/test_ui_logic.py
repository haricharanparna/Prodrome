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


def js(expr):
    out = subprocess.run(["node", "-e", PURE + "\nprocess.stdout.write(JSON.stringify(%s))" % expr],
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
    ({"patientTab": True, "isLive": False, "hasLive": True}, True),               # a simulated bed is open
    ({"wardTab": True}, True),
    ({"wardTab": True, "hasLive": True}, True),                                   # says which beds are which
    ({"isLive": True}, True),                                                     # Model, About: simulated results
])
def test_simulated_data_label(state, simulated):
    text = js("dataLabel(%s)" % json.dumps(state))
    assert ("simulated data" in text) is simulated and "not for clinical use" in text
    assert "not a medical device" in text and "not tested on real sensors" in text and "Research prototype" in text
    assert ("simulated data" in js("dataBadge(%s)[0]" % json.dumps(state))) is simulated
    if state.get("wardTab") and state.get("hasLive"):
        assert "live bed: sensor readings" in text and "other beds: simulated data" in text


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
    assert js("[[70,0.4],[70,-1.6],[70,3],[70,-9]].map(a=>vsNormal(...a))") == ["usual", "a little lower", "higher", "much lower"]
    assert js("[vsNormal(null,0),vsNormal(70,null),pct(null),pct(0.531)]") == ["no reading", "no reading", "–", "53%"]


@needs_node
def test_a_high_risk_is_never_called_low():
    assert js("riskText(0.97,0.13,[])").startswith("The risk is raised: 97%.")
    assert js("riskText(0.5,0.13,['temperature'])") == "The risk is raised: 50%. It comes mostly from temperature."
    assert js("riskText(0.01,0.13,['temperature'])") == "The risk is below the alert level: 1%."
    assert "The risk is low" not in HTML


def test_a_bed_opens_at_its_latest_reading_so_it_matches_the_ward():
    part = HTML[HTML.index("function openRun("):HTML.index("/* ---------------- time / replay */")]
    assert "setNow(j.records.length-1)" in part and "play(true)" not in part


def test_ok_is_never_described_as_healthy():
    assert "Nothing unusual" not in HTML and "No warning right now" in HTML


def test_folded_sections_open_when_something_links_to_them():
    for part in ("vitals", "obs"):
        assert re.search(rf'<details class="more" id="{part}">', HTML), part
    for part in ("medlog", "handover", "scores", "fairness"):
        assert re.search(rf'<details class="part sec" id="{part}">', HTML), part
    for part in ("why", "compare", "alerts", "records"):                          # always open now
        assert re.search(rf'<div class="part line" id="{part}">', HTML), part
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
    assert "simulated" in js("dataLabel(%s)" % (at % "false"))
    assert "simulated" in js("dataLabel({wardTab:false, realRecords:true})")      # other tabs still show simulated patients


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


def test_text_colours_are_readable_in_both_themes():
    css = (UI / "app.css").read_text(encoding="utf-8")
    light, dark = _tokens(css, ":root{--bg"), _tokens(css, ":root[data-theme=dark]{")
    assert dark == _tokens(css, ":root:not([data-theme=light]){")                 # dark by choice and by system match
    cb = _tokens(css, "html[data-cb=on]:root{")
    assert cb["alert"] != light["alert"] and cb["review"] != light["review"]
    for base in (light, dark):
        for extra in ({}, cb):
            t = dict(base, **extra)
            pairs = [(a, b) for a in ("ink", "mute", "green") for b in ("bg", "pale")]
            for a, b in pairs + [("bg", "ink"), ("onalert", "alert"), ("onreview", "review"), ("onbtn", "btn"), ("onbar", "bar")]:
                assert _ratio(t[a], t[b]) >= 4.5, (a, b, t[a], t[b])


def test_the_monitor_is_readable():
    m = dict(re.findall(r"(\w+):\"(#[0-9a-f]{6})\"", re.search(r"const M = \{.*", HTML).group(0)))
    for name in ("ink", "dim", "hr", "spo2", "breath", "temp"):
        assert _ratio(m[name], m["bg"]) >= 4.5, name
    css = (UI / "app.css").read_text(encoding="utf-8")
    for start in (":root{--bg", "html[data-cb=on]:root{"):                        # event lines are shapes, so 3:1
        t = _tokens(css, start)
        assert _ratio(t["alertline"], m["bg"]) >= 3 and _ratio(t["review"], m["bg"]) >= 3


def test_alert_and_review_differ_in_brightness_for_colour_blind_readers():
    css = (UI / "app.css").read_text(encoding="utf-8")
    for start in (":root{--bg", "html[data-cb=on]:root{"):
        t = _tokens(css, start)
        assert _ratio(t["alert"], t["review"]) >= 3


def test_simulated_data_is_quiet_but_still_said_on_every_page():
    page = (UI / "index.html").read_text(encoding="utf-8")
    assert page.index('id="dataLabel"') > page.index("</main>")                   # outside the tabs, so all five show it
    assert "From simulated patients. There is no valid accuracy figure for real patients yet." in page


def test_the_page_asks_nothing_from_the_internet():
    css = (UI / "app.css").read_text(encoding="utf-8")
    page = (UI / "index.html").read_text(encoding="utf-8")
    fonts = re.findall(r"url\((.*?)\)", css)
    assert len(fonts) == 3 and all((UI / f).is_file() for f in fonts)
    assert not re.search(r"(src|<link[^>]*href)=\"https?:", page) and "@import" not in css
    assert not re.search(r"fetch\([\"'`]https?:", HTML)
    server = (UI.parent / "server.py").read_text(encoding="utf-8")
    assert all(Path(f).name in server for f in fonts)
    assert (UI / "fonts" / "OFL.txt").is_file() and (UI / "fonts" / "OFL-Mono.txt").is_file()


@needs_node
def test_a_box_means_outside_the_range_that_is_printed():
    assert js("normalRange([66.4,6.2])") == [54, 78]
    assert js("normalRange([98.2,1.6],0,100)") == [95, 100]                       # oxygen can't pass 100
    assert js("normalRange([36.94,.31],1)") == [36.4, 37.5]
    assert js("[normalRange(null),normalRange([60,0]),normalRange([60,null])]") == [None] * 3
    assert js("[53.6,53.4,78.4,78.6,null].map(v=>outside(v,[54,78]))") == [0, -1, 0, 1, 0]
    assert js("outside(200,null)") == 0


@needs_node
def test_low_oxygen_on_an_ok_bed_asks_for_a_check():
    n = "[96.5,1.2]"
    assert js("lowOxygen('ok',91,%s,false)" % n) == "Check the oxygen reading. 91% is 6 points below this patient's normal."
    assert js("lowOxygen('ok',91,[91.5,3],false)") == "Check the oxygen reading. 91% is low."      # low for anyone
    assert js("lowOxygen('ok',90,[90,2],true)") is None                           # usual for this patient with COPD
    assert js("lowOxygen('ok',83,[84,3],true)") == "Check the oxygen reading. 83% is low."
    assert js("[lowOxygen('ok',97,%s),lowOxygen('ok',null,%s),lowOxygen('ALERT',80,%s)]" % (n, n, n)) == [None] * 3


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
