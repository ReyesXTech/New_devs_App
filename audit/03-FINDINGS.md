# Findings register

Status values: `HYPOTHESIS` (read-only code analysis) → `CONFIRMED` (reproduced, evidence
attached) → `FIXED` (retest passes) → `VERIFIED` (before/after pair + checklist criteria met).

> Rule: a finding is only `CONFIRMED` when `evidence/` contains raw output showing it happening.

---

## BUG-00 — Revenue queries never reach the database (tenant-blind mock fallback)

- **Status:** VERIFIED
- **Severity:** High (enabler: hides BUG-01/02/03 and fabricates numbers)
- **Location:** `backend/app/core/database_pool.py:2,18,22`; `backend/requirements.txt:21`
- **Symptom class:** accuracy + privacy (root enabler)
- **Detail:** Three stacked defects; the DB path cannot work as shipped:
  1. **Missing transitive dependency.** `requirements.txt` installs `sqlalchemy>=2.0.0`
     (resolves to 2.1.10), which no longer bundles `greenlet`. Importing
     `sqlalchemy.ext.asyncio` raises `ImportError: ... requires the Python 'greenlet' library`.
     The import sits inside `calculate_total_revenue()`'s `try`, so the failure is swallowed.
  2. **Async engine misconfigured.** Even with `greenlet`, `poolclass=QueuePool` is rejected:
     `ArgumentError: Pool class QueuePool cannot be used with asyncio engine`.
  3. **URL built from non-existent settings.** `settings.supabase_db_user/password/host/port/name`
     raise `AttributeError`; `config.py` defines `database_url` (line 12), already correct for
     Compose (`postgresql://postgres:postgres@db:5432/propertyflow`).
  Every failure is caught and replaced by the hard-coded mock in `reservations.py:93-99`:
  `prop-001 -> 1000.00 / 3 bookings` **for every tenant**.
- **Impact:** The app never reads the seeded data. Fake, tenant-blind numbers are returned as
  if they were financial truth; this both masks and amplifies the other bugs.
- **Evidence:** `evidence/11-bug00-mock-fallback.log` (endpoint returns 1000.0/3 for both
  tenants while the DB holds 2250.000/4 and 0/0), `evidence/12-bug00-dependency-probe.log`
- **Fix:** Declare `sqlalchemy[asyncio]`; build the URL from `settings.database_url`; drop the
  sync `QueuePool`; make the singleton pool idempotent; **remove the fabricated mock** and
  surface a 503 instead of inventing money.
- **Retest:** tenant-a/`prop-001` -> `"2250.00" / 4`; tenant-b/`prop-001` -> `"0.00" / 0`.
  See `evidence/51-after-fixes.log` §A-B and `evidence/60-acceptance-run.log` (8/8 PASS).

---

## BUG-01 — Cache key is not tenant-scoped (Client B: "numbers from another company")

- **Status:** VERIFIED
- **Severity:** Critical (privacy / data isolation)
- **Location:** `backend/app/services/cache.py:13`
- **Detail:** `cache_key = f"revenue:{property_id}"`. `property_id` is **not globally unique**:
  `database/schema.sql:18` makes `(id, tenant_id)` the primary key, and `database/seed.sql:8-9`
  seeds `prop-001` for both `tenant-a` and `tenant-b`. First tenant to request a property writes
  the payload; the second tenant reads it from Redis for up to 300 s
  (`cache.py:27`), i.e. exactly the intermittent "sometimes when we refresh" symptom.
- **Impact:** Cross-tenant disclosure of revenue and booking counts.
- **Evidence:** `evidence/21-bug01-cache-leak.log` — `KEYS 'revenue:*'` shows a single
  `revenue:prop-001`; the stored payload literally says `"tenant_id": "tenant-a"`; a tenant-b
  request for the same property returns `2250.0 / 4` (tenant-a figures).
- **Fix:** Scope the key by tenant (`revenue:{tenant_id}:{property_id}`), include the period in
  the key, refuse to serve a payload whose `tenant_id` does not match the caller, and delete the
  legacy `revenue:{property_id}` key to purge poisoned entries.
- **Retest:** `evidence/51-after-fixes.log` §B-C (A→B and B→A both isolated with a warm cache),
  §G (keys are `revenue:{tenant}:{property}:{period}`), §H (legacy key absent);
  `60-acceptance-run.log` AC-S2a/b PASS.

---

## BUG-02 — The "monthly" dashboard does not filter by month (Client A: March totals)

- **Status:** VERIFIED
- **Severity:** High (accuracy / client-facing reporting)
- **Location:** `backend/app/services/reservations.py:34` (live path),
  `backend/app/services/reservations.py:5` (dead helper)
