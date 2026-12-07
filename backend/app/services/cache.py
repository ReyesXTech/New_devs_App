import json
import logging
import os
from typing import Any, Dict, Optional

import redis.asyncio as redis

logger = logging.getLogger(__name__)

# Initialize Redis client (typically configured centrally).
redis_client = redis.Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))

CACHE_TTL_SECONDS = 300


def _cache_key(tenant_id: str, property_id: str, month: Optional[int], year: Optional[int]) -> str:
    """Tenant- and period-scoped cache key.

    property_id is NOT globally unique: properties are keyed by (id, tenant_id),
    and the same property_id can exist for two tenants. Omitting tenant_id here
    lets one tenant's revenue be served to another.
    """
    period = f"{year:04d}-{month:02d}" if month is not None and year is not None else "all"
    return f"revenue:{tenant_id}:{property_id}:{period}"


async def get_revenue_summary(
    property_id: str,
    tenant_id: str,
    month: Optional[int] = None,
    year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Fetches revenue summary, utilizing caching to improve performance.
    """
    cache_key = _cache_key(tenant_id, property_id, month, year)

    # Try to get from cache. A cache failure must never take the endpoint down.
    try:
        cached = await redis_client.get(cache_key)
        if cached:
            payload = json.loads(cached)
            if payload.get("tenant_id") == tenant_id:
                return payload
            # Defence in depth: never serve a payload that belongs to another tenant.
            logger.error(
                "Discarding cache entry with mismatched tenant: key=%s cached_tenant=%s caller=%s",
                cache_key,
                payload.get("tenant_id"),
                tenant_id,
            )
            await redis_client.delete(cache_key)
    except Exception as e:
        logger.warning("Revenue cache read failed for %s: %s", cache_key, e)

    # Revenue calculation is delegated to the reservation service.
    from app.services.reservations import calculate_total_revenue

    # Calculate revenue
    result = await calculate_total_revenue(
        property_id, tenant_id, month=month, year=year
    )

    # Cache the result for 5 minutes
    try:
        await redis_client.setex(cache_key, CACHE_TTL_SECONDS, json.dumps(result))
        # Purge the legacy, tenant-agnostic key so previously poisoned entries
        # cannot be served after this deploy.
        await redis_client.delete(f"revenue:{property_id}")
    except Exception as e:
        logger.warning("Revenue cache write failed for %s: %s", cache_key, e)

    return result
