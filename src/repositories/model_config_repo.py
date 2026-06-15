"""模型配置 Repository"""
from typing import Optional, Sequence

from sqlalchemy import select, delete, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.model_config import ModelConfig, AgentModelRouting
from src.repositories.base import BaseRepository


class ModelConfigRepository(BaseRepository[ModelConfig]):

    def __init__(self, session: AsyncSession):
        super().__init__(ModelConfig, session)

    async def list_by_user(self, user_id: int) -> Sequence[ModelConfig]:
        stmt = (
            select(ModelConfig)
            .where(ModelConfig.user_id == user_id)
            .order_by(desc(ModelConfig.is_default), desc(ModelConfig.created_at))
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_by_id_and_user(self, model_id: int, user_id: int) -> Optional[ModelConfig]:
        stmt = select(ModelConfig).where(
            ModelConfig.id == model_id,
            ModelConfig.user_id == user_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def unset_defaults(self, user_id: int) -> None:
        """取消该用户所有默认模型"""
        from sqlalchemy import update
        stmt = (
            update(ModelConfig)
            .where(ModelConfig.user_id == user_id, ModelConfig.is_default == True)
            .values(is_default=False)
        )
        await self.session.execute(stmt)

    async def delete_by_id_and_user(self, model_id: int, user_id: int) -> bool:
        model = await self.get_by_id_and_user(model_id, user_id)
        if not model:
            return False
        # 先删除路由引用
        await self.delete_routing_by_model(model_id, user_id)
        await self.session.delete(model)
        await self.session.flush()
        return True

    # === 路由规则 ===

    async def get_routing_rules(self, user_id: int) -> Sequence[dict]:
        stmt = (
            select(
                AgentModelRouting.agent_name,
                AgentModelRouting.model_config_id,
                AgentModelRouting.priority,
                ModelConfig.name.label("model_name"),
            )
            .join(ModelConfig, AgentModelRouting.model_config_id == ModelConfig.id)
            .where(AgentModelRouting.user_id == user_id)
            .order_by(AgentModelRouting.agent_name, AgentModelRouting.priority)
        )
        result = await self.session.execute(stmt)
        return [dict(row._mapping) for row in result.all()]

    async def replace_routing_rules(self, user_id: int, rules: list[dict]) -> None:
        """清空并重新插入路由规则"""
        # 清空
        stmt = delete(AgentModelRouting).where(AgentModelRouting.user_id == user_id)
        await self.session.execute(stmt)
        # 插入
        for rule in rules:
            self.session.add(AgentModelRouting(
                user_id=user_id,
                agent_name=rule["agent_name"],
                model_config_id=rule["model_config_id"],
                priority=rule.get("priority", 0),
            ))
        await self.session.flush()

    async def delete_routing_by_model(self, model_id: int, user_id: int) -> None:
        stmt = delete(AgentModelRouting).where(
            AgentModelRouting.model_config_id == model_id,
            AgentModelRouting.user_id == user_id,
        )
        await self.session.execute(stmt)
