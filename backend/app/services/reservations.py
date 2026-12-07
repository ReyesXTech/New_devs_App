from datetime import datetime
from decimal import Decimal
from typing import Dict, Any, Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text


async def _resolve_property_timezone(session, property_id: str, tenant_id: str) -> str:
    """Return the property's IANA timezone, falling back to UTC."""
    result = await session.execute(
        text(
            "SELECT timezone FROM properties "
            "WHERE id = :property_id AND tenant_id = :tenant_id"
        ),
        {"property_id": property_id, "tenant_id": tenant_id},
    )
    row = result.fetchone()
    return (row.timezone if row and row.timezone else "UTC")


def _month_bounds(month: int, year: int, timezone_name: str) -> tuple[datetime, datetime]:
    """Half-open [start, end) month boundaries in the property's local timezone.

    A booking at 2024-02-29 23:30 UTC belongs to March for a Europe/Paris property
    (local 2024-03-01 00:30), which naive UTC boundaries get wrong.
    """
    tz = ZoneInfo(timezone_name)
    start = datetime(year, month, 1, tzinfo=tz)
    if month == 12:
        end = datetime(year + 1, 1, 1, tzinfo=tz)
    else:
        end = datetime(year, month + 1, 1, tzinfo=tz)
    return start, end


async def calculate_total_revenue(
    property_id: str,
    tenant_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Aggregates revenue for a property and tenant, optionally restricted to one
    local-time month.

    Month attribution uses the property's own timezone (properties.timezone),
    never the server's or the client's.
    """
    from app.core.database_pool import db_pool

    await db_pool.initialize()

    async with db_pool.get_session() as session:
        timezone_name = await _resolve_property_timezone(session, property_id, tenant_id)

        params = {"property_id": property_id, "tenant_id": tenant_id}
        period_clause = ""
        if month is not None and year is not None:
            start_date, end_date = _month_bounds(month, year, timezone_name)
            period_clause = (
                " AND check_in_date >= :start_date AND check_in_date < :end_date"
            )
            params["start_date"] = start_date
            params["end_date"] = end_date

        query = text(
            f"""
            SELECT
                COALESCE(SUM(total_amount), 0) AS total_revenue,
                COUNT(*) AS reservation_count
            FROM reservations
            WHERE property_id = :property_id
              AND tenant_id = :tenant_id
              {period_clause}
            """
        )

        result = await session.execute(query, params)
        row = result.fetchone()

        total_revenue = Decimal(str(row.total_revenue))
        return {
            "property_id": property_id,
            "tenant_id": tenant_id,
            "total": str(total_revenue),
            "currency": "USD",
            "count": row.reservation_count,
            "timezone": timezone_name,
            "month": month,
            "year": year,
        }


async def calculate_monthly_revenue(
    property_id: str,
    tenant_id: str,
    month: int,
    year: int,
) -> Decimal:
    """Revenue for a specific property, tenant and local-time month."""
    summary = await calculate_total_revenue(
        property_id, tenant_id, month=month, year=year
    )
    return Decimal(summary["total"])
