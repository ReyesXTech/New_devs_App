# Audit Pack — Property Revenue Dashboard Debugging Exercise

Purpose: keep every claim in this exercise **traceable and reproducible**. Nothing here is
"trust me": each finding points to a file:line, a command, and a raw output log.

## Index

| File | What it is |
|---|---|
| `00-CHECKLIST.md` | Requirements extracted from `ASSIGNMENT.md` + acceptance criteria derived from the 3 reported symptoms. |
| `01-ENVIRONMENT.md` | How the stack was started, ports, credentials, versions, and how to reproduce each scenario manually. |
| `02-VERIFICATION-LOG.md` | Chronological log: timestamp, command, raw output file. Append-only. |
| `03-FINDINGS.md` | Findings register (BUG-xx) with status, root cause, file:line, evidence, fix, retest. |
| `04-SCOPE.md` | Why only a handful of files matter, and what was explicitly ruled out. |
| `05-DEMO.md` | Verified live before/after recipe and the UI numbers for the video. |
| `06-LOOM-SCRIPT.md` | Timed script, recording setup, Loom limits, and a one-page cheat sheet. |
| `CHANGELOG.md` | Every modification, why, whether it was pre-approved, and revert options. |
| `scripts/verify_revenue.py` | Executable acceptance suite (8 checks) run inside the backend container. |
| `evidence/` | Raw, unedited command output (logs, HTTP responses, SQL, Redis keys). |

## Rules followed

1. **Reproduce before fixing.** Every bug has a "before" artifact.
2. **One claim = one pointer.** File:line + command + output file.
3. **Minimal diff.** No refactors, no rebuilds (assignment constraint).
4. **"Before" evidence is never overwritten** — new runs get new files.
5. Evidence files are raw logs; analysis lives in the Markdown files.

## Environment snapshot

- Repo commit: `d1835ec` (`Initial commit`)
- Docker: 29.10.1, Compose: v5.8.1
- Host date at start: `2026-12-07T13:16Z`
- Backend: `http://localhost:8000` (FastAPI, `--reload`, source volume-mounted)
- Frontend: `http://localhost:3000` (nginx, static build from source)
- Postgres: `localhost:5433`, Redis: `localhost:6380`
