"""
Phase 5b (v3.26): one brain.

The old brain (co_brain.py) and its speech recogniser NetHyTechSTT are
deleted. NetHyTechSTT drove a hidden Chrome window to an external website
(allorizenproject1.netlify.app) that did the speech recognition, so every
word said in the default mode left the PC (D27). --service mode wrote the
command to input.txt, which nothing read in that mode (D28), and the old
brain's app commands reported success they never checked (D30).

These tests hold the new shape in place:
  * no module can import the deleted brain, its recogniser, or a cloud
    speech client, and no source file names the old speech website;
  * importing jarvis loads none of them;
  * plain `python jarvis.py` and --service both start the one modern brain,
    and a start failure exits non-zero instead of falling back;
  * --service handles exactly one command through the same turn handling
    as conversation mode;
  * a missing action engine is reported honestly, never as "Done.".
"""
import ast
import subprocess
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import jarvis

ROOT = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve()

#: Modules that must not be importable from anywhere in the repo again.
FORBIDDEN_IMPORTS = (
    "co_brain",
    "NetHyTechSTT",
    "Automation.Automation_Brain",
    "speech_recognition",  # client for Google's cloud speech API
    "webscout",            # the old brain's cloud chat fallback (review M3)
    "Brain",
    "AgentCore.pipeline",
)

#: Strings that identify an external speech endpoint.
FORBIDDEN_TEXT = (
    "allorizenproject1",
    "netlify.app",
    "recognize_google",
)


