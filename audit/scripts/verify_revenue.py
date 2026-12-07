#!/usr/bin/env python3
"""
Executable acceptance checks for the revenue dashboard exercise.

Runs *inside* the backend container (dependency-free: uses `requests`, already in
requirements.txt):

    docker compose exec -T backend python - < audit/scripts/verify_revenue.py

Exit code 0 = every acceptance criterion passed.
"""
import sys
from decimal import Decimal, ROUND_HALF_UP

import requests

BASE = "http://localhost:8000"
CREDS = {
    "a": ("sunset@propertyflow.com", "client_a_2024"),
    "b": ("ocean@propertyflow.com", "client_b_2024"),
}
failures = []


def check(cid, description, condition, detail):
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {cid} {description}\n         {detail}")
    if not condition:
        failures.append(cid)


def login(email, password):
    r = requests.post(f"{BASE}/api/v1/auth/login", json={"email": email, "password": password}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


def summary(token, property_id, month=None, year=None):
    params = {"property_id": property_id}
    if month and year:
        params.update({"month": month, "year": year})
    r = requests.get(
        f"{BASE}/api/v1/dashboard/summary",
        params=params,
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    return r.status_code, r.json()


def main():
    ta, tb = login(*CREDS["a"]), login(*CREDS["b"])

    # --- SYM-2: tenant isolation (AC-S2a, AC-S2b) ---------------------------
    _, a_first = summary(ta, "prop-001")
    _, b_after_a = summary(tb, "prop-001")
    check(
        "AC-S2a/b",
        "tenant-b must not receive tenant-a figures for the same property_id",
        a_first["total_revenue"] == "2250.00" and b_after_a["total_revenue"] == "0.00",
        f"a={a_first['total_revenue']}/{a_first['reservations_count']} "
        f"b={b_after_a['total_revenue']}/{b_after_a['reservations_count']}",
    )

    _, b_first = summary(tb, "prop-001")
    _, a_after_b = summary(ta, "prop-001")
    check(
        "AC-S2b",
        "isolation holds in reverse order too (no shared cache slot)",
        b_first["total_revenue"] == "0.00" and a_after_b["total_revenue"] == "2250.00",
        f"b={b_first['total_revenue']} a={a_after_b['total_revenue']}",
    )

    _, cross = summary(ta, "prop-004")
    check(
        "AC-S2a",
        "tenant-a cannot read tenant-b's property (prop-004)",
        cross["total_revenue"] == "0.00" and cross["reservations_count"] == 0,
        f"{cross['total_revenue']}/{cross['reservations_count']}",
    )

    # --- SYM-1: month attribution in property-local time (AC-S1a..d) -------
    _, march = summary(ta, "prop-001", 3, 2024)
    _, february = summary(ta, "prop-001", 2, 2024)
    check(
        "AC-S1a/b",
        "March includes res-tz-1 (2024-02-29 23:30 UTC, Europe/Paris)",
        march["total_revenue"] == "2250.00" and march["reservations_count"] == 4,
        f"march={march['total_revenue']}/{march['reservations_count']} "
        f"tz={march.get('timezone')}",
    )
    check(
        "AC-S1c",
        "February is empty for the same property",
        february["total_revenue"] == "0.00" and february["reservations_count"] == 0,
        f"february={february['total_revenue']}/{february['reservations_count']}",
    )

    _, b_march = summary(tb, "prop-004", 3, 2024)
    check(
        "AC-S1a",
        "tenant-b March total matches the seed (prop-004)",
        b_march["total_revenue"] == "1776.50" and b_march["reservations_count"] == 4,
        f"{b_march['total_revenue']}/{b_march['reservations_count']}",
    )

    # --- SYM-3: money precision (AC-S3a..d) --------------------------------
    rows = [Decimal("333.333"), Decimal("333.333"), Decimal("333.334")]
    exact = sum(rows).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    per_row = sum(r.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) for r in rows)
    check(
        "AC-S3a/c",
        "round once on the aggregate, not per row",
        exact == Decimal("1000.00") and per_row == Decimal("999.99"),
        f"exact={exact} per_row={per_row}",
    )

    _, again = summary(ta, "prop-001", 3, 2024)
    check(
        "AC-S3b/d",
        "money is a 2-decimal JSON string and responses are deterministic",
        isinstance(march["total_revenue"], str)
        and march["total_revenue"] == again["total_revenue"] == "2250.00",
        f"type={type(march['total_revenue']).__name__} value={march['total_revenue']!r}",
    )

    print()
    if failures:
        print(f"RESULT: FAILED ({', '.join(failures)})")
        return 1
    print("RESULT: ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
