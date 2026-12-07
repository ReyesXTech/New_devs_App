# Loom script — PropertyFlow revenue debugging

Two versions:

- **A. 6:30 min** (recommended): start a free 14-day Loom Business + AI trial (no card needed)
  so the 5-minute limit does not apply. Live before/after included.
- **B. 4:55 min** (free Loom Starter): same story, but the "before" is shown from the recorded
  evidence instead of live. Cut markers are marked `[CUT]`.

Language: English (the assignment and the app are in English). Spanish stage directions are in
italics.

---

## Pre-flight (10 minutes before recording)

```bash
cd /home/rafa/proyectos/New_devs_App
docker compose ps                      # 4 services Up
curl -s http://localhost:8000/up       # {"status":"up"}
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:3000/   # 200
docker compose exec -T redis redis-cli FLUSHDB
docker compose exec -T backend python - < audit/scripts/verify_revenue.py | tail -1
```

- Open the app at **http://localhost:3000** (not 3001; CORS now allows only 3000/5173/5174).
- Log in as **Sunset** and leave the dashboard on **Beach House Alpha**, period **2024-03**.
- Prepare a second browser profile/tab for **Ocean** (or log out/in during the demo).
- Terminal at repo root, font size 16+, dark theme, no personal tabs.
- Editor with these four files open at the relevant lines:
  - `backend/app/services/cache.py` -> `_cache_key`
  - `backend/app/services/reservations.py` -> `_property_timezone`, `_month_bounds`
  - `backend/app/api/v1/dashboard.py` -> `Decimal(...).quantize(...)`
  - `backend/app/core/database_pool.py` -> `settings.database_url`
- Close Slack/WhatsApp/notifications. Hide bookmarks. Do not show `.env` or tokens.
- Mic test: 10 seconds, play it back.
- Loom: screen + camera bubble (bottom-left), mic on, system audio off, 1080p.
- Browser zoom 110% so numbers are readable.

---

## A. 6:30 script

### 0:00–0:25 — Intro (camera on, dashboard visible)

> "Hi, I'm **[name]**. I investigated the three revenue problems reported by Sunset Properties
> and Ocean Rentals: wrong March totals, data from another company, and totals off by a few
> cents. I'll show what I found, the root cause of each, the fix, and a live before/after."

*Español: breve, mira a cámara, no leas. Luego comparte pantalla.*

### 0:25–1:20 — Privacy leak (screen: terminal + browser)

*Muestra la app como Sunset y luego como Ocean en `prop-001`; ambos dan el mismo número antes del
fix. Si haces la demo en vivo, usa el bloque "Live before" de más abajo; si no, muestra
`audit/evidence/95-demo-before-after.log`.*

> "Both clients were seeing the same revenue for the same property. The cache key was
> `revenue:{property_id}`, but a property ID is only unique **per tenant**: `prop-001` exists for
> both clients. Whoever queried first wrote the value into Redis, and the other client read it for
> up to five minutes. That explains the intermittent 'sometimes when I refresh' symptom."

*Señala `cache.py: _cache_key`.*

> "The fix is to scope the key by tenant and period, refuse a cached payload that belongs to a
> different tenant, and delete the legacy key so previously poisoned entries cannot be served."

### 1:20–2:20 — March / timezone (screen: `reservations.py` + DB row)

> "The dashboard calls itself 'monthly', but the live query had **no month filter at all** — it
> summed every reservation ever. And the only month-aware function was never called and used naive
> UTC boundaries."

*Muestra la fila `res-tz-1` o la query:*

> "This booking is 2024-02-29 23:30 UTC on a property in Paris. Locally it is 2024-03-01 00:30, so
> for the client it belongs to March. Naive UTC code puts it in February."

*Señala `_month_bounds`.*

> "The fix resolves the property's own timezone and uses a half-open interval — start inclusive,
> end exclusive — and exposes optional month/year so the monthly path is actually reachable.
> March now returns 2,250 with four bookings; February returns zero."

### 2:20–3:05 — Cents (screen: terminal with Decimal proof + `dashboard.py`)

> "Money was converted to a binary float at the API boundary, and the frontend re-rounded it,
> which hid the drift. These three rows are 333.333, 333.333 and 333.334. The exact decimal sum is
> 1,000.00. If you round each row first, you get 999.99 — one cent less."

*Muestra el bloque `Decimal`, `quantize`, `MONEY_QUANTUM`.*

> "The fix rounds once, on the final aggregate, with ROUND_HALF_UP, and serializes the amount as a
> decimal string. No float touches the value."

### 3:05–3:50 — The enabler: the app was not reading the database

*Muestra `database_pool.py` y el log `evidence/11-bug00-mock-fallback.log`.*

> "While validating the numbers against Postgres, I found the API was not reading the database at
> all. Three stacked defects: SQLAlchemy's async layer needs `greenlet`, which was not installed;
> the engine used a sync-only pool; and the connection URL was built from settings that do not
> exist. Every failure was caught and replaced by a hard-coded mock."

> "The mock matched four of the five properties exactly, which is why it looked real — but it was
> wrong for `prop-001` and identical for both tenants. I removed it: a fake financial number is
> worse than an error. If the database fails now, the API returns 503."

### 3:50–5:20 — Live after (screen: dashboard)

*Sunset, Beach House Alpha, period 2024-03:*

