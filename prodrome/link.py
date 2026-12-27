"""The secure link from the Raspberry Pi to the laptop. The Raspberry Pi only reads sensors and sends vital signs; the laptop runs the SI.

  laptop   Receiver: HTTPS on its own port, for vital signs only. It makes its own certificate and a pairing code.
  Raspberry Pi   SendSink: checks the laptop's certificate against the pairing code before it sends anything. Readings that can't be
           sent wait and go later, with the time they were really taken.

No name, picture or raw signal is sent. The Raspberry Pi half runs on Python 3.6.
"""
import hashlib
import hmac
import http.client
import json
import os
import secrets
import shutil
import ssl
import subprocess
import threading
import time
from collections import deque

from .config import SQI_REJECT, group_quality

PORT = 8766
MAX_BODY = 200000
WAITING = 2880                                              # readings kept while the Wi-Fi is down: a day at one every 30 s
BATCH = 200
RETRY_S = 20
SENT = {"hr": ("hr", "pulse"), "rr": ("resp_rate", "breath"), "spo2": ("spo2", "pulse"), "skin": ("t_core", "temp")}


def pair_file():
    return os.path.join(os.path.expanduser("~"), ".prodrome-pair")


def read_pair(path):
    """-> (secret, fingerprint of the laptop's certificate)"""
    try:
        with open(path) as f:
            secret, finger = f.read().strip().split(".")
    except (OSError, ValueError):
        raise SystemExit("No pairing code in %s. Start the laptop with:  prodrome-app --receive  and follow what it prints." % path)
    return secret, finger


