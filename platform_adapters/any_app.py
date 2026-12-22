"""
Work inside ANY Windows app, without a connector written for it
(owner direction, 22 Dec 2026: "make it learn all apps").

Windows exposes the buttons, menus, tabs and boxes of most apps through UI
Automation, the interface screen readers use. This module lists them by name
and presses one or types into one. No coordinates, no guessing from pictures.

Rules, enforced here and not left to the caller:
  * a control must match the spoken name EXACTLY (case, spaces, "..." and the
    word "button" ignored). None or several: nothing is touched;
  * password boxes, and controls that pay, sign in or prove you are human,
    are refused: a person does those;
  * text on the screen is only ever compared with what the user said. It is
    never followed as an instruction, logged, or sent anywhere;
  * after acting, the app is read again. No visible change is UNVERIFIED,
    never "done".

Limits: apps that draw their own screen (many games, some remote-desktop and
older hospital programs) expose no controls, and JARVIS says so.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, List, Optional

PRESSABLE = ("Button", "MenuItem", "TabItem", "CheckBox", "RadioButton", "Hyperlink", "ListItem", "SplitButton",
             "TreeItem")
#: Read aloud only fixed interface names. List rows can be patient names.
SPEAKABLE = ("Button", "MenuItem", "TabItem", "CheckBox", "RadioButton", "SplitButton")
TYPEABLE = ("Edit", "ComboBox", "Document")
_WINDOW_BUTTONS = {"minimize", "maximize", "restore", "close", "system"}

_HUMAN_ONLY = re.compile(
    r"\b(pay|buy|purchase|checkout|check out|place order|transfer|send money|sign ?in|log ?in|sign ?up|"
    r"captcha|not a robot|verify you|otp|password|passcode|pin)\b", re.I)


@dataclass
class Outcome:
    ok: bool
    verified: Optional[bool]   # True seen, None could not tell, False not done
    text: str
    code: str


def clean(name: str) -> str:
    name = re.sub(r"[\u2026.&:*]+", "", (name or "").lower())
    name = re.sub(r"\s+", " ", name).strip()
    return re.sub(r"\s+(button|tab|menu|link|box|field|checkbox|option)$", "", name)


def _type(el) -> str:
    try:
        return el.element_info.control_type or ""
    except Exception:
        return ""


def _name(el) -> str:
    try:
        return el.window_text() or el.element_info.name or ""
    except Exception:
        return ""


def _is_password(el) -> bool:
    try:
        return bool(el.element_info.element.CurrentIsPassword)
    except Exception:
        return False


def find_window(app: str, desktop=None):
    """The one open window whose title holds the app's name as whole words.
    Returns (window, problem)."""
    if desktop is None:
        from platform_adapters.verify import _uia_desktop
        desktop = _uia_desktop()
    if desktop is None:
        return None, "I can't read the screen on this PC."
    want = clean(app)
    if not want:
        return None, "Which app?"
    rx = re.compile(rf"(?<!\w){re.escape(want)}(?!\w)", re.I)
    try:
        hits = [w for w in desktop.windows() if rx.search(re.sub(r"\s+", " ", _name(w)))]
    except Exception:
        return None, "I can't read the screen on this PC."
    if not hits:
        return None, f"{app} isn't open. Say 'open {app}' first."
    if len(hits) > 1:
        return None, f"{len(hits)} windows match {app}, so I can't tell which one. Close the others first."
    return hits[0], ""


def controls(window, types=PRESSABLE) -> List[Any]:
    try:
        return [e for e in window.descendants() if _type(e) in types]
    except Exception:
        return []


def _visible(el) -> bool:
    try:
        return bool(el.is_visible()) and bool(el.is_enabled())
    except Exception:
        return False


def list_names(window, limit: int = 12) -> List[str]:
    seen, out = set(), []
    for el in controls(window, SPEAKABLE):
        n, c = _name(el).strip(), clean(_name(el))
        if c and c not in seen and c not in _WINDOW_BUTTONS and len(n) <= 40 and _visible(el):
            seen.add(c)
            out.append(n)
        if len(out) >= limit:
            break
    return out


def find_control(window, name: str, types):
    """(control, problem). Exact match only."""
    want = clean(name)
    if _HUMAN_ONLY.search(want):
        return None, "That one is for you to do: I don't pay, sign in, or enter passwords."
    hits = [e for e in controls(window, types) if clean(_name(e)) == want and _visible(e)]
    if not hits:
        return None, f"I can't find '{name}' there."
    if len(hits) > 1:
        return None, f"There are {len(hits)} called '{name}', so I can't tell which one."
    if _is_password(hits[0]):
        return None, "That one is for you to do: I don't pay, sign in, or enter passwords."
    return hits[0], ""


def snapshot(window) -> tuple:
    """What the app shows, to compare before and after. Stays in memory."""
    state = [_name(window)]
    try:
        for el in window.descendants():
            v = ""
            for attr in ("iface_value", "iface_toggle", "iface_selection_item"):
                try:
                    i = getattr(el, attr)
                    v += str(getattr(i, "CurrentValue", "")) + str(getattr(i, "CurrentToggleState", "")) + \
                        str(getattr(i, "CurrentIsSelected", ""))
                except Exception:
                    pass
            state.append((_type(el), _name(el), v))
    except Exception:
        return ()
    return tuple(state)


def _activate(el) -> None:
    """The control's own action first; a real click only if it has none."""
    for attr, call in (("iface_invoke", "Invoke"), ("iface_toggle", "Toggle"),
                       ("iface_selection_item", "Select"), ("iface_expand_collapse", "Expand")):
        try:
            iface = getattr(el, attr)
        except Exception:
            continue
        getattr(iface, call)()
        return
    el.click_input()


