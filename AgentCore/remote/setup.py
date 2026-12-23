"""Run at the PC, by its owner:  python -m AgentCore.remote.setup

Everything secret is typed or shown here, on this screen, and nowhere else."""
from __future__ import annotations

import getpass
import sys
import time


def main() -> None:
    from . import telegram
    from .gate import Gate
    from .login import Login
    login = Login()
    if "forget" in sys.argv[1:]:
        login.forget()
        print("No phone is paired now.")
        return
    print("JARVIS from your phone. Close JARVIS first if it is running.\nA phone that was set up before will stop working.\n")
    print("1. In Telegram, open @BotFather, send /newbot and follow it. It gives you a token.")
    key = getpass.getpass("   Paste the token here (it isn't shown), or press Enter to keep the one you have: ").strip()
    if key:
        telegram.keep_token(key)
    key = key or telegram.token()
    try:
        name = telegram._http("getMe", {}, key, 20)["username"]
    except Exception as e:
        print(f"   Telegram didn't accept it ({type(e).__name__}). Nothing else was changed.")
        return
    login.forget()  # a new key each time: an old phone's authenticator must not work
    print(f"\n2. In an authenticator app (Google Authenticator, Aegis...), choose 'enter a setup key'.\n   Name: JARVIS   Type: time based   Key: {login.setup_key()}")
    input("   Press Enter when it shows a six-digit code. ")
    print(f"\n3. In Telegram, open @{name} and send this within five minutes:\n\n   pair {login.start_pairing()}\n")
    post = telegram.Telegram(Gate(login, None, None, None), key)
    end = time.time() + 300
    while time.time() < end:
        try:
            post.once(10)
        except Exception as e:
            print(f"   (Telegram: {type(e).__name__})")
            time.sleep(3)
        if login._load().get("person"):
            print("Your phone is paired. To switch it on, set enabled: true in feature_flags/remote_access.yaml and start JARVIS again.\n"
                  "To undo it at any time: python -m AgentCore.remote.setup forget")
            return
    print("No phone was paired in time. Run this again.")


if __name__ == "__main__":
    main()
