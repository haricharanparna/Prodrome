"""The dashboard's status logic, run in Node on the exact code the page uses (skipped if Node isn't installed)."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

HTML = (Path(__file__).resolve().parents[1] / "prodrome" / "ui" / "index.html").read_text(encoding="utf-8")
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
