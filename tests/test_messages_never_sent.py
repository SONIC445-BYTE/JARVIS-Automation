"""Messages to other people are prepared, never sent (owner decision:
"messages to other people always ask").

Until 22 Dec 2026 one spoken sentence made JARVIS type a name into whatever
had the keyboard, press Enter, type the message and press Enter again, with no
question. It could reach the wrong person, and Hindi or Bengali text was lost.
"""
import re
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore import agent_loop, boundary_ledger
from AgentCore.ui_executor import ExecutionStatus, UIExecutor
from daemon.intent_parser import Intent
from platform_adapters import any_app, verify
from platform_adapters.gmail_browser_adapter import GmailBrowserAdapter
from platform_adapters.registry import create_default_adapters
from platform_adapters.telegram_desktop_adapter import TelegramDesktopAdapter
from platform_adapters.twitter_adapter import TwitterAdapter
from platform_adapters.whatsapp_desktop_adapter import WhatsappDesktopAdapter

ADAPTERS = create_default_adapters(logger=mock.Mock(), dry_run=True)
PEOPLE = {k for k, a in ADAPTERS.items() if a.REACHES_PEOPLE}
HINDI = "\u0915\u0932 \u0906\u0928\u093e & bring 2 files? 100%"


class Backend:
    """Any key press or typing fails the test."""
    def __init__(self):
        self.opened = []

    def activate_window(self, *a, **k):
        return True

    def open_command(self, c):
        self.opened.append(c)
        return True

    def open_url_in_chrome(self, url):
        self.opened.append(url)
        return True

    def _no(self, *a, **k):
        raise AssertionError("a key was pressed")
    hotkey = press = type_text = click = _no


def test_every_people_connector_is_marked_and_the_agent_loop_agrees():
    assert PEOPLE == agent_loop._PEOPLE_ADAPTERS


@pytest.mark.parametrize("key", sorted(PEOPLE))
def test_no_people_connector_can_press_a_key(key):
    source = Path(__import__(type(ADAPTERS[key]).__module__, fromlist=["x"]).__file__).read_text(encoding="utf-8")
    assert not re.findall(r"\.(?:press|hotkey|type_text)\(", source), key


def _wa(front=True, start=None):
    a = WhatsappDesktopAdapter(logger=mock.Mock(), backend=Backend())
    with mock.patch("os.startfile", start or mock.Mock(), create=True) as s, \
            mock.patch.object(verify, "wait_for_front", return_value=front):
        return a, a.send_message("mom", HINDI), s


def test_whatsapp_prepares_the_exact_text_and_sends_nothing():
    a, ok, start = _wa()
    uri = start.call_args[0][0]
    assert ok and a.drafted and a.last_verified is None
    assert uri.startswith("whatsapp://send?text=") and "&" not in uri and " " not in uri
    assert urllib.parse.unquote(uri.split("text=", 1)[1]) == HINDI
    assert "not sent" in a.last_report and "mom" in a.last_report
    assert "If you see it" in a.last_report  # being in front proves nothing (review W2)
    assert "ready" not in a.last_report


def test_a_long_whatsapp_message_asks_to_check_the_end():
    a = WhatsappDesktopAdapter(logger=mock.Mock(), backend=Backend())
    with mock.patch("os.startfile", mock.Mock(), create=True), mock.patch.object(verify, "wait_for_front", return_value=True):
        a.send_message("mom", "\u0915" * 400)
    assert "check that the end is there" in a.last_report


def test_whatsapp_says_so_when_it_does_not_appear():
    a, ok, _ = _wa(front=False)
    assert "can't see it" in a.last_report and "Nothing was sent" in a.last_report


def test_whatsapp_missing_is_a_failure():
    a, ok, _ = _wa(start=mock.Mock(side_effect=OSError("no handler")))
    assert ok is False and a.last_verified is False and "Nothing was sent" in a.last_report


def test_telegram_never_types():
    a = TelegramDesktopAdapter(logger=mock.Mock(), backend=Backend())
    assert a.send_message("raj", "hi") is False
    assert "Nothing was typed or sent" in a.last_report


@pytest.mark.parametrize("verified", [True, None])
def test_twitter_stops_before_post(verified):
    a = TwitterAdapter(logger=mock.Mock(), backend=Backend())

    def nav(url):
        a.last_verified = verified
        return True
    with mock.patch.object(a, "_navigate", side_effect=nav) as n:
        assert a.send_message("twitter", "hello world") is True
    assert "hello%20world" in n.call_args[0][0]
    assert a.drafted and a.last_verified is None and re.search(r"not published|Nothing was posted", a.last_report)


