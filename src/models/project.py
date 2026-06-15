"""项目记忆 ORM 模型"""
from sqlalchemy import Column, String, Text, Boolean, Float, Integer, DateTime, JSON, ForeignKey
from sqlalchemy.sql import func
from src.core.database import Base


class ProjectMemory(Base):
    __tablename__ = "project_memory"

    project_id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    project_name = Column(String(256), nullable=False)
    requirement_hash = Column(String(32), index=True)
    requirement_summary = Column(Text)
    tech_stack = Column(JSON, server_default="{}")
    architecture_pattern = Column(String(64), index=True)
    file_count = Column(Integer, server_default="0")
    output_path = Column(String(512))
    status = Column(String(32), server_default="pending", index=True)  # pending/running/completed/failed
    success = Column(Boolean, server_default="false")
    error_log = Column(JSON, server_default="[]")
    code_patterns = Column(JSON, server_default="[]")
    review_feedback = Column(JSON, server_default="[]")
    created_at = Column(DateTime, server_default=func.now(), index=True)
    duration_seconds = Column(Float, server_default="0")
    updated_at = Column(DateTime, server_default=func.now())

    # === plan8 新增字段 ===
    requirement_full = Column(Text, nullable=True)
    execution_strategy = Column(JSON, server_default="{}")
    agent_trace = Column(JSON, server_default="[]")
    total_tokens = Column(Integer, server_default="0")
    total_llm_calls = Column(Integer, server_default="0")
    review_rounds = Column(Integer, server_default="0")
    completed_at = Column(DateTime, nullable=True)
    tags = Column(JSON, server_default="[]")
    is_archived = Column(Boolean, server_default="false", index=True)
