"""项目记忆 Repository"""
from typing import Optional, Sequence

from sqlalchemy import select, desc, asc, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.project import ProjectMemory
from src.repositories.base import BaseRepository


class ProjectMemoryRepository(BaseRepository[ProjectMemory]):

    def __init__(self, session: AsyncSession):
        super().__init__(ProjectMemory, session)

    async def list_recent(self, limit: int = 50) -> Sequence[ProjectMemory]:
        stmt = select(ProjectMemory).order_by(desc(ProjectMemory.created_at)).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_by_project_id(self, project_id: str) -> Optional[ProjectMemory]:
        stmt = select(ProjectMemory).where(ProjectMemory.project_id == project_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_paginated(
        self,
        user_id: int,
        limit: int = 20,
        offset: int = 0,
        status: str = None,
        search: str = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        include_archived: bool = False,
    ) -> tuple[Sequence[ProjectMemory], int]:
        """分页查询用户的项目列表"""
        stmt = select(ProjectMemory).where(ProjectMemory.user_id == user_id)

        # 排除归档
        if not include_archived:
            stmt = stmt.where(ProjectMemory.is_archived == False)

        # 状态筛选
        if status:
            stmt = stmt.where(ProjectMemory.status == status)

        # 搜索
        if search:
            pattern = f"%{search}%"
            stmt = stmt.where(
                or_(
                    ProjectMemory.project_name.ilike(pattern),
                    ProjectMemory.requirement_summary.ilike(pattern),
                )
            )

        # 总数
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.session.execute(count_stmt)
        total = total_result.scalar() or 0

        # 排序
        order_col = getattr(ProjectMemory, sort_by, ProjectMemory.created_at)
        order_func = desc if sort_order == "desc" else asc
        stmt = stmt.order_by(order_func(order_col))

        # 分页
        stmt = stmt.offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        return result.scalars().all(), total
