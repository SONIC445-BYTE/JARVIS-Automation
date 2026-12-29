"""The encrypted line to the app on the phone. The other end is phone/android/.../PcLink.java.

TLS with a certificate this PC makes itself. Whether it is the right one, and the right
phone, is settled once by 16 characters (80 random bits) shown on this PC's screen: both
ends prove that they know them, bound to this very certificate, so somebody in between
cannot pass the proofs on. The code works once, for five minutes and five tries. After that
the phone accepts only this certificate, and shows a secret of 256 bits, of which this PC
keeps only the hash. One phone at a time: a new pairing makes the old one worthless.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import socket
import ssl
import struct
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable, Dict, Optional

PORT, LARGEST = 47827, 1 << 20
CODE_FOR, TRIES, TICK = 5 * 60, 5, 15
LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no I, O, 0, 1


def store() -> Path:
    return Path(os.environ.get("JARVIS_PHONE_DIR") or Path.home() / ".jarvis" / "phone")


def _sha(text: str) -> bytes:
    return hashlib.sha256(text.encode("utf-8")).digest()


def proof(key: bytes, who: str, mark: str, theirs: str, ours: str) -> str:
    return hmac.new(key, f"{who}|{mark}|{theirs}|{ours}".encode(), hashlib.sha256).hexdigest()


def frame(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body


class Keys:
    """The certificate, and which phone is paired. The private key lies in Windows' own store."""

    def __init__(self, folder: Optional[Path] = None):
        from AgentCore.secure_key import resolve_key
        self._folder = folder or store()
        self._key = resolve_key("phone_link", "JARVIS_PHONE_KEY")
        self._cert, self.mark = self._certificate()

    def _certificate(self):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.x509.oid import NameOID
        import datetime
        # The private key is worked out from the secret in Windows' store: nothing to steal from a file.
        order = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
        number = int.from_bytes(hashlib.sha512(self._key + b"phone certificate").digest(), "big") % (order - 1) + 1
        self._private = ec.derive_private_key(number, ec.SECP256R1())
        path = self._folder / "certificate.pem"
        cert = None
        try:
            cert = x509.load_pem_x509_certificate(path.read_bytes())
            if cert.public_key().public_numbers() != self._private.public_key().public_numbers():
                cert = None
        except (OSError, ValueError):
            pass
        if cert is None:
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "JARVIS")])
            start = datetime.datetime(2026, 1, 1)
            cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(self._private.public_key())
                    .serial_number(x509.random_serial_number()).not_valid_before(start).not_valid_after(start + datetime.timedelta(days=365 * 30))
                    .sign(self._private, hashes.SHA256()))
            self._folder.mkdir(parents=True, exist_ok=True)
            path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        return cert, hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()

    def context(self) -> ssl.SSLContext:
        from cryptography.hazmat.primitives import serialization
        word = secrets.token_hex(24)  # Python reads keys from files only: an encrypted one, for a moment
        pem = self._cert.public_bytes(serialization.Encoding.PEM) + self._private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(word.encode()))
        handle, name = tempfile.mkstemp(suffix=".pem")
        try:
            with os.fdopen(handle, "wb") as f:
                f.write(pem)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.minimum_version = ssl.TLSVersion.TLSv1_2
            context.load_cert_chain(name, password=word)
        finally:
            os.unlink(name)
        return context

    # -- the paired phone, signed so that nobody can add one by editing the file
    def _sign(self, about: Dict) -> str:
        return hmac.new(self._key, json.dumps(about, sort_keys=True).encode(), hashlib.sha256).hexdigest()

    def phone(self) -> Dict:
        try:
            saved = json.loads((self._folder / "phone.json").read_text(encoding="utf-8"))
            return saved["phone"] if hmac.compare_digest(saved["hmac"], self._sign(saved["phone"])) else {}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def add(self, name: str) -> Dict:
        """A new phone; the one before is out. Returns what the phone has to keep."""
        ident, token = secrets.token_hex(8), secrets.token_hex(32)
        about = {"id": ident, "token": hashlib.sha256(token.encode()).hexdigest(), "name": name, "since": int(time.time())}
        self._folder.mkdir(parents=True, exist_ok=True)
        new = self._folder / "phone.new"
        new.write_text(json.dumps({"phone": about, "hmac": self._sign(about)}), encoding="utf-8")
        os.replace(new, self._folder / "phone.json")
        return {"id": ident, "token": token}

    def forget(self) -> bool:
        try:
            (self._folder / "phone.json").unlink()
            return True
        except OSError:
            return False

    def knows(self, ident: str, token: str) -> bool:
        phone = self.phone()
        good = hashlib.sha256(token.encode()).hexdigest()
        return bool(phone) and hmac.compare_digest(phone.get("id", ""), ident) & hmac.compare_digest(phone.get("token", ""), good)


