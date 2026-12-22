"""
Phase 2d: ported from AgentCore/platform_adapters/calculator (audit
class-b -- real "calculate" logic, but no open_app/close_app declared at
all). Adding those here completes it. All keyboard/subprocess-driven,
no coordinate-based clicking needed.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List

import re

from .adapter_base import ActionSpec, AdapterBase, extract_query, REQUIRES_BUILTIN
from .gui_backend import GUIBackend

# Windows Calculator's text input accepts digits and operator symbols,
# not English words -- "12 times 8" typed literally does not compute.
# The original AgentCore/platform_adapters/calculator folder had this
# same gap (typed the raw expression as-is); fixed here since it's the
# one genuinely new capability added in this porting pass, found via a
# live end-to-end test.
_WORD_OPERATORS = [
    (r"\btimes\b", "*"),
    (r"\bmultiplied by\b", "*"),
    (r"\bplus\b", "+"),
    (r"\badded to\b", "+"),
    (r"\bminus\b", "-"),
    (r"\bdivided by\b", "/"),
    (r"\bover\b", "/"),
]


def _words_to_digits(text: str) -> str:
    """'twelve times eight' -> '12 times 8' (live-run D35: the words were
    sent to Calculator as-is and it showed 0). Uses the same spoken-number
    normaliser as JARVIS's skills when available."""
    try:
        from AgentCore.skills.spoken import normalize
        return normalize(text)
    except Exception:
        return text


def _normalize_expression(expression: str) -> str:
    result = _words_to_digits(expression).lower()
    result = re.sub(r"\bx\b|×", "*", result)
    for pattern, symbol in _WORD_OPERATORS:
        result = re.sub(pattern, symbol, result)
    result = re.sub(r"\s+", "", result)
    return result


_SAFE_EXPR = re.compile(r"^[0-9.+\-*/()%]+$")


def evaluate(expr: str):
    """Exact answer for a plain arithmetic expression, or None. No eval()."""
    import ast
    import operator as op
    if not expr or not _SAFE_EXPR.match(expr):
        return None
    ops = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv, ast.Mod: op.mod,
           ast.USub: op.neg, ast.UAdd: op.pos}

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in ops:
            return ops[type(n.op)](ev(n.operand))
        raise ValueError("unsupported")
    try:
        return ev(ast.parse(expr, mode="eval"))
    except Exception:
        return None


def format_number(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, int):
        return str(v)
    return f"{v:.10g}"


class CalculatorAdapter(AdapterBase):
    WINDOW_TITLE = "Calculator"
    PROGRAMS = ('applicationframehost.exe', 'calculatorapp.exe', 'calculator.exe', 'win32calc.exe', 'calc.exe')
    EXACT_TITLE = True
    # "calculate" included so "calculate 5 plus 3" resolves without the
    # user having to say "calculator" explicitly -- a natural phrasing gap
    # found via testing, not from the original audit folder.
    PLATFORM_ALIASES = ["calculator", "calculate"]
    INSTALL_REQUIREMENT = REQUIRES_BUILTIN
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("calculate", verbs=["calculate"], requires_message=True),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        self.log_action("open_app", {"target": "calculator", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        if self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS, exact=True):
            self.report("Calculator is open.", verified=True)
            return True
        if not self.backend.open_command("start calc"):
            self.report("I couldn't start Calculator.", verified=False)
            return False
        import sys
        if sys.platform.startswith("win"):
            from . import verify
            seen = verify.wait_for_title(r"^Calculator$", timeout=8)
            if seen == "":
                self.report("I tried to open Calculator, but it didn't appear.", verified=False)
                return False
            if seen:
                self.report("Calculator is open.", verified=True)
                return True
        self.report("I opened Calculator, but couldn't check the screen.")
        return True

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "calculator", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        return self.close_checked("Calculator")

    def calculate(self, target: str = "", message: str = "") -> bool:
        """Ported from the audit folder's real logic: type the expression,
        press Enter. No coordinates involved. Custom actions are called
        uniformly as method(target, message) -- the expression arrives as
        message (calculate declares requires_message=True)."""
        expression = extract_query(target, message, self.PLATFORM_ALIASES)
        if not expression:
            self.log_action("calculate_failed", {"reason": "no expression extracted", "target": target, "message": message})
            return False
        normalized = _normalize_expression(expression)
        answer = evaluate(normalized)
        self.log_action("calculate", {"expression": expression, "normalized": normalized,
                                      "answer": answer, "dry_run": self.dry_run})
        if answer is None:
            self.report(f"I couldn't turn \"{expression}\" into a sum I can calculate.")
            return False
        if self.dry_run:
            return True
        shown = format_number(answer)
        if not self.open_app():
            self.report(f"{expression} is {shown}, but Calculator wouldn't open.")
            return False
        from . import verify
        import sys
        if not self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS, exact=True):
            self.report(f"{expression} is {shown}. I couldn't bring Calculator to the front, so I didn't type into it.",
                        verified=False)
            return False
        time.sleep(0.3)
        if sys.platform.startswith("win"):
            # Windows 11's Calculator shows its window seconds before it takes
            # keys (probe run 51087925297: 5.5 s). Its display tells when.
            for _ in range(24):
                if verify.calculator_display() is not None:
                    break
                time.sleep(0.5)
            else:
                self.report(f"{expression} is {shown}. I can't read Calculator's display, so I didn't type into it.",
                            verified=False)
                return False
            if not self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS, exact=True) or not self._in_front():
                self.report(f"{expression} is {shown}. Calculator isn't in front any more, so I didn't type into it.",
                            verified=False)
                return False
        self.backend.press("escape")          # clear anything already entered
        self.backend.type_text(normalized)
        if sys.platform.startswith("win") and not self._in_front():
            self.report(f"{expression} is {shown}. Something else came to the front while I was typing, so I stopped.",
                        verified=False)
            return False
        self.backend.press("enter")
        time.sleep(0.4)
        if not sys.platform.startswith("win"):
            self.report(f"{expression} is {shown}. I typed it into the calculator but couldn't read its display.")
            return True
        display = verify.calculator_display()
        for _ in range(6):
            if display is not None and verify.same_number(display, float(answer)):
                break
            time.sleep(0.4)
            display = verify.calculator_display()
        if display is None:
            self.report(f"{expression} is {shown}. I typed it into Calculator but couldn't read its display.")
            return True
        if verify.same_number(display, float(answer)):
            self.report(f"{expression} is {shown}. Calculator shows the same.", verified=True)
            return True
        self.report(f"{expression} should be {shown}, but Calculator shows {format_number(display)}.", verified=False)
        return False

    def _in_front(self) -> bool:
        """By program and exact title: a web page called "eGFR Calculator" got
        the keys and an Enter before (review K1)."""
        from . import verify
        return (verify.active_title() or "").strip() == self.WINDOW_TITLE and \
            f"{verify.front_process()}.exe" in self.PROGRAMS

    def send_message(self, target: str, message: str) -> bool:
        raise NotImplementedError("Calculator has no messaging concept")

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        return []  # not applicable; not declared in ACTIONS
