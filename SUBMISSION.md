# Submission summary

## Fixes (reported symptoms)

1. **Cross-tenant revenue (Ocean).** Cache key was `revenue:{property_id}`; property IDs are only
   unique per tenant. Now `revenue:{tenant}:{property}:{period}`, with a tenant check on the cached
   payload and a purge of the legacy key. (`backend/app/services/cache.py`)
2. **Wrong March totals (Sunset).** The live query had no month filter and the only monthly helper
   was dead and UTC-naive. Now month boundaries are half-open in the property's own timezone;
   optional `month`/`year` expose the monthly path. (`services/reservations.py`, `api/v1/dashboard.py`)
3. **Cents off.** Money left the API as `float` and was re-rounded per row. Now `Decimal`, rounded
   once on the final aggregate, transported as a string. (`api/v1/dashboard.py`, `RevenueSummary.tsx`)
4. **Fake numbers (enabler).** The DB path could not start (missing `greenlet`, sync pool, wrong
   settings) and silently returned a tenant-blind mock. Fixed the pool, removed the mock; DB failure
   is now a 503, not invented money. (`core/database_pool.py`, `requirements.txt`)
5. **Related privacy finding.** The selector listed every tenant's properties. Added tenant-scoped
   `GET /api/v1/properties`; the dashboard loads from it. (`api/v1/properties.py`, `Dashboard.tsx`)

## Scope note (ASSIGNMENT.md "Important Notes")

- No rebuild: same architecture, schema, seed and compose; 10 files changed.
- The `month`/`year` params complete the existing (dead) monthly function; the period control is a
  small demonstration aid.
- Annual summary, currency and timezone selectors were **not** built: they are not in the original
  code and are not among the reported bugs. Timezone is handled in the calculation.
- Known limitations: currency fixed to USD (seed is USD); DB outage returns 503.

## Verify

```bash
docker compose up --build -d
docker compose exec -T backend python - < audit/scripts/verify_revenue.py
```

Expected: `RESULT: ALL CHECKS PASSED` (8/8).

## Audit trail

`audit/00-CHECKLIST.md` (requirements), `audit/03-FINDINGS.md` (root causes/evidence),
`audit/02-VERIFICATION-LOG.md` (commands), `audit/07-SUBMISSION-NOTES.md` (full rationale),
`audit/evidence/` (raw output).

## Loom

Loom link: https://www.loom.com/share/0d62fb6065b24a08832d87d7a3ff3397
