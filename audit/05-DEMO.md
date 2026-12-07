# Live before/after demo (for the Loom)

The fixes are already applied. To show "what it looked like before" in the video, you do **not**
need to rebuild anything: temporarily stash the four backend files that contain the fixes, record
the broken behaviour, then restore. A script with a `trap` does it safely and restores even if it
fails:

```bash
bash audit/scripts/demo_before_after.sh
```

Verified output: `evidence/95-demo-before-after.log`.

## What the script does

1. `git stash push` on exactly these four files (frontend and CORS stay fixed, so the UI still
   loads on 3000):
   - `backend/app/api/v1/dashboard.py`
   - `backend/app/services/cache.py`
   - `backend/app/services/reservations.py`
   - `backend/app/core/database_pool.py`
2. Flushes Redis (otherwise a warm cache hides the "before").
3. Waits for `uvicorn --reload` (~4 s), prints the **before** responses.
4. `git stash pop`, flushes Redis, prints the **after** responses.

## Verified before/after (from `evidence/95-demo-before-after.log`)

| Scenario | Before | After |
|---|---|---|
| Sunset / Urban Loft Modern (`prop-005`, **Ocean's** property) | `3256.0` / 3 — Ocean's revenue | `"0.00"` / 0 |
| Sunset / Beach House Alpha (`prop-001`) | `1000.0` / 3 — shared fake mock | `"2250.00"` / 4 |
| Ocean / Beach House Alpha (`prop-001`) | `1000.0` / 3 — **same number as Sunset** | `"0.00"` / 0 |
| Sunset / `prop-001` + `month=3&year=2024` | `1000.0` / 3 — month ignored | `"2250.00"` / 4, `Europe/Paris` |
| Sunset / `prop-001` + `month=2&year=2024` | `1000.0` / 3 — month ignored | `"0.00"` / 0 |

## If you prefer to drive it manually on camera

```bash
# BEFORE
git stash push -m demo-before -- \
  backend/app/api/v1/dashboard.py \
  backend/app/services/cache.py \
  backend/app/services/reservations.py \
  backend/app/core/database_pool.py
docker compose exec -T redis redis-cli FLUSHDB
# wait ~4 seconds, then in the UI (http://localhost:3000):
#   Sunset -> Urban Loft Modern: USD 3,256.00 (Ocean's data)
#   Sunset -> Beach House Alpha: USD 1,000.00, 3 bookings
#   Ocean  -> Beach House Alpha: USD 1,000.00, 3 bookings (identical)

# AFTER
git stash pop
docker compose exec -T redis redis-cli FLUSHDB
# wait ~4 seconds, then:
#   Sunset -> Urban Loft Modern: USD 0.00, 0 bookings
#   Sunset -> Beach House Alpha: USD 2,250.00, 4 bookings
#   Sunset -> Beach House Alpha + Period 2024-03: USD 2,250.00, 4
#   Sunset -> Beach House Alpha + Period 2024-02: USD 0.00, 0
```

## UI property ownership (why `prop-005` used to show `0.00` for Sunset)

| tenant | property_id | name |
|---|---|---|
| tenant-a (Sunset) | prop-001 | Beach House Alpha |
| tenant-a | prop-002 | City Apartment Downtown |
| tenant-a | prop-003 | Country Villa Estate |
| tenant-b (Ocean) | prop-001 | Mountain Lodge Beta |
| tenant-b | prop-004 | Lakeside Cottage |
| tenant-b | prop-005 | Urban Loft Modern |

**Update (BUG-04 fixed):** the selector is now loaded from `GET /api/v1/properties`, which is
tenant-scoped, so Sunset only sees its three properties and Ocean only its three (with
`Mountain Lodge Beta` as Ocean's name for `prop-001`). The old cross-tenant case
(Sunset requesting `prop-005`) is still reproducible with `curl` and is kept in the audit
evidence, but it is no longer reachable from the UI.

**Period control (UX-01 fixed):** it now defaults to `2024-03` and is constrained to 2024, with an
explicit **All time** button. Before this fix, the native month picker opened at 2026 and any
selected month returned `0.00` even though the server was right — the seed is 2024 data.
