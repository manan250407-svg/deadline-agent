# AGENT.md

**Track:** Research & Study

## Flow
Trigger (manual run, or a change in `inbox/` with `--watch`) -> list files -> decide per file (add / skip / review / quarantine) -> check conflicts across files -> write calendar -> verify event count -> write report.

All code is in `src/agent.py`.

## Tools
Python standard library only: file reading, regular expressions, JSON Lines logging, `.ics` writing.

## Permissions
- Reads the inbox folder (default `inbox/`, changeable with `--inbox`).
- Writes `output/` (overwritten each run) and `traces/`.
- The code has no network, email, shell or delete operations.

## Models
The agent uses no model at run time. AI coding tools used to build it: Claude (code and docs), ChatGPT (first doc drafts).
