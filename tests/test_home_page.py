"""The home page's saved data: it must match the project's own results and contain only simulated patients."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA, HOME = ROOT / "web" / "src" / "saved", ROOT / "prodrome" / "ui" / "home"


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_results_on_the_home_page_match_the_evidence_numbers():
    ours, real = _load("evidence.json"), json.loads((ROOT / "results" / "results.json").read_text(encoding="utf-8"))["test_siteA"]
    for who, name in (("prodrome", "Prodrome"), ("news2", next(k for k in real if k.startswith("NEWS2")))):
        for k, v in ours[who].items():
            assert v == pytest.approx(real[name].get(k, 0), abs=6e-4), (who, k)
    p, n = ours["prodrome"], ours["news2"]
    assert (round(p["patients_detected"] * ours["septic"]), round(n["patients_detected"] * ours["septic"])) == (40, 21)
    assert 2.9 < p["false_alarms_per_patient_day"] / n["false_alarms_per_patient_day"] < 3.1            # "Three times the false alarms"


def test_the_beds_are_simulated_and_bed_4_warns_when_the_page_says():
    b4, b6 = _load("bed4.json"), _load("bed6.json")
    assert b4["simulated"] is True and b6["simulated"] is True
    assert f"{b4['first_alert']:.1f}" == "14.3" and f"{b4['onset']:.1f}" == "17.6"


def test_bed_6_really_has_models_that_disagree_at_its_review():
    bed = _load("bed6.json")
    i = bed["status"].index("REVIEW")
    assert abs(bed["t"][i] - 25.5) < 0.05
    gap = [max(m[k] for m in bed["models"]) - min(m[k] for m in bed["models"]) for k in range(len(bed["t"]))]
    assert max(gap[i:i + 4]) > 0.5 and max(gap[:6]) < 0.1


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
    assert "There is no valid accuracy figure for real patients yet." in code and "finger temperature sensor" in code


def test_the_film_stops_at_the_end_and_offers_the_ward_or_another_watch():
    code, source = (HOME / "home.js").read_text(encoding="utf-8"), (ROOT / "web" / "src" / "Home.tsx").read_text(encoding="utf-8")
    assert "Click here to open the live ward" in code and "Watch again" in code and "Six simulated beds" not in code
    assert "% scenes.length" not in source                                                       # it used to start over by itself


def test_the_opening_goes_dark_before_the_name_and_respects_reduced_motion():
    source, blood = ((ROOT / "web" / "src" / n).read_text(encoding="utf-8") for n in ("Home.tsx", "blood.ts"))
    a, b = map(float, re.search(r"dark = \(q: number\) => span\(q, ([\d.]+), ([\d.]+)\)", blood).groups())
    word = float(re.search(r"word: \[([\d.]+)", blood).group(1))
    assert a < b < word and "sound.hush" in source
    assert "reduce ? <Stills />" in source                                                      # no flashes or shaking for readers who asked for less motion
