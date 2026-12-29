"""
Work inside ANY Windows app, without a connector written for it
(owner direction, 22 Dec 2026: "make it learn all apps").

Windows exposes the buttons, menus, tabs and boxes of most apps through UI
Automation, the interface screen readers use. This module lists them by name
and presses one or types into one. No coordinates, no guessing from pictures.

Rules, enforced here and not left to the caller:
  * a control must match the spoken name EXACTLY (case, spaces, "..." and the
    word "button" ignored). None or several: nothing is touched;
  * the window and control are fixed when the question is asked. After the
    yes they must still be the same ones, or nothing happens;
  * password boxes, controls that pay, sign in or prove you are human, and any
    window that looks like a payment or sign-in page, are refused. This is a
    list of names, so it can miss one: the spoken question is the real guard;
  * text on the screen is only ever compared with what the user said. It is
    never followed as an instruction, logged, or sent anywhere;
  * after acting, the app is read again. No visible change, or an app whose
    screen changes by itself, is UNVERIFIED, never "done";
  * no mouse clicks at a position: only the control's own action.

Not for real patient records yet: if a record screen has a fixed title AND
changes by itself, a switch to another patient between question and yes can't
be noticed.

Limits: apps that draw their own screen (many games, some remote-desktop and
older hospital programs) expose no controls, and JARVIS says so.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, List, Optional
from AgentCore import halt

PRESSABLE = ("Button", "MenuItem", "TabItem", "CheckBox", "RadioButton", "Hyperlink", "ListItem", "SplitButton",
             "TreeItem")
#: Read aloud only fixed interface names. List rows can be patient names.
#: Browser tabs are left out too: a page title can hold a name (review A6).
SPEAKABLE = ("Button", "MenuItem", "TabItem", "SplitButton")
TYPEABLE = ("Edit", "ComboBox", "Document")
_WINDOW_BUTTONS = {"minimize", "maximize", "restore", "close", "system"}

_HUMAN_ONLY = re.compile(
    r"\b(pay|pays|paynow|payment|payments|paypal|buy|recharge|book now|redeem|add to cart|proceed to (?:pay|buy|checkout|book)|"
    r"purchase|checkout|check out|order|subscribe|donate|withdraw|deposit|"
    r"transfer|send money|approve|authori[sz]e|card|cvv|cvc|upi|account number|"
    r"sign (?:in|on|up)|log (?:in|on)|login|logon|signin|signup|continue with|register|"
    r"captcha|robot|human|verify|verification|otp|one time|password|passcode|passkey|pin|security code|secret)\b", re.I)
#: Words that are money in a shop and medicine in a hospital: INR (a clotting
#: test), BID (twice a day), top up (fluids).
_MONEY = re.compile(
    r"[\u20b9$\u20ac\u00a3]|\b(?:rs|inr|rupees?)\W{0,2}\d|\d\s*(?:rs|inr|rupees?)\b|"
    r"\b(?:place|confirm|submit|increase|raise|enter|make|review|my|your|new|max(?:imum)?|auto|quick|swift|instant|fast|proxy) (?:an? |my |your |the )?bids?\b|"
    r"\bbids? (?:now|again|higher|more|amount|\d)|\bbidding\b|"
    r"\btop ups?\b(?! (?:the |iv |with )?(?:fluids?|feeds?|dose|saline|insulin|epidural|infusion|analgesia)\b)", re.I)
#: "Aspirin 75 mg bid": a dose twice a day, not an auction.
_DOSE_BID = re.compile(r"\b\d[\d.,]*\s*(?:mg|mcg|g|ml|units?|iu|tab(?:let)?s?|cap(?:sule)?s?|puffs?|drops?)\s+bid\b", re.I)
_HUMAN_WINDOW = re.compile(r"\b(checkout|payment|pay|billing|sign in|log in|login|signin|password|verification|"
                           r"captcha|credential|user account control)\b", re.I)
_REFUSED = "That one is for you to do: I don't pay, sign in, or enter passwords."
_BROWSER_NAMES = {"chrome", "edge", "mozilla firefox", "firefox", "brave", "opera", "vivaldi"}
_BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "iexplore"}
_SHELLS = re.compile(r"\b(powershell|command prompt|terminal|cmd|wsl|bash)\b", re.I)


def _plain(text: str) -> str:
    """Hyphens and zero-width characters as spaces, so "Sign-in" is "sign in"."""
    return re.sub(r"\s+", " ", re.sub("[\u200b-\u200d\ufeff\u2010-\u2015\\-_]", " ", text or "")).strip()


@dataclass
class Outcome:
    ok: bool
    verified: Optional[bool]   # True seen, None could not tell, False not done
    text: str
    code: str


def clean(name: str) -> str:
    name = re.sub("[\u200b-\u200d\ufeff]", "", name or "")
    name = re.sub(r"[\u2026.&:*]+", "", name.lower().replace("\u2019", "'"))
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
    """True also when Windows won't say: an unknown box is treated as secret."""
    try:
        return bool(el.element_info.element.CurrentIsPassword)
    except Exception:
        return True


