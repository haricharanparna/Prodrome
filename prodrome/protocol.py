"""Prodrome patch <-> gateway BLE protocol, version 2. Firmware must implement exactly this.

Pure Python + numpy, compatible with Python 3.6 and newer (the Raspberry Pi has 3.11).

GATT
----
Service      5E570001-0F5A-4A1B-9C3D-50524F44524F
Data         5E570002-...  notify   one packet per notification
Control      5E570003-...  write    1 byte command (see CMD_*)
Advertised name starts with "Prodrome".

Packet (little-endian)
----------------------
Header, 12 bytes:  magic u16 = 0x5E57 | version u8 = 2 | channel u8 | seq u32 | t_ms u32
  seq   : increments by 1 for EVERY packet the patch sends (all channels); used to detect loss
  t_ms  : time of the packet's first sample, ms since the start of the current 30 s window
  channel bit 7 (0x80) set = samples are int32, clear = int16
Payload: samples. A notification carries at most 244 bytes (ATT MTU 247 - 3), so at most
  116 int16 samples or 58 int32 samples per packet. Firmware may send fewer.

Channels and units (value in physical units = raw / SCALE)
  0 ecg      int32  250 Hz  raw ECG ADC counts (any gain; features are scale-free)
  1 ppg_ir   int32  100 Hz  raw PPG counts INCLUDING the DC level (SpO2 needs AC/DC)
  2 ppg_red  int32  100 Hz  same, red LED
  3-5 acc_x/y/z int16 50 Hz milli-g
  6 t_core   int16    1 Hz  centi-degrees C (36.90 C -> 3690)
  7 t_periph int16    1 Hz  centi-degrees C
  14 STATUS        payload: battery % u8 | flags u8 (bit0 charging, bit1 ECG lead-off, bit2 PPG saturated) | fw u16
  15 WINDOW_END    payload: packets_in_window u16 (data packets of this window, excluding this one)
"""
import struct
import numpy as np

MAGIC, VERSION = 0x5E57, 2
_BASE = "-0F5A-4A1B-9C3D-50524F44524F"
SERVICE_UUID = "5E570001" + _BASE
DATA_CHAR_UUID = "5E570002" + _BASE
CTRL_CHAR_UUID = "5E570003" + _BASE
DEVICE_NAME_PREFIX = "Prodrome"
CMD_START, CMD_STOP, CMD_STATUS_NOW = 0x01, 0x02, 0x03

HDR = struct.Struct("<HBBII")
MAX_PAYLOAD = 244                       # bytes per notification at ATT MTU 247
WINDOW_S = 30
INT32 = 0x80
CH_STATUS, CH_WINDOW_END = 14, 15

# name: (channel id, sample rate Hz, int32?, scale: raw units per physical unit)
CHANNELS = {
    "ecg":      (0, 250, True, 1e6),      # simulator: mV-ish floats * 1e6
    "ppg_ir":   (1, 100, True, 1e6),
    "ppg_red":  (2, 100, True, 1e6),
    "acc_x":    (3, 50, False, 1000.0),   # milli-g
    "acc_y":    (4, 50, False, 1000.0),
    "acc_z":    (5, 50, False, 1000.0),
    "t_core":   (6, 1, False, 100.0),     # centi-degC
    "t_periph": (7, 1, False, 100.0),
}
_BY_ID = {v[0]: k for k, v in CHANNELS.items()}
FS = {k: v[1] for k, v in CHANNELS.items()}


def max_samples(name, mtu_payload=MAX_PAYLOAD):
    return (mtu_payload - HDR.size) // (4 if CHANNELS[name][2] else 2)


def encode(name, seq, t_ms, samples):
    cid, _, is32, scale = CHANNELS[name]
    lim = 2 ** 31 - 1 if is32 else 32767
    q = np.clip(np.round(np.asarray(samples, float) * scale), -lim - 1, lim).astype("<i4" if is32 else "<i2")
    return HDR.pack(MAGIC, VERSION, cid | (INT32 if is32 else 0), seq & 0xFFFFFFFF, int(t_ms)) + q.tobytes()


def encode_status(seq, battery_pct, flags=0, fw=1):
    return HDR.pack(MAGIC, VERSION, CH_STATUS, seq, 0) + struct.pack("<BBH", battery_pct, flags, fw)


def encode_window_end(seq, n_packets):
    return HDR.pack(MAGIC, VERSION, CH_WINDOW_END, seq, WINDOW_S * 1000) + struct.pack("<H", n_packets)


