"""全局配置 — 基于 pydantic-settings，支持 .env / 环境变量 / Docker 注入"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    # === 应用 ===
    APP_NAME: str = "FullStack AI Assistant"
    APP_VERSION: str = "3.0.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # === 数据库 ===
    DATABASE_URL: str = "postgresql+asyncpg://dev:dev@localhost:5432/fullstack_ai"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20

    # === Redis ===
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_KEY_PREFIX: str = "fsai:"

    # === LLM ===
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None

    # === 模型 ===
    DEFAULT_MODEL: str = "mimo-v2.5-pro"
    MODEL_MAX_TOKENS: int = 8192
    MODEL_TEMPERATURE: float = 0.1
    CONTEXT_WINDOW_SIZE: int = 131072  # 模型上下文窗口大小（token 数），可通过 .env 覆盖
    CONTEXT_COMPRESS_THRESHOLD: float = 0.7  # 上下文使用率超过此阈值触发压缩

    # === RAG ===
    CHROMA_DIR: str = "./chroma_db"
    EMBEDDING_MODEL: str = "text-embedding-v3"
    EMBEDDING_DIMENSIONS: Optional[int] = 1024
    EMBEDDING_API_KEY: Optional[str] = None
    EMBEDDING_BASE_URL: Optional[str] = None
    RAG_CHUNK_SIZE: int = 800
    RAG_CHUNK_OVERLAP: int = 100
    RAG_TOP_K: int = 10
    RAG_RERANK_TOP_N: int = 4
    RAG_SCORE_THRESHOLD: float = 0.5
    RERANKER_MODEL: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    # === 输出 ===
    OUTPUT_DIR: str = "./output"

    # === 安全 ===
    JWT_SECRET_KEY: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_PERIOD: int = 60
    CORS_ORIGINS: list = ["http://localhost:5173", "http://localhost:3000"]

    # === 加密 ===
    ENCRYPTION_KEY: str = ""

    # === 可观测性 ===
    OTEL_EXPORTER_ENDPOINT: str = "http://localhost:4317"
    OTEL_SERVICE_NAME: str = "fullstack-ai-assistant"
    METRICS_ENABLED: bool = True

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


# 全局单例
settings = Settings()

# 安全检查：生产环境禁止使用默认密钥
if settings.JWT_SECRET_KEY == "change-me-in-production" and not settings.DEBUG:
    import warnings
    warnings.warn(
        "JWT_SECRET_KEY 使用默认值！请在 .env 中设置强随机密钥。"
        " 例如: python -c \"import secrets; print(secrets.token_urlsafe(64))\"",
        UserWarning,
        stacklevel=2,
    )
    # 生产环境下强制要求修改
    import os
    if os.environ.get("ENVIRONMENT") == "production":
        raise RuntimeError("JWT_SECRET_KEY 不能使用默认值，请在 .env 中设置强随机密钥")
