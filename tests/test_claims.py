"""Every result we state in words is compared with the saved result files, so a claim can't drift away from its evidence."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "prodrome" / "ui"
LUCK = json.loads((ROOT / "results_final" / "luck_all.json").read_text(encoding="utf-8"))["final_test"]
CURVES = json.loads((ROOT / "results_final" / "curves.json").read_text(encoding="utf-8"))
V4, TUNED, USUAL = "Version 4", "NEWS2 tuned", "NEWS2 at 5 or more"


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def spread(q):
    return "%.0f%% (%.0f to %.0f)" % tuple(100 * x for x in [q["value"]] + q["ci95"])


def table_row(work, model):
    m = LUCK[work][model]
    return "%.2f | %s | %s |" % (m["calls_per_day"], spread(m["caught"]), spread(m["beyond_luck"]))


def test_the_readme_results_match_the_saved_files():
    text = read("README.md")
    for work, model in (("0.5", V4), ("0.5", TUNED), ("1.0", V4), ("NEWS2", USUAL)):
        assert table_row(work, model) in text, (work, model, table_row(work, model))
    assert f"{CURVES['patients']:,} past ICU patients" in text and f"{CURVES['septic']} of them" in text
    missed = round(100 - 100 * LUCK["0.5"][V4]["caught"]["value"])
    assert "final test" in text and "missed %d%%" % missed in text and "new hospital" in text              # the limits sit beside the numbers


def test_the_words_in_the_demonstration_match_the_saved_files():
    demo = next(l for l in (UI / "lab.js").read_text(encoding="utf-8").split("\n") if "the SI warned" in l)
    m = LUCK["0.5"]
    said = [int(x) for x in re.search(r"the SI warned (\d+)%.*?warned (\d+)%.*?by luck for (\d+)%", demo).groups()]
    assert said == [round(100 * q["value"]) for q in (m[V4]["caught"], m[TUNED]["caught"], m[V4]["same_hours_without_sepsis"])]


def test_we_call_a_result_clear_only_when_its_range_leaves_out_zero():
    js = (UI / "lab.js").read_text(encoding="utf-8")
    assert "q.ci95[0]>0?" in js[js.index(" sure=q=>"):][:300]                                  # the page decides from the range, not from a typed word


@pytest.mark.parametrize("page", ["strengths", "news2", "versus", "versions", "people"])
def test_pages_with_results_say_how_sure_they_are(page):
    js = (UI / "lab.js").read_text(encoding="utf-8")
    code = (UI / "si.js").read_text(encoding="utf-8") if page == "versions" else js
    assert "${CHECKED}" in code[code.index("P.%s={" % page):].split("\n}};")[0]
    note = js[js.index("CHECKED="):][:700]
    assert "final test" in note and f"{CURVES['patients']:,}" in note and f"{CURVES['septic']} with sepsis" in note and 'href="#proof"' in note


def test_no_page_claims_a_new_hospital_or_a_proven_benefit():
    for name in ("lab.js", "si.js", "index.html", "app.js", "replay.js", "ai.js"):
        text = (UI / name).read_text(encoding="utf-8")
        assert not re.search(r"none of them were used to train it|clinically proven|saves lives|never misses|state.of.the.art", text, re.I), name


def test_what_we_say_about_a_new_hospital_follows_the_saved_results():
    out = {n: json.loads((ROOT / "results_outside_hospitals" / (n + ".json")).read_text(encoding="utf-8")) for n in ("swap_A", "swap_B", "setup_A", "setup_B", "eicu")}
    low = {n: out[n]["ranking"]["Version 4 minus NEWS2"]["auroc"]["ci95"][0] for n in ("swap_A", "swap_B", "eicu")}
    assert low["swap_A"] > 0 and low["swap_B"] > 0 and low["eicu"] < 0                          # "in both directions of a swap ... but not on a small set"
    both = [w for w in ("0.5", "1.0") for way in ("set up", "taught") if all(out[n]["verdict"][way][w] == "better" for n in ("setup_A", "setup_B"))]
    assert not both and "weren't clearly better than NEWS2's at both" in read("results_outside_hospitals", "report.md")
    assert "but not on a small set from other US hospitals" in read("README.md")
    for n in out:                                                                               # group results only
        assert not re.search(r'"(id|ids|pid|stay_ids)"', json.dumps(out[n]))


def test_the_final_test_is_told_the_same_way_everywhere():
    f, e = (json.loads(read("results_final", n + ".json")) for n in ("final", "evidence"))
    assert (f["patients"], f["septic"]) == (14933, 530) == (CURVES["patients"], CURVES["septic"])
    assert f["alerts"][V4]["0.5"]["caught"]["value"] == pytest.approx(LUCK["0.5"][V4]["caught"]["value"])
    assert {k: e[k]["n"] for k in ("caught", "missed", "false_alarm", "quiet")} == {k: v for k, v in f["marks"].items() if k != "late_left_out"}
    assert sum(f["marks"].values()) == f["patients"]
    for text in (read("README.md"), read("results_final", "report.md"), e["compare"]):
        assert f["answer"] in " ".join(text.split()).lower().replace("news2", "NEWS2"), text[:80]
    low, high = f["differences"]["main"]["beyond_luck"]["ci95"]                       # an unclear gap is never told as a win
    assert low < 0 < high and "No clear gap" in read("prodrome", "ui", "app.js") and all("beyond luck" in t and "not clear" in t for t in (read("README.md"), read("results_final", "report.md"), e["compare"]))
    assert not re.search(r"\bp[01]\d{5}\b", json.dumps(f) + json.dumps(e) + json.dumps(CURVES))