class Line:
    """One connected phone."""

    def __init__(self, sock: ssl.SSLSocket):
        self._sock, self._lock = sock, threading.Lock()

    def send(self, about: Dict) -> None:
        self._put(frame(b"J", json.dumps(about, ensure_ascii=False, separators=(",", ":")).encode("utf-8")))

    def picture(self, jpeg: bytes, about: Dict) -> None:
        self._put(frame(b"J", json.dumps({"picture": about}, separators=(",", ":")).encode()) + frame(b"P", jpeg))

    def _put(self, data: bytes) -> None:
        with self._lock:
            self._sock.sendall(data)

    def _exactly(self, n: int) -> bytes:
        out = b""
        while len(out) < n:
            got = self._sock.recv(n - len(out))
            if not got:
                raise ConnectionError("closed")
            out += got
        return out

    def next(self) -> Dict:
        size, kind = struct.unpack(">Ic", self._exactly(5))
        if size > LARGEST or kind != b"J":
            raise ConnectionError("not understood")
        about = json.loads(self._exactly(size).decode("utf-8"))
        if not isinstance(about, dict):
            raise ConnectionError("not understood")
        return about

    def close(self) -> None:
        for step in (lambda: self._sock.shutdown(socket.SHUT_RDWR), self._sock.close):
            try:
                step()
            except OSError:
                pass


