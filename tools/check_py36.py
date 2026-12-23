"""The Jetson Nano (JetPack 4) runs Python 3.6. Check that the files it runs use no newer syntax.
Syntax only: newer library calls are guarded in the code itself (see docs/JETSON_SETUP.md)."""
import ast
import sys

JETSON_FILES = ["prodrome/config.py", "prodrome/protocol.py", "prodrome/signals.py", "prodrome/receiver.py",
                "prodrome/jetson_sensors.py", "prodrome/drivers.py", "prodrome/camera.py", "prodrome/rppg.py",
                "prodrome/outputs.py", "prodrome/simulate.py", "prodrome/baseline.py", "prodrome/model.py",
                "prodrome/gateway.py", "prodrome/alerting.py", "prodrome/edge.py", "prodrome/server.py", "prodrome/scores.py", "prodrome/bedside.py", "prodrome/records.py"]
bad = 0
for f in JETSON_FILES:
    src = open(f, encoding="utf-8").read()
    try:
        ast.parse(src, filename=f, feature_version=(3, 6))
    except SyntaxError as e:
        bad += 1
        print("%s:%s: not Python 3.6 syntax: %s" % (f, e.lineno, e.msg))
    for i, line in enumerate(src.splitlines(), 1):
        code = line.split("#")[0]
        if "} | {" in code or ") | {" in code:
            bad += 1
            print("%s:%d: dict union (Python 3.9+)" % (f, i))
print("Python 3.6 check: %s" % ("OK" if not bad else "%d problem(s)" % bad))
sys.exit(1 if bad else 0)
