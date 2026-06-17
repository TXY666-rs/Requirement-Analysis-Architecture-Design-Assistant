"""模型配置服务"""
from sqlalchemy.ext.asyncio import AsyncSession

from src.repositories.model_config_repo import ModelConfigRepository
from src.repositories.audit_repo import AuditLogRepository
from src.core.key_store import key_store
from src.core.exceptions import NotFoundError, ConflictError
from src.schemas.model_config import (
    ModelConfigCreate, ModelConfigUpdate, ModelConfigResponse,
)
from src.models.model_config import ModelConfig


class ModelConfigService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repo = ModelConfigRepository(session)
        self.audit_repo = AuditLogRepository(session)

    async def list_models(self, user_id: int) -> list[ModelConfigResponse]:
        models = await self.repo.list_by_user(user_id)
        return [self._to_response(m) for m in models]

    async def create_model(
        self, req: ModelConfigCreate, user_id: int, ip: str = ""
    ) -> ModelConfigResponse:
        encrypted_key = key_store.encrypt(req.api_key)

        if req.is_default:
            await self.repo.unset_defaults(user_id)

        try:
            model = await self.repo.create(
                user_id=user_id,
                name=req.name,
                provider=req.provider,
                base_url=req.base_url,
                api_key=encrypted_key,
                model_name=req.model_name,
                max_tokens=req.max_tokens,
                temperature=req.temperature,
                is_default=req.is_default,
            )
        except Exception as e:
            if "unique" in str(e).lower() or "duplicate" in str(e).lower():
                raise ConflictError(f"模型配置名称 '{req.name}' 已存在")
            raise

        await self.audit_repo.log(
            user_id, "model_create", "/api/v2/models",
            details={"name": req.name, "model": req.model_name},
            ip=ip,
        )

        return self._to_response(model)

    async def update_model(
        self, model_id: int, req: ModelConfigUpdate, user_id: int, ip: str = ""
    ) -> ModelConfigResponse:
        model = await self.repo.get_by_id_and_user(model_id, user_id)
        if not model:
            raise NotFoundError("模型配置")

        update_data = req.model_dump(exclude_unset=True)
        if not update_data:
            return self._to_response(model)

        # 处理 api_key 加密
        if "api_key" in update_data and update_data["api_key"] is not None:
            update_data["api_key"] = key_store.encrypt(update_data["api_key"])

        # 处理默认模型
        if update_data.get("is_default"):
            await self.repo.unset_defaults(user_id)

        for key, value in update_data.items():
            if value is not None:
                setattr(model, key, value)

        await self.session.flush()
        await self.session.refresh(model)

        # ★ O1 修复：用户修改模型配置后，清除该用户的 LLM 缓存实例，
        # 否则旧的 base_url/api_key 仍被复用，需要重启服务才生效。
        try:
            from src.core.llm_router import invalidate_user_cache
            invalidate_user_cache(user_id)
        except Exception:
            pass

        return self._to_response(model)

    async def set_default_model(self, model_id: int, user_id: int) -> dict:
        """将指定模型设为用户默认（清除其他默认）"""
        model = await self.repo.get_by_id_and_user(model_id, user_id)
        if not model:
            raise NotFoundError("模型配置")

        await self.repo.unset_defaults(user_id)
        model.is_default = True
        await self.session.flush()
        await self.session.refresh(model)

        try:
            from src.core.llm_router import invalidate_user_cache
            invalidate_user_cache(user_id)
        except Exception:
            pass

        return {"status": "ok", "default_model_id": model_id, "model_name": model.model_name}

    async def delete_model(self, model_id: int, user_id: int, ip: str = "") -> None:
        deleted = await self.repo.delete_by_id_and_user(model_id, user_id)
        if not deleted:
            raise NotFoundError("模型配置")

        # ★ O1 修复：删除模型配置时也清除缓存
        try:
            from src.core.llm_router import invalidate_user_cache
            invalidate_user_cache(user_id)
        except Exception:
            pass

        await self.audit_repo.log(
            user_id, "model_delete", f"/api/v2/models/{model_id}",
            ip=ip,
        )

    async def get_routing_rules(self, user_id: int) -> list[dict]:
        return await self.repo.get_routing_rules(user_id)

    async def update_routing_rules(
        self, user_id: int, rules: list[dict], ip: str = ""
    ) -> int:
        await self.repo.replace_routing_rules(user_id, rules)
        await self.audit_repo.log(
            user_id, "routing_update", "/api/v2/models/routing",
            details={"rules_count": len(rules)},
            ip=ip,
        )
        return len(rules)

    async def get_model_for_test(self, model_id: int, user_id: int) -> dict:
        model = await self.repo.get_by_id_and_user(model_id, user_id)
        if not model:
            raise NotFoundError("模型配置")
        return {
            "base_url": model.base_url,
            "api_key": key_store.decrypt(model.api_key),
            "model_name": model.model_name,
        }

    @staticmethod
    def _to_response(model: ModelConfig) -> ModelConfigResponse:
        return ModelConfigResponse(
            id=model.id,
            name=model.name,
            provider=model.provider,
            base_url=model.base_url,
            model_name=model.model_name,
            max_tokens=model.max_tokens,
            temperature=float(model.temperature),
            is_default=model.is_default,
            created_at=str(model.created_at) if model.created_at else "",
        )
