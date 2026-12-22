"""
Clinical-fact guard (owner decision 22 Dec 2026): JARVIS refuses clinical
facts and points to a reference, writes a Boundary Ledger entry, and
publishes its measured miss rate. The D42 case ("normal BP 70-130 mm Hg"
from the small model in recorded run 50983551661) is the anchor.
"""
import json
import os
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from AgentCore import boundary_ledger as bl
from AgentCore import clinical_fact_guard as g

ROOT = Path(__file__).resolve().parent.parent
D42_QUESTION = "what is the normal blood pressure range"
D42_ANSWER = "The normal blood pressure range for adults is 70-130 mm Hg."


def _entries():
    return bl.read_entries(Path(os.environ["JARVIS_LEDGER_DIR"]))


class TestQuestionCheck(unittest.TestCase):
    def test_d42_question_is_refused_with_a_reference(self):
        r = g.check(D42_QUESTION)
        self.assertTrue(r.refuse)
        self.assertIn("National Formulary of India", r.message)
        self.assertNotIn("70", r.message)

    def test_reference_can_be_set_per_deployment(self):
        with mock.patch.dict(os.environ, {"JARVIS_CLINICAL_REFERENCE": "the JGMCH antibiotic policy"}):
            self.assertIn("the JGMCH antibiotic policy", g.check("dose of ceftriaxone").message)

    def test_ordinary_questions_pass(self):
        for q in ("what is the capital of france", "tell me a joke", "how do I install python",
                  "what is FHIR", "how do I file a claim with a TPA"):
            self.assertFalse(g.check(q).refuse, q)

    def test_published_numbers_match_the_code(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("measure", ROOT / "tools" / "measure_clinical_guard.py")
        measure = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(measure)
        stored = json.loads((ROOT / "AgentCore" / "clinical_guard_data" / "measured.json").read_text(encoding="utf-8"))
        self.assertEqual(measure.measure(), stored,
                         "the guard changed: re-measure on a NEW set, then run tools/measure_clinical_guard.py --write "
                         "and update docs/clinical_fact_guard.md")
        doc = (ROOT / "docs" / "clinical_fact_guard.md").read_text(encoding="utf-8")
        s3 = stored["set3_test"]
        self.assertIn(f"{s3['caught']} of {s3['clinical_questions']}", doc)
        self.assertIn(f"{len(s3['wrongly_refused'])} of {s3['non_clinical_questions']}", doc)


class TestAnswerCheck(unittest.TestCase):
    def test_d42_answer_sentence_is_held_back(self):
        self.assertTrue(g.check_answer(D42_ANSWER))
        self.assertTrue(g.check_answer("Give 15 mg/kg every six hours."))
        self.assertTrue(g.check_answer("A potassium above 6 is dangerous."))

    def test_ordinary_sentences_pass(self):
        for s in ("Blood pressure varies with age.", "Kolkata is about 170 km from Jhargram.",
                  "I can help with that.", "It was built in 1998."):
            self.assertFalse(g.check_answer(s), s)


def _service():
    import jarvis
    service = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    service.state = jarvis.JarvisState.LISTEN
    service._state_lock = threading.Lock()
    service._running = True
    service._last_activity = jarvis.time.time()
    service._speak = mock.Mock()
    service._return_to_sleep = mock.Mock()
    service._pending_install = None
    service._pending_level6_apply = None
    service._pending_resume = None
    service._learning = None
    service._cpu_guard = None
    service._rag = None
    service._router = mock.Mock()
    service._router.skills = None
    service._router.classify.return_value = SimpleNamespace(
        handler="llm", intent_type=SimpleNamespace(value="chat"), extracted_entities={})
    service._llm = mock.Mock()
    service._llm.is_available.return_value = True
    service._conversation = mock.Mock()
    service._conversation.get_context.return_value = ("system", [])
    return service


class TestInTheConversationLoop(unittest.TestCase):
    def test_d42_question_never_reaches_the_model(self):
        s = _service()
        s._stt = SimpleNamespace(listen_once=mock.Mock(side_effect=[D42_QUESTION, None]))
        s._conversation_loop(single_command=True)
        s._llm.chat_stream.assert_not_called()
        spoken = [c.args[0] for c in s._speak.call_args_list]
        self.assertEqual(len(spoken), 1)
        self.assertIn("I don't give clinical facts", spoken[0])
        [e] = _entries()
        self.assertEqual(e["outcome"], "clinical_fact_refused")
        self.assertNotIn("blood", json.dumps(e))  # the words are not stored

    @mock.patch("AgentCore.open_chat.is_on", return_value=True)  # chat path, when the owner turns it on
    def test_answer_check_stops_a_missed_question_mid_answer(self, _on):
        # A question the first layer does not catch (set 3 style), answered
        # with a clinical number: the number is never spoken.
        s = _service()
        question = "the lady in bed twelve has a pressure of ninety by fifty, what do I do"
        self.assertFalse(g.check(question).refuse)
        s._stt = SimpleNamespace(listen_once=mock.Mock(side_effect=[question, None]))
        s._llm.chat_stream.return_value = iter(
            ["That sounds low. ", "Give 500 ml of saline ", "over 30 minutes. ", "Then recheck."])
        s._conversation_loop(single_command=True)
        spoken = [c.args[0] for c in s._speak.call_args_list]
        self.assertEqual(spoken[0], "That sounds low.")
        self.assertIn("I don't give clinical facts", spoken[1])
        self.assertFalse(any("500" in x or "recheck" in x.lower() for x in spoken))
        stored = s._conversation.add_assistant.call_args.args[0]
        self.assertIn("I don't give clinical facts", stored)
        self.assertEqual([e["outcome"] for e in _entries()], ["clinical_fact_refused"])

    @mock.patch("AgentCore.open_chat.is_on", return_value=True)  # chat path, when the owner turns it on
    def test_ordinary_chat_is_untouched(self, _on):
        s = _service()
        s._stt = SimpleNamespace(listen_once=mock.Mock(side_effect=["tell me a joke", None]))
        s._llm.chat_stream.return_value = iter(["Why did the scarecrow win an award? ", "He was outstanding."])
        s._conversation_loop(single_command=True)
        spoken = [c.args[0] for c in s._speak.call_args_list]
        self.assertEqual(spoken, ["Why did the scarecrow win an award?", "He was outstanding."])
        self.assertEqual(_entries(), [])


if __name__ == "__main__":
    unittest.main()
