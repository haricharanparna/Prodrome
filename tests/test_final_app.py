"""The final app: what the research pages may and may not touch, and what every page must say."""
import ast
import json
import re
import time
from pathlib import Path

import pytest

from prodrome import server
from prodrome.phase3 import split
from prodrome.research import lab

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "prodrome" / "ui"
lab_js = (UI / "lab.js").read_text(encoding="utf-8")
si_js = (UI / "si.js").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODROME_LAB", str(tmp_path / "lab"))


# ------------------------------------------------------------------ the Lab can't open the final test
def test_no_research_code_can_reach_the_final_test():
    for p in (ROOT / "prodrome" / "research").glob("*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
        names += ["%s.%s" % (n.module or "", a.name) for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names]
        assert not [n for n in names if "phase3" in n or n.endswith((".icu", ".past_ward")) or n in ("icu", "past_ward")], p.name
        assert "read_part" not in p.read_text(encoding="utf-8") and "open_final_test" not in p.read_text(encoding="utf-8"), p.name


def test_every_lab_read_leaves_the_final_test_shut(monkeypatch):
    def never(*a, **k):
        raise AssertionError("the final test was asked for")
    monkeypatch.setattr(split, "read_part", never)
    opened = []
    real_open = open
    monkeypatch.setattr("builtins.open", lambda f, *a, **k: (opened.append(str(f)), real_open(f, *a, **k))[1])
    done = 0
    for path, f in lab.ROUTES.items():
        if path.startswith("get "):
            try:
                f({})
            except Exception as e:                       # many need an id: refusing is fine
                assert not isinstance(e, AssertionError), path
            done += 1
    assert done > 8 and not [o for o in opened if "final_test" in o or "phase3_split" in o]


def test_the_final_test_still_needs_its_flag(tmp_path):
    with pytest.raises(PermissionError):
        split.read_part(tmp_path, "final_test")


# ------------------------------------------------------------------ or change the chosen model
def test_switching_networks_leaves_the_real_patient_model_alone(monkeypatch, tmp_path):
    fake = tmp_path / "icu_models.joblib"
    fake.write_bytes(b"the chosen model")
    monkeypatch.setenv("PRODROME_ICU_MODELS", str(fake))
    before = server.RESULTS
    try:
        s = lab.ROUTES["post model_save"]({"note": "test"})
        lab.ROUTES["post model_use"]({"id": s.get("id") or s.get("in_use")})
        lab.ROUTES["post model_use"]({"id": "start"})
    finally:
        server.RESULTS = before
    assert fake.read_bytes() == b"the chosen model"


def test_nothing_in_the_lab_names_the_real_patient_model():
    for p in (ROOT / "prodrome" / "research").glob("*.py"):
        assert "icu_models" not in p.read_text(encoding="utf-8") and "PRODROME_ICU_MODELS" not in p.read_text(encoding="utf-8"), p.name


def test_real_past_patients_never_use_the_networks():
    s = (ROOT / "prodrome" / "past_ward.py").read_text(encoding="utf-8") + (ROOT / "prodrome" / "icu.py").read_text(encoding="utf-8")
    assert "load_ensemble" not in s and "_state" not in s and "PersonalBaseline" not in s


# ------------------------------------------------------------------ real and simulated are labelled
def test_every_research_page_says_where_its_numbers_come_from():
    pages = set(re.findall(r"^P\.(\w+)=\{", lab_js, re.M))
    kinds = set(re.findall(r"(\w+):", re.search(r"const KIND=\{(.*?)\};", lab_js).group(1)))
    assert pages and pages <= kinds
    assert lab_js.count("${srcNote()}") >= 2                 # both kinds of chart


def test_tested_ideas_and_security_are_stated():
    t = json.dumps(lab.CONTENT["tried"])
    assert "23%" in t and "47%" in t and "didn't help" in t and "no valid result on real patients" in t
    assert "no security expert has reviewed them" in lab_js.lower()
    assert "Not reviewed by a security expert" in (UI / "index.html").read_text(encoding="utf-8")


def test_roadmap_has_no_buttons():
    page = lab_js[lab_js.index("P.roadmap="):lab_js.index("/* ---------------- real patients")]
    assert all(i["next"] for g in lab.CONTENT["roadmap"] for i in g["items"]) and "<button" not in page and "Not built yet" in page and len(lab.CONTENT["roadmap"]) >= 4


# ------------------------------------------------------------------ the real-patient page
def test_real_results_are_totals_that_match_the_saved_ones():
    r = lab.real()
    c, l = r["curves"], r["luck"]
    assert (c["patients"], c["septic"]) == (14933, 530) == (r["final"]["patients"], r["final"]["septic"])
    assert sum(g["patients"] for g in c["groups"] if g["kind"] == "Sex") <= 14933
    assert c["ranking"]["Version 4"]["auroc"]["value"] == pytest.approx(json.loads((ROOT / "results_final" / "final.json").read_text(encoding="utf-8"))["ranking"]["A and B"]["Version 4"]["auroc"]["value"], abs=1e-6)
    old = r["before"]["curves"]                              # the validation results stay beside it
    assert old["patients"] == 6175 and old["septic"] == 230
    saved = json.loads((ROOT / "results_v2_validation" / "results.json").read_text(encoding="utf-8"))["validation"]["ranking"]["A and B"]
    assert old["ranking"]["Version 1"]["auroc"]["value"] == pytest.approx(saved["Version 1"]["auroc"]["value"], abs=1e-6)
    for m in l["0.5"].values():
        if "caught" in m:
            assert "same_hours_without_sepsis" in m and m["beyond_luck"]["value"] == pytest.approx(m["caught"]["value"] - m["same_hours_without_sepsis"]["value"], abs=1e-6)
    for g in c["groups"]:                                    # no group small enough to point at a person
        assert g["patients"] >= 10
    assert not re.search(r"\bp[01]\d{5}\b", json.dumps(r))


def test_the_beyond_luck_sentence_follows_the_numbers():
    m = lambda b: {"beyond_luck": {"value": b}, "any_alarm": {"all patients": {"value": .5}}}
    r = lambda a, b, lo: {"model": "Version 3", "luck": {"NEWS2": {"Version 3": m(a), "NEWS2 at 5 or more": m(b), "Version 3 minus NEWS2 at 5 or more": {"beyond_luck": {"value": a - b, "ci95": [lo, 1]}}}}}
    assert "no better than" in lab.beyond_say(r(.15, .19, -.1)) and "clearly ahead of" in lab.beyond_say(r(.3, .19, .02)) and "not clearly" in lab.beyond_say(r(.2, .19, -.02))


def test_model_card_for_real_patients():
    t = lab.report({"kind": "model_card_real"})["markdown"]
    assert "Not a medical device" in t and "used once" in t and lab._real()["final"]["answer"] in t and "same hours" in t.lower() and lab.beyond_say(lab._real()) in t and "minus false alarms" in t


def test_backup_holds_research_only():
    lab.note({"title": "Kept"})
    b = lab.backup()
    assert b["notes"][0]["title"] == "Kept" and b["experiments"] == []
    assert not re.search(r"password|secret|salt", json.dumps(b), re.I)


def _saved(i="0a1b2c3d", **more):
    e = dict({"id": i, "kind": "stress", "name": "Kept", "created": 1.7e9, "seconds": 1, "config": {}, "versions": {"model": "m"}, "results": {"rows": []}, "notes": "", "history": []}, **more)
    lab._write(lab._path(i), e)
    return e


@pytest.fixture
def readable(monkeypatch):
    monkeypatch.setattr(lab, "experiment_report", lambda e: e["results"]["rows"])      # the reports have their own tests


def test_a_backup_goes_back_and_never_replaces_anything(readable):
    _saved()
    n = lab.note({"title": "First"})
    b = json.loads(json.dumps(lab.backup()))
    lab.delete({"id": "0a1b2c3d"})
    lab.note_delete({"id": n["id"]})
    assert lab.restore(b) == {"experiments": 1, "notes": 1, "already_here": 0}
    assert lab.load("0a1b2c3d")["restored"] and lab.notes()["entries"][0]["title"] == "First"
    lab.edit({"id": "0a1b2c3d", "name": "Changed since"})
    lab.note({"id": n["id"], "title": "Changed too"})
    assert lab.restore(b) == {"experiments": 0, "notes": 0, "already_here": 2}
    assert lab.load("0a1b2c3d")["name"] == "Changed since" and lab.notes()["entries"][0]["title"] == "Changed too"


@pytest.mark.parametrize("harm", [
    {"id": "../../secret"}, {"id": 5}, {"kind": "other"}, {"name": None}, {"created": "today"}, {"created": True}, {"created": 9e12}, {"versions": {}}, {"results": None}, {"results": {}},
    {"results": {"rows": ["<img src=x onerror=alert(1)>"]}}, {"config": {"<b>": 1}}])
def test_a_damaged_backup_changes_nothing(harm, readable):
    good, bad = _saved(), _saved("ffffffff")
    b = {"what": "Prodrome research backup", "notes": [], "experiments": [good, dict(bad, **harm)]}
    for i in ("0a1b2c3d", "ffffffff"):
        lab.delete({"id": i})
    with pytest.raises(lab.Problem):
        lab.restore(b)
    assert lab.listing()["experiments"] == []


@pytest.mark.parametrize("b", [{}, {"what": "Prodrome research backup"}, {"what": "x", "experiments": [], "notes": []}, {"what": "Prodrome research backup", "experiments": [], "notes": [{"id": "0a1b2c3d", "created": 1.7e9}]}])
def test_other_files_are_not_backups(b):
    with pytest.raises(lab.Problem):
        lab.restore(b)


def test_a_backup_of_real_runs_goes_back_the_same():
    """A speed test has no settings and a comparison has many. Both must survive, whatever the reports read."""
    lab.run({"kind": "benchmark", "name": "Speed"})
    lab.run({"kind": "compare", "name": "Small", "patients": 20, "models": ["prodrome", "news2"]})
    end = time.time() + 90
    while time.time() < end and any(j["state"] in ("waiting", "running") for j in lab.jobs()["jobs"]):
        time.sleep(.2)
    b = json.loads(json.dumps(server._clean(lab.backup())))
    assert {e["kind"] for e in b["experiments"]} == {"benchmark", "compare"}
    for e in b["experiments"]:
        lab.delete({"id": e["id"]})
    assert lab.restore(b)["experiments"] == 2
    for e in b["experiments"]:
        back = lab.load(e["id"])
        assert back.pop("restored") and back == e and "Restored from a backup" in lab.experiment_report(dict(back, restored=1))


def test_restoring_needs_a_research_role():
    assert lab.NEEDS["post restore"] == "research" and "post restore" in lab.SAID


def test_tour_points_at_things_that_exist():
    t, h = (UI / "tour.js").read_text(encoding="utf-8"), (UI / "index.html").read_text(encoding="utf-8")
    for page, where in re.findall(r'\["(\w+)","#([\w-]+)', t):
        assert 'id="%s"' % page in h and 'id="%s"' % where in h


def test_the_place_kept_between_pages_holds_no_readings():
    js = (UI / "app.js").read_text(encoding="utf-8")
    kept = re.search(r'setItem\("prodrome-place",JSON.stringify\(\{(.*?)\}\)\)', js).group(1)
    assert re.findall(r"(?:^|,)(\w+):", kept) == ["t", "bed"] and js.count("prodrome-place") == 2 and 'localStorage.setItem("prodrome-place' not in js
    assert "askHour(PLACE?.t??12)" in (UI / "replay.js").read_text(encoding="utf-8")
    for page in ("index.html", "lab.html", "si.html"):                 # home and Help are on both sites
        h = (UI / page).read_text(encoding="utf-8")
        assert '<a class="brand" href="/"' in h and 'id="helpBtn"' in h
    assert 'id="labLink"' in (UI / "index.html").read_text(encoding="utf-8")


def test_research_has_its_own_sidebar_with_every_page_in_one_group():
    h = (UI / "lab.html").read_text(encoding="utf-8")
    assert 'id="side"' in h and 'href="/app#ward"' in h and "/app#patient" not in h and "<header" not in h      # none of the Ward's tabs
    pages = set(re.findall(r"^P\.(\w+)=\{", lab_js, re.M)) - {"home", "guide", "faq"}
    assert 'href="#guide"' in lab_js and 'href="/lab#guide"' in (UI / "index.html").read_text(encoding="utf-8")      # the user guide, from both sites
    menu = re.search(r"const MENU=(.*);", lab_js).group(1)
    listed = [k for part in re.findall(r"\[((?:\"\w+\",?)+)\]\]", menu) for k in re.findall(r"\w+", part)]
    assert sorted(listed) == sorted(pages)                                                 # each page once
    guides = set(re.findall(r"(\w+):\[\"", re.search(r"const GUIDE=\{(.*?)\};", lab_js, re.S).group(1)))
    assert guides == pages - {"sepsis", "strengths", "news2", "rivals", "versus", "people", "proof", "final", "hospitals"}      # those explain themselves


def test_moving_parts_make_up_no_numbers_and_respect_reduced_motion():
    fx = (UI / "fx.js").read_text(encoding="utf-8")
    assert "fetch(" not in fx and "localStorage" not in fx and fx.count("still()") >= 4
    for page in ("index.html", "lab.html", "si.html"):
        assert '<script src="fx.js"></script>' in (UI / page).read_text(encoding="utf-8")
    assert '"/fx.js"' in (UI.parent / "server.py").read_text(encoding="utf-8")


def test_the_guessing_game_shows_the_ais_mistakes():
    game = si_js[si_js.index("P.spot="):si_js.index("P.engine=")]
    for words in ("The SI missed this one.", "false ALERT", "too early to count as a catch", "far too few to judge"):
        assert words in game


def test_no_name_is_defined_twice_across_the_page_scripts():
    """The scripts share one page, so a second definition silently replaces the first. That once stopped a bed's ALERT from being announced."""
    page = (ROOT / "prodrome" / "ui" / "index.html").read_text(encoding="utf-8")
    where = {}
    for f in re.findall(r'<script src="([^"]+)"', page):
        for line in (ROOT / "prodrome" / "ui" / f).read_text(encoding="utf-8").splitlines():
            m = re.match(r"(?:async\s+)?(?:function\*?|const|let|var|class)\s+([\w$]+)", line)
            if m:
                where.setdefault(m.group(1), []).append(f)
    assert len(where) > 200
    assert {k: v for k, v in where.items() if len(v) > 1} == {}


def test_the_patient_tab_opens_a_patient_even_from_all_records():
    app, replay = (UI / "app.js").read_text(encoding="utf-8"), (UI / "replay.js").read_text(encoding="utf-8")
    go = app[app.index("const to=(PART_OF[id]"):][:500]
    assert 'PATIENT_TABS.includes(to)&&S.wardView==="real"' in go and "R.bed=chosen()" in go and "startWard()" in go
    assert 'id="bedPick"' in (UI / "index.html").read_text(encoding="utf-8") and "paintPick();" in replay        # and all six beds are one press away


def test_new_research_pages_work_out_their_results_and_link_to_the_limits():
    lab_js = (UI / "lab.js").read_text(encoding="utf-8")
    for page in ("strengths", "news2", "rivals", "versus", "versions", "people"):
        code = si_js if page == "versions" else lab_js
        part = code[code.index("P.%s={" % page):].split("\n}};")[0]
        assert 'real("%s"' % page in part and "${CHECKED}" in part, page
    assert 'href="#proof"' in lab_js[lab_js.index("CHECKED="):][:500] and 'href="#safety"' in lab_js[lab_js.index("P.proof={"):lab_js.index("P.people={")]


def test_the_page_of_other_scores_uses_the_saved_results_and_says_what_is_unfair():
    r, m = lab._real(), json.loads((ROOT / "results_real_validation" / "results.json").read_text(encoding="utf-8"))["held_out"]["A and B"]
    for n in ("NEWS2", "qSOFA", "SIRS"):
        assert r["scores"]["methods"][n]["caught"] == m["methods"][n]["detected"] and r["scores"]["methods"][n]["calls_per_day"] == m["methods"][n]["workload_per_day"]["value"]
    assert r["scores"]["septic"] == r["before"]["curves"]["septic"]                          # the same patients as the SI's own numbers
    assert abs(r["before"]["luck"]["NEWS2"]["NEWS2 at 5 or more"]["caught"]["value"] - m["methods"]["NEWS2"]["detected"]["value"]) < 1e-9      # and the same rules
    js = (UI / "lab.js").read_text(encoding="utf-8")
    page = js[js.index("P.rivals={"):js.index("P.versus={")]
    for words in ("how alert a patient was", "can flatter Prodrome", "Only NEWS2 was in our final test"):
        assert words in page


def test_the_news2_page_scores_like_the_app_and_shows_both_sides():
    lab_js, scores = (UI / "lab.js").read_text(encoding="utf-8"), (UI.parent / "scores.py").read_text(encoding="utf-8")
    page = lab_js[lab_js.index("P.news2={"):lab_js.index("P.rivals={")]
    for js_rule, py_rule in (("[8,11,20,24],[3,1,0,2,3]", "[8, 11, 20, 24], [3, 1, 0, 2, 3]"), ("[91,93,95],[3,2,1,0]", "[91, 93, 95], [3, 2, 1, 0]"),
                             ("[90,100,110,219],[3,2,1,0,3]", "[90, 100, 110, 219], [3, 2, 1, 0, 3]"), ("[40,50,90,110,130],[3,1,0,1,2,3]", "[40, 50, 90, 110, 130], [3, 1, 0, 1, 2, 3]"),
                             ("[35,36,38,39],[3,1,0,1,2]", "[35.0, 36.0, 38.0, 39.0], [3, 1, 0, 1, 2]")):
        assert js_rule in page and py_rule in scores
    assert "Compare: what is the same" in page and "Contrast: what is different" in page and "student research prototype" in page


def test_care_has_the_bed_buttons_and_a_first_visit_gets_one_line_of_help():
    page, replay, tour = ((UI / f).read_text(encoding="utf-8") for f in ("index.html", "replay.js", "tour.js"))
    assert 'id="carePick" class="bedpick"' in page and 'paintPick("carePick")' in replay
    assert 'id="hello" hidden' in page and 'href="/lab#guide"' in page and 'localStorage.setItem("prodrome-hello","1")' in tour


def test_research_and_the_questions_can_be_reached_from_everywhere():
    h, app, live = ((UI / f).read_text(encoding="utf-8") for f in ("index.html", "app.js", "live.js"))
    assert h.index('id="tabs"') < h.index('id="labLink"') < h.index('id="findBtn"') and 'id="helpFaq"' in h        # beside the tabs, and in Help
    deeper = re.search(r"const DEEPER = \{(.*)\};", app).group(1)
    tabs = re.findall(r'"(\w+)"', re.search(r"const TABS = \[(.*?)\]", app).group(1))
    assert set(re.findall(r"(\w+):\[\[", deeper)) == set(tabs)
    pages = set(re.findall(r"^P\.(\w+)=\{", lab_js + "\n" + si_js, re.M))
    asks = live[live.index("const ASK=["):live.index("const askHtml")]
    links = re.findall(r',"(\w+)"\]', deeper) + re.findall(r'\.","(\w+)"\]', asks)
    assert len(links) > 15 and set(links) <= pages
    home = (UI / "home" / "home.js").read_text(encoding="utf-8")
    assert home.count("/lab") >= 3


def test_numbers_in_the_questions_match_the_final_report():
    live = (UI / "live.js").read_text(encoding="utf-8")
    report = (UI.parent.parent / "results_final" / "report.md").read_text(encoding="utf-8")
    assert "it missed 42% of the patients" in live and "**missed 42%**" in report
    assert "about 3 in 10 patients who never got sepsis" in live and "4,154 of 14,097" in report and round(10 * 4154 / 14097) == 3
