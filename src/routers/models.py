"""模型配置路由 — /api/v2/models"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.auth import get_current_user
from src.services.model_config_service import ModelConfigService
from src.schemas.model_config import (
    ModelConfigCreate, ModelConfigUpdate, ModelConfigResponse,
    RoutingUpdate, ModelTestRequest,
)

router = APIRouter(prefix="/api/v2/models", tags=["模型配置"])


@router.get("")
async def list_models(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    models = await service.list_models(user["user_id"])
    return {"models": [m.model_dump() for m in models]}


@router.post("", response_model=ModelConfigResponse)
async def create_model(
    req: ModelConfigCreate,
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    return await service.create_model(req, user["user_id"], ip=request.client.host)


@router.put("/{model_id}", response_model=ModelConfigResponse)
async def update_model(
    model_id: int,
    req: ModelConfigUpdate,
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    return await service.update_model(model_id, req, user["user_id"], ip=request.client.host)


@router.put("/{model_id}/set-default")
async def set_default_model(
    model_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    return await service.set_default_model(model_id, user["user_id"])


@router.delete("/{model_id}")
async def delete_model(
    model_id: int,
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    await service.delete_model(model_id, user["user_id"], ip=request.client.host)
    return {"status": "ok", "deleted": model_id}


@router.get("/routing")
async def get_routing(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    rules = await service.get_routing_rules(user["user_id"])
    return {"rules": rules}


@router.put("/routing")
async def update_routing(
    req: RoutingUpdate,
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    rules_dicts = [r.model_dump() for r in req.rules]
    count = await service.update_routing_rules(user["user_id"], rules_dicts, ip=request.client.host)
    return {"status": "ok", "rules_count": count}


@router.post("/test")
async def test_model_direct(
    req: ModelTestRequest,
    user: dict = Depends(get_current_user),
):
    from src.core.llm_router import get_router
    router = get_router()
    return await router.test_connection(
        base_url=req.base_url,
        api_key=req.api_key,
        model_name=req.model_name,
    )


@router.post("/{model_id}/test")
async def test_model(
    model_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    service = ModelConfigService(session)
    model_info = await service.get_model_for_test(model_id, user["user_id"])

    from src.core.llm_router import get_router
    router = get_router()
    return await router.test_connection(**model_info)
