"""Agent 日志服务"""
from typing import Sequence, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.agent_log import AgentLog
from src.repositories.log_repo import AgentLogRepository


class LogService:

    def __init__(self, session: AsyncSession):
        self.repo = AgentLogRepository(session)
        self.session = session
        self._buffer: list[dict] = []
        self._flush_threshold = 10

    async def write_log(
        self,
        project_id: str,
        node: str,
        event_type: str,
        content: str,
        level: str = "info",
        metadata: Optional[dict] = None,
    ) -> AgentLog:
        """写入单条日志"""
        log = await self.repo.create(
            project_id=project_id,
            node=node,
            event_type=event_type,
            level=level,
            content=content,
            metadata_json=metadata or {},
        )
        await self.session.commit()
        return log

    async def write_logs_batch(self, logs: list[dict]) -> list[AgentLog]:
        """批量写入日志"""
        created = []
        for log_data in logs:
            log = await self.repo.create(**log_data)
            created.append(log)
        await self.session.commit()
        return created

    def buffer_log(self, log_data: dict):
        """缓冲日志，达到阈值后批量写入"""
        self._buffer.append(log_data)
        if len(self._buffer) >= self._flush_threshold:
            return self._flush_buffer()
        return None

    async def _flush_buffer(self) -> Optional[list[AgentLog]]:
        """刷新缓冲区"""
        if not self._buffer:
            return None
        logs = await self.write_logs_batch(self._buffer)
        self._buffer = []
        return logs

    async def flush(self):
        """手动刷新缓冲区"""
        return await self._flush_buffer()

    async def get_logs(
        self,
        project_id: str,
        node: Optional[str] = None,
        level: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> tuple[Sequence[AgentLog], int]:
        """获取日志列表"""
        logs = await self.repo.list_by_project(
            project_id=project_id,
            node=node,
            level=level,
            limit=limit,
            offset=offset,
        )
        total = await self.repo.count_by_project(
            project_id=project_id,
            node=node,
            level=level,
        )
        return logs, total
