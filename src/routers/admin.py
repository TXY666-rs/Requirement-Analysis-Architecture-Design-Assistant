"""管理路由 — /api/v2/admin"""
from fastapi import APIRouter, Depends

from src.core.auth import get_current_user
from src.config import settings

router = APIRouter(prefix="/api/v2/admin", tags=["管理"])


@router.get("/metrics")
async def system_metrics(user: dict = Depends(get_current_user)):
    from src.core.llm_router import get_metrics
    from src.core.cache import redis_client

    llm_metrics = get_metrics()

    redis_info = {}
    try:
        info = await redis_client.info("memory")
        redis_info = {
            "used_memory": info.get("used_memory_human", "N/A"),
            "connected_clients": info.get("connected_clients", 0),
        }
    except Exception:
        pass

    return {
        "llm": llm_metrics,
        "redis": redis_info,
        "version": settings.APP_VERSION,
    }
