# Environment setup & reproduction recipes

All commands are run from the repo root: `/home/rafa/proyectos/New_devs_App`.

## Stack

| Service | Image | Host port | Internal | Notes |
|---|---|---|---|---|
| frontend | nginx:alpine (built from `frontend/`) | 3000 | 80 | React SPA, built from `src/` at image build |
| backend | python:3.11-slim | 8000 | 8000 | FastAPI + `--reload`, `./backend` volume-mounted |
| db | postgres:15-alpine | **5434** (local override) | 5432 | schema+seed auto-loaded, ephemeral |
| redis | redis:alpine | not published | 6379 | no persistence |

### Local port override (this machine only)

Host port 5433 was already taken by an unrelated running container (`restoadmin-db`). The
tracked `docker-compose.yml` is left untouched; a local `docker-compose.override.yml` maps the
DB to `5434` and stops publishing Redis (6379 is unreachable from the host anyway in that
environment; Redis is only used container-to-container). This is what makes `docker compose up`
work here without editing the assignment's files.

Start:
```bash
docker compose up --build -d
docker compose ps
```

Reset to a pristine state (required before "before/after" comparisons):
```bash
docker compose down -v          # removes the ephemeral DB volume
docker compose up --build -d
```

Verify:
```bash
curl -s http://localhost:8000/up
curl -s http://localhost:8000/health | jq .
open http://localhost:3000
```

Full acceptance suite (runs inside the backend container, no extra deps):
```bash
docker compose exec -T backend python - < audit/scripts/verify_revenue.py
```

## Manual UI walkthrough (what to click)

1. Open `http://localhost:3000`, log in as Sunset (`sunset@propertyflow.com` / `client_a_2024`).

   > Use port **3000**. The backend CORS allowlist is the original one (`3000`, `5173`, `5174`);
   > a temporary `3001` allowance was removed at your request. If your Windows/WSL preview opens a
   > `3001` link, type `http://localhost:3000` manually.
2. Property **Beach House Alpha** (`prop-001`), period empty (all time) -> `USD 2,250.00`, 4 bookings,
   footer `All time · attributed in Europe/Paris`.
3. Set **Period** to `2024-03` -> same `2,250.00` / 4 (includes the 23:30 UTC booking that
   belongs to March in Paris). Set `2024-02` -> `USD 0.00` / 0.
4. Log out, log in as Ocean (`ocean@propertyflow.com` / `client_b_2024`).
5. Same **Beach House Alpha** -> `USD 0.00`, 0 bookings (before the fix: Ocean saw Sunset's
   numbers). **Lakeside Cottage** (`prop-004`) -> `1,776.50` / 4.
6. Toggle **Raw API Response** placement (prop `showRaw`) via DevTools/network to show
   `"total_revenue":"2250.00"` as a string.

## Credentials (from ASSIGNMENT.md)

| Client | Email | Password | Tenant |
|---|---|---|---|
| A — Sunset Properties | `sunset@propertyflow.com` | `client_a_2024` | `tenant-a` |
| B — Ocean Rentals | `ocean@propertyflow.com` | `client_b_2024` | `tenant-b` |

The frontend stores the JWT in `localStorage["base360-auth-token"]`; the backend reads it from
`Authorization: Bearer ...`. For auditability, **reproduce with curl**, not only the UI: raw HTTP
is deterministic and can be pasted into the Loom.

## Recipe R1 — login both tenants (AC-1)

```bash
TOKEN_A=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"sunset@propertyflow.com","password":"client_a_2024"}' | jq -r .access_token)

TOKEN_B=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"ocean@propertyflow.com","password":"client_b_2024"}' | jq -r .access_token)

echo "$TOKEN_A" | cut -d. -f2 | base64 -d 2>/dev/null | jq .
```

Decoded payload must show `app_metadata.tenant_id = tenant-a` / `tenant-b`.

## Recipe R2 — revenue summary (the only read path)

```bash
curl -s "http://localhost:8000/api/v1/dashboard/summary?property_id=prop-001" \
  -H "Authorization: Bearer $TOKEN_A" | jq .
```

## Recipe R3 — cross-tenant leak (SYM-2 / AC-S2)

Run in this exact order; both tenants request the **same** `property_id`:

```bash
curl -s "http://localhost:8000/api/v1/dashboard/summary?property_id=prop-001" \
  -H "Authorization: Bearer $TOKEN_A" | jq .
sleep 1
curl -s "http://localhost:8000/api/v1/dashboard/summary?property_id=prop-001" \
  -H "Authorization: Bearer $TOKEN_B" | jq .
```

Inspect what is actually stored:
```bash
docker compose exec redis redis-cli KEYS '*'
docker compose exec redis redis-cli GET 'revenue:prop-001'
```

To prove cache poisoning without changing code, seed the cache with tenant-a data and read as
tenant-b (see `02-VERIFICATION-LOG.md`, BUG-01).

## Recipe R4 — month attribution at the timezone boundary (SYM-1 / AC-S1)

Ground truth in the DB:
```bash
docker compose exec db psql -U postgres -d propertyflow -c \
"SELECT r.id, r.tenant_id, p.timezone, r.total_amount,
        r.check_in_date AT TIME ZONE p.timezone AS checkin_local
 FROM reservations r JOIN properties p
   ON p.id = r.property_id AND p.tenant_id = r.tenant_id
 WHERE r.id IN ('res-tz-1');"

docker compose exec db psql -U postgres -d propertyflow -c \
"SELECT r.id, r.property_id, r.tenant_id, p.timezone,
        date_trunc('month', r.check_in_date AT TIME ZONE p.timezone) AS local_month,
        r.total_amount
 FROM reservations r JOIN properties p
   ON p.id = r.property_id AND p.tenant_id = r.tenant_id
 ORDER BY local_month, r.id;"
```

Expected: `res-tz-1` local month is `2024-03-01`, while its UTC timestamp is `2024-02-29 23:30`.

## Recipe R5 — cents precision (SYM-3 / AC-S3)

```bash
docker compose exec db psql -U postgres -d propertyflow -c \
"SELECT total_amount, SUM(total_amount) OVER () AS sum_all
 FROM reservations
 WHERE property_id='prop-001' AND tenant_id='tenant-a';"
```

Expected exact sum: `2250.000`. The decimal sub-total of the three rows is `999.999` + `1250.000`.
Per-row rounding gives `999.99`, i.e. one cent less than the correct `1000.00`.

## Local helpers

`jq` available locally. `psql`/`redis-cli` are **not** installed on the host; use
`docker compose exec db psql ...` / `docker compose exec redis redis-cli ...`.
