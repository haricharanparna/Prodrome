"""Edge deployment: export Prodrome's model to ONNX, check it, and benchmark it (laptop or NVIDIA board).

  prodrome-export                              # student model -> results/prodrome_student.onnx (+ check)
  prodrome-export --model ensemble             # each ensemble member -> results/prodrome_member{i}.onnx
  prodrome-export --benchmark                  # latency + memory (+ power on NVIDIA board) -> results/edge_benchmark.json

On the NVIDIA board, turn the ONNX file into a TensorRT engine (JetPack ships trtexec):
  /usr/src/tensorrt/bin/trtexec --onnx=results/prodrome_student.onnx --saveEngine=results/prodrome_student.trt --fp16
The printed trtexec line already has the right input shapes.
"""
import argparse
import json
import os
import platform
import subprocess
import time

import numpy as np
import torch
from torch import nn

from .config import GROUPS, GROUP_NAMES, SEQ_LEN
from .model import ProdromeTransformer, H_LONG, HIST_DIM

INPUTS = GROUP_NAMES + ["glob", "hist"]


def input_shapes(batch=1):
    dims = dict({g: 3 * len(GROUPS[g]) for g in GROUP_NAMES}, glob=2)
    shapes = {g: (batch, SEQ_LEN, dims[g]) for g in GROUP_NAMES + ["glob"]}
    shapes["hist"] = (batch, H_LONG, HIST_DIM)
    return shapes


def example_inputs(batch=1, seed=0):
    g = torch.Generator().manual_seed(seed)
    xs = {k: torch.randn(*s, generator=g) for k, s in input_shapes(batch).items()}
    xs["hist"][..., -1] = 1.0                                     # all history hours available
    return xs


class Exportable(nn.Module):
    """Positional inputs (ONNX has no dicts) -> (risk logit, progression logits)."""

    def __init__(self, m):
        super().__init__()
        self.m = m.eval()

    def forward(self, pulse, temp, breath, derived, glob, hist):
        xs = dict(zip(INPUTS, (pulse, temp, breath, derived, glob, hist)))
        return self.m.forward_all(xs)


def load_member(path, which=0, student=False):
    if student:
        m = ProdromeTransformer(d=16, layers=1)
        m.load_state_dict(torch.load(path, map_location="cpu"))
        return m.eval()
    from .gateway import load_ensemble
    return load_ensemble(path).members[which]


def export(m, path, opset=17):
    xs = example_inputs()
    kw = dict(input_names=INPUTS, output_names=["risk_logit", "progression_logits"], opset_version=opset,
              dynamic_axes={k: {0: "batch"} for k in INPUTS + ["risk_logit", "progression_logits"]})
    args = tuple(xs[k] for k in INPUTS)
    try:
        torch.onnx.export(Exportable(m), args, path, dynamo=False, **kw)
    except TypeError:                                             # older PyTorch: no dynamo argument
        torch.onnx.export(Exportable(m), args, path, **kw)
    return path


def check(m, path, batch=8):
    """Run the ONNX file with onnxruntime and compare with PyTorch. Returns max abs difference."""
    import onnxruntime as ort
    xs = example_inputs(batch, seed=1)
    with torch.no_grad():
        ref = [t.numpy() for t in Exportable(m)(*[xs[k] for k in INPUTS])]
    sess = ort.InferenceSession(path, providers=["CPUExecutionProvider"])
    out = sess.run(None, {k: xs[k].numpy() for k in INPUTS})
    return float(max(np.abs(a - b).max() for a, b in zip(ref, out)))


def trtexec_command(onnx_path, engine_path):
    shp = lambda b: ",".join("%s:%s" % (k, "x".join(str(d) for d in (b,) + s[1:])) for k, s in input_shapes().items())
    return ("/usr/src/tensorrt/bin/trtexec --onnx=%s --saveEngine=%s --fp16 --minShapes=%s --optShapes=%s "
            "--maxShapes=%s" % (onnx_path, engine_path, shp(1), shp(1), shp(16)))


def _rss_mb():
    try:
        import resource
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / 1024.0 if platform.system() == "Linux" else r / 1e6
    except ImportError:                                           # Windows
        try:
            import psutil
            return psutil.Process().memory_info().rss / 1e6
        except ImportError:
            return None


