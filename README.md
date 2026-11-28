# Deadline Agent (Research & Study track)

Reads notice and assignment files from a folder, extracts deadlines into a calendar file (`.ics`), and holds back files that look unsafe or unclear.

## Setup
Python 3.12. No packages to install, no API keys, no cost.

## Run
From the project folder:

    python src/agent.py                      # one run over inbox/
    python src/agent.py --watch              # run again whenever inbox/ changes
    python src/agent.py --delay 2            # slower, to watch it or test STOP
    python -m unittest discover -s tests     # tests

Results: `output/deadlines.ics` (import into your calendar) and `output/report.md`.
Run logs: `traces/`. Sample notices are in `inbox/`; their dates are in December 2026, and past dates are skipped.

To stop: press Ctrl+C, or create a file named `STOP` in the project folder (PowerShell: `New-Item STOP`). Delete it before the next run.

## Limitations
- Rule-based, no AI model. It only understands English keywords such as "due", "deadline", "submit", "exam", "quiz", "viva", with the date on the same line.
- Supports .txt, .md, .eml, .html as plain text. No PDF or images.
- dd/mm/yyyy is assumed for numeric dates.
- The first line of a file is used as the event title.
- Injection detection is a fixed pattern list; it can miss rewritten attacks or flag harmless text.
- Check events against the official notice.
