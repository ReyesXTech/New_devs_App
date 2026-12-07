#!/usr/bin/env bash
# Live before/after demo for the Loom video.
#
# Temporarily reverts ONLY the four backend files that contain the revenue fixes,
# captures the "before" behaviour, restores the fixes, and captures the "after"
# behaviour. A trap guarantees the stash is restored even if something fails.
#
# Usage (from the repo root):
#   bash audit/scripts/demo_before_after.sh
#
# Requires: docker compose stack up, jq installed, the two seeded clients.
set -euo pipefail

cd "$(dirname "$0")/../.."

BASE="http://localhost:8000"
FILES=(
  backend/app/api/v1/dashboard.py
  backend/app/services/cache.py
  backend/app/services/reservations.py
  backend/app/core/database_pool.py
)

login() {
  curl -s -X POST "$BASE/api/v1/auth/login" -H 'Content-Type: application/json' \
    -d "{\"email\":\"$1\",\"password\":\"$2\"}" | jq -r .access_token
}

summary() {
  curl -s "$BASE/api/v1/dashboard/summary?property_id=$2${3:-}" \
    -H "Authorization: Bearer $1" | jq -c .
}

flush() { docker compose exec -T redis redis-cli FLUSHDB >/dev/null 2>&1 || true; }

TA=$(login sunset@propertyflow.com client_a_2024)
TB=$(login ocean@propertyflow.com client_b_2024)

restore() {
  if git stash list | grep -q 'demo-before'; then
    git stash pop >/dev/null
    echo "(stash restored by trap)"
  fi
}
trap restore EXIT

echo "=== BEFORE (fixes temporarily stashed) ==="
git stash push -m demo-before -- "${FILES[@]}" >/dev/null
sleep 4
flush

echo "Sunset / prop-005 (Ocean's property -> should be Ocean's 3256.00):"
summary "$TA" prop-005
echo "Sunset / prop-001 (fake shared mock: 1000.00 / 3):"
summary "$TA" prop-001
echo "Ocean / prop-001 (SAME 1000.00 / 3 -> tenant leak):"
summary "$TB" prop-001
echo "Sunset / prop-001 / March 2024 (month ignored):"
summary "$TA" prop-001 '&month=3&year=2024'

echo
echo "=== AFTER (fixes restored) ==="
git stash pop >/dev/null
trap - EXIT
sleep 4
flush

echo "Sunset / prop-005 (no access -> 0.00):"
summary "$TA" prop-005
echo "Sunset / prop-001 (real DB total: 2250.00 / 4):"
summary "$TA" prop-001
echo "Ocean / prop-001 (own data: 0.00 / 0):"
summary "$TB" prop-001
echo "Sunset / prop-001 / March 2024 (local time: 2250.00 / 4):"
summary "$TA" prop-001 '&month=3&year=2024'
echo "Sunset / prop-001 / February 2024 (0.00 / 0):"
summary "$TA" prop-001 '&month=2&year=2024'