- **Detail:** Two independent defects in the same file:
  1. **No period filter on the live path.** `calculate_total_revenue()` aggregates
     `SUM(total_amount)` for all reservations of the property, ever. `dashboard.py` exposes no
     `month`/`year`, and the UI label claims "Monthly performance insights"
     (`frontend/src/components/Dashboard.tsx:26`). A lifetime total will never match a March
     ledger.
  2. **The only month-aware function is dead and UTC-naive.**
     `calculate_monthly_revenue()` has zero call sites (`grep` in `04-SCOPE.md` §2), builds
     `datetime(year, month, 1)` with no timezone, never reads `properties.timezone`, and does not
     even accept the `tenant_id` its own SQL references as `$2`. For `res-tz-1`
     (`2024-02-29 23:30 UTC`, property `Europe/Paris`, local `2024-03-01 00:30`) UTC bucketing
     puts a March booking into February.
- **Impact:** March figures are wrong twice: wrong window (lifetime vs March) and, once filtered,
  wrong boundary attribution for non-UTC properties.
- **Evidence:** `evidence/30-bug02-month.log` — `?month=2` and `?month=3` return the identical
  response; `grep` shows the helper has zero call sites; the DB attributes `res-tz-1` to
  `2024-03` local while naive UTC code would use `2024-02`.
- **Fix (applied):** Period logic implemented once, in `calculate_total_revenue()`: it resolves
  `properties.timezone` and builds half-open `[start, end)` aware boundaries (`ZoneInfo`), with
  `tenant_id` in the filter. `calculate_monthly_revenue()` is kept as a thin wrapper only; it has
  no call sites (verified by grep), so the naive code cannot be reached by accident.
  The endpoint exposes optional `month`/`year`, leaving the default response shape intact.
- **Retest:** March/tenant-a/`prop-001` = 4 reservations and `"2250.00"` (including `res-tz-1`);
  February = `"0.00"`. See `51-after-fixes.log` §D, `60-acceptance-run.log` AC-S1a..c PASS.

---

## BUG-03 — Money crosses the API boundary through `float` (finance: "off by cents")

- **Status:** VERIFIED
- **Severity:** Medium (financial accuracy / trust)
- **Location:** `backend/app/api/v1/dashboard.py:18`; consumer
  `frontend/src/components/RevenueSummary.tsx:64`
- **Detail:** `float(revenue_data['total'])` converts the exact `Decimal`/`NUMERIC(10,3)` into
  binary floating point. With the seeded rows `333.333 + 333.333 + 333.334` the exact decimal sum
  is `1000.000`; rounding each row first yields `999.99`. Any per-row rounding or float
  round-trip can move the total by one cent. The UI then re-rounds with
  `Math.round(x*100)/100`, which hides the discrepancy instead of fixing it.
- **Impact:** Off-by-a-cent totals; non-deterministic display; audit failures.
- **Evidence:** `evidence/40-bug03-cents.log` — exact `1000.000` vs per-row-rounded `999.99`
  (one cent lost); `float` contract proof; current endpoint returns a JSON `number`.
- **Fix:** Serialize money as a string produced from `Decimal`, quantized **once** on the final
  aggregate with `ROUND_HALF_UP` (`0.01`); keep the DB sum in `NUMERIC`. Update the frontend to
  keep the value as `string` and format for display only.
- **Retest:** `333.333 + 333.333 + 333.334` -> `"1000.00"`; repeated calls byte-identical;
  tenant-a/`prop-001` sums to `"2250.00"` as a JSON string.
  See `60-acceptance-run.log` AC-S3a..d PASS.

---

## Cross-cutting observations (report, not necessarily fix)

| Observation | Where | Note |
|---|---|---|
| `tenant_id` fallback to `"default_tenant"` | `dashboard.py:14` | Unreachable with the seeded resolver, but it is an unsafe default. Cheap to harden. |
| `calculate_monthly_revenue` SQL references `$2` with no parameter | `reservations.py:23` | Would raise at runtime if wired as-is; part of BUG-02 fix. |
| Mock data is keyed only by property | `reservations.py:93-99` (removed) | The mock itself was a cross-tenant leak; removing the fallback removes it. A DB failure now returns 503 instead of inventing money. |
| Redis used by `cache.py` is a separate client from `app/core/redis_client.py` | `cache.py:7` | Works (same `REDIS_URL`), but means the app's circuit-breaker/fallback logic does not cover this cache. Not a bug for this exercise. |
| No `/api` proxy in nginx | `frontend/nginx.conf` | Not a bug: the SPA calls the backend cross-origin on localhost. |
| CORS allowlist did not include `localhost:3001` | `backend/app/main.py:150-157` | Not a product bug and **not caused by the fixes** (ENV-01). The initial commit never allowed `3001` (`grep -c 3001 HEAD:backend/app/main.py` = 0), the tracked compose publishes only `3000:80`, and there is only one frontend container. The browser was reaching that same container through a local preview/port-forward on `3001`; the preflight returned 400 and the UI showed `fetch failed`. **Reverted at your request**: the allowlist is back to the original `3000`/`5173`/`5174`; use `http://localhost:3000`. Historical evidence: `evidence/90-cors-env.log`. |
| `DatabasePool.get_session` was `async def` but returned a session | `core/database_pool.py` | Found during retest: `async with` received a coroutine. Fixed to a plain method. This is why the fix was retested, not assumed. |

---