#: "<tab>F5", "<tab>Ctrl+Shift+P". Nothing that could be a side or an amount ("<tab>Left", "<tab>5").
_SHORTCUT = re.compile(r"\t\s*(?:f\d{1,2}|del(?:ete)?|ins(?:ert)?|enter|esc(?:ape)?|backspace|"
                       r"(?:(?:ctrl|control|alt|shift|win)\s*\+\s*)+(?:f\d{1,2}|[a-z]+(?: (?:up|down))?|\S))\s*$", re.I)


def label(el) -> str:
    """What the control is called. Windows calls a menu item "Refresh<tab>F5"; the shortcut
    isn't its name. Everywhere else a tab can stand before a dose or an age, and stays."""
    return _SHORTCUT.sub("", _name(el)) if _type(el) == "MenuItem" else _name(el)


def _handle(w):
    try:
        return w.element_info.handle or w.handle
    except Exception:
        return None


def process_name(w) -> str:
    """"winword" for Word, "" if unknown."""
    try:
        import psutil
        return re.sub(r"\.exe$", "", psutil.Process(w.element_info.process_id).name().lower())
    except Exception:
        return ""


def _is_app(w, want: str) -> bool:
    """Is this window that app? By its program name, or by the app name that
    Windows apps put LAST in the title ("Letter - Notepad"). A web page called
    "Notepad tips - Google Chrome" is Chrome, not Notepad (review A2)."""
    proc = process_name(w)
    title = re.sub("[\u200b-\u200d\ufeff]", "", _name(w))
    last = clean(re.split(r"\s+[-\u2013\u2014]\s+", title)[-1])
    names = {last, re.sub(r"^(microsoft|google) ", "", last)}
    if proc in _BROWSERS and names.isdisjoint(_BROWSER_NAMES):
        return want == proc  # a bare page title, whatever it says
    want = re.sub(r"^(microsoft|google) ", "", want)
    return want in names or want == proc


#: Parts of an ordinary Windows 10/11 app window (Calculator, Settings), not
#: dialogs, though Windows calls them "Window" too (review B1).
#: All but the last seen in live run 51084607226 with no dialog open.
_FRAME_PARTS = {"Windows.UI.Core.CoreWindow", "ApplicationFrameTitleBarWindow", "SplitViewPane", "MMCChildFrm",
                "ApplicationFrameInputSinkWindow",
                # The "what's new" bubble of Windows 11's Notepad (run 51094346909).
                # It asks nothing; the cursor check still has to pass before typing.
                "Microsoft.UI.Xaml.Controls.TeachingTip"}


def _class(el) -> str:
    try:
        return el.element_info.class_name or ""
    except Exception:
        return ""


def dialog_open(app: str, desktop=None) -> Optional[bool]:
    """Does ANY window of the app have a dialog up (save prompt, Save As...),
    whatever its buttons say or in what language? None: can't tell."""
    found = dialog_found(app, desktop)
    return None if found is None else bool(found)


def dialog_found(app: str, desktop=None) -> Optional[str]:
    """What dialog_open saw, as "type class", for the live check. Never its
    text, which can hold a file or patient name. "" if none, None: can't tell."""
    desktop = _desktop(desktop)
    if desktop is None:
        return None
    try:
        mine = [w for w in desktop.windows() if _is_app(w, clean(app))]
        for w in mine:
            for e in w.descendants():
                if (_type(e) == "Window" and _class(e) not in _FRAME_PARTS) or (_type(e) == "Button" and clean(_name(e)) in ("don't save", "dont save")):
                    return f"{_type(e)} {_class(e) or '(no class)'}"
        return ""
    except Exception:
        return None