> "As Sunset, March 2024: 2,250 dollars, four bookings, attributed in Europe/Paris. February:
> zero. 'All time' also works. The property list now only contains Sunset's three properties — I
> added a tenant-scoped properties endpoint, because the old selector was a hard-coded global list
> that leaked the other client's property names."

*Cambia a Ocean (segundo perfil o logout/login):*

> "As Ocean, I only see Ocean's properties. `prop-001` here is Mountain Lodge Beta, and it has no
> bookings in the seed — so 0.00 is correct. Before the fix, this exact screen showed Sunset's
> revenue. Lakeside Cottage returns 1,776.50 with four bookings."

### 5:20–6:20 — Proof and close

*Terminal:*

```bash
docker compose exec -T backend python - < audit/scripts/verify_revenue.py
git diff --stat
```

> "These are executable acceptance checks: eight out of eight pass on a clean stack. The diff is
> ten files: the revenue path, one small tenant-scoped endpoint, and CORS/environment only. No
> rebuild: same architecture, same database schema, same seed. Thanks for watching."

*Español: termina mirando a cámara. No alargues.*

---

## B. 4:55 version (free Loom Starter: hard 5:00 limit)

Use the same script with these cuts:

- **Skip the live "before"**; at 0:25 show `audit/evidence/95-demo-before-after.log` for 20 seconds
  and say: "This is the before/after I captured while debugging."
- **[CUT]** the sentence-by-sentence walkthrough of `_month_bounds`; keep only the `res-tz-1`
  example.
- **[CUT]** the mock section to 25 seconds: "The API was silently falling back to a hard-coded
  mock; I fixed the DB path and removed the mock."
- Keep the live dashboard demo, the 8/8 check, and the diff.

Target **4:50**, not 5:00 — the timer cuts at 5:00.

---

## Optional live "before" insert (only for the 6:30 version)

*Antes de grabar, ensaya esto una vez. Dura ~50 segundos.*

```bash
# terminal 1
git stash push -m demo-before -- \
  backend/app/api/v1/dashboard.py \
  backend/app/services/cache.py \
  backend/app/services/reservations.py \
  backend/app/core/database_pool.py
docker compose exec -T redis redis-cli FLUSHDB
# wait ~4 s (uvicorn reload)
```

*En la UI: Sunset -> Beach House Alpha = 1,000.00 / 3. Ocean -> Beach House Alpha = 1,000.00 / 3
(el mismo número: la fuga).*

```bash
git stash pop
docker compose exec -T redis redis-cli FLUSHDB
# wait ~4 s
```

*En la UI: Sunset = 2,250.00 / 4; Ocean = 0.00 / 0.*

---

## Tooling: what to use and how

### Recommended: Loom

- **Which app:** Loom desktop app (Windows/macOS). It records screen + camera + mic in one take.
  The Chrome extension also works but the desktop app is more stable for a 6-minute recording.
- **Plan limits (checked Dec 2026):** Loom Starter (free) = **5 minutes max per recording**, 25
  videos. Loom Business/Business + AI = unlimited recording time. New workspaces get a **14-day
  Business + AI trial, no card required**.
- **If you stay on free:** record at most **4:50** (version B). A 5:00 video is within the
  assignment's 5–10 minute range, but the timer is unforgiving.
- **If you start the trial:** use version A (6:30). No charge if you do not add a card; the
  workspace downgrades automatically after 14 days.
- **Settings:** 1080p, camera bubble bottom-left, mic on, system audio off, notifications off.
- **Editing:** Business has trim/stitch. Free has very limited editing, so rehearse and record in
  one take.
- **Share:** set "Anyone with the link can view", open the link in an incognito window to confirm,
  then paste it in your delivery message.

### Rehearsal/backup: OBS Studio

- Free, unlimited, local recording. Use it to rehearse the timing and as a backup if Loom fails.
- Do **not** deliver an OBS file as "the Loom"; the assignment asks for a Loom. Use OBS only to
  practice. (Loom's Business trial does not allow uploading an existing video.)

### Audio and camera

- Headset or USB mic; record 10 seconds and listen back before the real take.
- Camera: optional. A small bubble is enough; good light in front of you, not behind.
- Do not read the script word for word; keep it as bullet points on a second screen.

### WSL specifics

- Record on the **Windows side**. Open **http://localhost:3000** manually in Edge/Chrome; do not
  use a preview link that rewrites the port to 3001 (CORS now allows only 3000/5173/5174).
- If you show the terminal, use Windows Terminal with a WSL tab or VS Code's integrated terminal,
  so the recording captures it. Do not switch between unrelated windows.
- Keep the app and terminal side by side at 110% zoom.

### Safety

- Do not show `.env`, JWTs, tokens, or personal browser tabs.
- Hide the bookmarks bar; close chat apps; enable Do Not Disturb.
- Name the video: `PropertyFlow — Revenue Dashboard Debugging — [Your Name]`.

---

## One-page cheat sheet (what to show, in order)

| Order | Bug | Screen | One-line root cause |
|---|---|---|---|
| 1 | Cross-tenant leak | Redis key + both clients | Cache key ignored `tenant_id`; `prop-001` is not globally unique |
| 2 | Wrong March | `res-tz-1` + `_month_bounds` | No month filter live; dead helper used naive UTC |
| 3 | Cents | Decimal proof + `quantize` | `float` boundary + per-row rounding lost a cent |
| 4 | Fake numbers | pool + mock log | Missing greenlet, sync pool, wrong settings; mock fallback |
| 5 | Extra: property names | selector | Hard-coded global list; now tenant-scoped endpoint |