## Before / after (paste-ready for the video)

| Scenario | Before | After |
|---|---|---|
| Sunset (`tenant-a`) / `prop-001`, all time | `1000.0` / 3 (mock) | `"2250.00"` / 4 |
| Ocean (`tenant-b`) / `prop-001`, all time | `1000.0` / 3 (mock) | `"0.00"` / 0 |
| Ocean requesting `prop-001` right after Sunset | receives Sunset's payload (`tenant_id: tenant-a`) | receives its own `0.00` |
| Sunset / `prop-001` / March 2024 | no month filter: lifetime total | `"2250.00"` / 4, `tz=Europe/Paris` |
| Sunset / `prop-001` / February 2024 | identical to March | `"0.00"` / 0 |
| Ocean / `prop-004` / March 2024 | `1776.50` (mock, accidentally right) | `"1776.50"` / 4 from the DB |
| Sunset requesting Ocean's `prop-004` | returned Ocean's mock figures | `"0.00"` / 0 |
| Money type | JSON `number` (`float`) | JSON `string`, one `ROUND_HALF_UP` |
| Redis keys | `revenue:prop-001` (shared) | `revenue:{tenant}:{property}:{period}` |
| DB failure | fabricated mock | `503 Revenue data temporarily unavailable` |

## Suggested Loom script (5–8 min)

1. **0:00–0:40** — Restate the three symptoms from the assignment; say the investigation is
   scoped to the revenue read path (`04-SCOPE.md`).
2. **0:40–2:00 — Privacy (BUG-01).** Show `KEYS 'revenue:*'` with one shared key, show the
   stored payload saying `tenant_id: tenant-a`, show Ocean receiving 2250.00. Root cause: cache
   key lacks tenant; `prop-001` is not globally unique. Fix: tenant+period key, payload check,
   legacy purge. Demo after: A then B, each gets its own numbers.
3. **2:00–3:30 — Accuracy (BUG-02).** Show `?month=2` and `?month=3` returning the same value.
   Show the dead helper and its naive `datetime(...)`. Show `res-tz-1` at 23:30 UTC = March in
   Paris. Fix: half-open local-time bounds from `properties.timezone`; optional month/year.
   Demo in the UI month selector.
4. **3:30–4:40 — Cents (BUG-03).** Show exact `1000.000` vs per-row `999.99`; show the old
   `float()` line; show the new string contract. Demo raw response in DevTools/`showRaw`.
5. **4:40–5:40 — Why the app was lying (BUG-00).** Show the mock fallback and the three stacked
   defects (greenlet, QueuePool, wrong settings). Explain that a fake financial number is worse
   than an error, hence 503. Demo: real DB numbers end-to-end.
6. **5:40–6:40** — Run `audit/scripts/verify_revenue.py` on camera: 8/8 PASS; show `git diff --stat`
   (8 files, no rebuild) and `00-CHECKLIST.md` fully green except the video items.

---

## BUG-04 — Dashboard listed other tenants' properties (metadata leak)

- **Status:** VERIFIED
- **Severity:** Medium (privacy metadata; also confusing: selecting them showed `0.00`)
- **Location:** `frontend/src/components/Dashboard.tsx:4-10` (hard-coded global list) and a missing
  `/api/v1/properties` endpoint (`secureApi.ts:1057` called it; backend had no route).
- **Detail:** The selector showed all five seeded properties to every tenant, including the other
  client's names, and `prop-001` has a different name per tenant (`Beach House Alpha` vs
  `Mountain Lodge Beta`). Revenue was already isolated, but names/IDs were not.
- **Fix:** Added tenant-scoped `GET /api/v1/properties` (`backend/app/api/v1/properties.py`) using
  the authenticated `tenant_id`, and the Dashboard now loads the selector from it.
- **Evidence:** `evidence/96-properties-endpoint.log` — Sunset gets its 3 properties, Ocean gets
  its 3 (including the tenant-specific name for `prop-001`); the frontend bundle contains the call.
- **Retest:** Sunset's selector no longer offers `prop-004`/`prop-005`; Ocean's no longer offers
  `prop-002`/`prop-003`.

---

## UX-01 — Month picker opened at the current year (2026), seed data is 2024

- **Status:** VERIFIED (fixed)
- **Severity:** Low (demo/UX; correct server behaviour, misleading control)
- **Location:** `frontend/src/components/Dashboard.tsx` (period input)
- **Detail:** A native `<input type="month">` opens at the current year. The seed reservations are
  `2024-02-29` .. `2024-03-28`. Picking "March" therefore produced `2026-03` and the API correctly
  returned `0.00`. This was **not pre-existing**: the original endpoint had no month parameter at
  all; the control was added as part of the BUG-02 fix.
- **Proof:** `month=3&year=2024 -> "2250.00"/4`; `month=3&year=2026 -> "0.00"/0`; data range query
  `min=2024-02-29, max=2024-03-28` (`evidence/96-properties-endpoint.log`).
- **Fix:** Period defaults to `2024-03`, constrained to `2024-01..2024-12`, with an explicit
  "All time" button.
