# Verification log (append-only)

Format: `UTC timestamp | ID | action | raw output`

---

## V-000 — Baseline snapshot

```
2026-12-07T13:16Z  commit d1835ec5d  working tree clean (git status --short: empty)
Docker 29.10.1 / Compose v5.8.1 / Python 3.12.3 (host)
Host tools: jq=yes, psql=no, redis-cli=no  -> use docker compose exec
Ports: frontend 3000, backend 8000, db 5433->5434 (local override), redis (internal only)
```

## V-001 — Stack bring-up

```
13:16Z  docker compose up --build -d            -> FAILED: host port 5433 already allocated
                                                 (unrelated container `restoadmin-db`)
13:18Z  add docker-compose.override.yml         -> db 5434:5432, redis not published
13:18Z  docker compose up -d                    -> EXIT=0, 4/4 services Up
13:19Z  curl /up = 200, GET :3000 = 200
raw: evidence/00-compose-build.log, evidence/01-compose-up.log
```

Note: the tracked `docker-compose.yml` was **not** modified; only a local override was added.

## V-002 — Login as both clients (AC-1)

```
13:19Z  POST /api/v1/auth/login (Sunset)  -> tenant_id=tenant-a, jwt.app_metadata.tenant_id=tenant-a
        POST /api/v1/auth/login (Ocean)   -> tenant_id=tenant-b, jwt.app_metadata.tenant_id=tenant-b
raw: evidence/10-login.log
```

## V-003 — Database ground truth (fixtures, not app)

```
13:19Z  db: prop-001 exists for tenant-a AND tenant-b        -> duplicate id across tenants
        db: res-tz-1 = 2024-02-29 23:30Z -> 2024-03-01 00:30 Europe/Paris
        db: tenant-a/prop-001 local March = 4 bookings, 2250.000
raw: evidence/20-db-groundtruth.log
```

## V-004 — BUG-00 reproduced: every revenue query falls back to a mock

```
13:19Z  GET summary A prop-001 -> 1000.0 / 3   (DB truth: 2250.000 / 4)
        GET summary B prop-001 -> 1000.0 / 3   (DB truth: 0 / 0)
        backend log: ImportError ... requires the Python 'greenlet' library
        fresh image: pip show greenlet -> not found
        with greenlet: create_async_engine(poolclass=QueuePool) -> ArgumentError
        settings: database_url OK; settings.supabase_db_host -> AttributeError
raw: evidence/11-bug00-mock-fallback.log, evidence/12-bug00-dependency-probe.log
```

## V-005 — BUG-01 reproduced: cross-tenant cache leak

```
13:19Z  KEYS 'revenue:*'                      -> ["revenue:prop-001"]  (no tenant)
        GET revenue:prop-001                  -> {"tenant_id":"tenant-a","total":"1000.00",...}
        SET revenue:prop-001 = 2250.000/4 (tenant-a figures)
        GET summary as tenant-b               -> 2250.0 / 4   <-- tenant-a data served to B
raw: evidence/21-bug01-cache-leak.log
```

## V-006 — BUG-02 reproduced: no month filtering; dead UTC-naive helper

```
13:19Z  GET summary ?property_id=prop-001                -> 1000.0/3 (mock)
        GET summary ?...&month=2&year=2024               -> 1000.0/3 (identical)
        GET summary ?...&month=3&year=2024               -> 1000.0/3 (identical)
        grep calculate_monthly_revenue                   -> definition only, 0 call sites
        naive UTC month of res-tz-1                      -> 2024-02
        property-local month                             -> 2024-03
raw: evidence/30-bug02-month.log
```

## V-007 — BUG-03 reproduced: float boundary + per-row rounding

```
13:19Z  Decimal sum of 333.333+333.333+333.334        -> 1000.000
        quantize once (0.01, HALF_UP)                 -> 1000.00
        per-row rounding then sum                     -> 999.99  (one cent lost)
        float(Decimal('333.333'))                     -> 333.333 (binary approximation)
        current API contract                          -> JSON number (float)
raw: evidence/40-bug03-cents.log
```

## V-008 — Fixes applied

```
13:20Z  backend/requirements.txt      sqlalchemy -> sqlalchemy[asyncio]
13:20Z  core/database_pool.py         URL from settings.database_url; no sync QueuePool;
                                      idempotent singleton; get_session() no longer async
13:20Z  services/reservations.py      tenant+timezone-aware half-open month bounds;
                                      mock fallback removed; single aggregation query
13:21Z  services/cache.py             key = revenue:{tenant}:{property}:{period};
                                      payload tenant check; legacy key purge; fail-open
13:21Z  api/v1/dashboard.py           optional month/year; 403 without tenant;
                                      Decimal -> string, one ROUND_HALF_UP; 503 on failure
13:21Z  frontend RevenueSummary/secureApi/Dashboard  string money type; month selector
13:21Z  docker compose up --build -d backend  -> EXIT=0
         (first retest exposed a real API mismatch: get_session was `async def` returning a
         session, so `async with` received a coroutine -> fixed to a plain method)
raw: evidence/50-rebuild-backend.log
```

## V-009 — Retest after fixes