def _jetson_power(seconds=3):
    """Average board input power (W) from tegrastats, if this is an NVIDIA board."""
    try:
        p = subprocess.Popen(["tegrastats", "--interval", "200"], stdout=subprocess.PIPE, universal_newlines=True)
    except (FileNotFoundError, PermissionError):
        return None
    time.sleep(seconds)
    p.terminate()
    txt = p.communicate(timeout=2)[0]
    import re
    vals = [int(m.group(1)) for m in re.finditer(r"(?:POM_5V_IN|VDD_IN)\s+(\d+)/", txt)]
    return round(float(np.mean(vals)) / 1000.0, 2) if vals else None


def benchmark(m, onnx_path=None, runs=200):
    xs = example_inputs(1)
    res = {"device": platform.machine(), "python": platform.python_version(), "torch": torch.__version__,
           "params": int(sum(p.numel() for p in m.parameters()))}
    with torch.no_grad():
        for _ in range(10):
            m.forward_all(xs)
        t = time.perf_counter()
        for _ in range(runs):
            m.forward_all(xs)
        res["pytorch_cpu_ms"] = round((time.perf_counter() - t) / runs * 1000, 3)
        if torch.cuda.is_available():
            mg = m.cuda()
            xg = {k: v.cuda() for k, v in xs.items()}
            for _ in range(10):
                mg.forward_all(xg)
            torch.cuda.synchronize()
            t = time.perf_counter()
            for _ in range(runs):
                mg.forward_all(xg)
            torch.cuda.synchronize()
            res["pytorch_gpu_ms"] = round((time.perf_counter() - t) / runs * 1000, 3)
            m.cpu()
    if onnx_path and os.path.exists(onnx_path):
        try:
            import onnxruntime as ort
            sess = ort.InferenceSession(onnx_path, providers=ort.get_available_providers())
            feed = {k: xs[k].numpy() for k in INPUTS}
            for _ in range(10):
                sess.run(None, feed)
            t = time.perf_counter()
            for _ in range(runs):
                sess.run(None, feed)
            res["onnxruntime_ms"] = round((time.perf_counter() - t) / runs * 1000, 3)
            res["onnxruntime_providers"] = sess.get_providers()
        except ImportError:
            pass
    res["process_memory_mb"] = _rss_mb()
    res["board_power_w"] = _jetson_power()
    res["note"] = ("One 5-minute window per patient means ~0.003 inferences/s; even 100 ms per inference "
                   "would be far below 1% of the NVIDIA board's time.")
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=["student", "ensemble"], default="student")
    ap.add_argument("--results", default="results")
    ap.add_argument("--benchmark", action="store_true")
    a = ap.parse_args(argv)
    torch.set_num_threads(4)
    if a.model == "student":
        members = [load_member(os.path.join(a.results, "prodrome_student.pt"), student=True)]
        names = ["prodrome_student"]
    else:
        from .gateway import load_ensemble
        members = load_ensemble(os.path.join(a.results, "prodrome_ensemble.pt")).members
        names = ["prodrome_member%d" % i for i in range(len(members))]
    out = {}
    for m, name in zip(members, names):
        path = os.path.join(a.results, name + ".onnx")
        export(m, path)
        info = {"onnx": path, "size_kb": round(os.path.getsize(path) / 1024, 1),
                "trtexec": trtexec_command(path, path.replace(".onnx", ".trt"))}
        try:
            info["max_difference_vs_pytorch"] = check(m, path)
        except ImportError:
            info["max_difference_vs_pytorch"] = "onnxruntime not installed"
        if a.benchmark:
            info["benchmark"] = benchmark(m, path)
        out[name] = info
        print("%s: %s (%.1f kB), max difference vs PyTorch: %s" % (name, path, info["size_kb"],
                                                                 info["max_difference_vs_pytorch"]))
        print("  on the NVIDIA board: " + info["trtexec"])
        if a.benchmark:
            print("  benchmark: " + json.dumps(info["benchmark"]))
    with open(os.path.join(a.results, "edge_benchmark.json" if a.benchmark else "edge_export.json"), "w") as fh:
        json.dump(out, fh, indent=2)


if __name__ == "__main__":
    main()