def typing_in_text(program: str) -> bool:
    """Is the keyboard in a text area of THIS program right now? False if
    Windows won't say. Without the program, a click into a WhatsApp chat at the
    wrong moment got the note, and Enter (review N1)."""
    from platform_adapters import verify
    if verify.front_process() != program:
        return False
    try:
        from pywinauto.uia_defines import IUIA
        return IUIA().iuia.GetFocusedElement().CurrentControlType in (50004, 50030)  # Edit, Document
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
    try:
        hits = [w for w in desktop.windows() if _is_app(w, want)]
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
    types = tuple(t for t in SPEAKABLE if t != "TabItem" or process_name(window) not in _BROWSERS)
    for el in controls(window, types):
        n, c = label(el).strip(), clean(label(el))
        if c and c not in seen and c not in _WINDOW_BUTTONS and len(n) <= 40 and _visible(el):
            seen.add(c)
            out.append(n)
        if len(out) >= limit:
            break
    return out


def _for_a_person(label: str) -> bool:
    label = _plain(label)
    return bool(_HUMAN_ONLY.search(label) or _MONEY.search(label))


def find_control(window, name: str, types):
    """(control, problem). Exact match only."""
    want = clean(name)
    if _for_a_person(name) or _HUMAN_WINDOW.search(_plain(_name(window))):
        return None, _REFUSED
    boxes = controls(window, ("Edit",))
    if any(_is_password(e) and _visible(e) for e in boxes if types is not TYPEABLE or clean(_name(e)) == want):
        return None, _REFUSED
    hits = [e for e in controls(window, types) if clean(label(e)) == want and _visible(e)]
    if not hits:
        return None, f"I can't find '{name}' there."
    if len(hits) > 1:
        return None, f"There are {len(hits)} called '{name}', so I can't tell which one."
    # What the button really says, not only how it was spoken: "Bid" is an
    # auction, "BID" is twice a day.
    real = _DOSE_BID.sub("", _plain(_name(hits[0])))
    if _for_a_person(real) or re.search(r"\b(?:[Bb]ids?|BIDS)\b", real):
        return None, _REFUSED
    return hits[0], ""


_UNREADABLE = "I couldn't read the {} window just now, so I didn't do it. Ask me again."
_CHANGED = "The {} window changed since I asked, so I didn't do it. Ask me again."


@dataclass
class Target:
    """The exact window and control a question was about."""
    app: str
    name: str
    window: Any
    control: Any
    handle: Any
    title: str
    seen: tuple = ()   # what the window showed when the question was asked

    def problem(self, desktop) -> str:
        """"" if it is still the same window, title and control."""
        try:
            open_now = {_handle(w): _name(w) for w in desktop.windows()}
        except Exception:
            return "I can't read the screen on this PC."
        if self.handle is None or open_now.get(self.handle) != self.title:
            return _CHANGED.format(self.app)
        if clean(label(self.control)) != clean(self.name) or not _visible(self.control):
            return f"'{self.name}' changed since I asked, so I didn't do it. Ask me again."
        return ""


def _desktop(desktop=None):
    if desktop is not None:
        return desktop
    from platform_adapters.verify import _uia_desktop
    return _uia_desktop()


def aim(app: str, name: str, types, desktop=None):
    """(Target, problem). Nothing is touched."""
    window, problem = find_window(app, _desktop(desktop))
    if window is None:
        return None, problem
    el, problem = find_control(window, name, types)
    if el is None:
        return None, problem
    return Target(app, name, window, el, _handle(window), _name(window), snapshot(window)), ""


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
    """The control's own action. Never a mouse click at a position: another
    window could be lying on top of it."""
    halt.check()
    for attr, call in (("iface_invoke", "Invoke"), ("iface_toggle", "Toggle"),
                       ("iface_selection_item", "Select"), ("iface_expand_collapse", "Expand")):
        try:
            iface = getattr(el, attr)
        except Exception:
            continue
        getattr(iface, call)()
        return
    raise LookupError("no action")


def _handles(desktop) -> frozenset:
    try:
        return frozenset(h for h in (_handle(w) for w in desktop.windows() if _name(w)) if h is not None)
    except Exception:
        return frozenset()