def parse(pkt):
    """-> dict(kind='data'|'status'|'window_end', seq, t_ms, ...). Raises ValueError on a bad packet."""
    if len(pkt) < HDR.size:
        raise ValueError("short packet")
    magic, ver, ch, seq, t_ms = HDR.unpack_from(pkt)
    if magic != MAGIC:
        raise ValueError("bad magic")
    if ver != VERSION:
        raise ValueError("protocol version %d, expected %d" % (ver, VERSION))
    body = pkt[HDR.size:]
    cid = ch & 0x7F
    if cid == CH_STATUS:
        b, f, fw = struct.unpack_from("<BBH", body)
        return {"kind": "status", "seq": seq, "battery_pct": b, "charging": bool(f & 1),
                "lead_off": bool(f & 2), "ppg_saturated": bool(f & 4), "fw": fw}
    if cid == CH_WINDOW_END:
        return {"kind": "window_end", "seq": seq, "n_packets": struct.unpack_from("<H", body)[0]}
    if cid not in _BY_ID:
        raise ValueError("unknown channel %d" % cid)
    name = _BY_ID[cid]
    is32 = bool(ch & INT32)
    if len(body) % (4 if is32 else 2):
        raise ValueError("payload length not a whole number of samples")
    x = np.frombuffer(body, dtype="<i4" if is32 else "<i2").astype(float) / CHANNELS[name][3]
    return {"kind": "data", "seq": seq, "t_ms": t_ms, "channel": name, "x": x}


def window_to_packets(win, seq0=0, mtu_payload=MAX_PAYLOAD, battery_pct=None):
    """Split a raw window (simulate_window format) into packets, as the firmware will."""
    chans = {"ecg": win["ecg"], "ppg_ir": win["ppg_ir"], "ppg_red": win["ppg_red"],
             "acc_x": win["acc"][:, 0], "acc_y": win["acc"][:, 1], "acc_z": win["acc"][:, 2],
             "t_core": win["t_core"], "t_periph": win["t_periph"]}
    pkts, seq = [], seq0
    if battery_pct is not None:
        pkts.append(encode_status(seq, battery_pct))
        seq += 1
    n_data = 0
    for name, x in chans.items():
        n = max_samples(name, mtu_payload)
        for s in range(0, len(x), n):
            pkts.append(encode(name, seq, round(s * 1000 / FS[name]), x[s:s + n]))
            seq += 1
            n_data += 1
    pkts.append(encode_window_end(seq, n_data))
    return pkts, seq + 1


def packets_to_window(pkts):
    """Rebuild a window from its packets. Samples are placed by timestamp, so a lost packet
    leaves a gap at the right time instead of shifting everything after it. Short gaps are
    interpolated; per-channel loss is reported so the gateway can down-weight that sensor.

    Returns the simulate_window-style dict plus:
      lost_packets, channel_loss {name: fraction of samples missing}, missing (channels with no data), status
    """
    data, status, end = {}, None, None
    seqs = []
    for p in pkts:
        m = p if isinstance(p, dict) else parse(p)
        if m["kind"] == "data":
            data.setdefault(m["channel"], []).append(m)
            seqs.append(m["seq"])
        elif m["kind"] == "status":
            status = m
        else:
            end = m
    if end is not None:
        lost = max(0, end["n_packets"] - len(seqs))
    else:
        lost = (max(seqs) - min(seqs) + 1 - len(seqs)) if seqs else 0

    out, loss, missing = {}, {}, []
    for name, (cid, fs, is32, scale) in CHANNELS.items():
        n = WINDOW_S * fs
        buf = np.full(n, np.nan)
        for m in data.get(name, []):
            i0 = int(round(m["t_ms"] * fs / 1000))
            k = max(0, min(len(m["x"]), n - i0))
            if k > 0:
                buf[i0:i0 + k] = m["x"][:k]
        good = ~np.isnan(buf)
        loss[name] = float(1 - good.mean())
        if not good.any():
            missing.append(name)
            buf[:] = 0.0
        elif not good.all():
            idx = np.arange(n)
            buf = np.interp(idx, idx[good], buf[good])
        out[name] = buf
    return {"ecg": out["ecg"], "ppg_ir": out["ppg_ir"], "ppg_red": out["ppg_red"],
            "acc": np.stack([out["acc_x"], out["acc_y"], out["acc_z"]], -1),
            "t_core": out["t_core"], "t_periph": out["t_periph"],
            "lost_packets": lost, "channel_loss": loss, "missing": missing, "status": status}


GROUP_CHANNELS = {"ecg": ["ecg"], "ppg": ["ppg_ir", "ppg_red"], "temp": ["t_core"],      # the finger board is optional
                  "imu": ["acc_x", "acc_y", "acc_z"]}


def quality_penalty(win):
    """Per sensor group multiplier 0..1 from packet loss and device flags (applied to SQI)."""
    pen = {}
    for g, chans in GROUP_CHANNELS.items():
        worst = max(win["channel_loss"][c] for c in chans)
        pen[g] = 0.0 if any(c in win["missing"] for c in chans) else float(np.clip(1 - 3 * worst, 0, 1))
    st = win.get("status") or {}
    if st.get("lead_off"):
        pen["ecg"] = 0.0
    if st.get("ppg_saturated"):
        pen["ppg"] = 0.0
    return pen
