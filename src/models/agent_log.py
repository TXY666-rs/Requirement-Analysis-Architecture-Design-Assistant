"""Agent 日志 ORM 模型"""
from sqlalchemy import Column, String, Text, Integer, DateTime, JSON, ForeignKey
from sqlalchemy.sql import func
from src.core.database import Base


class AgentLog(Base):
    __tablename__ = "agent_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String(64), ForeignKey("project_memory.project_id"), nullable=False, index=True)
    node = Column(String(64), nullable=False, index=True)
    event_type = Column(String(32), nullable=False)
    level = Column(String(16), server_default="info")
    content = Column(Text)
    metadata_json = Column(JSON, server_default="{}")
    timestamp = Column(DateTime, server_default=func.now(), index=True)