def press(target: Target, desktop=None, wait: float = 4.0) -> Outcome:
    desktop = _desktop(desktop)
    problem = target.problem(desktop) if desktop is not None else "I can't read the screen on this PC."
    if problem:
        return Outcome(False, False, problem, "target_changed")
    app, name, window = target.app, target.name, target.window
    first = snapshot(window)
    time.sleep(1.2 if wait else 0)
    before, handles = snapshot(window), _handles(desktop)
    restless = first != before  # a clock, a graph: a later change proves nothing
    if not first or not before or not target.seen:
        return Outcome(False, False, _UNREADABLE.format(app), "unreadable")
    if not restless and before != target.seen:
        # Same title, other content: maybe another patient's record (review S1).
        # A restless screen can't be compared; see the limits above.
        return Outcome(False, False, _CHANGED.format(app), "target_changed")
    problem = target.problem(desktop)  # again: those reads take time (review M1)
    if problem:
        return Outcome(False, False, problem, "target_changed")
    try:
        _activate(target.control)
    except LookupError:
        return Outcome(False, False, f"'{name}' in {app} can't be pressed without the mouse, so I left it.", "no_action")
    except Exception as e:
        # An error doesn't prove nothing happened, so it can't say "not done".
        return Outcome(False, None, f"Windows gave an error when I pressed '{name}' in {app}, so I can't tell if it "
                                    "worked. Please look before trying again.", f"press_failed:{type(e).__name__.lower()}")
    end = time.time() + wait
    while True:
        if handles and _handles(desktop) != handles:
            return Outcome(True, True, f"I pressed '{name}' in {app}, and a window opened or closed.", "pressed")
        now = snapshot(window)
        if not restless and now and before and now != before:
            return Outcome(True, True, f"I pressed '{name}' in {app}, and the app changed.", "pressed")
        if time.time() >= end:
            why = "its screen changes by itself, so I can't tell if it worked" if restless \
                else "I couldn't see anything change"
            return Outcome(True, None, f"I pressed '{name}' in {app}, but {why}.", "restless" if restless else "no_change")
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


def type_into(target: Target, text: str, desktop=None) -> Outcome:
    """Fills an EMPTY box. A box with something in it is never overwritten."""
    desktop = _desktop(desktop)
    problem = target.problem(desktop) if desktop is not None else "I can't read the screen on this PC."
    if problem:
        return Outcome(False, False, problem, "target_changed")
    app, field, el = target.app, target.name, target.control
    now = snapshot(target.window)
    if not target.seen or not now:
        return Outcome(False, False, _UNREADABLE.format(app), "unreadable")
    if now != target.seen:
        return Outcome(False, False, _CHANGED.format(app), "target_changed")
    old = _value(el)
    if old is None:
        return Outcome(False, False, f"I can't read the '{field}' box, so I won't type into it.", "unreadable")
    problem = target.problem(desktop)
    if problem:
        return Outcome(False, False, problem, "target_changed")
    if old.strip():
        return Outcome(False, False, f"The '{field}' box already has something in it. I don't overwrite.", "not_empty")
    halt.check()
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
    want = clean(re.sub(r"^(?:microsoft|ms)\s+", "", name, flags=re.I))
    if not want:
        return None, "Which app?"
    usable = [a for a in apps if a.get("AppID") and not _NOT_AN_APP.search(a.get("Name", ""))]

    def key(a):
        return clean(re.sub(r"^microsoft\s+", "", a["Name"], flags=re.I))
    exact = [a for a in usable if key(a) == want]
    if len({a["AppID"] for a in exact}) > 1:
        return None, f"{len(exact)} apps match {name}, so I can't tell which one."
    if exact:
        return exact[0], ""
    words = want.split()
    part = [a for a in usable if all(w in re.findall(r"\w+", key(a)) for w in words)]
    if len(part) == 1:
        return part[0], ""
    if part:
        return None, f"{len(part)} apps match {name}: " + ", ".join(a["Name"] for a in part[:4]) + ". Say the full name."
    return None, f"I can't find an app called {name} in the Start menu."


def would_open(text: str, apps=None) -> tuple:
    """For a plan: (the app "open ..." would start, or ""; why not, or ""). Opens nothing."""
    m = _OPEN.match((text or "").strip())
    if not m:
        return "", ""
    from platform_adapters import start_apps
    apps = start_apps.list_start_apps() if apps is None else apps
    if not apps:
        return "", ""
    entry, problem = match_start_app(m.group("app"), apps)
    if entry is None:
        return "", problem
    return ("", f"I don't open {entry['Name']}") if _SHELLS.search(entry["Name"]) else (entry["Name"], "")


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
    if _SHELLS.search(entry["Name"]):
        return Outcome(False, False, f"I don't open {entry['Name']}: typed commands can change anything on the PC.", "shell")
    handles = _handles(desktop) if desktop is not None else frozenset()
    halt.check()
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
        if _handles(desktop) - handles:
            return Outcome(True, True, f"{entry['Name']} is open.", "opened")
        if time.time() >= end:
            break
        time.sleep(0.5)
    return Outcome(True, None, f"I started {entry['Name']}, but I didn't see a new window.", "no_new_window")
