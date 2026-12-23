# 🤖 J.A.R.V.I.S — Just A Rather Very Intelligent System

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Local First](https://img.shields.io/badge/Local--First-Privacy-green.svg)](#-why-jarvis)
[![Python 3.12](https://img.shields.io/badge/python-3.12%20(64--bit)-blue.svg)](https://www.python.org/downloads/)

**J.A.R.V.I.S** is a cutting-edge, local-first autonomous assistant designed to bring the power of an Iron Man-like AI to your desktop. Unlike cloud-dependent assistants, J.A.R.V.I.S runs entirely on your hardware, prioritizing privacy, speed, and deep system integration.

---

## 🌟 Why J.A.R.V.I.S?

Most AI assistants are just chatbots. **J.A.R.V.I.S is an operator.**

- **🔒 Privacy First:** Your data never leaves your machine. Local-first architecture ensures your interactions stay private.
- **🛠️ Level-6 Autonomous Coding:** Beyond simple code snippets. J.A.R.V.I.S can plan refactors, generate tests, run them in a sandbox, and auto-debug failures.
- **👁️ UI Vision & Automation:** J.A.R.V.I.S sees what you see. It uses OCR and accessibility trees to automate *any* application—from WhatsApp to File Explorer.
- **🎙️ Persistent Wake Service:** A low-CPU standby mode that listens for its name and engages in natural, multi-turn conversations.

---

## 🚀 Key Features

### 🧠 The Brain (AgentCore)
- **Autonomous Planning:** Complex intent routing and task decomposition.
- **Self-Reflection:** Evaluates its own actions to improve accuracy.
- **Memory Store:** Remembers context across sessions for a truly personal experience.

### 💻 Level-6 Self-Debugging Engine
The pinnacle of autonomous engineering:
1. **Plan:** Architect a solution for your request.
2. **Test:** Generate unit tests *before* writing code.
3. **Execute:** Run code in an isolated sandbox.
4. **Debug:** If tests fail, J.A.R.V.I.S analyzes the stack trace and fixes itself.

### 🖱️ UI Agent (Vision + Action)
- **Multi-Mode Execution:** Tries native API adapters first, then falls back to UI automation (PyAutoGUI/OCR) if needed.
- **Safety Gated:** Every action is checked against a strict safety policy.
- **Vision Aware:** Real-time screen capture and element detection.

---

## 🛠️ Installation & Setup

### Prerequisites
- Windows 10/11 with **64-bit Python 3.12** (the version the Level6 sandbox's package lock was built for; see `constraints.txt`). Mac/Linux support is planned, not available yet.

### Quick Start
1. **Clone and Install:**
   ```bash
   git clone https://github.com/yourusername/jarvis.git
   cd jarvis
   pip install -r requirements.txt
   pip install -e .
   ```
   The second command registers a real `jarvis` command on your PATH
   (an editable install, so it stays pointed at this checkout -- no
   separate copy is made). After this, `jarvis` works from any
   directory, any terminal, the same way `git` or `claude` do.
2. **Launch J.A.R.V.I.S:**
   - **Conversation mode (default):** `jarvis` or `jarvis --convo`. Say
     "Jarvis", then talk; it keeps listening until you say "goodbye".
   - **One command per wake word:** `jarvis --service`. Same assistant,
     back to sleep after each command.
   All modes use local speech recognition (Whisper and Vosk). Nothing you say is sent
   to a website for recognition.
   - **Re-run the first-time setup walkthrough:** `jarvis --convo --setup`

   Still callable the old way too (`python jarvis.py ...` from inside
   the project directory) if you'd rather not install the PATH command.

### Configuration
- **Wake Word:** Default is `JARVIS`. Configure via `JARVIS_WAKE_WORD` environment variable.
- **Safety:** Set `ALLOW_DESTRUCTIVE=true` to enable high-risk commands (Default: `false`).

---

## 🏗️ Architecture

```mermaid
graph TD
    User((User)) -->|Voice/Text| Wake[Wake Service]
    Wake -->|Intent| Router[Intent Router]
    Router -->|Code Task| L6[Level-6 Engine]
    Router -->|System Task| UI[UI Agent]
    Router -->|Question| LLM[Local LLM]
    L6 -->|Sandbox| Files[(Filesystem)]
    UI -->|Vision/Click| OS[Operating System]
```

---

## 🔐 What JARVIS may do by itself

You choose by voice. JARVIS keeps the choice on your PC.

| Say | What happens with a job of several steps |
|---|---|
| "ask me every time" (the default) | JARVIS says the plan, starts after your yes, and asks before every step that changes something |
| "switch to auto mode" | JARVIS says the plan and starts. A search goes to its website at once too, so don't put a patient's name in one. It still asks before messages to people, closing, saving, adding to a note that already has text, pressing in other apps and patient lists |
| "switch to plan only" | JARVIS only says the plan |
| "what are your permissions" | JARVIS tells you what is chosen |

Two notes in one job: JARVIS asks before the second, because the first is already there. A single order like "type ... in Notepad" is done at once, and JARVIS tells you if the note already had text. Hold the Escape key to stop a running job. The list of medicine names is kept on GitHub; JARVIS asks before it connects to get a newer one ("update your word list" does it at once).

## 🛡️ Safety & Auditing

- **Dry-Run Mode:** Actions are logged but not executed. Enable via CLI or environment.
- **Structured Logs:** Action history is written to `logs/jarvis_actions.log` (JSONL).
- **Automation Verifier:**
  ```bash
  python tools/automation_verifier.py --output logs/audit.json
  ```

---

## 🚀 Deployment & Maintenance

### Start with Windows
- `python WakeService/service_installer.py install` starts `jarvis.py --service` at login; `uninstall` removes it.
- If you ever ran the old `tools/installer.ps1`, remove its task once, in PowerShell:
  `Unregister-ScheduledTask -TaskName JarvisAutomationDaemon -Confirm:$false`

---

## 🧪 Testing
- **Baseline:** `PYTHONPATH=. pytest -q tests`
- **Automation Upgrade:** `PYTHONPATH=. pytest -q tests/automation_upgrade`

---

## 📄 License
Distributed under the GNU General Public License v3. See `LICENSE` for more information.

---
*Built with ❤️ for the open-source community.*
