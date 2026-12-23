"""
Agent loop, stage 1: plan only (owner decision, shared channel row 15).

A request with several steps is mapped onto registered tools only, said
and logged, and nothing runs. A step no registered tool can do makes the
whole plan invalid. Action classes mark what could later run unattended:
open app, navigate, read only. Messages to people always ask.
"""
import os
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from AgentCore import agent_loop as a
from AgentCore import boundary_ledger as bl


def _intent(adapter, action):
    return SimpleNamespace(adapter=adapter, action=action)


class FakeRouter:
    """Deterministic stand-in for IntentRouter.classify."""
    TABLE = {
        "open notepad": ("action", _intent("text_editor", "open_app")),
        "type patient is stable in notepad": ("action", _intent("text_editor", "send_message")),
        "open calculator": ("action", _intent("calculator", "open_app")),
        "calculate 12 times 8": ("action", _intent("calculator", "calculate")),
        "send whatsapp message to mom saying hi": ("action", _intent("whatsapp_desktop", "send_message")),
        "search google for dengue": ("action", _intent("google", "send_message")),
        "read my unread gmail": ("action", _intent("gmail_browser", "read_unread")),
        "close notepad": ("action", _intent("text_editor", "close_app")),
        "type open the window in notepad": ("action", _intent("text_editor", "open_app")),  # router misread
    }
    SKILLS = {"what's the weather": "weather", "set volume to forty": "volume_set"}

    skills = None

    def __init__(self):
        self.calls = []

    def classify(self, text):
        self.calls.append(text)
        if text in self.TABLE:
            handler, resolved = self.TABLE[text]
            return SimpleNamespace(handler=handler, extracted_entities={"resolved_intent": resolved},
                                   intent_type=SimpleNamespace(value="command"))
        if text in self.SKILLS:
            return SimpleNamespace(handler="skill", extracted_entities={"skill": self.SKILLS[text]},
                                   intent_type=SimpleNamespace(value="command"))
        return SimpleNamespace(handler="llm", extracted_entities={}, intent_type=SimpleNamespace(value="chat"))


class TestSplitting(unittest.TestCase):
    def test_splits_on_new_steps_only(self):
        self.assertEqual(a.split_steps("open notepad and type patient is stable"),
                         ["open notepad", "type patient is stable"])
        self.assertEqual(a.split_steps("open calculator then calculate 12 times 8"),
                         ["open calculator", "calculate 12 times 8"])
        self.assertEqual(a.split_steps("type milk and bread in notepad"), ["type milk and bread in notepad"])

    def test_and_inside_free_text_never_splits(self):
        for single in ("remind me to call mom and check the drip in one hour",
                       "send whatsapp message to mom saying come home and check the oven",
                       "log this decision start ceftriaxone and check renal function",
                       "search google for dengue and open fractures"):
            self.assertFalse(a.is_multi_step(single), single)

    def test_explicit_sequence_splits_even_after_free_text(self):
        self.assertEqual(a.split_steps("send whatsapp message to mom saying hi and then open notepad"),
                         ["send whatsapp message to mom saying hi", "open notepad"])

    def test_questions_and_chat_are_not_plans(self):
        # Review A-1: these went to the chat model before; they still do.
        for q in ("what is hypertension and what causes it", "tell me a joke and then tell me another one",
                  "what's the weather and what should I wear"):
            self.assertFalse(a.is_multi_step(q), q)

    def test_then_inside_free_text_does_not_split(self):
        # Review A-1: dictated or reminded text containing "then".
        for single in ("type first wash hands then check vitals in notepad",
                       "remind me to open the window and then close the door at 5 pm",
                       "type if pressure drops then open the valve in notepad"):
            self.assertFalse(a.is_multi_step(single), single)
        self.assertEqual(a.split_steps("type hello in notepad and then open calculator"),
                         ["type hello in notepad", "open calculator"])

    def test_single_commands_are_not_multi_step(self):
        for single in ("open notepad", "what is the capital of france", "goodbye", ""):
            self.assertFalse(a.is_multi_step(single), single)