# ----------------------------------------------------------------------------- Raspberry Pi
def post(host, port, secret, finger, body, timeout=5):
    """Send one message. Nothing leaves before the certificate matches the pairing code."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False                              # the exact certificate is checked instead, which is stricter
    ctx.verify_mode = ssl.CERT_NONE
    c = http.client.HTTPSConnection(host, port, timeout=timeout, context=ctx)
    try:
        c.connect()
        if not hmac.compare_digest(hashlib.sha256(c.sock.getpeercert(binary_form=True)).hexdigest(), finger):
            raise ValueError("this isn't the laptop the Raspberry Pi was paired with")
        c.request("POST", "/readings", json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + secret})
        r = c.getresponse()
        r.read()
        return r.status
    finally:
        c.close()


class SendSink:
    """Vital signs of each window -> the laptop. A vital sign whose signal was too poor is sent as missing, never as a number."""

    def __init__(self, host, port, secret, finger, sensors=None, simulated=False, send=post, log=None):
        from .signals import extract_features
        self.to, self.sensors, self.simulated, self.send = (host, port, secret, finger), sorted(sensors or []), simulated, send
        self.extract, self.log = extract_features, log or (lambda m: None)
        self.offline, self.again = False, 0.0                                # the pretend Raspberry Pi's lost Wi-Fi
        self.restart()

    def restart(self):
        self.session, self.n, self.waiting, self.down = secrets.token_hex(8), 0, deque(maxlen=WAITING), False
        self.t0 = time.monotonic()

    def __call__(self, win):
        from .protocol import quality_penalty
        feats, sqi = self.extract(win)
        pen = quality_penalty(win) if "channel_loss" in win else {}
        q = group_quality({k: v * pen.get(k, 1.0) for k, v in sqi.items()})
        at = win.get("clock_s")                             # the pretend Raspberry Pi runs faster than real time
        now = time.monotonic() - self.t0 if at is None else at
        item = {"n": self.n, "t_s": round(now, 1)}
        for name, (f, g) in SENT.items():
            v = feats.get(f)
            item[name] = None if v is None or v != v or q.get(g, 0) < SQI_REJECT else round(float(v), 2)
        self.n += 1
        self.waiting.append(item)
        if self.down and time.monotonic() < self.again:     # don't hold up the sensors by trying at every window
            return
        self.flush(now)

    def flush(self, now):
        while self.waiting:
            part = [self.waiting[i] for i in range(min(BATCH, len(self.waiting)))]
            try:
                if self.offline:
                    raise OSError("no Wi-Fi")
                code = self.send(*(self.to + ({"session": self.session, "now_s": now, "sensors": self.sensors, "simulated": self.simulated, "readings": part},)))
                if code != 200:
                    raise OSError("the laptop answered %s" % code)
            except (OSError, ValueError, http.client.HTTPException) as e:
                if not self.down:
                    self.log("can't reach the laptop (%s). Readings wait and are sent later." % e)
                self.down, self.again = True, time.monotonic() + (0 if self.offline else RETRY_S)
                return
            for _ in part:
                self.waiting.popleft()
            if self.down:
                self.log("connected again: waiting readings sent")
            self.down = False


# ----------------------------------------------------------------------------- laptop
def find_openssl():
    """On Windows it comes with Git, but isn't on the PATH outside Git Bash."""
    git = shutil.which("git")
    roots = [r"C:\Program Files\Git", os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Git")]
    up = git and os.path.dirname(os.path.abspath(git))
    for _ in range(4):
        if up:
            roots.append(up)
            up = os.path.dirname(up)
    places = [os.path.join(r, *p) for r in roots for p in (("usr", "bin", "openssl.exe"), ("mingw64", "bin", "openssl.exe"), ("ucrt64", "bin", "openssl.exe"))]
    return shutil.which("openssl") or next((p for p in places if os.path.exists(p)), None)


def make_pair(folder):
    """The laptop's certificate, private key and pairing code, made once. They stay in `folder`, outside the project."""
    os.makedirs(folder, exist_ok=True)
    cert, key, code = (os.path.join(folder, n) for n in ("link-cert.pem", "link-key.pem", "link-secret.txt"))
    if not all(os.path.exists(p) for p in (cert, key, code)):
        tool = find_openssl()
        if not tool:
            raise SystemExit("OpenSSL is needed once, to make this laptop's certificate. It comes with Git for Windows, macOS and Linux.")
        env = dict(os.environ, MSYS_NO_PATHCONV="1")
        r = subprocess.run([tool, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "825", "-subj", "/CN=prodrome-laptop", "-keyout", key, "-out", cert],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        if r.returncode:
            raise SystemExit("OpenSSL couldn't make the certificate: %s" % r.stderr.decode(errors="replace")[-300:])
        with open(code, "w") as f:
            f.write(secrets.token_urlsafe(24))
        for p in (key, code):
            os.chmod(p, 0o600)
    with open(cert) as f, open(code) as g:
        finger = hashlib.sha256(ssl.PEM_cert_to_DER_cert(f.read())).hexdigest()
        return cert, key, g.read().strip(), finger


def receiver(bed, folder, host="0.0.0.0", port=PORT):
    """Start listening in the background. bed.receive(message) gets each checked message. -> (server, pairing code)"""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from socketserver import ThreadingMixIn
    cert, key, secret, finger = make_pair(folder)

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def _say(self, code):
            self.send_response(code)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = 0
            body = self.rfile.read(n) if 0 < n <= MAX_BODY else b""       # read first: closing on unread data would lose the answer
            given = (self.headers.get("Authorization") or "").encode("latin-1", "replace")
            if not hmac.compare_digest(given, ("Bearer " + secret).encode()):
                return self._say(401)
            try:
                if self.path != "/readings" or not body:
                    return self._say(400)
                bed.receive(json.loads(body.decode("utf-8")))
            except (ValueError, KeyError, TypeError, AttributeError):
                return self._say(400)
            self._say(200)

        def log_message(self, *a):
            pass

    class Server(ThreadingMixIn, HTTPServer):
        daemon_threads = True

        def finish_request(self, request, client_address):       # the handshake runs in the request's own thread, so a slow device can't block others
            request.settimeout(15)
            with ctx.wrap_socket(request, server_side=True) as s:
                self.RequestHandlerClass(s, client_address, self)

        def handle_error(self, request, client_address):
            pass                                            # a device that isn't paired, or a broken connection
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    srv = Server((host, port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "%s.%s" % (secret, finger)
