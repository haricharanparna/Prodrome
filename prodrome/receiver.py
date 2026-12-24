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
import sys
import time

import numpy as np

from . import protocol as P
from .outputs import log, build_outputs, send
from .outputs import RecordSink, FeatureSink, ModelSink  # re-exported for older imports

__all__ = ["WindowAssembler", "run_ble", "run_simulated", "find_patch", "main",
           "RecordSink", "FeatureSink", "ModelSink"]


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
    from .simulate import fill_gaps, simulate_cohort, simulate_window
    from .config import FEATURES, EPOCH_MIN
    rng = np.random.default_rng(seed)
    c = simulate_cohort(1, max(16, int(np.ceil(hours))), seed=seed, overrides={"septic": septic})
    X = c.X[0]
    fill_gaps(X)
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
    from .config import recordings_dir
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address", help="patch BLE address (default: first device named Prodrome*)")
    ap.add_argument("--sink", action="append", choices=["record", "features", "model"],
                    help="what to do with each window (repeatable). Default: features")
    ap.add_argument("--outdir", default=recordings_dir(), help="folder for --sink record and the jsonl logs (default: %(default)s)")
    ap.add_argument("--bed", help="name of an extra live bed, e.g. 2; leave out for the usual one")
    ap.add_argument("--results", default="results", help="trained model folder for --sink model")
    ap.add_argument("--simulate", action="store_true", help="no hardware: stream from a simulated patch")
    ap.add_argument("--hours", type=float, default=6.0, help="simulated hours (--simulate)")
    ap.add_argument("--speed", type=float, default=300.0, help="simulation speed-up (--simulate)")
    ap.add_argument("--loss", type=float, default=0.01, help="simulated packet loss 0..1 (--simulate)")
    ap.add_argument("--well", action="store_true", help="simulated patient stays well (--simulate)")
    a = ap.parse_args(argv)

    sinks = build_outputs(a.sink, a.outdir, a.results, simulated=a.simulate, bed=a.bed)

    def on_window(win):
        send(sinks, win)

    asm = WindowAssembler(on_window)
    if a.simulate:
        coro = run_simulated(asm, hours=a.hours, speed=a.speed, loss=a.loss, septic=not a.well)
    else:
        import importlib.util
        if importlib.util.find_spec("bleak") is None:
            sys.exit("bleak is not installed: pip install bleak   (see docs/JETSON_SETUP.md)")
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
