"""Redis 连接池封装"""
import redis.asyncio as aioredis

from src.config import settings

# 全局 Redis 连接池（异步）
redis_client = aioredis.from_url(
    settings.REDIS_URL,
    decode_responses=True,
    max_connections=20,
)


async def get_redis() -> aioredis.Redis:
    """FastAPI 依赖注入：获取 Redis 客户端"""
    return redis_client
