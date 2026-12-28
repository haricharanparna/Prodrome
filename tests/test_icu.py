"""The real-record models as the app uses them. Stand-in models and made-up patients only."""
import re
from pathlib import Path

import numpy as np
import pytest

from prodrome import icu, past_ward
from prodrome.inputs import VITALS

SET = {"threshold": 0.0, "hours_in_a_row": 1, "rising": False, "quiet_h": 8}


@pytest.mark.parametrize("n", [1, 2, 3])
@pytest.mark.parametrize("rising", [False, True])
def test_the_ward_calls_alerts_exactly_like_the_results(n, rising):
    from prodrome.phase3 import v2 as V
    rng = np.random.default_rng(n)
    for quiet in (4, 8, 12):
        z = np.cumsum(rng.normal(0, .4, 72))
        s = dict(SET, hours_in_a_row=n, rising=rising, quiet_h=quiet)
        pid = np.zeros(72, int)
        k = np.flatnonzero((V.in_a_row(pid, z >= 0) >= n) & (V.is_rising(pid, z) | (not rising)))
        p = icu.Policy(s)
        assert [h for h in range(72) if p.step(h, z[h])[1]] == V.alerts(pid, z, k, quiet, V.WORSE).tolist()
    assert icu.WORSE == V.WORSE


def stay(hours=12, stop=99):
    t = np.arange(1.0, hours + 1)
    s = {k: (t[t <= stop], np.full((t <= stop).sum(), v) + .1 * (t[t <= stop] % 3)) for k, v in
         {"hr": 80, "rr": 16, "spo2": 97, "temp": 37.0, "sbp": 120}.items()}
    return {"hours": float(hours), "series": s}


def judged(z, why, stop=99, reasons=True):
    s = stay(len(z), stop)
    return past_ward.judge(past_ward.follow(s), s, {h + 1: v for h, v in enumerate(z)}, why, SET, reasons)


def test_an_alert_needs_the_level_and_names_its_reading():
    r = judged([-1, -1, 1, 1, -1], {h: ["hr", "temp"] for h in range(1, 6)})
    assert [x["status"] for x in r] == ["OK", "OK", "URGENT", "URGENT", "OK"] and [x["call"] for x in r] == [False, False, True, False, False]
    assert r[2]["main"] == "hr" and "heart rate" in past_ward.say(r[2]) and "NEWS2" in past_ward.why(r[2])
    assert past_ward.say(r[4]) == "Keep watching: there was an ALERT at hour 3."                  # a cleared ALERT is not forgotten


def test_no_reasons_unless_the_check_was_passed():
    r = judged([1, 1], {1: ["hr"], 2: ["hr"]}, reasons=False)
    assert r[1]["named"] == [] and past_ward.say(r[1]) == "Get a clinician now: the risk is high." and "gives no reasons" in past_ward.why(r[1])


def test_an_alert_on_old_readings_says_so_and_silence_is_never_calm():
    r = judged([1] * 8, {h: ["rr"] for h in range(1, 9)}, stop=3)
    assert r[7]["status"] == "URGENT" and past_ward.say(r[7]) == "Get a clinician now: the risk is high, but the last breathing reading is 5 hours old."
    assert judged([-1] * 8, {}, stop=3)[7]["status"] == "SENSOR"


def test_no_model_file_means_news2_and_the_page_says_which(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_ICU_MODELS", str(tmp_path / "none.joblib"))
    assert icu.load() is None
    page = (Path(past_ward.__file__).parent / "ui" / "replay.js").read_text(encoding="utf-8")
    assert "Status from NEWS2, a score hospitals already use. Prodrome's own risk isn't on this computer." in page
    assert "This SI raises the ALERTs. It learned from 16,890 other ICU patients." in page


def test_only_the_wards_model_is_in_git_and_it_holds_no_patients():
    import subprocess
    root = Path(past_ward.__file__).parents[1]
    files = subprocess.run(["git", "ls-files"], cwd=str(root), stdout=subprocess.PIPE).stdout.decode().split()
    assert not [f for f in files if f != "results/ward_model.joblib" and f.endswith((".joblib", ".pem")) or "live_bed.jsonl" in f or "link-secret" in f]
    assert set(VITALS) == {"hr", "rr", "spo2", "temp"}
    assert icu.INCLUDED.exists() and not re.search(rb"p[01]\d{5}", icu.INCLUDED.read_bytes())
    import joblib
    big, seen = [], set()

    def look(x):
        if id(x) in seen:
            return
        seen.add(id(x))
        if isinstance(x, np.ndarray):
            big.append(x.size)
        for y in x.values() if isinstance(x, dict) else x if isinstance(x, (list, tuple)) else [getattr(x, "__dict__", None)]:
            if y is not None:
                look(y)
    look(joblib.load(icu.INCLUDED))
    assert max(big) < 1000                                  # a table of patients would be far bigger


def sick(z, onset=None, **v):
    s = stay(len(z))
    s["series"].update({k: (np.arange(1., len(z) + 1), np.full(len(z), x)) for k, x in v.items()})
    s["onset_h"] = onset
    return past_ward.judge(past_ward.follow(s), s, {h + 1: x for h, x in enumerate(z) if x is not None}, {}, SET, True)


def test_an_unwell_patient_without_an_alert_never_looks_calm():
    r = sick([-1] * 3, rr=34.0, hr=135.0)[1]
    assert r["status"] == "NEWS2" and not r["call"] and past_ward.say(r) == "Prodrome: no sepsis alert. NEWS2 is %d: check this patient." % r["score"]
    r = sick([-1] * 3, rr=26.0)[1]                                                                 # 3 points in all, but from one reading
    assert r["score"] == 3 and past_ward.say(r) == "Prodrome: no sepsis alert. Breathing alone scores 3 in NEWS2: check this patient."
    r = sick([1, -1, -1], rr=34.0, hr=135.0)
    assert [x["status"] for x in r] == ["URGENT", "NEWS2", "NEWS2"] and "no sepsis alert now" in past_ward.say(r[2]) and "The last ALERT was at hour 1" in past_ward.why(r[2])
    assert sick([-1] * 3)[1]["status"] == "OK"


def test_after_sepsis_begins_the_page_says_so_and_if_it_was_caught():
    r = sick([-1, 1, -1, -1, None, None], onset=5.0)
    assert [x["status"] for x in r][3:] == ["OK", "SEPSIS", "SEPSIS"] and past_ward.say(r[5]) == "Sepsis began at hour 5. Prodrome alerted 3 hours earlier."
    assert all("epsis began" not in past_ward.say(x) for x in r[:4])                               # nothing before the hour it began
    assert past_ward.say(sick([-1] * 4 + [None], onset=5.0)[4]) == "Sepsis began at hour 5. Prodrome missed it."
    early = past_ward.say(sick([1] + [-1] * 13 + [None], onset=15.0)[14])                          # more than 12 hours before is not a catch in the results either
    assert early == "Sepsis began at hour 15. Prodrome missed it: its last ALERT was 14 hours earlier, too early to count."


def test_the_last_hour_of_a_record_is_not_the_first():
    r = sick([-1, -1, None])
    assert r[2]["status"] == "OK" and "no risk for this hour" in past_ward.why(r[2]) and sick([None, -1])[0]["status"] == "WAITING"
