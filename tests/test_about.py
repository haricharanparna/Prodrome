"""The About page: the team's own words and photos, and nothing made up when a line is still empty."""
import json
import re
from pathlib import Path

import pytest

from prodrome import server, team

UI = Path(__file__).parent.parent / "prodrome" / "ui"
JS, PAGE, CSS = ((UI / f).read_text(encoding="utf-8") for f in ("about.js", "about.html", "about.css"))


def test_the_team_file_is_complete():
    listed = json.loads((team.FOLDER / "team.json").read_text(encoding="utf-8"))["people"]
    ids = [p["id"] for p in listed]
    assert len(ids) == len(set(ids)) >= 2 and all(re.fullmatch(r"[a-z0-9-]+", i) for i in ids)
    for p in team.people():
        assert p["name"] and set(p) == {"id", "photo", *team.SAYS}
    assert all('["%s",' % k in JS for k in ("about", "built", "why", "fun"))       # each line has a tab


def test_an_empty_line_says_so_and_words_are_shown_as_text():
    assert "is still writing this. Coming soon." in JS and "Photo soon" not in JS and all(p["photo"] or p["id"]+":'" in JS for p in team.people())
    assert "esc(words)" in JS and "esc(p.name)" in JS and "esc(p.photo)" in JS


def test_photos_come_only_from_the_team_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "FOLDER", tmp_path)
    (tmp_path / "hari.jpg").write_bytes(b"x")
    (tmp_path / "team.json").write_text('\ufeff{"people":[{"id":"hari","name":"Hari","fun":null},{"id":"sam","name":"Sam"}]}', encoding="utf-8")
    got = team.people()
    assert got[0]["photo"].startswith("/team/hari?v=") and got[1]["photo"] is None and got[0]["fun"] == ""
    for bad in ("team.json", "../server", "..", "", None, "hari.jpg", "C:hari", "a/b", "Hari\n"):
        assert team.photo(bad) is None


def test_a_broken_team_file_gives_a_clear_message(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "FOLDER", tmp_path)
    (tmp_path / "team.json").write_text("{oops", encoding="utf-8")
    with pytest.raises(server.BadRequest, match="quotes and commas"):
        server.team_list()


def test_every_page_links_to_it():
    assert server.PAGES["/about"][0] == "about.html"
    for f in ("index.html", "si.html", "about.html"):
        assert 'id="aboutLink" href="/about"' in (UI / f).read_text(encoding="utf-8")
    assert 'href="/about"' in (UI / "lab.js").read_text(encoding="utf-8") and '"/about"' in (UI / "live.js").read_text(encoding="utf-8")


def test_it_works_without_a_mouse_or_motion():
    assert 'class="frame"' in JS and '"Escape"' in JS and "ArrowRight" in JS and "FX.still()" in JS
    assert "prefers-reduced-motion" in CSS and "[data-motion=reduce]" in CSS and 'role="switch"' in PAGE
    assert not re.search(r"https?://(?!www\.w3\.org)", JS + CSS + PAGE)             # nothing from the internet
