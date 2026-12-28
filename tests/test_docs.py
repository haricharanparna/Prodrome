"""Every link between the guides points at a file (and heading) that exists."""
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = [p for p in list(ROOT.glob("*.md")) + list(ROOT.glob("docs/**/*.md")) + list(ROOT.glob("results/**/*.md")) if p.name not in ("DEMO_VIDEO.md", "CLAUDE.local.md")]


def anchors(path):
    heads = re.findall(r"^#+ (.+)$", path.read_text(encoding="utf-8"), re.M)
    return {re.sub(r"[^\w\- ]", "", h.lower()).replace(" ", "-") for h in heads}


@pytest.mark.parametrize("guide", GUIDES, ids=lambda p: p.name)
def test_links_work(guide):
    for link in re.findall(r"\]\(([^)\s]+)\)", guide.read_text(encoding="utf-8")):
        if link.startswith("http"):
            continue
        name, _, anchor = link.partition("#")
        target = (guide.parent / name).resolve() if name else guide
        assert target.exists(), "%s links to %s" % (guide.name, link)
        assert not anchor or anchor in anchors(target), "%s links to a missing heading: %s" % (guide.name, link)


def test_the_app_links_to_the_manual_where_it_is():
    html = "".join((ROOT / "prodrome" / "ui" / f).read_text(encoding="utf-8") for f in ("index.html", "app.js"))
    for path in re.findall(r"Prodrome/blob/main/([^\"#]+)", html):
        assert (ROOT / path).exists(), path


def test_readme_starts_with_how_to_run_it():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.index("## Run it") < 1200 and "**Windows**" in text and "**Mac**" in text


def test_small_screens_keep_the_numbers_clear_and_the_way_back():
    ui = ROOT / "prodrome" / "ui"
    ask, lab = ((ui / n).read_text(encoding="utf-8") for n in ("ask.css", "lab.css"))
    assert "body:has(#replay:not([hidden])){--askbot:7px}" in ask                    # the Ask cell sits in the time bar, not on a bed's risk
    html = (ui / "lab.html").read_text(encoding="utf-8")
    assert '<span id="quick"><a href="/app#ward">Ward</a><a href="/si">SI</a></span>' in html and "#quick{display:flex" in lab


def test_readme_leads_with_what_works():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.index("**What we found:**") < text.index("## Run it") < text.index("didn't help") and "How AI tools" not in text
    names = subprocess.run(["git", "ls-files"], cwd=str(ROOT), stdout=subprocess.PIPE).stdout.decode().split()
    top = {n.split("/")[0] for n in names}
    assert len(top) <= 13, sorted(top)                                               # the first screen on GitHub stays short
    assert "Not a medical device" in text[:text.index("## Run it")]                  # the limits still come first too