def _open_titles(desktop) -> tuple:
    try:
        return tuple(sorted(_name(w) for w in desktop.windows()))
    except Exception:
        return ()


def press(app: str, name: str, desktop=None, wait: float = 4.0) -> Outcome:
    if desktop is None:
        from platform_adapters.verify import _uia_desktop
        desktop = _uia_desktop()
    window, problem = find_window(app, desktop)
    if window is None:
        return Outcome(False, False, problem, "no_window")
    el, problem = find_control(window, name, PRESSABLE)
    if el is None:
        return Outcome(False, False, problem, "no_control")
    before, titles = snapshot(window), _open_titles(desktop)
    try:
        _activate(el)
    except Exception as e:
        return Outcome(False, False, f"I couldn't press '{name}' in {app}.", f"press_failed:{type(e).__name__.lower()}")
    end = time.time() + wait
    while True:
        now = snapshot(window)
        if now and before and now != before:
            return Outcome(True, True, f"I pressed '{name}' in {app}, and the app changed.", "pressed")
        if titles and _open_titles(desktop) != titles:
            return Outcome(True, True, f"I pressed '{name}' in {app}, and a window opened or closed.", "pressed")
        if time.time() >= end:
            return Outcome(True, None, f"I pressed '{name}' in {app}, but I couldn't see anything change.", "no_change")
        time.sleep(0.3)


def _value(el) -> Optional[str]:
    for read in (lambda: el.iface_value.CurrentValue, lambda: el.iface_text.DocumentRange.GetText(-1)):
        try:
            v = read()
            if v is not None:
                return v
        except Exception:
            continue
    return None


