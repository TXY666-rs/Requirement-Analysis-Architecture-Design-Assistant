"""Agent 日志 Repository"""
from typing import Sequence

from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.agent_log import AgentLog
from src.repositories.base import BaseRepository


class AgentLogRepository(BaseRepository[AgentLog]):

    def __init__(self, session: AsyncSession):
        super().__init__(AgentLog, session)

    async def list_by_project(
        self,
        project_id: str,
        node: str = None,
        level: str = None,
        limit: int = 200,
        offset: int = 0,
    ) -> Sequence[AgentLog]:
        stmt = select(AgentLog).where(AgentLog.project_id == project_id)
        if node:
            stmt = stmt.where(AgentLog.node == node)
        if level:
            stmt = stmt.where(AgentLog.level == level)
        stmt = stmt.order_by(desc(AgentLog.timestamp)).offset(offset).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def count_by_project(
        self, project_id: str, node: str = None, level: str = None
    ) -> int:
        stmt = select(func.count()).where(AgentLog.project_id == project_id)
        if node:
            stmt = stmt.where(AgentLog.node == node)
        if level:
            stmt = stmt.where(AgentLog.level == level)
        result = await self.session.execute(stmt)
        return result.scalar() or 0
