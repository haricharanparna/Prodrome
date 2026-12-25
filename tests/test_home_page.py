"""The home page's saved data: it must match the project's own results and hold nothing about a single real patient."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA, HOME = ROOT / "web" / "src" / "saved", ROOT / "prodrome" / "ui" / "home"


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_results_on_the_home_page_match_the_validation_results():
    ours = _load("real.json")
    real = json.loads((ROOT / "results_v2_validation" / "luck_all.json").read_text(encoding="utf-8"))["validation"]
    for part, where in (("quiet", "0.5"), ("busy", "NEWS2")):
        for ours_one, key in zip(ours[part], ("Version 1", "NEWS2 tuned" if part == "quiet" else "NEWS2 at 5 or more")):
            for mine, theirs in (("caught", "caught"), ("luck", "same_hours_without_sepsis"), ("beyond", "beyond_luck")):
                assert ours_one[mine]["value"] == pytest.approx(real[where][key][theirs]["value"], abs=1e-4)
                assert ours_one[mine]["ci95"] == pytest.approx(real[where][key][theirs]["ci95"], abs=1e-4)
            assert ours_one["calls"] == pytest.approx(real[where][key]["calls_per_day"], abs=1e-3)
    p, n = ours["quiet"]
    assert round(p["caught"]["value"] * 100) == round(n["caught"]["value"] * 100) == 50                    # "Half had an ALERT first", "about the same share"
    p, n = ours["busy"]
    assert p["caught"]["value"] > n["caught"]["value"] and p["beyond"]["value"] < n["beyond"]["value"]   # "the extra catches come from alarming on more patients"
    assert (ours["patients"], ours["septic"]) == (6175, 230)


def test_the_page_makes_no_old_claims():
    code = (HOME / "home.js").read_text(encoding="utf-8")
    for old in ("caught all 40", "Learn.", "Compare.", "Ask.", "has learned is normal", "It says so", "120 simulated"):
        assert old not in code, old
    for said in ("Listen.", "Score.", "Warn.", "The final test is not opened yet.", "Luck: same hours, patients without sepsis", "didn't improve detection", "for one simulated patient"):
        assert said in code or said.replace("'", "\\'") in code, said


def test_bed_4_is_simulated_and_warns_when_the_page_says():
    b = _load("bed4.json")
    assert b["simulated"] is True
    assert f"{b['first_alert']:.1f}" == "14.3" and f"{b['onset']:.1f}" == "17.6"
    assert f"{b['onset'] - b['first_alert']:.1f}" == "3.3"


def test_what_the_page_says_about_bed_4s_night_is_true():
    b = _load("bed4.json")
    i = b["t"].index(b["first_alert"])
    assert b["v"]["resp_rate"][i] > b["normal"]["resp_rate"][i][1]                              # breathing is above this patient's normal at the alert
    assert [c["news2"] for c in b["checks"] if c["t"] in (12.0, 16.0)] == [1, 1]                 # "NEWS2 is still 1"


def test_the_home_page_sounds_need_no_files_and_can_be_turned_off():
    code = (HOME / "home.js").read_text(encoding="utf-8")
    assert "createOscillator" in code and not re.search(r"\.(mp3|wav|ogg|m4a)\b", code)
    assert "Turn sound off" in code and "Turn sound on" in code


def test_home_page_works_offline_and_says_what_it_is():
    page, code = (HOME / "index.html").read_text(encoding="utf-8"), (HOME / "home.js").read_text(encoding="utf-8")
    assert not re.search(r'(src|<link[^>]*href)="https?:', page) and "fetch(\"http" not in code
    assert "Simulated patient, research prototype. Not a medical device." in code
    assert "Real past patients. Research prototype. Not a medical device." in code


def test_no_full_red_backgrounds_and_sound_starts_off():
    code, css = ((ROOT / "web" / "src" / name).read_text(encoding="utf-8") for name in ("Home.tsx", "index.css"))
    assert not re.search(r"bg-night|bg-\[#(?:c4161c|4d0810|fdf3f1)|radial-gradient\([^\]]*#(?:a3141d|e2262d|b3131c)", code)     # red means ALERT
    assert "html { background: #000" in css
    sounds = (ROOT / "web" / "src" / "sound.tsx").read_text(encoding="utf-8")
    assert "let wanted = false" in sounds and "startSound" not in code