def _tracked_python_files():
    out = subprocess.run(
        ["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    return [ROOT / p for p in out if (ROOT / p).resolve() != THIS_FILE]


def _imported_names(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module
            for alias in node.names:
                yield f"{node.module}.{alias.name}"


class TestOldBrainIsGone(unittest.TestCase):
    def test_deleted_files_stay_deleted(self):
        for rel in ("co_brain.py", "NetHyTechSTT/listen.py", "Automation/Automation_Brain.py", "Brain/brain.py", "ui.py",
                    "AgentCore/pipeline/engine_router.py", "WakeService/jarvis_service.py",
                    "WakeService/windows_service.py", "WakeService/audio_helper.py"):
            self.assertFalse((ROOT / rel).exists(), f"{rel} is back")
        # A leftover __pycache__ folder is harmless; source files are not.
        self.assertEqual(sorted((ROOT / "NetHyTechSTT").glob("*.py")) if (ROOT / "NetHyTechSTT").exists() else [], [])

    def test_no_module_imports_the_old_brain_or_a_cloud_speech_client(self):
        offenders = []
        files = _tracked_python_files()
        self.assertGreater(len(files), 100, "git ls-files found too few files; the scan would prove nothing")
        for path in files:
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            for name in _imported_names(tree):
                for bad in FORBIDDEN_IMPORTS:
                    if name == bad or name.startswith(bad + "."):
                        offenders.append(f"{path.relative_to(ROOT)} imports {name}")
        self.assertEqual(offenders, [])

    def test_no_source_names_an_external_speech_endpoint(self):
        offenders = []
        for path in _tracked_python_files():
            if path.name == "test_local_stt_no_cloud_path.py":
                continue  # its own regression test names recognize_google on purpose
            text = path.read_text(encoding="utf-8", errors="replace")
            for bad in FORBIDDEN_TEXT:
                if bad in text:
                    offenders.append(f"{path.relative_to(ROOT)} contains {bad!r}")
        self.assertEqual(offenders, [])

    def test_cloud_speech_client_is_not_a_dependency(self):
        reqs = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower().split()
        self.assertNotIn("speechrecognition", reqs)
        self.assertFalse(any(r.startswith("webscout") for r in reqs))

    def test_no_start_path_drops_commands_into_input_txt(self):
        # Review M3: three other start paths wrote commands to input.txt,
        # which nothing reads any more (the D28 problem).
        offenders = []
        for path in _tracked_python_files():
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and node.value == "input.txt":
                    offenders.append(str(path.relative_to(ROOT)))
        self.assertEqual(offenders, [])

    def test_importing_jarvis_loads_none_of_them(self):
        code = (
            "import sys, jarvis\n"
            f"bad = {FORBIDDEN_IMPORTS!r}\n"
            "hits = [m for m in sys.modules for b in bad if m == b or m.startswith(b + '.')]\n"
            "print('HITS=' + ','.join(sorted(set(hits))))\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=180
        )
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        line = [l for l in proc.stdout.splitlines() if l.startswith("HITS=")][-1]
        self.assertEqual(line, "HITS=")


class TestEntryPoint(unittest.TestCase):
    def test_old_normal_mode_is_gone(self):
        self.assertFalse(hasattr(jarvis, "main"), "the old browser-speech normal mode is back")
        source = (ROOT / "jarvis.py").read_text(encoding="utf-8")
        self.assertNotIn("input.txt for co_brain", source)
        self.assertNotIn('open(input_file, "w")', source)

    def test_no_flag_and_service_both_start_the_modern_brain(self):
        source = (ROOT / "jarvis.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        main_if = [
            n for n in tree.body
            if isinstance(n, ast.If) and "__name__" in ast.unparse(n.test)
        ]
        self.assertEqual(len(main_if), 1)
        text = ast.unparse(main_if[0])
        self.assertIn("_run(conversation_mode=False)", text)  # --service
        self.assertGreaterEqual(text.count("_run(conversation_mode=True)"), 2)  # --background, default/--convo
        self.assertNotIn("main()", text)

    def test_start_failure_exits_nonzero_instead_of_falling_back(self):
        fake = mock.Mock()
        fake.return_value.start.return_value = False
        with mock.patch.object(jarvis, "PersistentWakeService", fake):
            with self.assertRaises(SystemExit) as cm:
                jarvis._run(conversation_mode=False)
        self.assertEqual(cm.exception.code, 1)
        fake.assert_called_once()
        self.assertFalse(fake.call_args.kwargs["conversation_mode"])

    def test_initialize_fails_when_the_brain_cannot_load(self):
        service = jarvis.PersistentWakeService(conversation_mode=False)
        fake_wake = SimpleNamespace(WakeDetector=mock.Mock())
        fake_stt = SimpleNamespace(LocalSTT=mock.Mock())
        with mock.patch.dict(sys.modules, {"WakeService.wake_detector": fake_wake, "WakeService.local_stt": fake_stt}):
            with mock.patch.object(service, "_initialize_conversation", return_value=False) as init_conv:
                self.assertFalse(service._initialize())
            init_conv.assert_called_once()  # --service needs the brain too now
            with mock.patch.object(service, "_initialize_conversation", return_value=True):
                self.assertTrue(service._initialize())


def _intent(handler, kind="command", **entities):
    return SimpleNamespace(handler=handler, intent_type=SimpleNamespace(value=kind), extracted_entities=entities)


class _FakeSTT:
    def __init__(self, utterances):
        self._utterances = list(utterances)
        self.calls = 0

    def listen_once(self, timeout=8.0, answer=False):
        self.calls += 1
        return self._utterances.pop(0) if self._utterances else None


class TestOneLoopForBothModes(unittest.TestCase):
    def _service(self, utterances, router_handler="action", odav=True):
        service = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        service.state = jarvis.JarvisState.LISTEN
        service._state_lock = threading.Lock()
        service._running = True
        service._last_activity = jarvis.time.time()
        service._stt = _FakeSTT(utterances)
        service._speak = mock.Mock()
        service._return_to_sleep = mock.Mock()
        service._pending_install = None
        service._pending_level6_apply = None
        service._pending_resume = None
        service._learning = None
        service._router = mock.Mock()
        service._router.skills = None
        service._router.classify.return_value = _intent(router_handler)
        if odav:
            service._odav = mock.Mock()
            service._odav.execute.return_value = SimpleNamespace(
                success=True, blocked=False, message="Opened Notepad and checked it is on screen."
            )
        return service

    def _spoken(self, service):
        return [c.args[0] for c in service._speak.call_args_list]

    def test_service_mode_handles_exactly_one_command_through_the_action_path(self):
        service = self._service(["open notepad", "open calculator"])
        service._conversation_loop(single_command=True)
        service._odav.execute.assert_called_once_with("open notepad")
        self.assertIn("Opened Notepad and checked it is on screen.", self._spoken(service))
        self.assertEqual(service._stt.calls, 1)
        service._return_to_sleep.assert_called_once()

    def test_service_mode_never_mind_goes_back_to_sleep_without_acting(self):
        service = self._service(["never mind"])
        service._conversation_loop(single_command=True)
        service._router.classify.assert_not_called()
        self.assertEqual(self._spoken(service), ["Going to sleep."])

    def test_service_mode_shutdown_needs_a_spoken_yes(self):
        service = self._service(["shut down", "yes"])
        service._conversation_loop(single_command=True)
        self.assertFalse(service._running)
        service._router.classify.assert_not_called()

        service = self._service(["shut down", "no"])
        service._conversation_loop(single_command=True)
        self.assertTrue(service._running)
        self.assertIn("Shutdown cancelled.", self._spoken(service))

    def test_shutdown_only_matches_the_bare_phrase(self):
        # "shut down chrome" is a command for the router, not JARVIS quitting.
        service = self._service(["shut down chrome"])
        service._conversation_loop(single_command=True)
        service._router.classify.assert_called_once_with("shut down chrome")
        self.assertTrue(service._running)

    def test_service_mode_waits_command_timeout_not_conversation_timeout(self):
        service = self._service([])
        service.COMMAND_TIMEOUT = 0.2
        service.SILENCE_TIMEOUT = 60.0
        started = jarvis.time.time()
        service._conversation_loop(single_command=True)
        self.assertLess(jarvis.time.time() - started, 5.0)
        self.assertEqual(self._spoken(service), ["Going to sleep."])
        service._router.classify.assert_not_called()

    def test_conversation_mode_keeps_going_until_goodbye(self):
        service = self._service(["open notepad", "open calculator", "goodbye"])
        service._conversation_loop(single_command=False)
        self.assertEqual(service._odav.execute.call_count, 2)
        self.assertEqual(self._spoken(service)[-1], "Goodbye.")

    def test_service_mode_waits_for_the_answer_to_its_own_question(self):
        # Review M1: "want me to install it?" must be answered in the same
        # wake, not by the first words of the next one.
        service = self._service(["open whatsapp", "no", "open calculator"])
        gate = SimpleNamespace(message="WhatsApp isn't installed. Want me to install it?",
                               platform_display_name="WhatsApp", adapter_key="whatsapp_desktop", winget_id="x")
        service._router.classify.return_value = _intent("action_not_installed", gate_result=gate)
        service._handle_install_confirmation = mock.Mock(
            side_effect=lambda t: (setattr(service, "_pending_install", None), "Okay, I won't install it.")[1])
        with mock.patch("onboarding.persist_pending_state"):
            service._conversation_loop(single_command=True)
        service._handle_install_confirmation.assert_called_once_with("no")
        self.assertEqual(service._stt.calls, 2)  # "open calculator" was NOT consumed
        self.assertIsNone(service._pending_install)

    def test_nothing_to_install_means_no_question_is_left_open(self):
        service = self._service(["open whatsapp web", "open calculator"])
        gate = SimpleNamespace(message="I can't use Whatsapp Web by name yet.", platform_display_name="Whatsapp Web",
                               adapter_key="whatsapp_web", winget_id=None)
        service._router.classify.return_value = _intent("action_not_installed", gate_result=gate)
        service._conversation_loop(single_command=True)
        self.assertIsNone(service._pending_install)
        self.assertEqual(service._stt.calls, 1)

    def test_service_mode_drops_an_unanswered_question_before_sleeping(self):
        service = self._service(["open whatsapp"])
        service.COMMAND_TIMEOUT = 0.2
        gate = SimpleNamespace(message="Want me to install it?", platform_display_name="WhatsApp",
                               adapter_key="whatsapp_desktop", winget_id="x")
        service._router.classify.return_value = _intent("action_not_installed", gate_result=gate)
        with mock.patch("onboarding.persist_pending_state"):
            service._conversation_loop(single_command=True)
        self.assertIsNone(service._pending_install)
        service._return_to_sleep.assert_called_once()

    def test_conversation_mode_also_drops_an_unanswered_question(self):
        # Re-check note: after a silence timeout the next wake's command
        # must not be swallowed as the answer in conversation mode either.
        service = self._service(["open whatsapp"])
        service.SILENCE_TIMEOUT = 0.2
        gate = SimpleNamespace(message="Want me to install it?", platform_display_name="WhatsApp",
                               adapter_key="whatsapp_desktop", winget_id="x")
        service._router.classify.return_value = _intent("action_not_installed", gate_result=gate)
        with mock.patch("onboarding.persist_pending_state"):
            service._conversation_loop(single_command=False)
        self.assertIsNone(service._pending_install)

    def test_main_voice_missing_falls_back_without_a_dead_name(self):
        service = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        service._tts = None
        fake = mock.Mock()
        with mock.patch.dict(sys.modules, {"pyttsx3": fake}), mock.patch("builtins.print") as printed:
            service._speak_unlocked("hello")
        fake.init.return_value.say.assert_called_once_with("hello")
        self.assertFalse(any("is not defined" in str(c) for c in printed.call_args_list))

    def test_sleep_words_match_whole_phrases_only(self):
        # Review M2: "cancel my reminders" is a command, not "go to sleep".
        for command in ("cancel my reminders", "cancel the alarm", "maybe open notepad", "open the byelaws",
                        "send goodbye to mom on whatsapp", "type bye in notepad"):
            service = self._service([command])
            service._conversation_loop(single_command=True)
            service._router.classify.assert_called_once_with(command)
        for reply in ("cancel", "Cancel.", "never mind jarvis", "ok bye", "goodbye jarvis", "that's all for now",
                      "Good night, Jarvis.", "see you", "see you later", "thank you, bye"):
            service = self._service([reply])
            service._conversation_loop(single_command=True)
            service._router.classify.assert_not_called()

    def test_missing_action_engine_is_reported_never_done(self):
        # D30: this branch used to write input.txt and say "Done.".
        service = self._service(["open notepad"], odav=False)
        service._conversation_loop(single_command=True)
        spoken = self._spoken(service)
        self.assertEqual(len(spoken), 1)
        self.assertNotIn("Done.", spoken[0])
        self.assertIn("Nothing was done", spoken[0])


if __name__ == "__main__":
    unittest.main()
