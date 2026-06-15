"""Embedding 配置 Repository"""
from typing import Sequence, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.embedding_config import EmbeddingConfig
from src.repositories.base import BaseRepository


class EmbeddingConfigRepository(BaseRepository[EmbeddingConfig]):

    def __init__(self, session: AsyncSession):
        super().__init__(EmbeddingConfig, session)

    async def list_by_user(self, user_id: int) -> Sequence[EmbeddingConfig]:
        stmt = select(EmbeddingConfig).where(
            EmbeddingConfig.user_id == user_id
        ).order_by(EmbeddingConfig.created_at.desc())
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_active(self, user_id: int) -> Optional[EmbeddingConfig]:
        stmt = select(EmbeddingConfig).where(
            EmbeddingConfig.user_id == user_id,
            EmbeddingConfig.is_active == True,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_name(self, user_id: int, name: str) -> Optional[EmbeddingConfig]:
        stmt = select(EmbeddingConfig).where(
            EmbeddingConfig.user_id == user_id,
            EmbeddingConfig.name == name,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def deactivate_all(self, user_id: int):
        stmt = update(EmbeddingConfig).where(
            EmbeddingConfig.user_id == user_id,
        ).values(is_active=False)
        await self.session.execute(stmt)

    async def activate(self, config_id: int, user_id: int):
        # 先取消所有激活
        await self.deactivate_all(user_id)
        # 再激活指定配置
        config = await self.get_by_id(config_id)
        if config and config.user_id == user_id:
            config.is_active = True
            await self.session.commit()
            return config
        return None