```
13:22Z  A prop-001 all-time   -> "2250.00" / 4  tz=Europe/Paris
        B prop-001 all-time   -> "0.00" / 0     tz=America/New_York   (cache warm from A)
        B then A              -> "0.00" then "2250.00"
        A prop-001 2024-03    -> "2250.00" / 4
        A prop-001 2024-02    -> "0.00" / 0
        B prop-004 2024-03    -> "1776.50" / 4
        A prop-004            -> "0.00" / 0
        KEYS 'revenue:*'      -> tenant+period scoped; legacy key absent
raw: evidence/51-after-fixes.log
```

## V-010 — Executable acceptance suite

```
13:22Z  docker compose exec backend python - < audit/scripts/verify_revenue.py
        -> 8/8 checks PASS, exit 0
raw: evidence/60-acceptance-run.log
```

## V-011 — Frontend rebuilt and serving the patched bundle

```
13:23Z  docker compose up --build -d frontend -> EXIT=0, vite build ok
        GET :3000 -> 200
        bundle grep "Period (optional)" -> 1 match (new selector is deployed)
raw: evidence/70-rebuild-frontend.log
```

## V-012 — Reproducibility from a pristine stack

```
13:26Z  docker compose down -v                  -> network + ephemeral DB volume removed
13:27Z  docker compose up --build -d            -> 4/4 Up, backend /up = 200
        db: count(reservations) = 17            (schema + seed reloaded from scratch)
        acceptance suite (empty cache)          -> 8/8 PASS, exit 0
raw: evidence/80-fresh-stack.log
```

## V-013 — Call chain re-verified after the fixes (line numbers had shifted)

```
13:31Z  positive hops (8 edges, frontend route -> DSN)   -> evidence/05-callchain.log
        negative checks (other consumers/queries/keys)    -> evidence/06-callchain-negative.log
        dynamic: OpenAPI exposes /api/v1/dashboard/summary with property_id/month/year
        dynamic: served SPA bundle /assets/index-*.js contains the endpoint string
        dynamic: live request logged as GET /api/v1/dashboard/summary?... 200 OK
```

## V-014 — ENV-01: UI "fetch failed" (CORS allowlist did not include the browser's origin)

```
13:30Z  nginx log: browser requests carry Referer http://localhost:3001/login
13:30Z  backend log: OPTIONS /api/v1/auth/login -> 400 Bad Request
13:32Z  curl preflight Origin http://localhost:3000 -> 200 (allowed)
        curl preflight Origin http://localhost:3001 -> 400 (disallowed)  <-- cause
13:33Z  fix: allow http://localhost:3001 and http://127.0.0.1:3001 in main.py
        preflight 3001 -> 200, login 200 with access-control-allow-origin: http://localhost:3001
        control: origin 3002 still 400 (allowlist still enforced)
raw: evidence/90-cors-env.log

## V-015 — Before/after demo recipe verified (for the Loom)

```
13:45Z  bash audit/scripts/demo_before_after.sh
        BEFORE (4 backend files stashed):
          Sunset prop-005 -> 3256.0 / 3   (Ocean's property, Ocean's revenue)
          Sunset prop-001 -> 1000.0 / 3   (shared mock)
          Ocean  prop-001 -> 1000.0 / 3   (identical -> leak)
          month=3 ignored                 -> 1000.0 / 3
        AFTER (stash restored):
          Sunset prop-005 -> "0.00" / 0
          Sunset prop-001 -> "2250.00" / 4
          Ocean  prop-001 -> "0.00" / 0
          2024-03 -> "2250.00" / 4 ; 2024-02 -> "0.00" / 0
        stash restored by script; final tree = 9 modified files; acceptance 8/8 PASS
raw: evidence/95-demo-before-after.log
```

## V-016 — BUG-04 (tenant-scoped selector) and UX-01 (month picker year)

```
13:55Z  GET /api/v1/properties as Sunset -> prop-001 Beach House Alpha, prop-002, prop-003
        GET /api/v1/properties as Ocean  -> prop-004, prop-001 Mountain Lodge Beta, prop-005
        (same prop-001 id, correct per-tenant name; no cross-tenant names)
13:56Z  period probe: 2024-03 -> "2250.00"/4 ; 2025-03 -> 0 ; 2026-03 -> 0
        DB range: 2024-02-29 .. 2024-03-28  -> native month input was opening at 2026
13:57Z  Dashboard: selector loads /api/v1/properties; period defaults 2024-03, min/max 2024,
        "All time" button; frontend rebuilt (EXIT=0), bundle contains api/v1/properties
        acceptance suite -> 8/8 PASS
raw: evidence/96-properties-endpoint.log, evidence/71-rebuild-frontend-selector.log
```

## V-017 — ENV-01 reverted (3001 allowance removed) and final state

```
17:12Z  main.py: removed http://localhost:3001 and http://127.0.0.1:3001 from CORS allowlist
        preflight Origin http://localhost:3000 -> 200
        preflight Origin http://localhost:3001 -> 400 (original behaviour)
        frontend http://localhost:3000 -> 200
        acceptance suite -> 8/8 PASS
        diff: 9 modified files + 1 new (properties.py) = 10; compose/schema/seed untouched
raw: evidence/97-cors-revert-final.log
```
