import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from app.core.auth import authenticate_request as get_current_user
from app.core.database_pool import db_pool

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/properties")
async def list_properties(
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    current_user: dict = Depends(get_current_user),
) -> Dict[str, Any]:
    """List the properties that belong to the authenticated tenant.

    The dashboard selector must never show another client's property names;
    property_id is not globally unique, so the tenant filter is mandatory.
    """
    tenant_id = getattr(current_user, "tenant_id", None)
    if not tenant_id:
        raise HTTPException(status_code=403, detail="No tenant context for this user")

    try:
        await db_pool.initialize()
        async with db_pool.get_session() as session:
            result = await session.execute(
                text(
                    "SELECT id, name, timezone FROM properties "
                    "WHERE tenant_id = :tenant_id ORDER BY name"
                ),
                {"tenant_id": tenant_id},
            )
            rows = result.fetchall()
    except Exception:
        logger.exception("Failed to list properties for tenant %s", tenant_id)
        raise HTTPException(status_code=503, detail="Properties temporarily unavailable")

    items = [
        {"id": row.id, "name": row.name, "timezone": row.timezone} for row in rows
    ]
    start = (page - 1) * page_size
    return {"items": items[start : start + page_size], "total": len(items)}
