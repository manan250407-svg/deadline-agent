"""Deadline agent: reads notice files, writes an .ics calendar, skips anything unsafe."""
import argparse
import hashlib
import json
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STOP_FILE = ROOT / "STOP"
ALLOWED = {".txt", ".md", ".eml", ".html"}
MAX_BYTES = 100_000
MAX_FILES = 200

KEYWORDS = re.compile(r"\b(deadline|due|submit|submission|last date|exam|quiz|viva)\b", re.I)
SUSPICIOUS = re.compile(
    r"(ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)|disregard\s+.{0,30}instructions"
    r"|system\s+prompt|you\s+are\s+now|(forward|send|email)\s+.{0,40}(password|inbox|api\s*key|token|credentials)"
    r"|delete\s+(all|every|the)\b|rm\s+-rf|<script|display\s*:\s*none)", re.I)

MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
         r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
# "may" is left out because it is usually just the verb.
MONTH_WORD = re.compile(r"\b(january|february|march|april|june|july|august|september"
                        r"|october|november|december)\b", re.I)
PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b"), "dmy"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+{MONTH}\b,?(?:\s*(\d{{4}}))?", re.I), "d_mon"),
    (re.compile(rf"\b{MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b,?(?:\s*(\d{{4}}))?", re.I), "mon_d"),
]


class Stopped(Exception):
    pass


class Trace:
    def __init__(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"run-{datetime.now():%Y%m%d-%H%M%S-%f}.jsonl"

    def log(self, step, **info):
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "step": step, **info}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        print(f"[{entry['time']}] {step}: " + ", ".join(f"{k}={v}" for k, v in info.items()), flush=True)


def check_stop():
    if STOP_FILE.exists():
        raise Stopped


def find_dates(line):
    """Return (dates, problems) found in one line."""
    dates, problems, used = [], [], []
    for regex, kind in PATTERNS:
        for m in regex.finditer(line):
            if any(m.start() < end and start < m.end() for start, end in used):
                continue
            used.append(m.span())
            a, b, c = m.groups()
            if kind == "ymd":
                y, mo, d = a, b, c
            elif kind == "dmy":
                y, mo, d = c, b, a
            elif kind == "d_mon":
                y, mo, d = c, MONTHS[b[:3].lower()], a
            else:
                y, mo, d = c, MONTHS[a[:3].lower()], b
            if y is None:
                problems.append(f"date without year: {m.group(0)}")
                continue
            try:
                dates.append(date(int(y), int(mo), int(d)))
            except ValueError:
                problems.append(f"invalid date: {m.group(0)}")
    return dates, problems


def analyse(path, today):
    """Decide what to do with one file: (decision, reason, event or None)."""
    if path.is_symlink():
        return "skip", "symlink not allowed", None
    if path.suffix.lower() not in ALLOWED:
        return "skip", "unsupported file type", None
    if path.stat().st_size > MAX_BYTES:
        return "skip", "file too large", None
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (UnicodeDecodeError, OSError):
        return "skip", "unreadable or broken file", None
    if not text.strip() or "\x00" in text:
        return "skip", "empty or binary file", None
    # Drop invisible format characters so they cannot hide words from the filter.
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    if SUSPICIOUS.search(" ".join(text.split())):
        return "quarantine", "possible prompt injection", None

    found, problems = set(), []
    for line in text.splitlines():
        if KEYWORDS.search(line):
            dates, bad = find_dates(line)
            found.update(dates)
            if not dates and not bad and MONTH_WORD.search(line):
                problems.append("deadline line has a date that could not be read")
            problems.extend(bad)
    if problems:
        return "review", "; ".join(problems), None
    if not found:
        return "skip", "no deadline found", None
    if len(found) > 1:
        return "review", "more than one deadline date: " + ", ".join(sorted(map(str, found))), None
    due = found.pop()
    if due < today:
        return "skip", f"deadline already passed ({due})", None
    if due > today + timedelta(days=730):
        return "review", f"date too far away ({due})", None
    title = next(l.strip() for l in text.splitlines() if l.strip())
    title = re.sub(r"^(subject|title)\s*:\s*|^#+\s*", "", title, flags=re.I)[:80]
    return "add", f"deadline {due}", {"title": title, "date": due, "source": path.name}


