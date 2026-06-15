"""审计日志 Repository"""
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.audit_log import AuditLog
from src.repositories.base import BaseRepository


class AuditLogRepository(BaseRepository[AuditLog]):

    def __init__(self, session: AsyncSession):
        super().__init__(AuditLog, session)

    async def log(
        self,
        user_id: int,
        action: str,
        resource: str = "",
        details: dict = None,
        ip: str = "",
    ) -> AuditLog:
        """写入审计日志"""
        return await self.create(
            user_id=user_id,
            action=action,
            resource=resource,
            details=details or {},
            ip_address=ip,
        )
