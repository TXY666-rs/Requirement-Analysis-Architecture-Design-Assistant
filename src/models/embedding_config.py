"""Embedding 配置模型"""
from datetime import datetime, timezone

from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, JSON, UniqueConstraint, ForeignKey
from sqlalchemy.orm import relationship

from src.core.database import Base


class EmbeddingConfig(Base):
    __tablename__ = "embedding_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(128), nullable=False)
    provider = Column(String(32), nullable=False)  # openai, azure, local, etc.
    model_name = Column(String(128), nullable=False)
    api_key = Column(Text, nullable=True)  # 加密存储
    base_url = Column(String(256), nullable=True)
    dimensions = Column(Integer, nullable=True)
    is_active = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_embedding_config_user_name"),
    )
