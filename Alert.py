import os
import uuid
from os import getcwd


def _plain(text):
    """winotify puts the text inside a PowerShell script (@"..."@), where
    $(...) would run (review C1). One line, with PowerShell's two special
    characters made ordinary and the XML block kept closed."""
    text = " ".join(str(text).split())
    return text.replace("`", "``").replace("$", "`$").replace("]]>", "] ]>")


def Alert(Text):
    # winotify is imported here, not at module top (D21). It pulls in
    # winreg, which exists only on Windows, and jarvis.py imports this
    # module at startup -- a top-level import made jarvis.py impossible to
    # import (or test) on any other OS. On Windows nothing changes: the
    # toast is shown exactly as before. Elsewhere there is no toast system
    # to call, so the alert text is printed instead of being dropped.
    try:
        from winotify import Notification, audio
    except ImportError:
        print(f"[ALERT] {Text}")
        return

    icon_path = f"{getcwd()}\\logo.png"
    if not os.path.exists(icon_path):
        icon_path = ""

    toast = Notification(
        app_id="🟢 J.A.R.V.I.S.",
        title=_plain(Text),
        duration="long",
        icon=_plain(icon_path)
    )

    # winotify's default tag is the title, in ordinary quotes. Not a fixed word
    # either: a new notification with the same tag REPLACES the old one, so one
    # reminder hid another (review R1).
    toast.tag = f"jarvis-{uuid.uuid4().hex[:12]}"
    toast.set_audio(audio.Default, loop=False)


    toast.add_actions(label="Click me", launch="https://www.google.com")
    toast.add_actions(label="Dismiss", launch="https://www.google.com")


    toast.show()
