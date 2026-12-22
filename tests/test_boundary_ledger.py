"""
Boundary Ledger instrumentation (Stage 0.5 S05-E3, v3.27).

Capture broad, classify downstream: every job that was not provably done
is written once, at the point where it happened, with no fault field and
no question to the physician. What was said is never stored, only a keyed
hash and its length; reasons have dictated words blanked. The ledger must
never break or block the action it records.
"""
import json
import os
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from AgentCore import boundary_ledger as bl
from AgentCore.ui_executor import UIExecutor, ExecutionResult, ExecutionStatus
from AgentCore.secure_key import KeyConfigurationError
from daemon.intent_parser import Intent


def _entries():
    return bl.read_entries(Path(os.environ["JARVIS_LEDGER_DIR"]))


def _raw_text():
    d = Path(os.environ["JARVIS_LEDGER_DIR"])
    return "".join(p.read_text(encoding="utf-8") for p in d.glob("*.jsonl"))


class TestRecord(unittest.TestCase):
    def test_entry_shape_and_no_fault_field(self):
        self.assertTrue(bl.record(bl.FAILED, utterance="open notepad", intent="action",
                                  platform="notepad", action="open_app", reason_code="status:failed"))
        [e] = _entries()
        for field in ("schema", "id", "ts", "session", "channel", "outcome", "intent", "platform",
                      "action", "utterance_hmac", "utterance_chars", "reason", "verified", "workarounds"):
            self.assertIn(field, e)
        self.assertEqual(e["outcome"], "failed")
        self.assertEqual(e["utterance_chars"], len("open notepad"))
        # Classification happens downstream, never at capture.
        for forbidden in ("fault", "classification", "fixable", "blame"):
            self.assertNotIn(forbidden, e)

    def test_a_record_carries_only_schema_fields(self):
        # Planner row 26: free text must not come back through a new field.
        allowed = {"schema", "id", "ts", "session", "channel", "outcome", "intent", "platform", "action",
                   "utterance_hmac", "utterance_chars", "reason", "verified", "workarounds"}
        bl.record(bl.FAILED, utterance="open notepad", intent="action", platform="text_editor",
                  action="open_app", reason_code="status:failed", workarounds=["retry 1"])
        [e] = _entries()
        self.assertEqual(set(e), allowed)
        with self.assertRaises(TypeError):
            bl.record(bl.FAILED, utterance="x", note="free text")  # no free-text parameter exists

    def test_what_was_said_is_never_stored(self):
        said = "type patient Ramesh Kumar has dengue fever in notepad"
        bl.record(bl.FAILED, utterance=said, intent="action", platform="notepad", action="send_message",
                  reason_code="I couldn't type 'patient Ramesh Kumar has dengue fever'")
        raw = _raw_text()
        for word in ("Ramesh", "Kumar", "dengue", "fever", "patient"):
            self.assertNotIn(word, raw)
        [e] = _entries()
        self.assertEqual(e["reason"], "unspecified")  # free text is never stored, only codes

    def test_screen_text_in_an_adapter_report_never_reaches_the_ledger(self):
        # Review L-1: Notepad's failure report quotes the document's end;
        # the old redaction only blanked words the user said.
        intent = SimpleNamespace(adapter="text_editor", action="send_message", source_text="type note in notepad")
        report = "I couldn't confirm the text. It shows: hb 6.2 pt ramesh kumar bed 12 hiv positive started art"
        bl.record_execution_result(intent, _result(ExecutionStatus.FAILED, False, report))
        raw = _raw_text()
        for leaked in ("ramesh", "kumar", "hiv", "6.2", "positive", "shows"):
            self.assertNotIn(leaked, raw.lower())
        [e] = _entries()
        self.assertEqual(e["reason"], "status:failed:checked_false")

    def test_reason_codes_are_a_closed_shape(self):
        for ok in ("cpu_busy", "gate:not_installed", "question_type:dose", "exception:timeouterror"):
            self.assertEqual(bl.clean_reason_code(ok), ok)
        for bad in ("Ramesh Kumar", "hb 6.2", "", "x" * 80, "status: failed"):
            self.assertEqual(bl.clean_reason_code(bad), "unspecified")

    def test_same_request_same_hash_different_request_different_hash(self):
        bl.record(bl.FAILED, utterance="Open Notepad")
        bl.record(bl.FAILED, utterance="open   notepad!")
        bl.record(bl.FAILED, utterance="open calculator")
        a, b, c = _entries()
        self.assertEqual(a["utterance_hmac"], b["utterance_hmac"])
        self.assertNotEqual(a["utterance_hmac"], c["utterance_hmac"])
        self.assertEqual(bl.summary(_entries())["same_request_repeated"], 1)

    def test_hash_key_is_private_to_this_install_and_not_beside_the_ledger(self):
        bl.record(bl.FAILED, utterance="open notepad")
        first = _entries()[0]["utterance_hmac"]
        key = bl.key_path()
        self.assertEqual(len(key.read_bytes()), 32)
        ledger = Path(os.environ["JARVIS_LEDGER_DIR"]).resolve()
        self.assertNotIn(ledger, key.resolve().parents)  # review L-3
        self.assertEqual(list(ledger.glob(".*key*")), [])
        self.assertEqual(bl._DEFAULT_KEY.parent.name, ".jarvis")
        other = Path(os.environ["JARVIS_LEDGER_DIR"]).parent / "other_install"
        with mock.patch.dict(os.environ, {"JARVIS_LEDGER_DIR": str(other),
                                          "JARVIS_LEDGER_KEY_PATH": str(other / "k" / "key")}):
            bl.record(bl.FAILED, utterance="open notepad")
            second = bl.read_entries(other)[0]["utterance_hmac"]
        self.assertNotEqual(first, second)

    def test_never_raises(self):
        self.assertFalse(bl.record("made_up_outcome", utterance="x"))
        with mock.patch.object(bl, "_hash_key", side_effect=OSError("disk gone")):
            self.assertFalse(bl.record(bl.FAILED, utterance="x"))
        self.assertEqual(_entries(), [])

    def test_concurrent_writers_produce_whole_lines(self):
        threads = [threading.Thread(target=lambda i=i: bl.record(bl.FAILED, utterance=f"cmd {i}"))
                   for i in range(40)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(len(_entries()), 40)

    def test_summary_counts_only(self):
        bl.record(bl.NO_ADAPTER, platform="hmis", action="open_app")
        bl.record(bl.NO_ADAPTER, platform="hmis", action="open_app")
        bl.record(bl.UNVERIFIED, platform="notepad", action="open_app")
        s = bl.summary(_entries())
        self.assertEqual(s["entries"], 3)
        self.assertEqual(s["by_outcome"], {"no_adapter": 2, "unverified": 1})
        self.assertEqual(s["by_target"]["hmis:open_app"], 2)


def _result(status, verified=None, report=""):
    meta = {}
    if report:
        meta["report"] = report
        meta["verified"] = verified
    return ExecutionResult(status=status, step_id=0, action_type="open_app", metadata=meta)


class TestRecordExecutionResult(unittest.TestCase):
    intent = SimpleNamespace(adapter="notepad", action="open_app", source_text="open notepad")

    def test_checked_success_is_not_a_failure(self):
        self.assertFalse(bl.record_execution_result(self.intent, _result(ExecutionStatus.SUCCESS, True, "Notepad is open.")))
        self.assertEqual(_entries(), [])

    def test_unchecked_success_is_recorded_as_unverified(self):
        bl.record_execution_result(self.intent, _result(ExecutionStatus.SUCCESS))
        self.assertEqual(_entries()[0]["outcome"], "unverified")

    def test_blocked_and_failed(self):
        bl.record_execution_result(self.intent, _result(ExecutionStatus.BLOCKED))
        bl.record_execution_result(self.intent, _result(ExecutionStatus.FAILED, False, "Notepad never opened."))
        bl.record_execution_result(self.intent, _result(ExecutionStatus.PERMISSION_DENIED))
        self.assertEqual([e["outcome"] for e in _entries()], ["blocked", "failed", "refused"])
        self.assertIs(_entries()[1]["verified"], False)

    def test_read_unread_success_is_not_unverified(self):
        intent = SimpleNamespace(adapter="gmail", action="read_unread", source_text="read my mail")
        self.assertFalse(bl.record_execution_result(intent, _result(ExecutionStatus.SUCCESS)))


class _Adapter:
    def __init__(self, ok, report="", verified=None):
        self._ok, self.last_report, self.last_verified = ok, "", None
        self._report, self._verified = report, verified

    def supports(self, action):
        return action == "open_app"

    def open_app(self):
        self.last_report, self.last_verified = self._report, self._verified
        return self._ok


class TestExecutorChokepoint(unittest.TestCase):
    def _run(self, adapter):
        executor = UIExecutor.__new__(UIExecutor)
        executor._adapters = {"notepad": adapter}
        intent = Intent(adapter="notepad", action="open_app", target="notepad", source_text="open notepad")
        with mock.patch("AgentCore.audit_trail.get_clinical_audit_log", return_value=mock.Mock()), \
             mock.patch("AgentCore.audit_trail.emit_clinical_action", return_value=mock.Mock(ok=True)):
            return executor.execute_intent(intent)

    def test_failed_adapter_action_is_recorded_once(self):
        self._run(_Adapter(False, "Notepad never opened.", False))
        [e] = _entries()
        self.assertEqual((e["outcome"], e["platform"], e["action"]), ("failed", "notepad", "open_app"))

    def test_checked_success_writes_nothing(self):
        result = self._run(_Adapter(True, "Notepad is open.", True))
        self.assertTrue(result.ok)
        self.assertEqual(_entries(), [])

    def test_ledger_failure_never_changes_the_result(self):
        with mock.patch.object(bl, "_hash_key", side_effect=OSError("disk gone")):
            result = self._run(_Adapter(True, "Notepad is open.", None))
        self.assertTrue(result.ok)

    def test_audit_not_configured_is_recorded_as_refused(self):
        executor = UIExecutor.__new__(UIExecutor)
        executor._adapters = {"notepad": _Adapter(True)}
        intent = Intent(adapter="notepad", action="open_app", target="notepad", source_text="open notepad")
        with mock.patch("AgentCore.audit_trail.get_clinical_audit_log", side_effect=KeyConfigurationError("no key")):
            executor.execute_intent(intent)
        [e] = _entries()
        self.assertEqual(e["outcome"], "refused")


class TestOdavPathsOutsideTheExecutor(unittest.TestCase):
    def test_no_plan_is_recorded_as_not_understood(self):
        from AgentCore.odav_loop import ODAVLoop
        loop = ODAVLoop.__new__(ODAVLoop)
        loop._init_modules = lambda: None
        loop._router = None
        loop._inspector = None
        loop._planner = None
        loop._executor = None
        loop._reflection = None
        loop._create_simple_plan = lambda command: None
        result = loop.execute("do the thing")
        self.assertFalse(result.success)
        [e] = _entries()
        self.assertEqual(e["outcome"], "not_understood")


class TestTurnHandlerEntries(unittest.TestCase):
    def _service(self, intent, utterance):
        import jarvis
        service = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        service.state = jarvis.JarvisState.LISTEN
        service._state_lock = threading.Lock()
        service._running = True
        service._last_activity = jarvis.time.time()
        replies = [utterance]
        service._stt = SimpleNamespace(listen_once=lambda timeout=8.0: replies.pop(0) if replies else None)
        service.COMMAND_TIMEOUT = 0.3  # a pending yes/no question keeps --service listening briefly
        service._speak = mock.Mock()
        service._return_to_sleep = mock.Mock()
        service._pending_install = None
        service._pending_level6_apply = None
        service._pending_resume = None
        service._learning = None
        service._router = mock.Mock()
        service._router.skills = mock.Mock()
        service._router.classify.return_value = intent
        service._llm = None
        return service

    def _intent(self, handler, kind="command", **ents):
        return SimpleNamespace(handler=handler, intent_type=SimpleNamespace(value=kind), extracted_entities=ents)

    def test_unknown_platform(self):
        s = self._service(self._intent("action_platform_unknown", attempted_target="warfare"), "open warfare")
        s._conversation_loop(single_command=True)
        self.assertEqual([e["outcome"] for e in _entries()], ["unknown_target"])

    def test_no_adapter_and_not_installed(self):
        gate = SimpleNamespace(message="I can't control that yet.", adapter_key="hmis",
                               platform_display_name="HMIS", winget_id=None)
        s = self._service(self._intent("action_no_adapter", gate_result=gate), "open hmis")
        s._conversation_loop(single_command=True)
        with mock.patch("onboarding.persist_pending_state"):
            s = self._service(self._intent("action_not_installed", gate_result=gate), "open hmis")
            s._conversation_loop(single_command=True)
        self.assertEqual([(e["outcome"], e["platform"]) for e in _entries()],
                         [("no_adapter", "hmis"), ("not_installed", "hmis")])

    def test_failed_skill(self):
        s = self._service(self._intent("skill", skill="weather"), "what's the weather")
        s._router.skills.run.return_value = SimpleNamespace(ok=False, spoken=lambda: "I couldn't reach the weather service.")
        s._conversation_loop(single_command=True)
        [e] = _entries()
        self.assertEqual((e["outcome"], e["action"]), ("failed", "weather"))

    @mock.patch("AgentCore.open_chat.is_on", return_value=True)  # chat path, when the owner turns it on
    def test_chat_model_unavailable_is_a_failure_not_misunderstanding(self, _on):
        s = self._service(self._intent("llm", kind="chat"), "blorp")  # LLM missing: no reply
        s._conversation_loop(single_command=True)
        self.assertEqual([(e["outcome"], e["reason"]) for e in _entries()], [("failed", "llm_unavailable")])

    @mock.patch("AgentCore.open_chat.is_on", return_value=True)  # chat path, when the owner turns it on
    def test_busy_cpu_is_recorded(self, _on):
        s = self._service(self._intent("llm", kind="chat"), "tell me a joke")
        s._llm = mock.Mock()
        s._llm.is_available.return_value = True
        s._cpu_guard = mock.Mock()
        s._cpu_guard.should_proceed.return_value = False
        s._conversation_loop(single_command=True)
        self.assertEqual([(e["outcome"], e["reason"]) for e in _entries()], [("failed", "cpu_busy")])

    def test_rhinal_read_failure_is_recorded(self):
        import jarvis
        from AgentCore.rhinal_mcp_client import RhinalConfigError
        with mock.patch("AgentCore.rhinal_mcp_client.RhinalMCPClient", side_effect=RhinalConfigError("not set up")):
            jarvis.handle_rhinal_other("rhinal_recall", "what did I decide about bed seven", {"rhinal_text": "bed seven"})
        [e] = _entries()
        self.assertEqual((e["outcome"], e["intent"], e["reason"]), ("failed", "rhinal", "rhinal_not_configured"))

    def test_missing_action_engine(self):
        s = self._service(self._intent("action"), "open notepad")
        s._conversation_loop(single_command=True)
        [e] = _entries()
        self.assertEqual((e["outcome"], e["reason"]), ("failed", "action_engine_missing"))


if __name__ == "__main__":
    unittest.main()
