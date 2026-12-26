"""Carry the Ward to another computer without the whole dataset: the six patients' records and the SI's file, in one zip.

  python -m prodrome.demo_pack make  <file.zip>      on a computer where the Ward works
  python -m prodrome.demo_pack open  <file.zip>      on the other computer, then start Prodrome as usual

The records are open (Challenge 2019, ODbL) and carry no patient number here, but they are still about real people: hand the file over on a
USB stick, and never put it on GitHub. Only open a pack your own team made, because the SI's file can run code when it is loaded.
"""
import argparse
import json
import os
import re
import zipfile
from pathlib import Path

FOLDER, CARD, MODEL = "ward_pack", "ward.json", "icu_models.joblib"
RECORD = re.compile(r"training_set[AB]/bed[1-6]\.psv")
LIMIT = 200 * 2 ** 20
CREDIT = "PhysioNet/CinC Challenge 2019, https://physionet.org/content/challenge-2019/, Open Database License"


def make(path):
    import sklearn
    from . import icu, past_ward
    root, six = past_ward.chosen()
    path = Path(path)
    if path.exists():
        raise SystemExit("%s is already there" % path)
    if not icu.model_file().exists():
        raise SystemExit("this computer has no SI file, so the other one couldn't show the SI either")
    if Path(__file__).resolve().parent.parent in path.resolve().parents:
        raise SystemExit("save it outside the project folder, so it can't end up on GitHub")
    beds = [{"id": "bed%d" % (i + 1), "hospital": r["hospital"]} for i, r in enumerate(six)]
    with zipfile.ZipFile(str(path), "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(CARD, json.dumps({"beds": beds, "sklearn": sklearn.__version__, "credit": CREDIT}, indent=1))
        for r, b in zip(six, beds):
            z.write(str(root / ("training_set" + r["hospital"]) / (r["id"] + ".psv")), "training_set%s/%s.psv" % (b["hospital"], b["id"]))
        z.write(str(icu.model_file()), MODEL)
    return path


def read(folder):
    """The six beds of an opened pack, or None."""
    f = Path(folder, FOLDER, CARD)
    if not f.exists():
        return None
    beds = json.loads(f.read_text())["beds"]
    return Path(folder, FOLDER), beds


def open_pack(path):
    import sklearn
    from . import icu
    from .records import data_dir
    to = data_dir() / FOLDER
    if to.exists():
        raise SystemExit("a pack is already open in %s" % to)
    with zipfile.ZipFile(str(path)) as z:
        names = z.namelist()
        records = [n for n in names if RECORD.fullmatch(n)]
        if sorted(names) != sorted(records + [CARD, MODEL]) or len(records) != 6:
            raise SystemExit("this isn't a Prodrome demo pack")
        if sum(i.file_size for i in z.infolist()) > LIMIT:
            raise SystemExit("this file is too large to be a demo pack")
        card = json.loads(z.read(CARD))
        if card["sklearn"] != sklearn.__version__:
            raise SystemExit("the SI's file needs another version of scikit-learn. Run: pip install scikit-learn==%s" % re.sub(r"[^0-9.]", "", card["sklearn"]))
        model = icu.model_file()
        for n in records:
            (to / n).parent.mkdir(parents=True, exist_ok=True)
            (to / n).write_bytes(z.read(n))
        if not model.exists():                              # never replaces one that is there
            model.parent.mkdir(parents=True, exist_ok=True)
            Path(str(model) + ".tmp").write_bytes(z.read(MODEL))
            os.replace(str(model) + ".tmp", str(model))
        (to / CARD).write_text(json.dumps(card))            # last, so half a pack is never used
    return to


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("make", "open"))
    ap.add_argument("file")
    a = ap.parse_args(argv)
    print("saved %s" % make(a.file) if a.what == "make" else "ready in %s. Start Prodrome as usual." % open_pack(a.file))


if __name__ == "__main__":
    main()