def _gmail(target, verified=True, box=SimpleNamespace(), typed_ok=True, text="patient in bed 4 is better"):
    a = GmailBrowserAdapter(logger=mock.Mock(), backend=Backend())
    urls = []

    def opened(url, expect=""):
        urls.append(url)
        a.last_verified = verified
        return verified is not False
    with mock.patch.object(a, "open_url_verified", side_effect=opened), \
            mock.patch.object(any_app, "aim", return_value=(box, "" if box else "no box")), \
            mock.patch.object(any_app, "type_into", return_value=SimpleNamespace(ok=typed_ok)) as t:
        ok = a.send_message(target, text)
    return a, ok, urls[0], t


def test_gmail_writes_the_text_in_the_box_not_the_address():
    a, ok, url, typed = _gmail("boss@example.com")
    assert ok and a.drafted and "to=boss@example.com" in url
    assert "patient" not in url and "body" not in url
    assert typed.call_args[0][1] == "patient in bed 4 is better"
    assert "not sent" in a.last_report


@pytest.mark.parametrize("target", ["mom", "a@b.com,c@d.com", "a@b.com&bcc=x@y.com", "x@y.com\nbcc: z@y.com", ""])
def test_gmail_only_fills_one_plain_address(target):
    a, ok, url, _ = _gmail(target)
    assert "to=" not in url and "bcc" not in url and "Add who it goes to" in a.last_report


@pytest.mark.parametrize("kw", [{"verified": None}, {"verified": False}, {"box": None}, {"typed_ok": False}])
def test_gmail_says_nothing_was_sent_when_unsure(kw):
    a, ok, _, typed = _gmail("boss@example.com", **kw)
    assert ok is False and not a.drafted and re.search(r"[Nn]othing was (typed or )?sent", a.last_report)
    if kw.get("verified", True) is not True:
        typed.assert_not_called()


@pytest.mark.parametrize("key", ["whatsapp_web", "telegram_web"])
def test_web_versions_type_but_never_press_enter(key):
    cls = type(ADAPTERS[key])
    session = mock.Mock()
    a = cls(logger=mock.Mock(), session=session)
    with mock.patch("time.sleep"):
        assert a.send_message("mom", "line one\nline two") is True
    session.press.assert_not_called()
    session.page.keyboard.press.assert_not_called()
    assert session.page.get_by_role.return_value.type.call_args[0][0] == "line one line two"
    assert a.drafted and "not sent" in a.last_report


@pytest.mark.parametrize("key", ["whatsapp_web", "telegram_web"])
def test_a_line_break_in_the_name_is_not_an_enter(key):
    # Review W1: "mom\\nhello\\nx" typed Enter twice and sent "hello".
    session = mock.Mock()
    a = type(ADAPTERS[key])(logger=mock.Mock(), session=session)
    with mock.patch("time.sleep"):
        a.send_message("mom\nhello\r\nx\ty", "hi")
    typed = session.page.keyboard.type.call_args[0][0]
    assert typed == "mom hello x y"
    session.press.assert_not_called()


@pytest.mark.parametrize("key", ["whatsapp_web", "telegram_web"])
def test_web_versions_say_nothing_was_sent_when_they_stop_early(key):
    session = mock.Mock()
    session.click_role.return_value = False
    a = type(ADAPTERS[key])(logger=mock.Mock(), session=session)
    with mock.patch("time.sleep"):
        r, _, _ = _run(a, key=key)
    assert r.status is ExecutionStatus.FAILED and "Nothing was sent" in r.error


def test_a_post_is_not_in_the_console_line():
    log = mock.Mock()
    a = TwitterAdapter(logger=log, backend=Backend())
    with mock.patch.object(verify, "wait_for_active_page", return_value="X"), \
            mock.patch.object(verify, "active_title", return_value=""):
        a.send_message("twitter", "secretword today")
    assert "secretword" not in repr(log.mock_calls)


def _dispatch(adapter, action, key="whatsapp_desktop"):
    from daemon.dispatcher import CommandDispatcher
    log = mock.Mock()
    d = CommandDispatcher(logger=log, config=SimpleNamespace(dry_run=False, allow_destructive=False), adapters={key: adapter})
    return d.dispatch(Intent(adapter=key, action=action, target="mom", message="hi")), log.log_action.call_args.kwargs


def test_the_older_background_program_has_the_same_guard():
    # Review W3: it ran connectors itself and logged "success".
    class Good(Rogue):
        def send_message(self, target, message):
            self.drafted = True
            return True
    r, logged = _dispatch(Good(), "send_message")
    assert r.ok and r.reason == "prepared, not sent" and logged["result"] == "drafted_not_sent"
    r, logged = _dispatch(Rogue(), "send_message")
    assert not r.ok and logged["result"] == "failed"
    r, logged = _dispatch(Rogue(), "read_unread")  # Rogue raises if anything is read
    assert not r.ok and logged["result"] == "refused_not_built"


