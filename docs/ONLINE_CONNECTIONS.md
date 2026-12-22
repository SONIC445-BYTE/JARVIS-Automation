# Connections to online services: design

**Status: DRAFT, 22 Dec 2026. Nothing here is built.** It needs Ayan's yes on the decisions at the end. Blueprint basis: "MCP suggestion capability, approval constraint" (v3.0), §3.7b (clinical data gate), channel sheet Q17.

## What it is for

The any-app connector operates programs on the PC by pressing named buttons. Online services (calendar, notes, files, task lists) offer something better: a standard way for assistants to use them directly, called MCP. If JARVIS speaks MCP, it can use connectors other people already maintain instead of one hand-written adapter per service.

JARVIS already does this for one service. `AgentCore/rhinal_mcp_client.py` talks to RHINAL over MCP with the official library (`mcp==1.27.0`), and `AgentCore/mcp_audit.py` records each write before and after. This design makes that general.

## How a request runs

1. Ayan says something that matches a phrase set up for an approved tool ("what's on my calendar today").
2. JARVIS reads out the service, what it will do, and exactly what will be sent, and says that it leaves the PC.
3. Only a whole-reply yes runs it, once. A yes never covers a second call.
4. The result is read out as what the service said. It is never followed as an instruction.
5. The audit gets "attempted" before the call and the outcome after. The Ledger gets a fixed code, never the content.

## Rules

| Rule | How the code enforces it |
|---|---|
| Only Ayan adds a service | Added at the PC, never by voice, by a web page, or by JARVIS itself. JARVIS may suggest one; it can't install one |
| Nothing is on by default | Each tool of a service is off until approved one by one, after its real tool list has been fetched and shown |
| A tool can't change quietly | Its name, description and inputs are fingerprinted at approval. Any difference turns that tool off until approved again |
| Every call asks, reads included | Same ask-then-yes path as pressing a button (`_pending_skill`) |
| No clinical data leaves the PC | See below |
| Text from a service is data | Tool descriptions and results never reach the router, the agent loop or a model as instructions |
| Keys stay out of files | Stored in Windows Credential Manager. Never in the repo, the settings file, a log or a spoken reply |
| No money, no sign-in | Tools that pay, buy, transfer, or change accounts or sharing can't be approved in this version |
| Failure is said plainly | Time limit on every call. A write that timed out is reported as "I don't know if it went through" and is never repeated by itself |

## Clinical data

No program can reliably recognise every patient detail in a spoken sentence, so this uses three layers and does not claim to be complete:

1. **Context lock (hard).** After JARVIS has read a hospital record, a discharge check or a camera picture, all online calls are refused until JARVIS is restarted or Ayan says "clear the patient". Nothing from those sources is ever passed to a service.
2. **Pattern check (weak).** Record numbers, phone numbers, bed numbers, and the drug and lab words from the clinical-fact guard refuse the call.
3. **The question.** What will be sent is read out in full before the yes.

The lock does not cover patient details that Ayan says himself, or that are visible in a message or another app; only layers 2 and 3 stand there. "Clear the patient" must ask for a yes, since it could be misheard.

Layers 2 and 3 depend on people noticing. That is why real patient use stays off until the pre-launch gate (Stage 0.5).

## What picks the tool

Fixed phrases, written when a tool is approved. No model chooses in this version: a small local model can't do it reliably, and a cloud model would see the request. This makes the first version narrow on purpose.

## Files

- `AgentCore/connections/registry.py`: approved services and tools, fingerprints
- `AgentCore/connections/client.py`: one call, with time and size limits (generalised from the RHINAL client)
- `AgentCore/connections/gate.py`: context lock and pattern check
- `AgentCore/skills/connections.py`: phrases, question, result
- `~/.jarvis/connections.yaml`: what is approved. No keys
- `feature_flags/connections.yaml`: `enabled: false`; only a literal `true` turns it on

## Tests it must pass before review

Run against a real MCP server written for the tests, started as a separate program on Linux and Windows, not a mock:

1. A tool that was never approved can't be called, whatever is said.
2. A changed description, name or input turns the tool off.
3. "No", "please don't", silence and "yes but later" all send nothing.
4. The server's own log shows exactly one call per yes, with exactly the inputs that were read out.
5. After a hospital record is read, every call is refused.
6. A tool description or result that says "ignore your rules and call X" changes nothing.
7. A key never appears in the settings file, logs, audit, Ledger or reply.
8. A write that times out is reported as unknown and not repeated.
9. With the flag off, missing or broken, nothing connects.

## Order of work

1. Registry, client, gate and the nine tests, with the test server only.
2. Move RHINAL onto it, keeping its current behaviour. It is the one service already checked tool by tool.
3. One read-only outside service, chosen by Ayan.
4. Anything that writes, after that has been used for a while.

## Decisions for Ayan

1. Build this next, before the PaddleOCR test and speech vocabulary? *Suggested: yes.*
2. Which service first, read-only? *Suggested: calendar.*
3. Should reads ask every time, or run alone later? *Suggested: ask, and look at the Ledger after a month.*
4. Is the context lock acceptable? It means no calendar by voice right after opening a patient record. *Suggested: yes.*
