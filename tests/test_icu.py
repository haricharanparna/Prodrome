"""The real-record models as the app uses them. Stand-in models and made-up patients only."""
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
    assert "Status from NEWS2. Prodrome's risk isn't on this computer." in page
    assert "Status from Prodrome, trained on past ICU records." in page


def test_model_files_never_go_in_git():
    import subprocess
    root = Path(past_ward.__file__).parents[1]
    files = subprocess.run(["git", "ls-files"], cwd=str(root), stdout=subprocess.PIPE).stdout.decode().split()
    assert not [f for f in files if f.endswith((".joblib", ".pem")) or "live_bed.jsonl" in f or "link-secret" in f]
    assert set(VITALS) == {"hr", "rr", "spo2", "temp"}
