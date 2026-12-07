import logging
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.auth import authenticate_request as get_current_user
from app.services.cache import get_revenue_summary

logger = logging.getLogger(__name__)
router = APIRouter()

MONEY_QUANTUM = Decimal("0.01")


@router.get("/dashboard/summary")
async def get_dashboard_summary(
    property_id: str,
    month: Optional[int] = Query(None, ge=1, le=12),
    year: Optional[int] = Query(None, ge=2000, le=2100),
    current_user: dict = Depends(get_current_user),
) -> Dict[str, Any]:

    # Never fall back to a shared/default tenant: without tenant context there is
    # no safe answer.
    tenant_id = getattr(current_user, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(status_code=403, detail="No tenant context for this user")

    if (month is None) != (year is None):
        raise HTTPException(
            status_code=422, detail="month and year must be provided together"
        )

    try:
        revenue_data = await get_revenue_summary(
            property_id, tenant_id, month=month, year=year
        )
    except Exception:
        logger.exception(
            "Revenue calculation failed for %s (tenant: %s)", property_id, tenant_id
        )
        raise HTTPException(
            status_code=503, detail="Revenue data temporarily unavailable"
        )

    # Money is decimal. Round once, on the final aggregate, and serialize as a
    # string so no binary float ever touches the value.
    total_revenue = Decimal(str(revenue_data["total"])).quantize(
        MONEY_QUANTUM, rounding=ROUND_HALF_UP
    )

    return {
        "property_id": revenue_data["property_id"],
        "total_revenue": str(total_revenue),
        "currency": revenue_data["currency"],
        "reservations_count": revenue_data["count"],
        "month": month,
        "year": year,
        "timezone": revenue_data.get("timezone"),
    }
