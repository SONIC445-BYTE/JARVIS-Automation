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
        for rel in ("co_brain.py", "NetHyTechSTT/listen.py", "Automation/Automation_Brain.py"):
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

    def listen_once(self, timeout=8.0):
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
