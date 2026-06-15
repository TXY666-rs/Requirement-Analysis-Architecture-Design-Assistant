"""模型配置 + Agent 路由 ORM 模型"""
from sqlalchemy import Column, Integer, String, DateTime, Boolean, Numeric, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from src.core.database import Base


class ModelConfig(Base):
    __tablename__ = "model_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(64), nullable=False)
    provider = Column(String(32), nullable=False, server_default="openai")
    base_url = Column(String(512), nullable=False)
    api_key = Column(String(512), nullable=False)
    model_name = Column(String(128), nullable=False)
    max_tokens = Column(Integer, server_default="8192")
    temperature = Column(Numeric(3, 2), server_default="0.10")
    is_default = Column(Boolean, server_default="false")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_model_configs_user_name"),
    )


class AgentModelRouting(Base):
    __tablename__ = "agent_model_routing"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    agent_name = Column(String(64), nullable=False)
    model_config_id = Column(Integer, ForeignKey("model_configs.id"), nullable=False)
    priority = Column(Integer, server_default="0")

    __table_args__ = (
        UniqueConstraint("user_id", "agent_name", "priority", name="uq_routing_user_agent_pri"),
    )
