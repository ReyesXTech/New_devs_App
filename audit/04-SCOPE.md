# Scope — why only a few files matter

This repo is a large, noisy real-world codebase (~300 source files, mostly auth/session/city
management). The reported symptoms constrain the search to the **revenue read path**. This
document proves that scope with commands, so the diff stays small and defensible.

## 1. The only live call chain that can produce the reported numbers

Verified hop by hop; raw grep output is in `evidence/05-callchain.log` (positive checks) and
`evidence/06-callchain-negative.log` (negative checks). Line numbers below are from the current
tree; they were re-verified after the fixes (the baseline numbers were different).

| # | Hop | File:line (verified) | How verified |
|---|---|---|---|
| 0 | route `/dashboard` -> component | `frontend/src/App.tsx:195` | `grep -n "Dashboard" App.tsx` |
| 1 | `Dashboard` renders `RevenueSummary` | `frontend/src/components/Dashboard.tsx:68` | `grep -n RevenueSummary` |
| 2 | `RevenueSummary` calls the API client | `frontend/src/components/RevenueSummary.tsx:36` | `grep -n getDashboardSummary` |
| 3 | client builds the HTTP request | `frontend/src/lib/secureApi.ts:1455` -> `:1472` | `grep -n -A3 getDashboardSummary` |
| 4 | backend router mounted under `/api/v1` | `backend/app/main.py:185` | `grep -n dashboard main.py` |
| 5 | endpoint -> cache service | `backend/app/api/v1/dashboard.py:16` -> `:36` | `grep -n "dashboard/summary\|get_revenue_summary"` |
| 6 | cache -> aggregation | `backend/app/services/cache.py:57` -> `:60` | `grep -rn calculate_total_revenue` (single importer) |
| 7 | aggregation -> DB pool | `backend/app/services/reservations.py:50-54` | `grep -n db_pool reservations.py` |
| 8 | pool -> DSN -> tables | `backend/app/core/database_pool.py:20-28` | `grep -n database_url database_pool.py` |

Auth (needed to reach the endpoint) is a second, short chain and it is **working**:

```
login.py:33  POST /api/v1/auth/login  -> signed JWT with app_metadata.tenant_id
  -> auth.py:66 authenticate_request  -> decodes JWT, TenantResolver.resolve_tenant_id
```

## 2. Proof that no other code path computes revenue

Negative checks, raw output in `evidence/06-callchain-negative.log`:

```bash
grep -rn "dashboard/summary" . --include=*.py --include=*.ts --include=*.tsx \
  | grep -v node_modules | grep -v /dist/
# -> secureApi.ts (client), dashboard.py (route), audit/scripts/verify_revenue.py (test only)

grep -rn "SUM(\|total_amount" backend/app --include=*.py
# -> reservations.py only (one aggregation query)

grep -rn "revenue:" backend/app --include=*.py
# -> cache.py only (one cache namespace)

grep -rn "getDashboardSummary\|getRevenueSummary" frontend/src
# -> RevenueSummary.tsx (caller) + secureApi.ts (definition) only
```

Result: one endpoint, one aggregation query, one cache namespace, one UI component. Everything
else in `backend/app` (cities, departments, tokens, persistent sessions, storage recovery,
monitoring) is not on this path and is excluded from the exercise.

Note: `calculate_monthly_revenue()` still has **zero call sites** after the fix (verified by the
same grep). That is intentional: the period logic lives in `calculate_total_revenue()`, which the
endpoint reaches through the cache. The helper is kept as a thin compatibility wrapper so a
future month-only caller does not re-introduce naive month bounds.

## 3. Files in scope (justified one by one)

| File | Why it matters | Bug |
|---|---|---|
| `backend/app/services/cache.py` | Cache key is built from `property_id` only. The only cross-tenant state in the read path. | BUG-01 (privacy) |
| `backend/app/services/reservations.py` | The only aggregation. Contains the dead `calculate_monthly_revenue()` with naive UTC month boundaries; live path has **no month filter at all**. | BUG-02 (accuracy) |
| `backend/app/api/v1/dashboard.py` | Converts `Decimal` -> `float` at the API boundary, and defaults `tenant_id` to `"default_tenant"`. | BUG-03 (cents) |
| `backend/app/core/database_pool.py` | Builds the DB URL from `settings.supabase_db_*`, attributes that do not exist. Every query silently falls back to a hard-coded, tenant-blind mock. | BUG-00 (enabler) |
| `frontend/src/components/RevenueSummary.tsx` | Displays and re-rounds the value; must follow the API's money type. | BUG-03 (consumer) |
| `frontend/src/lib/secureApi.ts` | Only if the summary call needs an optional `month`/`year`. Otherwise untouched. | BUG-02 (optional) |
| `frontend/src/components/Dashboard.tsx` | Only if the fix exposes a month selector. Otherwise untouched. | BUG-02 (optional) |
| `backend/app/main.py` | **Routing only, not product logic**: mounts the tenant-scoped properties route. The temporary CORS `3001` allowance was reverted; the original allowlist is intact. See BUG-04. | BUG-04 |
| `backend/app/api/v1/properties.py` | **New, small**: tenant-scoped property list. `secureApi.ts:1057` already called `/api/v1/properties`, but the route did not exist; the Dashboard used a hard-coded global list that leaked other tenants' property names. | BUG-04 |

## 4. Things that look suspicious but were ruled out (with reason)

| Candidate | Verdict | Proof / reason |
|---|---|---|
| `frontend/dist/` (stale prebuilt JS) | Not in play | `frontend/Dockerfile:6-7` rebuilds from `src` (`COPY . .` + `npm run build`). |
| `frontend/nginx.conf` has no `/api` proxy | Not a bug | `secureApi.ts:34-40` calls `http://localhost:8000` directly in localhost; `main.py:150-158` CORS allows `localhost:3000`. |
| `X-Simulated-Tenant` header sent by the UI | Ignored, not a leak vector | `grep -rn "X-Simulated-Tenant" backend` -> no matches. Backend uses the JWT tenant only. |
| `dashboard.py:14` `"default_tenant"` fallback | Latent, unreachable today | `TenantResolver.resolve_tenant_id` always returns `tenant-a`/`tenant-b` for the seeded users; `AuthenticatedUser.tenant_id` is always set. Harden anyway, cheap. |
| `database/schema.sql` | Correct | Composite PK `(id, tenant_id)`, `NUMERIC(10,3)` is intentional (sub-cent tracking). |
| `database/seed.sql` | Fixtures, not bugs | Deliberately contains the three test cases: duplicate `prop-001` per tenant, `res-tz-1` at the month boundary, `333.333/333.333/333.334`. |
| `calculate_monthly_revenue` unused | **This is itself a finding** | `grep -rn "calculate_monthly_revenue" backend` -> definition only, zero call sites. The "monthly" dashboard never filters by month. |
| `main.py` static SPA mount, monitoring middleware, circuit breakers | Off-path | Not imported/executed by the revenue chain. |

## 5. Rule for adding files to scope

A file enters scope only if it is on the call chain above **and** a fix cannot be correct
without editing it. New files are limited to this `audit/` folder and (optionally) a test.
