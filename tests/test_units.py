"""Temperatures: stored in °C, shown in °F, and typed °F goes back to °C without changing a score."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SRC = (Path(__file__).parent.parent / "prodrome" / "ui" / "fx.js").read_text(encoding="utf-8")


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_fahrenheit_there_and_back():
    lines = "\n".join(re.findall(r"^const (?:degF|showT)=.*$", SRC, re.M))
    out = json.loads(subprocess.run(["node", "-e", lines + """
      console.log(JSON.stringify([degF(37), degF(null), showT("temp",38), showT("hr",80), showT("t_gradient",1), degC(98.6), degC(100.4), degC(96.8), degC(100.5)]))"""],
                                    capture_output=True, text=True, check=True).stdout)
    assert [None if v is None else round(v, 3) for v in out] == [98.6, None, 100.4, 80, 1.8, 37, 38, 36, 38.1]
