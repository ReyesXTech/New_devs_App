# Submission notes

## What was fixed (mapped to the reported symptoms)

| Symptom | Root cause | Fix | Evidence |
|---|---|---|---|
| Cross-tenant revenue | Cache key was `revenue:{property_id}`; `property_id` is only unique per tenant | Tenant+period key, payload tenant check, legacy key purge | `evidence/21-*`, `evidence/51-*`, `evidence/60-*` |
| Wrong March totals | Live query had no month filter; the only monthly helper was dead and used naive UTC | Half-open month bounds in the property's timezone; optional month/year | `evidence/30-*`, `evidence/60-*` |
| Cents off | `float` at the API boundary and per-row rounding | `Decimal`, one `ROUND_HALF_UP` on the final aggregate, string transport | `evidence/40-*`, `evidence/60-*` |
| Fake numbers (enabler) | DB path could not start (greenlet, sync pool, wrong settings) and silently used a tenant-blind mock | Correct async pool from `DATABASE_URL`; remove the mock; 503 on DB failure | `evidence/11-*`, `evidence/12-*` |

Related finding: the dashboard selector listed every tenant's properties (metadata leak). Fixed with a
tenant-scoped `GET /api/v1/properties` that the frontend client already expected.

## Compliance with ASSIGNMENT.md

- **Investigate as each client (L68):** yes, both credentials used.
- **Identify/fix (L69-70):** yes; acceptance suite 8/8 on a clean stack.
- **Video (L71, L77-82):** script and demo recipe ready (`05-DEMO.md`, `06-LOOM-SCRIPT.md`); link to be
  added here before the deadline.
- **Do NOT rebuild (L75, L85):** no architecture change, no schema/seed/compose change, no dependency
  version bump. Ten files: the revenue path, one small tenant-scoped endpoint, one router import.
- **Existing structure/patterns (L87):** service/API layering kept; the frontend client method that
  pointed to `/api/v1/properties` already existed.
- **Credentials (L88):** tested with `sunset@` and `ocean@`.
- **Accuracy/privacy (L102):** verified in `00-CHECKLIST.md` (AC-S1/S2/S3).

## Scope decisions (the borderline items)

- **Month/year API params + period control:** the original code had `calculate_monthly_revenue()`
  with zero call sites and a live endpoint that ignored months, while the UI claimed "monthly".
  The params make that existing monthly path reachable; the UI control is a small demonstration aid.
- **Tenant-scoped properties endpoint:** required to stop showing another client's property names;
  the frontend already called this route. This is a metadata-isolation fix, not a feature build.
- **Deliberately not built:** annual summary, currency selector, timezone selector. They are not in the
  original code and are not among the reported bugs. Building them would be a product feature and
  would contradict "Do NOT rebuild". Timezone is handled where it matters: month attribution.
- **Known limitations:** currency is fixed to USD (seed is USD); a DB outage returns 503; the UI is the
  minimal skeleton plus the period selector.

## Verification

```bash
docker compose up --build -d
docker compose exec -T backend python - < audit/scripts/verify_revenue.py   # 8/8 PASS
docker compose exec -T redis redis-cli KEYS 'revenue:*'                     # tenant+period keys
```

## Local environment note

`docker-compose.override.yml` is **not committed**: it only remaps the DB to host port 5434 on this
machine because 5433 is occupied by an unrelated container. The provided `docker-compose.yml` is
untouched; the reviewer can run the original stack as-is.

## Video

Loom link: https://www.loom.com/share/0d62fb6065b24a08832d87d7a3ff3397
