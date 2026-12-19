"""Receiver tests. No Bluetooth hardware needed: a fake `bleak` module stands in for the radio."""
import asyncio
import sys
import types

import numpy as np

from prodrome import protocol as P
from prodrome.receiver import WindowAssembler, run_ble
from prodrome.simulate import simulate_window
from prodrome.signals import extract_features


def _windows(n=3, seed=0):
    pkts, seq = [], 0
    for k in range(n):
        p, seq = P.window_to_packets(simulate_window(seed=seed + k), seq, battery_pct=90 - k)
        pkts.append(p)
    return pkts


def test_every_packet_fits_one_notification():
    pkts = _windows(1)[0]
    assert max(len(p) for p in pkts) <= P.MAX_PAYLOAD
    small = P.window_to_packets(simulate_window(seed=1), mtu_payload=20)[0]   # default ATT MTU 23
    assert max(len(p) for p in small) <= 20


def test_clean_stream_rebuilds_windows_exactly():
    got = []
    asm = WindowAssembler(got.append)
    wins = _windows(3)
    for w in wins:
        for p in w:
            asm.feed(p)
    assert len(got) == 3 and all(g["closed_by"] == "end" for g in got)
    w = simulate_window(seed=0)
    assert np.allclose(got[0]["ecg"], w["ecg"], atol=1e-5)
    assert np.allclose(got[0]["t_core"], w["t_core"], atol=0.01)
    assert got[0]["lost_packets"] == 0 and got[2]["status"]["battery_pct"] == 88


def test_lost_packet_leaves_gap_at_right_time_not_shift():
    pkts = _windows(1)[0]
    ecg_pkts = [i for i, p in enumerate(pkts) if P.parse(p)["kind"] == "data" and P.parse(p)["channel"] == "ecg"]
    drop = ecg_pkts[len(ecg_pkts) // 2]
    got = []
    asm = WindowAssembler(got.append)
    for i, p in enumerate(pkts):
        if i != drop:
            asm.feed(p)
    w = got[0]
    ref = simulate_window(seed=0)["ecg"]
    assert w["lost_packets"] == 1 and 0 < w["channel_loss"]["ecg"] < 0.05
    tail = slice(len(ref) * 3 // 4, None)                        # after the gap: still time-aligned
    assert np.allclose(w["ecg"][tail], ref[tail], atol=1e-5)
    f_ok, _ = extract_features(w)
    assert abs(f_ok["hr"] - 75) < 3


def test_lost_window_end_is_recovered_by_timestamp_restart():
    wins = _windows(2)
    got = []
    asm = WindowAssembler(got.append)
    for p in wins[0][:-1] + wins[1]:                             # first WINDOW_END lost
        asm.feed(p)
    assert len(got) == 2 and got[0]["closed_by"] == "restart"


def test_idle_timeout_closes_window():
    now = [0.0]
    got = []
    asm = WindowAssembler(got.append, idle_s=10, clock=lambda: now[0])
    for p in _windows(1)[0][:-1]:
        asm.feed(p)
    now[0] = 11.0
    asm.tick()
    assert len(got) == 1 and got[0]["closed_by"] == "timeout"


def test_garbage_and_missing_channel_are_survivable():
    pkts = _windows(1)[0]
    keep = [p for p in pkts if not (P.parse(p)["kind"] == "data" and P.parse(p)["channel"].startswith("ppg"))]
    got = []
    asm = WindowAssembler(got.append)
    asm.feed(b"\x00\x01garbage")
    asm.feed(b"")
    for p in keep:
        asm.feed(p)
    w = got[0]
    assert asm.stats["bad"] == 2
    assert "ppg_ir" in w["missing"] and P.quality_penalty(w)["ppg"] == 0.0
    assert P.quality_penalty(w)["ecg"] == 1.0


def test_device_flags_reject_sensor():
    pkts = _windows(1)[0]
    pkts[0] = P.encode_status(0, 50, flags=0b010)                # ECG lead off
    got = []
    asm = WindowAssembler(got.append)
    for p in pkts:
        asm.feed(p)
    assert P.quality_penalty(got[0])["ecg"] == 0.0


# --------------------------------------------------------------------- fake bleak
class _Dev:
    def __init__(self, name, address):
        self.name, self.address = name, address


def _fake_bleak(script, events):
    """script: list of packet lists, one per connection; the link drops after each."""
    mod = types.ModuleType("bleak")

    class BleakScanner:
        @staticmethod
        async def discover(timeout=10.0):
            return [_Dev("Other", "00:00"), _Dev("Prodrome-01", "AA:BB")]

    class BleakClient:
        def __init__(self, dev):
            self.dev, self.connected, self.mtu_size = dev, False, 247

        async def __aenter__(self):
            self.connected = True
            events.append("connect")
            return self

        async def __aexit__(self, *a):
            self.connected = False

        async def start_notify(self, uuid, cb):
            assert uuid == P.DATA_CHAR_UUID
            for p in script.pop(0):
                cb(1, bytearray(p))
            self.connected = False                               # link drops after delivering
            if not script:
                events.append("done")

        async def write_gatt_char(self, uuid, data):
            assert uuid == P.CTRL_CHAR_UUID and data == bytes([P.CMD_START])

        @property
        def is_connected(self):
            return self.connected

    mod.BleakScanner, mod.BleakClient = BleakScanner, BleakClient
    return mod


def test_ble_connects_streams_and_reconnects(monkeypatch):
    wins = _windows(2)
    events, got = [], []
    monkeypatch.setitem(sys.modules, "bleak", _fake_bleak([wins[0], wins[1]], events))
    monkeypatch.setattr(asyncio, "sleep", _fast_sleep)
    asm = WindowAssembler(got.append)

    class Stop:
        def is_set(self):
            return "done" in events and events.count("connect") >= 2

    asyncio.run(run_ble(asm, stop=Stop()))
    assert events.count("connect") == 2                          # reconnected after the drop
    assert len(got) == 2 and got[1]["lost_packets"] == 0


_real_sleep = asyncio.sleep


async def _fast_sleep(t):
    await _real_sleep(0)
