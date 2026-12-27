"""The code that runs beside the sensors also supports older small computers (Python 3.6). Keep it parseable and free of 3.7+ APIs."""
import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "prodrome"
PI_MODULES = ["__init__", "access", "alerting", "baseline", "camera", "config", "drivers", "gateway", "pi_sensors",
                  "link", "model", "outputs", "protocol", "receiver", "rppg", "signals", "simulate", "study", "vault"]
NEWER_APIS = [r"\.fromisoformat\(", r"\.removeprefix\(", r"\.removesuffix\(", r"math\.(dist|prod|isqrt|comb)\(",
              r"functools\.cache\b", r"cached_property", r"from __future__ import annotations", r"capture_output\s*=",
              r"\bbreakpoint\(", r"importlib\.(resources|metadata)", r"nullcontext", r"_ns\("]


@pytest.mark.parametrize("name", PI_MODULES)
def test_parses_as_python36(name):
    src = (ROOT / (name + ".py")).read_text(encoding="utf-8")
    ast.parse(src, feature_version=(3, 6))
    tree = ast.parse(src)
    for n in ast.walk(tree):
        assert not (isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr)
                    and (isinstance(n.left, ast.Dict) or isinstance(n.right, ast.Dict))), "dict | dict needs 3.9"
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assert not n.args.posonlyargs, "positional-only parameters need 3.8"
    for i, line in enumerate(src.split("\n"), 1):
        if "hasattr(asyncio" in line or line.strip().startswith("#"):
            continue
        for rx in NEWER_APIS:
            assert not re.search(rx, line), "%s.py:%d uses %s (not on Python 3.6)" % (name, i, rx)


def test_study_time_parsing_without_fromisoformat():
    from prodrome.study import _t
    assert _t("1767225600") == 1767225600.0
    a, b = _t("2026-03-01 14:05:30"), _t("2026-03-01T14:05:30")
    assert a == b and _t("2026-03-01 14:05") == a - 30
    with pytest.raises(ValueError):
        _t("yesterday")
