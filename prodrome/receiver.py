"""Prodrome BLE receiver for the bedside gateway (Jetson Nano or any Linux/Windows/macOS machine).

Connects to the patch, reassembles 30 s windows from notifications, and hands each window to
one or more sinks:
  record   save raw windows to disk (.npz + index.jsonl) - for volunteer studies and debugging
  features extract vitals + signal quality and print them (numpy/scipy only, no PyTorch)
  model    full gateway: personal baseline + risk model + alert policy (needs PyTorch, trained model)

Runs on Python 3.6+ (JetPack 4 ships 3.6). Needs `bleak` for real BLE.

  # no hardware yet: a simulated patch streams through the same code path
  python -m prodrome.receiver --simulate --sink features --sink record

  # real patch (scans for a device named "Prodrome...")
  python -m prodrome.receiver --sink features --sink record
  python -m prodrome.receiver --address AA:BB:CC:DD:EE:FF --sink model
"""
import argparse
import asyncio
import json
import os
import sys
import time

import numpy as np

from . import protocol as P

LOG = sys.stderr


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=LOG, flush=True)


# ----------------------------------------------------------------------------- window assembly
class WindowAssembler:
    """Collects notifications into windows. A window closes on its WINDOW_END packet, or if that
    packet was lost, when a channel's timestamps restart (next window began) or after `idle_s`
    seconds of silence. Bad packets are counted and dropped, never crash the receiver."""

    def __init__(self, on_window, idle_s=10.0, clock=time.monotonic):
        self.on_window = on_window
        self.idle_s = idle_s
        self.clock = clock
        self.pkts = []
        self.last_t = {}
        self.last_rx = None
        self.last_seq = None
        self.stats = {"packets": 0, "bad": 0, "windows": 0, "seq_gaps": 0}
        self.status = None

    def feed(self, raw):
        self.stats["packets"] += 1
        try:
            m = P.parse(bytes(raw))
        except (ValueError, KeyError) as e:
            self.stats["bad"] += 1
            if self.stats["bad"] <= 5:
                log("dropped bad packet (%s)" % e)
            return
        self.last_rx = self.clock()
        if self.last_seq is not None and m["seq"] != (self.last_seq + 1) & 0xFFFFFFFF:
            self.stats["seq_gaps"] += 1
        self.last_seq = m["seq"]

        if m["kind"] == "status":
            self.status = m
            self.pkts.append(m)
            return
        if m["kind"] == "window_end":
            self.pkts.append(m)
            self.flush("end")
            return
        ch = m["channel"]
        if ch in self.last_t and m["t_ms"] < self.last_t[ch]:     # timestamps restarted: WINDOW_END was lost
            self.flush("restart")
        self.last_t[ch] = m["t_ms"]
        self.pkts.append(m)

    def tick(self):
        """Call periodically; closes a window whose end packet never arrived."""
        if self.pkts and self.last_rx is not None and self.clock() - self.last_rx > self.idle_s:
            self.flush("timeout")

    def flush(self, reason):
        data = [p for p in self.pkts if p["kind"] == "data"]
        pkts, self.pkts, self.last_t = self.pkts, [], {}
        if not data:
            return
        win = P.packets_to_window(pkts)
        if win.get("status") is None and self.status is not None:
            win["status"] = self.status
        self.stats["windows"] += 1
        win["closed_by"] = reason
        win["received_at"] = time.time()
        self.on_window(win)


# ----------------------------------------------------------------------------- sinks
class RecordSink:
    """Saves every raw window (for the volunteer study and for replaying later)."""

    def __init__(self, outdir):
        self.outdir = outdir
        os.makedirs(outdir, exist_ok=True)
        self.index = open(os.path.join(outdir, "index.jsonl"), "a")
        self.n = 0

    def __call__(self, win):
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(win["received_at"]))
        name = "win-%s-%04d.npz" % (stamp, self.n)
        np.savez_compressed(os.path.join(self.outdir, name), ecg=win["ecg"], ppg_ir=win["ppg_ir"],
                            ppg_red=win["ppg_red"], acc=win["acc"], t_core=win["t_core"], t_periph=win["t_periph"])
        meta = {"file": name, "received_at": win["received_at"], "lost_packets": win["lost_packets"],
                "missing": win["missing"], "channel_loss": win["channel_loss"], "closed_by": win["closed_by"],
                "status": _plain(win.get("status"))}
        self.index.write(json.dumps(meta) + "\n")
        self.index.flush()
        self.n += 1