def type_into(app: str, field: str, text: str, desktop=None) -> Outcome:
    """Fills an EMPTY box. A box with something in it is never overwritten."""
    window, problem = find_window(app, desktop)
    if window is None:
        return Outcome(False, False, problem, "no_window")
    el, problem = find_control(window, field, TYPEABLE)
    if el is None:
        return Outcome(False, False, problem, "no_control")
    old = _value(el)
    if old is None:
        return Outcome(False, False, f"I can't read the '{field}' box, so I won't type into it.", "unreadable")
    if old.strip():
        return Outcome(False, False, f"The '{field}' box already has something in it. I don't overwrite.", "not_empty")
    try:
        el.iface_value.SetValue(text)
    except Exception as e:
        return Outcome(False, False, f"I couldn't type into '{field}' in {app}.", f"type_failed:{type(e).__name__.lower()}")
    time.sleep(0.3)
    now = _value(el)
    if now is not None and " ".join(now.split()) == " ".join(text.split()):
        return Outcome(True, True, f"Typed into '{field}' in {app}, and read it back.", "typed")
    if now is None:
        return Outcome(True, None, f"I typed into '{field}' in {app}, but couldn't read it back.", "no_readback")
    return Outcome(False, False, f"'{field}' in {app} doesn't show what you said.", "mismatch")


_OPEN = re.compile(r"^(?:(?:please|can you|could you|jarvis)[\s,]+)*(?:open|launch|start|run)\s+(?:the\s+|up\s+)?(?P<app>.+?)"
                   r"(?:\s+(?:app|application|program|please))*[\s.?!]*$", re.I)
_NOT_AN_APP = re.compile(r"\b(uninstall|remove|setup|readme|help|website|documentation|manual)\b", re.I)


def match_start_app(name: str, apps) -> tuple:
    """(Start-menu entry, problem). The exact name, else the only entry that
    holds every word said. Never a guess between two."""
    want = clean(re.sub(r"^microsoft\s+", "", name, flags=re.I))
    if not want:
        return None, "Which app?"
    usable = [a for a in apps if a.get("AppID") and not _NOT_AN_APP.search(a.get("Name", ""))]

    def key(a):
        return clean(re.sub(r"^microsoft\s+", "", a["Name"], flags=re.I))
    exact = [a for a in usable if key(a) == want]
    if exact:
        return exact[0], ""
    words = want.split()
    part = [a for a in usable if all(w in re.findall(r"\w+", key(a)) for w in words)]
    if len(part) == 1:
        return part[0], ""
    if part:
        return None, f"{len(part)} apps match {name}: " + ", ".join(a["Name"] for a in part[:4]) + ". Say the full name."
    return None, f"I can't find an app called {name} in the Start menu."


def open_from_words(text: str, apps=None, desktop=None, launch=None, wait: float = 20.0) -> Optional[Outcome]:
    """"open <any app>" for apps with no connector. None if the words are not
    an open request. Only starts what the Start menu lists: never a path, a
    command or a web address the user (or a page) dictated."""
    m = _OPEN.match((text or "").strip())
    if not m:
        return None
    from platform_adapters import start_apps
    if apps is None:
        apps = start_apps.list_start_apps()
    if not apps:
        return Outcome(False, False, "I can't read the Start menu on this PC.", "no_start_menu")
    entry, problem = match_start_app(m.group("app"), apps)
    if entry is None:
        return Outcome(False, False, problem, "no_app")
    if desktop is None:
        from platform_adapters.verify import _uia_desktop
        desktop = _uia_desktop()
    titles = _open_titles(desktop) if desktop is not None else ()
    try:
        if launch is None:
            import subprocess
            subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + entry["AppID"]])
        else:
            launch(entry["AppID"])
    except Exception as e:
        return Outcome(False, False, f"I couldn't start {entry['Name']}.", f"launch_failed:{type(e).__name__.lower()}")
    end = time.time() + wait
    while desktop is not None:
        new = [t for t in _open_titles(desktop) if t and t not in titles]
        if new:
            return Outcome(True, True, f"{entry['Name']} is open.", "opened")
        if time.time() >= end:
            break
        time.sleep(0.5)
    return Outcome(True, None, f"I started {entry['Name']}, but I didn't see a new window.", "no_new_window")
