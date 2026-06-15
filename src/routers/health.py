"""健康检查 + 指标路由"""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from src.config import settings
from src.core.cache import redis_client

router = APIRouter(tags=["健康检查"])


@router.get("/api/v2/health")
async def health():
    from src.core.database import engine
    from sqlalchemy import text

    redis_ok = False
    try:
        await redis_client.ping()
        redis_ok = True
    except Exception:
        pass

    db_ok = False
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        pass

    overall = "ok" if (redis_ok and db_ok) else "degraded"

    return {
        "status": overall,
        "version": settings.APP_VERSION,
        "redis": "ok" if redis_ok else "unavailable",
        "database": "ok" if db_ok else "unavailable",
    }


@router.get("/metrics")
async def metrics():
    from prometheus_client import generate_latest
    return StreamingResponse(
        iter([generate_latest()]),
        media_type="text/plain; version=0.0.4",
    )
