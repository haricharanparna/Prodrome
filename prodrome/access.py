"""Accounts, roles, sign-in, the access record and the HTTPS certificate for the web app.

  prodrome-access add NAME --role admin      (asks for a password)
  prodrome-access list | remove NAME | verify
  prodrome-access unlock FILE...             (makes a readable copy of an encrypted recording)

With no accounts the app works as before. Once one exists, everybody must sign in, on this computer too.
Passwords are stored only as salted scrypt hashes. A prototype: it has had no security review.
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time

from . import vault

ROLES = {"viewer": set(), "care": {"care"}, "researcher": {"research"}, "admin": {"care", "research", "admin"}}
ROLE_TEXT = {"viewer": "see everything, change nothing", "care": "also restart a patient's baseline", "researcher": "also run and edit experiments", "admin": "everything"}
SESSION_H, IDLE_MIN, TRIES, WAIT_S = 8, 30, 5, 300
_lock = threading.RLock()
_sessions, _fails, _seen = {}, {}, {}


def _path(name):
    os.makedirs(vault.home(), exist_ok=True)
    return os.path.join(vault.home(), name)


def accounts():
    p = _path("accounts.json")
    if not os.path.exists(p):
        return {}
    with open(p, encoding="utf-8") as f:                    # unreadable accounts must stop the app, not open it to everyone
        return json.load(f)


def _save(d):
    tmp = _path("accounts.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, _path("accounts.json"))


def on():
    return bool(accounts())


def _hash(password, salt):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def add(name, password, role, by="command line"):
    if not re.match(r"^[A-Za-z0-9_.-]{2,30}$", name or ""):
        raise ValueError("A name needs 2 to 30 letters, digits, dots, - or _.")
    if role not in ROLES:
        raise ValueError("The role must be one of: " + ", ".join(ROLES))
    if len(password or "") < 10:
        raise ValueError("The password needs at least 10 characters.")
    with _lock:
        d = accounts()
        if not d and role != "admin":
            raise ValueError("The first account must be an admin.")
        if name in d and d[name]["role"] == "admin" and role != "admin" and sum(a["role"] == "admin" for a in d.values()) == 1:
            raise ValueError("This is the only admin.")
        salt = secrets.token_bytes(16)
        d[name] = {"role": role, "salt": base64.b64encode(salt).decode(), "hash": base64.b64encode(_hash(password, salt)).decode(), "made": time.time()}
        _save(d)
    record(by, "account saved", "%s, %s" % (name, role))


def remove(name, by="command line"):
    with _lock:
        d = accounts()
        if name not in d:
            raise ValueError("There is no account called %s." % name)
        if d[name]["role"] == "admin" and len(d) > 1 and sum(a["role"] == "admin" for a in d.values()) == 1:
            raise ValueError("This is the only admin. Remove the other accounts first.")
        del d[name]
        _save(d)
    record(by, "account removed", name)


def sign_in(name, password):
    """-> session token, or ValueError with a message for the page."""
    name = str(name or "")[:60]
    with _lock:
        now = time.time()
        for k in [k for k, v in _fails.items() if now - v[1] > WAIT_S]:
            del _fails[k]
        n, last = _fails.get(name, (0, 0))
        if n >= TRIES:
            raise ValueError("Too many tries. Wait 5 minutes.")
        if len(_fails) >= 1000 and name not in _fails:
            raise ValueError("Too many tries. Wait 5 minutes.")
        a = accounts().get(name)
        got = _hash(str(password or "")[:200], base64.b64decode(a["salt"]) if a else b"0" * 16)      # the same work for unknown names
        if not a or not hmac.compare_digest(got, base64.b64decode(a["hash"])):
            _fails[name] = (n + 1, now)
            record(name if a else "unknown", "sign-in failed")
            raise ValueError("The name or password is wrong.")
        _fails.pop(name, None)
        token = secrets.token_urlsafe(32)
        _sessions[token] = {"name": name, "hash": a["hash"], "start": now, "last": now}
    record(name, "signed in")
    return token


def who(token):
    """-> {"name", "role"} for a session that is still good, else None."""
    with _lock:
        s, now = _sessions.get(token or ""), time.time()
        if not s:
            return None
        a = accounts().get(s["name"])
        if not a or a["hash"] != s["hash"] or now - s["start"] > SESSION_H * 3600:
            _sessions.pop(token, None)                      # removed, new password, or too old
            return None
        s["idle"] = s.get("idle") or now - s["last"] > IDLE_MIN * 60
        # An unattended screen keeps showing its bed, because a blank one could hide an alert. But it can't change anything.
        return {"name": s["name"], "role": "viewer" if s["idle"] else a["role"], "idle": s["idle"]}


def touch(token):
    """Something the person did, not the page refreshing itself."""
    with _lock:
        if token in _sessions:
            _sessions[token]["last"] = time.time()


def sign_out(token):
    with _lock:
        s = _sessions.pop(token or "", None)
    if s:
        record(s["name"], "signed out")


def may(user, need):
    """user None = no accounts are set up, so the person at this computer may do everything."""
    return need is None or user is None or need in ROLES[user["role"]]


# ------------------------------------------------------------------ the access record: each line carries a hash of the one before
def _digest(prev, e):
    return hashlib.sha256((prev + json.dumps(e, sort_keys=True)).encode("utf-8")).hexdigest()


def last_line(path):
    """Last complete line of a file, read from its end."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size, data = f.tell(), b""
            while size > 0 and data.strip().count(b"\n") < 1:
                step = min(65536, size)
                size -= step
                f.seek(size)
                data = f.read(step) + data
        lines = data.strip().splitlines()
        return lines[-1].decode("utf-8") if lines else ""
    except OSError:
        return ""


