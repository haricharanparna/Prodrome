"""Every link between the guides points at a file (and heading) that exists."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDES = [p for p in list(ROOT.glob("*.md")) + list(ROOT.glob("docs/*.md")) if p.name not in ("DEMO_VIDEO.md", "CLAUDE.local.md")]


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