class FeatureSink:
    """Vitals + per-sensor quality, no PyTorch needed."""

    def __init__(self, out=None):
        from .signals import extract_features
        self.extract = extract_features
        self.out = open(out, "a") if out else None

    def __call__(self, win):
        feats, sqi = self.extract(win)
        pen = P.quality_penalty(win)
        sqi = {k: round(v * pen.get(k, 1.0), 2) for k, v in sqi.items()}
        bat = (win.get("status") or {}).get("battery_pct")
        log("window  HR %s  RR %s%s  SpO2 %s  T %s/%s  quality %s  lost %d%s" % (
            _f(feats.get("hr"), 0), _f(feats.get("resp_rate"), 0),
            "(%s)" % feats["resp_source"] if feats.get("resp_source") else "", _f(feats.get("spo2"), 0),
            _f(feats.get("t_core"), 1), _f(feats.get("t_periph"), 1), sqi, win["lost_packets"],
            "" if bat is None else "  battery %d%%" % bat))
        if self.out:
            self.out.write(json.dumps({"t": win["received_at"], "features": _plain(feats), "sqi": sqi,
                                       "lost_packets": win["lost_packets"]}) + "\n")
            self.out.flush()


class ModelSink:
    """Full gateway: baseline, risk, abstention, alert policy. Needs PyTorch + results/ from training."""

    def __init__(self, results_dir="results", out=None):
        from .gateway import Gateway, load_ensemble      # imports torch
        from .alerting import AlertPolicy
        res = json.load(open(os.path.join(results_dir, "results.json")))
        pol = AlertPolicy(**{k: (float("inf") if v is None else v) for k, v in res["policy"].items()})
        self.gw = Gateway(load_ensemble(os.path.join(results_dir, "prodrome_ensemble.pt")), pol)
        self.out = open(out, "a") if out else None

    def __call__(self, win):
        rec = self.gw.ingest_window(win)
        risk = rec.get("risk")
        log("gateway %-10s risk %s  %s" % ("[%s]" % rec["status"].split(" ")[0], _f(risk, 2),
                                           "" if rec["status"] in ("ok", "warming up") else rec["status"]))
        if self.out:
            self.out.write(json.dumps(_plain(rec)) + "\n")
            self.out.flush()


def _f(v, d):
    return "--" if v is None or not np.isfinite(v) else ("%." + str(d) + "f") % v


def _plain(o):
    if isinstance(o, dict):
        return {str(k): _plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_plain(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.ndarray):
        return _plain(o.tolist())
    return o


# ----------------------------------------------------------------------------- BLE transport
async def _is_connected(client):
    ic = client.is_connected                         # property in new bleak, coroutine in old bleak
    if callable(ic):
        ic = ic()
    if asyncio.iscoroutine(ic):
        ic = await ic
    return bool(ic)


async def find_patch(address=None, name_prefix=P.DEVICE_NAME_PREFIX, timeout=10.0):
    from bleak import BleakScanner
    devices = await BleakScanner.discover(timeout=timeout)
    for d in devices:
        if address and d.address.upper() == address.upper():
            return d
        if not address and (d.name or "").startswith(name_prefix):
            return d
    return None


async def run_ble(assembler, address=None, stop=None):
    """Connect, subscribe, keep the link up. Reconnects with backoff when the patch drops out."""
    from bleak import BleakClient
    backoff = 2.0
    while not (stop and stop.is_set()):
        dev = await find_patch(address)
        if dev is None:
            log("no patch found (%s); retrying in %.0f s" % (address or "name " + P.DEVICE_NAME_PREFIX + "*", backoff))
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)
            continue
        log("connecting to %s (%s)" % (dev.name, dev.address))
        try:
            async with BleakClient(dev) as client:
                mtu = getattr(client, "mtu_size", None)
                if mtu:
                    log("connected, ATT MTU %d (max %d bytes per packet)" % (mtu, mtu - 3))
                    if mtu - 3 < P.MAX_PAYLOAD:
                        log("note: firmware must size packets for this smaller MTU")
                await client.start_notify(P.DATA_CHAR_UUID, lambda _h, data: assembler.feed(data))
                try:
                    await client.write_gatt_char(P.CTRL_CHAR_UUID, bytes([P.CMD_START]))
                except Exception as e:                   # control characteristic is optional in early firmware
                    log("could not send START (%s); waiting for data anyway" % e)
                backoff = 2.0
                while await _is_connected(client) and not (stop and stop.is_set()):
                    await asyncio.sleep(1.0)
                    assembler.tick()
                log("patch disconnected")
        except Exception as e:
            log("BLE error: %s: %s" % (type(e).__name__, e))
        assembler.flush("disconnect")
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)


