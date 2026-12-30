"""The phone's own Java code for the online AI against a stand-in server: what it sends, how it streams,
that Stop ends it, and that the key is never carried on to another address."""
import json
import shutil
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
JAVA = ROOT / "phone/android/app/src/main/java/io/github/sonic445byte/jarvis"
SEEN = []


class StandIn(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _say(self, status, kind, text):
        b = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        SEEN.append((self.path, dict(self.headers), None))
        if self.path == "/away/models":
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/stolen")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        self._say(200, "application/json", '{"data":[{"id":"models/gemini-flash-latest"}]}')

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        SEEN.append((self.path, dict(self.headers), body))
        if self.path.startswith("/bad"):
            return self._say(int(self.path.split("/")[2]), "application/json", '{"error":{"message":"API key not valid"}}')
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()  # no length: it goes on until it is closed
        try:
            for w in ["নমস্কার ", "hello ", "world"] + ["more "] * (400 if self.path.startswith("/long") else 0):
                self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": w}}]}, ensure_ascii=False) + "\n\n").encode())
                self.wfile.flush()
                time.sleep(0.02)
            self.wfile.write(b"data: [DONE]\n\n")
        except OSError:
            SEEN.append(("closed", {}, None))
        self.close_connection = True


@pytest.fixture(scope="module")
def ask(tmp_path_factory):
    if not shutil.which("javac"):
        pytest.skip("java is not here")
    out = tmp_path_factory.mktemp("ask")
    subprocess.run(["javac", "-encoding", "UTF-8", "-Xlint:-options", "-d", str(out), str(JAVA / "Ask.java"), str(ROOT / "phone/test/AskTry.java")], check=True, timeout=120)
    server = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def run(path, body="-", stop=0, port=None):
        SEEN.clear()
        r = subprocess.run(["java", "-cp", str(out), "io.github.sonic445byte.jarvis.AskTry", f"http://127.0.0.1:{port or server.server_port}{path}", "secret-key", body, str(stop)],
                           capture_output=True, timeout=60)
        return r.stdout.decode("utf-8").splitlines()
    yield run
    server.shutdown()


def test_a_question_goes_out_and_the_answer_streams_in(ask):
    got = ask("/chat/completions", '{"q":"\\u0995"}')
    assert [json.loads(x[11:])["choices"][0]["delta"]["content"] for x in got[:3]] == ["নমস্কার ", "hello ", "world"] and got[-1].strip() == "END 200"
    path, head, body = SEEN[0]
    assert path == "/chat/completions" and head["Authorization"] == "Bearer secret-key" and json.loads(body) == {"q": "ক"}


def test_an_error_comes_back_with_its_words(ask):
    assert ask("/bad/400", "{}") == ['END 400 {"error":{"message":"API key not valid"}}']
    assert ask("/bad/429", "{}")[0].startswith("END 429 ")
    assert ask("/chat/completions", "{}", port=1)[0].startswith("END 0 ")  # nobody there


def test_stop_ends_it_at_once(ask):
    began = time.time()
    got = ask("/long", "{}", stop=5)
    assert got[-1].startswith("END ") and 5 <= sum(x.startswith("LINE") for x in got) <= 7 and time.time() - began < 6


def test_the_key_is_not_carried_on_to_another_address(ask):
    assert ask("/models") == ['END 200 {"data":[{"id":"models/gemini-flash-latest"}]}']
    assert ask("/away/models")[0].startswith("END 302") and [s[0] for s in SEEN] == ["/away/models"]


def test_only_two_addresses_and_both_encrypted():
    code = (JAVA / "Ask.java").read_text(encoding="utf-8")
    import re
    assert sorted(re.findall(r'"(http[^"]+)"', code)) == ["https://api.groq.com/openai/v1", "https://generativelanguage.googleapis.com/v1beta/openai"]
    phone = (JAVA / "Phone.java").read_text(encoding="utf-8")
    assert phone.count("new Ask()") == 2 and "Keys.get" in phone and 'put("key"' not in phone  # the page never gets the key back