class TestPlanning(unittest.TestCase):
    def test_maps_steps_to_registered_tools_with_classes(self):
        p = a.plan("open notepad and type patient is stable", FakeRouter())
        self.assertTrue(p.ok)
        self.assertEqual([s.tool for s in p.steps],
                         ["adapter:text_editor.open_app", "adapter:text_editor.send_message"])
        self.assertEqual([s.action_class for s in p.steps], [a.OPEN, a.LOCAL_WRITE])
        self.assertEqual([s.runs_alone_later for s in p.steps], [True, False])

    def test_unattended_classes_are_exactly_the_owner_list(self):
        self.assertEqual(set(a.UNATTENDED_CLASSES), {a.OPEN, a.NAVIGATE, a.READ_ONLY})
        router = FakeRouter()
        p = a.plan("send whatsapp message to mom saying hi and then search google for dengue "
                   "and then read my unread gmail and then close notepad", router)
        self.assertEqual([s.action_class for s in p.steps], [a.MESSAGE_PEOPLE, a.NAVIGATE, a.READ_MESSAGES, a.CLOSE])
        self.assertEqual([s.runs_alone_later for s in p.steps], [False, True, False, False])

    def test_skills_are_registered_tools(self):
        p = a.plan("what's the weather and set volume to forty", FakeRouter())
        self.assertEqual([(s.tool, s.action_class) for s in p.steps],
                         [("skill:weather", a.READ_ONLY), ("skill:volume_set", a.SETTING)])

    def test_unmappable_step_invalidates_the_whole_plan(self):
        p = a.plan("open notepad and find the discharge summary for bed seven", FakeRouter())
        self.assertFalse(p.ok)
        self.assertIn("find the discharge summary", p.problem)
        self.assertIn("haven't done any of it", a.describe(p))

    def test_router_misreading_dictated_text_is_caught(self):
        # "type open the window" must never become an unattended open_app.
        p = a.plan("open notepad and type open the window", FakeRouter())
        self.assertFalse(p.ok)
        self.assertIn("not sure what you mean", p.problem)

    def test_a_dictated_phrase_is_never_an_instruction(self):
        # Review A-2: "my note says open notepad" must not become an
        # unattended open_app.
        router = FakeRouter()
        router.TABLE = dict(router.TABLE, **{"my note says open notepad": ("action", _intent("text_editor", "open_app"))})
        p = a.plan("my note says open notepad and close notepad", router)
        self.assertFalse(p.ok)
        self.assertIn("not sure what you mean", p.problem)

    def test_polite_words_are_fine(self):
        router = FakeRouter()
        router.TABLE = dict(router.TABLE, **{"please open notepad": ("action", _intent("text_editor", "open_app"))})
        p = a.plan("please open notepad and then close notepad", router)
        self.assertTrue(p.ok, p.problem)

    def test_step_limit(self):
        goal = " and then ".join(["open notepad"] * (a.max_steps() + 1))
        p = a.plan(goal, FakeRouter())
        self.assertFalse(p.ok)

    def test_unbuilt_modes_fall_back_to_dry_run(self):
        with mock.patch("yaml.safe_load", return_value={"mode": "limited"}):
            self.assertEqual(a.mode(), "dry_run")


class TestInTheConversationLoop(unittest.TestCase):
    def _service(self, utterance, router):
        import jarvis
        s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        s.state = jarvis.JarvisState.LISTEN
        s._state_lock = threading.Lock()
        s._running = True
        s._last_activity = jarvis.time.time()
        replies = [utterance]
        s._stt = SimpleNamespace(listen_once=lambda timeout=8.0, answer=False: replies.pop(0) if replies else None)
        s._speak = mock.Mock()
        s._return_to_sleep = mock.Mock()
        s._pending_install = s._pending_level6_apply = s._pending_resume = None
        s._learning = None
        s._router = router
        s._odav = mock.Mock()
        return s

    def test_multi_step_request_is_planned_and_nothing_runs(self):
        s = self._service("open notepad and type patient is stable", FakeRouter())
        with mock.patch.object(a, "mode", return_value="dry_run"):  # "switch to plan only"
            s._conversation_loop(single_command=True)
        s._odav.execute.assert_not_called()
        spoken = s._speak.call_args_list[0].args[0]
        self.assertIn("Here's my plan, 2 steps", spoken)
        self.assertIn("haven't done any of it", spoken)
        self.assertEqual(bl.read_entries(Path(os.environ["JARVIS_LEDGER_DIR"])), [])  # a plan is not a failure

    def test_invalid_plan_is_a_ledger_entry(self):
        s = self._service("open notepad and find the discharge summary for bed seven", FakeRouter())
        s._conversation_loop(single_command=True)
        s._odav.execute.assert_not_called()
        [e] = bl.read_entries(Path(os.environ["JARVIS_LEDGER_DIR"]))
        self.assertEqual((e["outcome"], e["intent"]), ("not_understood", "agent_plan"))
        self.assertNotIn("discharge", e["reason"])  # dictated words blanked

    def test_single_command_still_runs_normally(self):
        router = FakeRouter()
        s = self._service("open notepad", router)
        s._odav.execute.return_value = SimpleNamespace(success=True, blocked=False, message="Notepad is open.")
        s._conversation_loop(single_command=True)
        s._odav.execute.assert_called_once_with("open notepad")


if __name__ == "__main__":
    unittest.main()
