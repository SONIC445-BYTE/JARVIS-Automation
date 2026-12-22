"""Review H1 (22 Dec 2026): "search for hello mom in whatsapp and open it" typed
"hello mom" into whatever window was in front and pressed Enter, with no
question. It came from an old second engine that guessed steps. That engine also
gave spoken words to a Windows command and force-closed programs. It is gone.

(Replaces test_odav_loop_action_step_attrs.py, which tested that engine.)
"""
import re
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore import boundary_ledger
from AgentCore.intent_router import IntentRouter
from AgentCore.odav_loop import ODAVLoop
from AgentCore.ui_executor import UIExecutor

ROOT = Path(__file__).resolve().parent.parent
SENTENCES = [
    "search for sepsis in chrome and open the first result",
    "search for hello mom in whatsapp and open it",
    "search for hello in telegram and send it",
    "type hello", "click on submit", "click the first result", "scroll down",
    "go to settings page", "download the report", "upload the file", "start recording",
    "maximize window", "shut down the computer", "open chrome & del notes.txt", "close everything",
]


@pytest.fixture
def machine():
    """Any key, click, program start or kill fails the test."""
    def no(*a, **k):
        raise AssertionError(f"something ran: {a} {k}")
    fake = mock.Mock(**{n + ".side_effect": no for n in
                        ("typewrite", "write", "press", "hotkey", "click", "scroll", "moveTo", "keyDown")})
    with mock.patch.dict("sys.modules", {"pyautogui": fake}), \
            mock.patch("subprocess.Popen", side_effect=no), mock.patch("subprocess.call", side_effect=no), \
            mock.patch("os.system", side_effect=no), mock.patch("os.startfile", side_effect=no, create=True), \
            mock.patch("webbrowser.open", side_effect=no):
        yield


@pytest.mark.parametrize("said", SENTENCES)
def test_an_unclear_sentence_runs_nothing(said, machine):
    loop = ODAVLoop()
    loop._router = IntentRouter()
    loop._executor = mock.Mock()
    routed = loop._router.classify(said)
    if routed.handler != "action":
        return  # another branch answers it, and that branch runs nothing here
    if routed.extracted_entities.get("resolved_intent") is not None:
        pytest.fail(f"{said!r} resolved to a connector; pick another example")
    with mock.patch.object(boundary_ledger, "record") as ledger:
        r = loop.execute(said)
    assert r.success is False and "didn't do anything" in r.message and r.steps_executed == 0
    loop._executor.execute_intent.assert_not_called()
    assert ledger.call_args.kwargs["reason_code"] == "no_registered_action"


def test_the_two_reported_sentences_do_reach_the_refusal():
    # So the test above can't pass by the sentences going somewhere else.
    for said in SENTENCES[:2]:
        routed = IntentRouter().classify(said)
        assert routed.handler == "action" and routed.extracted_entities.get("resolved_intent") is None, said


def test_the_engine_has_no_keys_clicks_or_shell_of_its_own():
    for f in ("AgentCore/ui_executor.py", "AgentCore/odav_loop.py"):
        source = (ROOT / f).read_text(encoding="utf-8")
        code = re.sub(r'"""[\s\S]*?"""|#[^\n]*', "", source)
        assert not re.search(r"pyautogui|subprocess|startfile|taskkill|webbrowser|typewrite|os\.system", code), f
    assert not hasattr(UIExecutor, "execute_step") and not hasattr(ODAVLoop, "_create_simple_plan")


def test_a_registered_command_still_runs():
    loop = ODAVLoop()
    intent = SimpleNamespace(adapter="browser", action="open_app")
    loop._router = mock.Mock()
    loop._router.classify.return_value = SimpleNamespace(handler="action", extracted_entities={"resolved_intent": intent})
    loop._executor = mock.Mock()
    loop._executor.execute_intent.return_value = SimpleNamespace(ok=True, status=None, error=None,
                                                                 metadata={"report": "Chrome is open."})
    r = loop.execute("open chrome")
    assert r.success and r.message == "Chrome is open."
    loop._executor.execute_intent.assert_called_once_with(intent)


def test_a_broken_engine_is_reported_not_raised():
    loop = ODAVLoop()
    with mock.patch.object(loop, "_init_modules", side_effect=ImportError("x")):
        assert loop.execute("open chrome").success is False