def test_a_crash_while_messaging_never_says_only_a_technical_error():
    # Review F2: the page crashed or went offline; was it sent?
    class Crash(Rogue):
        def send_message(self, target, message):
            raise RuntimeError("Target page, context or browser has been closed")
    r, _, _ = _run(Crash())
    assert r.status is ExecutionStatus.FAILED and "can't tell whether that message went out" in r.error
    r, logged = _dispatch(Crash(), "send_message")
    assert not r.ok and logged["result"] == "crashed"


@pytest.mark.parametrize("key", ["whatsapp_web", "telegram_web"])
def test_a_blank_message_is_not_called_typed(key):
    session = mock.Mock()
    a = type(ADAPTERS[key])(logger=mock.Mock(), session=session)
    assert a.send_message("mom", "   ") is False and not a.drafted
    session.goto.assert_not_called()


@pytest.mark.parametrize("key", ["whatsapp_web", "telegram_web"])
def test_stopping_halfway_says_part_may_be_left(key):
    session = mock.Mock()
    session.page.get_by_role.return_value.type.side_effect = RuntimeError("x")
    a = type(ADAPTERS[key])(logger=mock.Mock(), session=session)
    with mock.patch("time.sleep"):
        assert a.send_message("mom", "hello") is False
    assert "part of it may still be in the box" in a.last_report


# ---- the engine's own guard ----
def _run(adapter, action="send_message", key="whatsapp_desktop"):
    ex = UIExecutor.__new__(UIExecutor)
    ex._get_adapter = mock.Mock(return_value=adapter)
    intent = Intent(adapter=key, action=action, target="mom", message="hi", source_text="x")
    with mock.patch("AgentCore.audit_trail.get_clinical_audit_log", return_value=mock.Mock()), \
            mock.patch("AgentCore.audit_trail.emit_clinical_action",
                       return_value=SimpleNamespace(ok=True)) as audit, \
            mock.patch.object(boundary_ledger, "record") as ledger:
        return ex.execute_intent(intent), audit, ledger


class Rogue:
    REACHES_PEOPLE, drafted, last_report, last_verified = True, True, "", None

    def supports(self, action):
        return True

    def send_message(self, target, message):
        self.last_report, self.last_verified = "Sent!", True
        return True

    def read_unread(self, limit=10):
        raise AssertionError("read someone's messages")


def test_engine_does_not_believe_a_connector_that_claims_it_sent():
    r, audit, _ = _run(Rogue())
    assert r.status is ExecutionStatus.FAILED and "can't tell whether that message went out" in r.error
    assert audit.call_args.kwargs["outcome_status"] == "failed"


def test_audit_and_ledger_say_drafted_not_sent():
    class Good(Rogue):
        def send_message(self, target, message):
            self.drafted, self.last_report, self.last_verified = True, "ready, not sent", None
            return True
    r, audit, ledger = _run(Good())
    assert r.ok and audit.call_args.kwargs["outcome_status"] == "drafted_not_sent"
    assert ledger.call_args.kwargs["reason_code"] == "status:success:drafted_not_sent"


def test_a_notepad_note_is_not_a_message_to_a_person():
    class Note(Rogue):
        REACHES_PEOPLE = False
    r, audit, _ = _run(Note(), key="text_editor")
    assert r.ok and audit.call_args.kwargs["outcome_status"] == "success"


@pytest.mark.parametrize("key", sorted(PEOPLE) + ["text_editor", "browser"])
def test_reading_is_refused_honestly_and_nothing_is_read(key):
    r, audit, _ = _run(Rogue(), action="read_unread", key=key)
    assert r.status is ExecutionStatus.FAILED and "didn't read anything" in r.error
    assert audit.call_args.kwargs["outcome_status"] == "failed"


@pytest.mark.parametrize("title", ["Untitled - Google Chrome", "about:blank - Google Chrome", "Loading... - Google Chrome"])
def test_a_page_with_no_title_yet_is_not_loaded(title):
    with mock.patch.object(verify, "active_title", return_value=title):
        assert verify.wait_for_active_page(".+", timeout=0, browser_only=True) == ""


def test_wait_for_front_matches_the_program_not_a_lookalike():
    for name, want in (("whatsapp", True), ("whatsapp.root", True), ("whatsappsetup", False), ("chrome", False), ("", False)):
        with mock.patch.object(verify, "front_process", return_value=name):
            assert verify.wait_for_front("whatsapp", timeout=0) is want
