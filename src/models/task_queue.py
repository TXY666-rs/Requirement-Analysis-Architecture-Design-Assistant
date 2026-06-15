"""任务队列 ORM 模型"""
from sqlalchemy import Column, Integer, String, DateTime, JSON, Text
from sqlalchemy.sql import func
from src.core.database import Base


class TaskQueue(Base):
    __tablename__ = "task_queue"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String(64))
    task_type = Column(String(64), nullable=False)
    status = Column(String(32), server_default="pending", index=True)
    priority = Column(Integer, server_default="0")
    payload = Column(JSON)
    result = Column(JSON)
    error = Column(Text)
    created_at = Column(DateTime, server_default=func.now())
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