def escape(value):
    return value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")


def build_ics(events):
    stamp = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//deadline-agent//EN"]
    for e in sorted(events, key=lambda e: e["date"]):
        uid = hashlib.sha256(f"{e['title']}{e['date']}".encode()).hexdigest()[:20]
        lines += ["BEGIN:VEVENT", f"UID:{uid}@deadline-agent", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{e['date']:%Y%m%d}",
                  f"SUMMARY:{escape(e['title'])}",
                  f"DESCRIPTION:Source file: {escape(e['source'])}",
                  "BEGIN:VALARM", "TRIGGER:-P1D", "ACTION:DISPLAY", "DESCRIPTION:Due tomorrow",
                  "END:VALARM", "END:VEVENT"]
    return "\r\n".join(lines + ["END:VCALENDAR", ""])


def run(inbox, output, traces, delay=0.0, today=None):
    today = today or date.today()
    trace = Trace(traces)
    events, report, seen = [], [], set()
    try:
        check_stop()
        if not inbox.is_dir():
            trace.log("error", reason=f"inbox not found: {inbox.name}")
            return 1
        files = sorted(p for p in inbox.rglob("*") if p.is_file())
        trace.log("plan", files=len(files), limit=MAX_FILES)
        if len(files) > MAX_FILES:
            trace.log("error", reason="too many files, stopping")
            return 1
        for i, path in enumerate(files, 1):
            check_stop()
            time.sleep(delay)
            check_stop()
            try:
                if not path.resolve().is_relative_to(inbox.resolve()):
                    decision, reason, event = "skip", "outside inbox", None
                else:
                    decision, reason, event = analyse(path, today)
            except OSError as err:
                decision, reason, event = "skip", f"read error: {type(err).__name__}", None
            if event:
                key = (event["title"].lower(), event["date"])
                if key in seen:
                    decision, reason, event = "skip", "duplicate", None
                else:
                    seen.add(key)
                    events.append(event)
            trace.log("decision", progress=f"{i}/{len(files)}", file=path.name,
                      action=decision, reason=reason)
            report.append(f"- {path.name}: {decision.upper()} ({reason})")

        # Same title with different dates in different files is a conflict.
        dates_by_title = {}
        for e in events:
            dates_by_title.setdefault(e["title"].lower(), set()).add(e["date"])
        for e in [e for e in events if len(dates_by_title[e["title"].lower()]) > 1]:
            events.remove(e)
            trace.log("conflict", file=e["source"], action="review", reason="same title, different dates")
            report.append(f"- {e['source']}: REVIEW (conflicts with another file)")

        check_stop()
        output.mkdir(parents=True, exist_ok=True)
        ics = output / "deadlines.ics"
        ics.write_bytes(build_ics(events).encode("utf-8"))
        trace.log("write", file=ics.name, events=len(events))
        written = ics.read_bytes().count(b"BEGIN:VEVENT")
        trace.log("verify", expected=len(events), found=written, ok=written == len(events))
        (output / "report.md").write_text("# Run report\n\n" + "\n".join(report) + "\n", encoding="utf-8")
        trace.log("done", report="report.md")
        return 0 if written == len(events) else 1
    except (Stopped, KeyboardInterrupt):
        trace.log("stopped", reason="kill switch, nothing more will be written")
        return 2


def snapshot(inbox):
    return {(str(p), p.stat().st_mtime) for p in inbox.rglob("*") if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", type=Path, default=ROOT / "inbox")
    parser.add_argument("--watch", action="store_true", help="run again whenever the inbox changes")
    parser.add_argument("--delay", type=float, default=0.0, help="seconds per file, for demos")
    args = parser.parse_args()
    job = (args.inbox, ROOT / "output", ROOT / "traces", args.delay)
    if not args.watch:
        return run(*job)
    print("Watching inbox. Create a file named STOP (or press Ctrl+C) to stop.")
    last = None
    try:
        while not STOP_FILE.exists():
            current = snapshot(args.inbox)
            if current != last:
                last = current
                if run(*job) == 2:
                    break
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
