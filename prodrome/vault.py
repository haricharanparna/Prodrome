"""Optional encryption of what Prodrome saves (experiments, notebook, logs, live-bed records), with one passphrase.
Off until PRODROME_PASSPHRASE is set, or prodrome-app is started with --encrypt. Uses the `cryptography` package.
The passphrase is never saved: without it the files can't be read again. Raw recordings are saved as .npz.sealed;
`prodrome-access unlock FILE` turns one back into a normal file.
Python 3.6 compatible."""
import base64
import hashlib
import hmac
import os
import threading

MARK = "gAAAA"                                              # how every sealed (Fernet) text starts
_keys = {}
_first = threading.Lock()                                  # two requests at once must not both set the files up


class Locked(ValueError):
    """Something is encrypted and the right passphrase wasn't given."""


def home():
    return os.environ.get("PRODROME_LAB") or os.path.join(os.path.expanduser("~"), "prodrome-lab")


def _write_private(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def _fernet():
    with _first:
        return _load()


def _load():
    phrase = os.environ.get("PRODROME_PASSPHRASE")
    if not phrase:
        return None
    where = home()
    if (where, phrase) in _keys:
        return _keys[(where, phrase)]
    try:
        from cryptography.fernet import Fernet, InvalidToken
    except ImportError:
        raise Locked("Encryption needs one more package. Run: python -m pip install cryptography")
    if len(phrase) < 10:
        raise Locked("The passphrase needs at least 10 characters.")
    os.makedirs(where, exist_ok=True)
    salt_file, check = os.path.join(where, "vault.salt"), os.path.join(where, "vault.check")
    if not os.path.exists(salt_file):
        _write_private(salt_file, os.urandom(16))
    with open(salt_file, "rb") as f:
        salt = f.read()
    key = Fernet(base64.urlsafe_b64encode(hashlib.scrypt(phrase.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)))
    if not os.path.exists(check):
        _write_private(check, key.encrypt(b"prodrome"))
    with open(check, "rb") as f:
        try:
            ok = hmac.compare_digest(key.decrypt(f.read()), b"prodrome")
        except InvalidToken:
            ok = False
    if not ok:
        raise Locked("That isn't the passphrase these files were encrypted with.")
    _keys[(where, phrase)] = key
    return key


def on():
    return _fernet() is not None


def sealed(text):
    return text.startswith(MARK)


def seal(text):
    """Text -> one line of encrypted text, or the same text when encryption is off."""
    f = _fernet()
    return text if f is None else f.encrypt(text.encode("utf-8")).decode("ascii")


def seal_bytes(data):
    """Bytes -> encrypted bytes. Only call it when on()."""
    return _fernet().encrypt(data)


def unseal_bytes(data):
    return _open(data)


def _open(data):
    f = _fernet()
    if f is None:
        raise Locked("These files are encrypted. Start Prodrome with --encrypt and the passphrase.")
    from cryptography.fernet import InvalidToken
    try:
        return f.decrypt(data)
    except InvalidToken:
        raise Locked("An encrypted entry can't be read: it was changed, or uses another passphrase.")


def unseal(text):
    """Reads sealed and plain text alike, so older files still open."""
    if not sealed(text):
        return text
    return _open(text.strip().encode("ascii")).decode("utf-8")
