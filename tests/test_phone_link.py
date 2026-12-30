"""The line between the phone app and this PC: the app's own Java code against AgentCore/phone_link/link.py."""
import base64
import hashlib
import json
import os
import shutil
import socket
import ssl
import subprocess
import threading
import time
from pathlib import Path

import pytest

from AgentCore.phone_link import link as L

ROOT = Path(__file__).resolve().parent.parent
JAVA = ROOT / "phone" / "android" / "app" / "src" / "main" / "java" / "io" / "github" / "sonic445byte" / "jarvis"


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_PHONE_KEY", base64.b64encode(b"\x07" * 32).decode())
    heard, came = [], threading.Event()
    s = L.Server(lambda m: heard.append(m), came=came.set, port=0, folder=tmp_path)
    s.heard, s.came = heard, came
    # UDP and TCP share a number; with port 0 the first free one is taken
    s.where = s.start()
    yield s
    s.stop()


@pytest.fixture(scope="module")
def phone(tmp_path_factory):
    if not (shutil.which("javac") and shutil.which("java")):
        pytest.skip("no Java here")
    out = tmp_path_factory.mktemp("java")
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", str(out), str(JAVA / "PcLink.java"), str(ROOT / "phone" / "test" / "LinkTry.java")], check=True, capture_output=True, timeout=120)

    def run(*a):
        return subprocess.Popen(["java", "-cp", str(out), "io.github.sonic445byte.jarvis.LinkTry", *map(str, a)], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    return run


def _words(p, seconds=40):
    return [x for x in p.communicate(timeout=seconds)[0].splitlines() if x]


def _pair(phone, server, code=None):
    return _words(phone("pair", code or server.show_code(), f"127.0.0.1:{server.where}"))[-1].split(" ")


def test_the_phones_own_code_pairs_talks_and_gets_pictures(phone, server):
    got = _pair(phone, server)
    assert got[0] == "PAIRED" and got[3] == server.keys.mark
    assert server.keys.phone()["name"] == "Test phone x" and got[5] not in (server.keys._folder / "phone.json").read_text()
    p = phone("open", *got[1:6], json.dumps({"order": "open notepad, রোগী"}))
    assert server.came.wait(20)
    server.line.send({"state": {"mood": "work", "text": "শুরু “ok”"}})
    server.line.picture(b"\xff\xd8jpeg", {"w": 10, "h": 5})
    end = time.time() + 10
    while not server.heard and time.time() < end:
        time.sleep(0.05)
    server.line.send({"bye": 1})
    said = _words(p)
    assert server.heard == [{"order": "open notepad, রোগী"}]
    assert "OPEN" in said and any("শুরু “ok”" in x for x in said) and any(x.startswith("PICTURE 6 ") and '"w":10' in x for x in said)


def test_a_wrong_code_an_old_code_and_no_code(phone, server):
    assert _pair(phone, server) != ["REFUSED", "wrong"]
    code = server.show_code()
    wrong = "".join("B" if c == "A" else "A" for c in code)
    assert _pair(phone, server, wrong) == ["REFUSED", "wrong"]
    assert _pair(phone, server, code)[0] == "PAIRED"
    assert _pair(phone, server, code) == ["REFUSED", "wrong"], "a code worked twice"
    now = [time.time()]
    server._now = lambda: now[0]
    code = server.show_code()
    now[0] += L.CODE_FOR + 1
    assert _pair(phone, server, code) == ["REFUSED", "wrong"], "an old code worked"


def test_wrong_guesses_from_the_wifi_dont_lock_the_owner_out(phone, server):
    code = server.show_code()
    assert len(code) == 16 and len(L.LETTERS) == 32  # 80 bits
    for _ in range(12):
        line = _stranger(server)
        line.send({"hello": "pair", "nonce": "0" * 64})
        assert "proof" in line.next()
        line.close()
    assert _pair(phone, server, "A" * 16)[0] == "REFUSED"
    assert _pair(phone, server, code)[0] == "PAIRED"


def test_another_pc_with_the_same_address_is_refused_and_learns_nothing(phone, server, tmp_path, monkeypatch):
    got = _pair(phone, server)
    monkeypatch.setenv("JARVIS_PHONE_KEY", base64.b64encode(b"\x09" * 32).decode())
    heard = []
    other = L.Server(heard.append, port=0, folder=tmp_path / "other")
    where = other.start()
    try:
        assert _words(phone("open", "127.0.0.1", where, *got[3:6], "{}")) == ["REFUSED fake"]
        assert heard == []
    finally:
        other.stop()


def test_a_new_phone_puts_the_old_one_out(phone, server):
    old, new = _pair(phone, server), _pair(phone, server)
    assert _words(phone("open", *old[1:6], "{}")) == ["REFUSED wrong"]
    assert server.keys.knows(new[4], new[5]) and not server.keys.knows(old[4], old[5])
    assert server.keys.forget() and not server.keys.knows(new[4], new[5])


# ------------------------------------------------------------ whoever else is in the Wi-Fi
def _stranger(server):
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
    return L.Line(c.wrap_socket(socket.create_connection(("127.0.0.1", server.where), timeout=5)))


def test_a_man_in_the_middle_cannot_pass_the_proof_on(server):
    """He has his own certificate, so the phone's proof is bound to the wrong mark."""
    code = server.show_code()
    key = hashlib.sha256(f"jarvis-pair-v1|{code}".encode()).digest()
    line, mine = _stranger(server), "ab" * 32
    line.send({"hello": "pair", "nonce": mine})
    a = line.next()
    assert a["proof"] == L.proof(key, "pc", server.keys.mark, mine, a["nonce"])
    line.send({"proof": L.proof(key, "phone", "cd" * 32, mine, a["nonce"]), "name": "x"})  # what the phone said to him
    assert line.next() == {"no": "wrong"} and server.keys.phone() == {}


def test_strangers_get_nothing(server):
    for first in ({"hello": "open", "id": "", "token": ""}, {"hello": "open", "id": "x", "token": "y"}, {"hello": "open"}, {"stop": True}):
        line = _stranger(server)
        line.send(first)
        assert line.next() == {"no": "unknown"}
    line = _stranger(server)
    line.send({"hello": "pair", "nonce": "ab" * 32})
    assert line.next() == {"no": "no code"}
    assert server.heard == [] and server.line is None


def test_rubbish_does_not_hurt(server):
    for data in (b"GET / HTTP/1.1\r\n\r\n", b"\x00" * 50):
        with socket.create_connection(("127.0.0.1", server.where), timeout=5) as s:
            s.sendall(data)
    line = _stranger(server)
    line._put(b"\xff\xff\xff\xffJ")
    with pytest.raises((OSError, ConnectionError)):
        line.next()
    line = _stranger(server)
    line._put(L.frame(b"J", b"[1, 2"))
    with pytest.raises((OSError, ConnectionError)):
        line.next()
    line = _stranger(server)
    line.send({"stop": 1})
    assert line.next() == {"no": "unknown"}


def test_many_silent_callers_do_not_pile_up(server):
    calls = [socket.create_connection(("127.0.0.1", server.where), timeout=5) for _ in range(20)]
    time.sleep(0.5)
    assert sum(t.name == "jarvis-phone-line" for t in threading.enumerate()) <= 8
    for c in calls:
        c.close()


def test_it_answers_in_the_wifi_only_when_there_is_a_phone_to_answer(server):
    def ask():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.6)
            s.sendto(b"JARVIS?1", ("127.0.0.1", server.where))
            try:
                return s.recvfrom(200)[0].decode()
            except (TimeoutError, OSError):
                return ""
    assert ask() == ""
    server.show_code()
    assert ask() == f"JARVIS!1 {server.where} {server.keys.mark[:32]}"


