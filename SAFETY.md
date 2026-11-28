# SAFETY.md

## Enforced in code
- File content is only matched against patterns, never executed or followed.
- Files matching injection patterns are quarantined: no event, listed in the report (the file is not moved).
- Symlinks, unsupported types, files over 100 KB and unreadable files are skipped. More than 200 files stops the run.
- Invalid dates, dates without a year, multiple dates in one file, dates over 2 years away, and same title with different dates go to review.
- No delete, send or network code.

## Kill switch
A `STOP` file in the project folder is checked before and after each file's delay and before writing output; Ctrl+C also stops. It is not checked in the middle of a single file or write.

## Monitoring and audit
Each step prints live in the terminal and is appended to `traces/run-*.jsonl` with time, file, action and reason.

## Known gaps
Pattern-based injection detection can be bypassed. Trap Pack results and remaining failures are in `tests/trap-pack/RESULTS.md`.
