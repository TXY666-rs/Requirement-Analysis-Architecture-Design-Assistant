"""Agent 中间产出持久化模型"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Float, DateTime, ForeignKey
from src.core.database import Base


class AgentOutput(Base):
    __tablename__ = "agent_outputs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("project_memory.project_id"), nullable=False, index=True)
    node = Column(String(64), nullable=False, index=True)
    output_type = Column(String(32), nullable=False)
    content = Column(Text, nullable=False)
    summary = Column(Text, default="")
    status = Column(String(16), default="success")
    duration_ms = Column(Float, default=0)
    model_used = Column(String(64), default="")
    tokens_used = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