def test_nobody_adds_a_phone_by_editing_the_file(server):
    server.keys.add("mine")
    f = server.keys._folder / "phone.json"
    saved = json.loads(f.read_text())
    saved["phone"]["token"] = hashlib.sha256(b"evil").hexdigest()
    f.write_text(json.dumps(saved))
    assert not server.keys.knows(saved["phone"]["id"], "evil") and server.keys.phone() == {}


def test_no_private_key_lies_in_a_file(server, monkeypatch):
    left = []
    real = os.unlink
    monkeypatch.setattr(L.os, "unlink", lambda n: (left.append(Path(n).read_bytes()), real(n)))
    server.keys.context()
    assert b"ENCRYPTED PRIVATE KEY" in left[0]
    assert all(b"PRIVATE" not in f.read_bytes() for f in server.keys._folder.iterdir())
    again = L.Keys(server.keys._folder)
    assert again.mark == server.keys.mark, "the phone would have to be paired again after every start"


def test_a_number_that_only_one_of_the_two_sockets_may_have(tmp_path, monkeypatch):
    """Windows gave a free TCP port whose number is forbidden for UDP (CI, 30 Dec 2026)."""
    monkeypatch.setenv("JARVIS_PHONE_KEY", base64.b64encode(b"\x07" * 32).decode())
    real, no = socket.socket, []

    class Picky(real):
        def bind(self, address):
            if self.type == socket.SOCK_DGRAM and len(no) < want:
                no.append(address[1])
                raise PermissionError(13, "forbidden")
            return super().bind(address)
    monkeypatch.setattr(L.socket, "socket", Picky)
    want = 2
    s = L.Server(lambda *a: None, folder=tmp_path, port=0)
    assert s.start() not in (0, *no) and len(no) == 2
    s.stop()
    # a whole block is forbidden, as Windows does it: the numbers beside the first one don't work either
    want, block = 0, []

    class Blocked(real):
        def bind(self, address):
            if self.type == socket.SOCK_DGRAM:
                block[:] = block or [address[1]]
                if abs(address[1] - block[0]) < 600:
                    raise PermissionError(13, "forbidden")
            return super().bind(address)
    monkeypatch.setattr(L.socket, "socket", Blocked)
    s = L.Server(lambda *a: None, folder=tmp_path, port=0)
    assert abs(s.start() - block[0]) >= 600
    s.stop()
    monkeypatch.setattr(L.socket, "socket", Picky)
    # a fixed number: said at once, and the first socket is free again
    want = 3
    fixed = no[0]
    with pytest.raises(PermissionError):
        L.Server(lambda *a: None, folder=tmp_path, port=fixed).start()
    monkeypatch.setattr(L.socket, "socket", real)
    s = L.Server(lambda *a: None, folder=tmp_path, port=fixed)
    assert s.start() == fixed
    s.stop()