def record(person, what, detail="", every_s=0):
    """every_s: leave out a repeat of the same line within that many seconds (pages that refresh themselves)."""
    with _lock:
        now = time.time()
        if every_s:
            k = (person, what, detail)
            if now - _seen.get(k, 0) < every_s:
                return
            _seen[k] = now
        p = _path("access.jsonl")
        last = last_line(p)
        prev = json.loads(vault.unseal(last))["hash"] if last else ""
        e = {"at": round(now, 3), "who": person, "what": what, "detail": str(detail)[:200]}
        e["hash"] = _digest(prev, e)
        with open(p, "a", encoding="utf-8") as f:
            f.write(vault.seal(json.dumps(e)) + "\n")


def entries():
    p = _path("access.jsonl")
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as f:
        return [json.loads(vault.unseal(x)) for x in f if x.strip()]


def verify():
    """Finds a line that was changed, removed or added in the middle. Can't see lines cut off the end, or a file rewritten whole."""
    prev, n = "", 0
    try:
        for e in entries():
            n += 1
            h = e.pop("hash", "")
            if _digest(prev, e) != h:
                return {"ok": False, "lines": n, "bad_line": n}
            prev = h
    except (ValueError, TypeError):
        return {"ok": False, "lines": n, "bad_line": n + 1}
    return {"ok": True, "lines": n, "bad_line": None}


# ------------------------------------------------------------------ HTTPS
def certificate():
    """(certificate, key) files for this computer, made once. Browsers warn about it, because no authority signed it."""
    crt, key = _path("https.crt"), _path("https.key")
    if os.path.exists(crt) and os.path.exists(key):
        return crt, key
    try:
        import datetime
        import ipaddress
        import socket
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
    except ImportError:
        raise ValueError("--https needs one more package. Run: python -m pip install cryptography")
    k, name = ec.generate_private_key(ec.SECP256R1()), x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Prodrome")])
    host = socket.gethostname()
    alt, ips = [x509.DNSName("localhost")], {"127.0.0.1"}
    if re.match(r"^[A-Za-z0-9.-]+$", host):
        alt.append(x509.DNSName(host))
    try:
        ips |= set(socket.gethostbyname_ex(host)[2])
    except OSError:
        pass
    now = datetime.datetime.now(datetime.timezone.utc)
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=365))
         .add_extension(x509.SubjectAlternativeName(alt + [x509.IPAddress(ipaddress.ip_address(i)) for i in sorted(ips)]), False).sign(k, hashes.SHA256()))
    for p, data in ((key, k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())),
                    (crt, c.public_bytes(serialization.Encoding.PEM))):
        if os.path.exists(p):
            os.remove(p)
        vault._write_private(p, data)
    return crt, key


def main(argv=None):
    ap = argparse.ArgumentParser(prog="prodrome-access", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do")
    a = sub.add_parser("add")
    a.add_argument("name")
    a.add_argument("--role", choices=sorted(ROLES), default="viewer")
    sub.add_parser("remove").add_argument("name")
    sub.add_parser("list")
    sub.add_parser("verify")
    sub.add_parser("unlock").add_argument("files", nargs="+")
    q = ap.parse_args(argv)
    try:
        if q.do == "add":
            p = getpass.getpass("Password for %s (10 characters or more): " % q.name)
            if p != getpass.getpass("Again: "):
                raise ValueError("The two passwords differ.")
            add(q.name, p, q.role)
            print("Saved. Everybody must now sign in.")
        elif q.do == "remove":
            remove(q.name)
            print("Removed." + ("" if on() else " No accounts are left, so nobody has to sign in."))
        elif q.do == "list":
            for n, d in sorted(accounts().items()):
                print("%-20s %-11s %s" % (n, d["role"], ROLE_TEXT[d["role"]]))
        elif q.do == "unlock":
            if not os.environ.get("PRODROME_PASSPHRASE"):
                os.environ["PRODROME_PASSPHRASE"] = getpass.getpass("Passphrase: ")
            for p in q.files:
                out = p[:-7] if p.endswith(".sealed") else p + ".readable"
                with open(p, "rb") as f:
                    data = f.read()
                data = vault.unseal_bytes(data) if p.endswith(".sealed") else "".join(vault.unseal(x.strip()) + "\n" for x in data.decode("utf-8").splitlines() if x.strip()).encode("utf-8")
                vault._write_private(out, data)
                print("Readable copy, not encrypted: " + out)
        elif q.do == "verify":
            r = verify()
            print("The access record is intact (%d lines)." % r["lines"] if r["ok"] else "Line %d was changed, or a line before it is missing." % r["bad_line"])
            return 0 if r["ok"] else 1
        else:
            ap.error("choose what to do")
    except (ValueError, OSError) as e:
        raise SystemExit(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main())