# ----------------------------------------------------------------------------- simulated patch
async def run_simulated(assembler, hours=6.0, speed=300.0, loss=0.01, mtu_payload=P.MAX_PAYLOAD,
                        septic=True, seed=7, stop=None):
    """Stands in for the patch: the same packets the firmware will send, with random loss,
    delivered through the same assembler. speed=300 plays a 5-min window every second."""
    from .simulate import simulate_cohort, simulate_window
    from .config import FEATURES, EPOCH_MIN
    rng = np.random.default_rng(seed)
    c = simulate_cohort(1, max(16, int(np.ceil(hours))), seed=seed, overrides={"septic": septic})
    X = c.X[0]
    for t in range(1, len(X)):
        X[t] = np.where(np.isnan(X[t]), X[t - 1], X[t])
    seq, battery = 0, 100.0
    n_windows = int(hours * 60 / EPOCH_MIN)
    log("simulated patch: %d windows, %s, onset at %s h, %.0f%% packet loss" % (
        n_windows, "sepsis" if septic else "stays well",
        "--" if c.onset[0] < 0 else "%.1f" % (c.onset[0] * EPOCH_MIN / 60), loss * 100))
    for t in range(n_windows):
        if stop and stop.is_set():
            break
        v = dict(zip(FEATURES, X[t]))
        win = simulate_window(hr=v["hr"], rmssd=max(v["rmssd"], 3), sdnn=max(v["sdnn"], 4),
                              resp_rate=float(np.clip(v["resp_rate"], 7, 40)), perf_index=max(v["perf_index"], 0.2),
                              spo2=v["spo2"], pulse_amp_var=v["pulse_amp_var"], t_core=v["t_core"],
                              t_periph=v["t_periph"], motion=float(np.clip(v["activity"], 0, 1)),
                              skin_tone=int(c.demo["skin_tone"][0]), seed=seed * 10000 + t)
        battery -= 0.15
        pkts, seq = P.window_to_packets(win, seq, mtu_payload=mtu_payload, battery_pct=int(battery))
        for p in pkts:
            if rng.random() >= loss:
                assembler.feed(p)
        await asyncio.sleep(EPOCH_MIN * 60 / speed)
        assembler.tick()
    assembler.flush("end of simulation")


# ----------------------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address", help="patch BLE address (default: first device named Prodrome*)")
    ap.add_argument("--sink", action="append", choices=["record", "features", "model"],
                    help="what to do with each window (repeatable). Default: features")
    ap.add_argument("--outdir", default="recordings", help="folder for --sink record and the jsonl logs")
    ap.add_argument("--results", default="results", help="trained model folder for --sink model")
    ap.add_argument("--simulate", action="store_true", help="no hardware: stream from a simulated patch")
    ap.add_argument("--hours", type=float, default=6.0, help="simulated hours (--simulate)")
    ap.add_argument("--speed", type=float, default=300.0, help="simulation speed-up (--simulate)")
    ap.add_argument("--loss", type=float, default=0.01, help="simulated packet loss 0..1 (--simulate)")
    ap.add_argument("--well", action="store_true", help="simulated patient stays well (--simulate)")
    a = ap.parse_args(argv)

    chosen = a.sink or ["features"]
    if "record" in chosen or "model" in chosen:
        os.makedirs(a.outdir, exist_ok=True)
    sinks = []
    for s in chosen:
        if s == "record":
            sinks.append(RecordSink(a.outdir))
        elif s == "features":
            sinks.append(FeatureSink(os.path.join(a.outdir, "features.jsonl") if "record" in chosen else None))
        else:
            sinks.append(ModelSink(a.results, os.path.join(a.outdir, "gateway.jsonl")))

    def on_window(win):
        for s in sinks:
            try:
                s(win)
            except Exception as e:                       # one sink failing must not stop recording
                log("sink %s failed: %s: %s" % (type(s).__name__, type(e).__name__, e))

    asm = WindowAssembler(on_window)
    if a.simulate:
        coro = run_simulated(asm, hours=a.hours, speed=a.speed, loss=a.loss, septic=not a.well)
    else:
        try:
            import bleak  # noqa: F401
        except ImportError:
            sys.exit("bleak is not installed: pip install bleak   (see JETSON_SETUP.md)")
        coro = run_ble(asm, a.address)
    try:
        if hasattr(asyncio, "run"):                      # Python 3.7+
            asyncio.run(coro)
        else:                                            # Python 3.6 (JetPack 4)
            asyncio.get_event_loop().run_until_complete(coro)
    except KeyboardInterrupt:
        asm.flush("stopped")
    log("done: %s" % asm.stats)


if __name__ == "__main__":
    main()
