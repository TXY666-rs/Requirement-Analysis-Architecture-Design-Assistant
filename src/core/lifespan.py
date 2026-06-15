"""应用生命周期管理 — 启动校验 + 优雅关闭"""
from contextlib import asynccontextmanager

import structlog
from sqlalchemy import text

from src.core.database import engine

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app):
    """应用生命周期：启动时校验依赖，关闭时释放资源"""
    # === 启动阶段 ===
    logger.info("应用启动中...")

    # 1. 检查数据库连通性
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("数据库连接正常")
    except Exception as e:
        logger.error("数据库连接失败", error=str(e))
        raise RuntimeError(f"数据库不可用: {e}")

    # 2. 检查 Redis 连通性（不可用时降级，不阻止启动）
    try:
        from src.core.cache import redis_client
        await redis_client.ping()
        logger.info("Redis 连接正常")
    except Exception as e:
        logger.warning("Redis 不可用，限流/缓存功能降级", error=str(e))

    yield  # === 运行阶段 ===

    # === 关闭阶段 ===
    await engine.dispose()
    logger.info("应用已优雅关闭")