class Server:
    """Listens in the Wi-Fi. `heard(message)` is called on the phone's own thread."""

    def __init__(self, heard: Callable[[Dict], None], came: Callable[[], None] = lambda: None, left: Callable[[], None] = lambda: None,
                 paired: Callable[[str], None] = lambda name: None, port: int = PORT, folder: Optional[Path] = None, now=time.time):
        self.keys = Keys(folder)
        self._heard, self._came, self._left, self._paired, self._now = heard, came, left, paired, now
        self._code: Optional[bytes] = None
        self._until, self._tries, self._lock = 0.0, 0, threading.Lock()
        self.line: Optional[Line] = None
        self._on, self._port = False, port
        self._places = threading.BoundedSemaphore(8)  # connections that haven't shown who they are

    # -- pairing, only ever started at the PC
    def show_code(self) -> str:
        """16 characters for the PC's own screen; never spoken, sent or written down."""
        code = "".join(secrets.choice(LETTERS) for _ in range(16))
        with self._lock:
            self._code, self._until, self._tries = _sha("jarvis-pair-v1|" + code), self._now() + CODE_FOR, TRIES
        return code

    def _secret(self) -> Optional[bytes]:
        with self._lock:
            if self._code is None or self._now() > self._until or self._tries <= 0:
                self._code = None
                return None
            self._tries -= 1
            return self._code

    def _pair(self, line: Line, first: Dict) -> None:
        key, theirs = self._secret(), str(first.get("nonce", ""))
        if key is None or len(theirs) != 64:
            line.send({"no": "no code"})
            return
        ours = secrets.token_hex(32)
        line.send({"nonce": ours, "proof": proof(key, "pc", self.keys.mark, theirs, ours)})
        back = line.next()
        good = hmac.compare_digest(str(back.get("proof", "")), proof(key, "phone", self.keys.mark, theirs, ours))
        with self._lock:
            if not good or self._code != key:
                good = False
            else:
                self._code = None  # it worked, so it never works again
        if not good:
            line.send({"no": "wrong"})
            return
        name = "".join(c for c in str(back.get("name", "")) if c.isalnum() or c in " ._-")[:40] or "phone"
        self.drop()
        given = self.keys.add(name)
        line.send({**given, "pc": socket.gethostname()[:40].replace('"', "").replace("\\", "") or "PC"})
        self._paired(name)

    # -- the server itself
    def start(self) -> int:
        self._context = self.keys.context()
        self._tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name == "nt":
            self._tcp.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            self._tcp.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._tcp.bind(("", self._port))
        self._tcp.listen(8)
        self._port = self._tcp.getsockname()[1]
        self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._udp.bind(("", self._port))
        self._on = True
        for job in (self._answer_calls, self._accept, self._tick):
            threading.Thread(target=job, name="jarvis-phone", daemon=True).start()
        return self._port

    def stop(self) -> None:
        self._on = False
        self.drop()
        for s in (getattr(self, "_tcp", None), getattr(self, "_udp", None)):
            if s is not None:
                s.close()

    def drop(self) -> None:
        line, self.line = self.line, None
        if line is not None:
            line.close()

    def send(self, about: Dict) -> bool:
        line = self.line
        if line is None:
            return False
        try:
            line.send(about)
            return True
        except OSError:
            line.close()
            return False

    def _answer_calls(self) -> None:
        """"JARVIS?" in the Wi-Fi gets the port and half of the certificate's mark: nothing about the PC or its owner."""
        while self._on:
            try:
                said, who = self._udp.recvfrom(64)
                if said == b"JARVIS?1" and (self.keys.phone() or self._code is not None):
                    self._udp.sendto(f"JARVIS!1 {self._port} {self.keys.mark[:32]}".encode(), who)
            except ConnectionResetError:  # Windows says so when an earlier asker is gone
                continue
            except OSError:
                return

    def _tick(self) -> None:
        while self._on:
            time.sleep(TICK)
            self.send({"tick": 1})

    def _accept(self) -> None:
        while self._on:
            try:
                sock, _ = self._tcp.accept()
            except OSError:
                return
            if not self._places.acquire(blocking=False):
                sock.close()  # somebody opens many and says nothing
                continue
            threading.Thread(target=self._serve, args=(sock,), name="jarvis-phone-line", daemon=True).start()

    def _serve(self, sock: socket.socket) -> None:
        line, inside = None, False
        try:
            sock.settimeout(8)
            line = Line(self._context.wrap_socket(sock, server_side=True))
            first = line.next()
            if first.get("hello") == "pair":
                self._pair(line, first)
                return
            if first.get("hello") != "open" or not self.keys.knows(str(first.get("id", "")), str(first.get("token", ""))):
                line.send({"no": "unknown"})
                return
            self._places.release()
            inside = True
            self.drop()
            line._sock.settimeout(None)
            line.send({"open": True})
            self.line = line
            self._came()
            while self._on:
                self._heard(line.next())
        except (OSError, ValueError, ConnectionError, struct.error):
            pass
        except Exception as e:  # nothing a phone sends may end JARVIS
            print(f"[Phone] {type(e).__name__}")
        finally:
            if not inside:
                self._places.release()
            (line.close if line is not None else sock.close)()
            if inside and self.line is line:
                self.line = None
                self._left()


def addresses() -> list:
    """Where this PC can be reached in the Wi-Fi, for the screen."""
    try:
        found = {a[4][0] for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    except OSError:
        found = set()
    return sorted(a for a in found if not a.startswith(("127.", "169.254.")))
