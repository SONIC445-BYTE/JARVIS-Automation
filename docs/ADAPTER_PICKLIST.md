# Which apps should JARVIS learn next? (Ayan picks)

**Nothing on this list is built until Ayan ticks it** (Planner rows 9, 24, 32). JARVIS can already *open* any app in the Windows Start menu. This list is about going further: working *inside* an app.

This is the builder's shortlist, not a survey of what hospitals use. Nobody has checked which software is on the PCs at JGMCH; that would be the best input.

## Already has a connector (14)

Browser, Notepad, Calculator, File Explorer, Google, YouTube, Amazon, Spotify, Twitter/X, WhatsApp (app and web), Telegram (app and web), Gmail.

Checked on a recorded real Windows PC: Notepad typing, Calculator, Google search, and opening a YouTube video. The messaging, Gmail, Amazon, Spotify and Twitter connectors have **not** been proven live, because they need a signed-in account.

## Candidates

"Asks first" follows the 22 Dec decision: only opening, navigating and reading may ever run alone.

| Pick | App | What JARVIS would do | Data it touches | Asks first? | Effort |
|---|---|---|---|---|---|
| ☐ | **Microsoft Word** | Open a document, dictate into it, save | May hold patient details: stays on the PC | Typing and saving ask | Medium |
| ☐ | **Microsoft Excel** | Open a sheet, read a cell, add a row | May hold patient details: stays on the PC | Changes ask | Medium |
| ☐ | **PDF reader** | Open a PDF, go to a page, find a word | May hold patient details: stays on the PC | No (reading only) | Small |
| ☐ | **Printing** | Print the open document | May hold patient details | Always | Small |
| ☐ | **Your hospital's own software** | Read a screen, find a patient | Patient records: stays on the PC | Read only; no writing until the liability question is settled | Large; needs the software's name |
| ☐ | **Google Calendar** | Say today's duties, add an event | Your schedule, on Google | Adding asks | Medium; needs sign-in |
| ☐ | **PowerPoint** | Open slides, next and previous slide | Usually none | No | Small |
| ☐ | **Zoom / Google Meet** | Join a class, mute and unmute | Meeting audio | Joining asks | Medium |
| ☐ | **Outlook** | Say unread subjects, draft a mail | People's messages: treated as patient data | Always | Medium; needs sign-in |
| ☐ | **VLC / media player** | Play, pause, next | None | No | Small |

Effort is the builder's estimate, not a measurement.

**Builder's suggestion:** PDF reader and Word first. Both work without a sign-in, so they can be proven on the recorded Windows PC.

## Old library

The 160 old app folders were audited in July: 3 worked, 8 were half-built, 149 did nothing real (`docs/adapter_audit.md`). They have been removed and are not a shortcut to any item above.
