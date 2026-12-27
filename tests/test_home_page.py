"""The home page's saved data: it must match the project's own results, and its two beds are made by computer."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA, HOME = ROOT / "web" / "src" / "saved", ROOT / "prodrome" / "ui" / "home"


def _load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def test_results_on_the_home_page_match_the_final_test():
    ours, luck = _load("evidence.json"), json.loads((ROOT / "results_final" / "luck_all.json").read_text(encoding="utf-8"))["final_test"]
    for part, level, news in (("usual", "NEWS2", "NEWS2 at 5 or more"), ("quiet", "0.5", "NEWS2 tuned")):
        for who, name in (("prodrome", "Version 4"), ("news2", news)):
            real = luck[level][name]
            assert ours[part][who]["caught"] == pytest.approx(real["caught"]["value"], abs=6e-5)
            assert ours[part][who]["beyond_luck"] == pytest.approx(real["beyond_luck"]["value"], abs=6e-5)
            assert ours[part][who]["false"] == pytest.approx(real["any_alarm"]["without sepsis"]["value"], abs=6e-5)
    assert (ours["patients"], ours["septic"]) == (14933, 530)
    assert luck["NEWS2"]["Version 4 minus NEWS2 at 5 or more"]["beyond_luck"]["ci95"][0] < 0 < luck["0.5"]["Version 4 minus NEWS2 tuned"]["beyond_luck"]["ci95"][0]      # why the page claims the catches and the calls, not more
    assert set(ours) == {"patients", "septic", "usual", "quiet"}                              # totals only, never a patient's readings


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
    assert "Example patient, research prototype. Not a medical device." in code
    assert "made by computer, not real people" in code and not re.search("simulated (patient|night|bed)", code, re.I)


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


def test_one_hard_flick_cannot_skip_scenes():
    src = (ROOT / "web" / "src" / "Home.tsx").read_text(encoding="utf-8")
    assert "useGentleWheel(!reduce)" in src and "e.ctrlKey" in src                              # off with reduced motion, and zooming still works
    ahead, fastest = (float(re.search(name + r" = ([\d.]+)", src).group(1)) for name in ("AHEAD", "FASTEST"))
    shows = [[float(x) for x in m.split(",")] for m in re.findall(r"show: \[([\d., ]+)\]", src[src.index("const OPENING"):src.index("const OPENING") + 2500])]
    gap = min(b[0] - a[0] for a, b in zip(shows, shows[1:])) * int(re.search(r"BEFORE = (\d+)", src).group(1))
    assert len(shows) == 4 and ahead + fastest * 0.7 < gap                                       # screens in a 0.7 second flick, against the closest two scenes
