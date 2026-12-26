"""The About page: who made Prodrome. The words are in ui/team/team.json and each photo sits beside it, named after the person's id."""
import json
import re
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "ui" / "team"
KINDS = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
SAYS = ("name", "role", "about", "built", "why", "fun")


def photo(who):
    """The person's photo file, or None. The id is checked first, so no other file can be asked for."""
    if not re.fullmatch(r"[a-z0-9-]{1,40}", who or ""):
        return None
    return next((p for p in (FOLDER / (who + end) for end in KINDS) if p.is_file()), None)


def people():
    """Everyone in team.json. A missing word is an empty string, so the page can say "Coming soon"."""
    try:
        listed = json.loads((FOLDER / "team.json").read_text(encoding="utf-8-sig"))["people"]      # Notepad may add a mark at the start
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValueError("team.json can't be read. Check its quotes and commas.") from e
    out = []
    for p in listed:
        who = str(p.get("id", ""))
        file = photo(who)
        out.append({"id": who, **{k: str(p.get(k) or "").strip() for k in SAYS},
                    "photo": "/team/%s?v=%d" % (who, file.stat().st_mtime) if file else None})
    return out
