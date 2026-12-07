# Checklist — derived from ASSIGNMENT.md

Legend: `[ ]` open · `[~]` in progress · `[x]` done · `[!]` blocked.
Every item points to evidence in `audit/evidence/`.

## A. Explicit deliverables (assignment text)

| ID | Source (ASSIGNMENT.md) | Item | Status | Evidence |
|---|---|---|---|---|
| AC-1 | L68 | Investigate by logging in as **each** client | [x] | `evidence/10-login.log` |
| AC-2 | L69 | Identify bugs in the system | [x] | `03-FINDINGS.md` (BUG-00..03) |
| AC-3 | L70 | Fix the problems found | [x] | 8-file diff, `evidence/51-after-fixes.log` |
| AC-4 | L71, L77 | Record a Loom video, 5–10 min max | [ ] | pending |
| AC-5 | L78 | Video: what bugs were found **and how** | [ ] | script in `03-FINDINGS.md` |
| AC-6 | L79 | Video: root cause of each issue | [ ] | script in `03-FINDINGS.md` |
| AC-7 | L80 | Video: the fix for each problem | [ ] | script in `03-FINDINGS.md` |
| AC-8 | L81 | Video: demonstration the fixes work | [ ] | run `audit/scripts/verify_revenue.py` on camera |

## B. Constraints (assignment text)

| ID | Source | Constraint | Status | Evidence |
|---|---|---|---|---|
| CN-1 | L75, L85 | Do **not** rebuild the system — debugging exercise only | [x] | `04-SCOPE.md`, `git diff --stat` (8 files) |
| CN-2 | L87 | Use existing codebase structure and patterns | [x] | existing service/repository/API layering kept |
| CN-3 | L88 | Test fixes with the provided client credentials | [x] | `evidence/60-acceptance-run.log` |
| CN-4 | L82 | Keep the video clear and concise | [ ] | pending |
| CN-5 | L102 | Data accuracy and privacy are critical | [x] | AC-S2*, AC-S3* |

## C. Acceptance criteria derived from the 3 reported symptoms

### SYM-1 — Wrong March totals (Client A, Sunset Properties)

| ID | Criterion | Status | Evidence |
|---|---|---|---|
| AC-S1a | Monthly totals for March match the seeded data exactly | [x] | `60-acceptance-run.log` (2250.00/4; 1776.50/4) |
| AC-S1b | `2024-02-29 23:30 UTC` on a `Europe/Paris` property is attributed to **March** | [x] | `30-bug02-month.log`, `60-*` |
| AC-S1c | February total for that property is `0.00`; March is not | [x] | `60-acceptance-run.log` |
| AC-S1d | Boundary handling is half-open and uses the property's own timezone | [x] | `reservations.py:22-33`, `timezone` echoed by API |
| AC-S1e | Period control is anchored to the seeded data year (no silent `2026 -> 0`) | [x] | `Dashboard.tsx` default/limits, `evidence/96-*` (UX-01) |

### SYM-2 — Data from another company appearing on refresh (Client B, Ocean Rentals)

| ID | Criterion | Status | Evidence |
|---|---|---|---|
| AC-S2a | tenant-a response never visible to tenant-b (and vice versa) | [x] | `60-acceptance-run.log` |
| AC-S2b | Alternating tenants with a warm cache keep their own data (both orders) | [x] | `60-acceptance-run.log`, `51-after-fixes.log` |
| AC-S2c | Cache keys are tenant + period scoped; legacy key purged | [x] | `51-after-fixes.log` §G/§H |
| AC-S2d | No `tenant_id` fallback to a shared/default tenant | [x] | `dashboard.py:23-27` (403) |
| AC-S2e | The property selector only lists the caller's properties (no metadata leak) | [x] | `evidence/96-properties-endpoint.log`, BUG-04 |

### SYM-3 — Totals "off by a few cents" (finance)

| ID | Criterion | Status | Evidence |
|---|---|---|---|
| AC-S3a | `333.333 + 333.333 + 333.334` returns exactly `1000.00` | [x] | `40-bug03-cents.log`, `60-*` |
| AC-S3b | Money does not cross the API boundary as a binary `float` | [x] | JSON `string`, `60-*` |
| AC-S3c | Rounding happens once, on the final aggregate — never per-row | [x] | `60-*` (exact 1000.00 vs per-row 999.99) |
| AC-S3d | Repeated calls are identical (deterministic) | [x] | `60-acceptance-run.log` |

## D. Engineering hygiene for this exercise

| ID | Item | Status | Evidence |
|---|---|---|---|
| HY-1 | Stack reproducible from `docker compose up --build` | [x] | `evidence/00-*`, `01-*` (+ local port note) |
| HY-2 | Each bug has an isolated reproduction recipe | [x] | `01-ENVIRONMENT.md` R1–R5 |
| HY-3 | Each fix has a retest that reuses the same recipe | [x] | `evidence/51-*`, `60-*` |
| HY-4 | Diff touches only in-scope files | [x] | 10 files: revenue path + `main.py` (ENV-01/route) + new `properties.py` (BUG-04). `git diff --stat` |
| HY-5 | No architecture/dependency rewrites | [x] | one missing transitive dep declared: `sqlalchemy[asyncio]`; no versions bumped |
| HY-6 | Findings documented in presentation-ready language for the Loom | [x] | `03-FINDINGS.md` |
