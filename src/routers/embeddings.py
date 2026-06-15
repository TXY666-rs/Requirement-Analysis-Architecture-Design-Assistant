"""Embedding 配置路由 — /api/v2/embeddings"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.auth import get_current_user
from src.core.key_store import key_store
from src.repositories.embedding_config_repo import EmbeddingConfigRepository
from src.schemas.embedding import (
    EmbeddingConfigCreate,
    EmbeddingConfigUpdate,
    EmbeddingConfigResponse,
    EmbeddingTestRequest,
)

router = APIRouter(tags=["Embedding 配置"])


@router.get("/api/v2/embeddings")
async def list_embeddings(
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """获取用户的 embedding 配置列表"""
    repo = EmbeddingConfigRepository(session)
    configs = await repo.list_by_user(user["user_id"])
    return {
        "configs": [
            {
                "id": c.id,
                "name": c.name,
                "provider": c.provider,
                "model_name": c.model_name,
                "base_url": c.base_url,
                "dimensions": c.dimensions,
                "is_active": c.is_active,
                "created_at": str(c.created_at) if c.created_at else None,
            }
            for c in configs
        ]
    }


@router.post("/api/v2/embeddings")
async def create_embedding(
    req: EmbeddingConfigCreate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """创建 embedding 配置"""
    repo = EmbeddingConfigRepository(session)

    # 检查名称唯一性
    existing = await repo.get_by_name(user["user_id"], req.name)
    if existing:
        raise HTTPException(status_code=400, detail="配置名称已存在")

    # 加密 API key
    encrypted_key = key_store.encrypt(req.api_key) if req.api_key else None

    config = await repo.create(
        user_id=user["user_id"],
        name=req.name,
        provider=req.provider,
        model_name=req.model_name,
        api_key=encrypted_key,
        base_url=req.base_url,
        dimensions=req.dimensions,
    )
    await session.commit()

    return {
        "id": config.id,
        "name": config.name,
        "provider": config.provider,
        "model_name": config.model_name,
        "message": "Embedding 配置已创建",
    }


@router.put("/api/v2/embeddings/{config_id}")
async def update_embedding(
    config_id: int,
    req: EmbeddingConfigUpdate,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """更新 embedding 配置"""
    repo = EmbeddingConfigRepository(session)
    config = await repo.get_by_id(config_id)

    if not config or config.user_id != user["user_id"]:
        raise HTTPException(status_code=404, detail="配置不存在")

    update_data = req.model_dump(exclude_unset=True)

    # 加密 API key
    if "api_key" in update_data and update_data["api_key"]:
        update_data["api_key"] = key_store.encrypt(update_data["api_key"])
    elif "api_key" in update_data:
        update_data["api_key"] = None

    for key, value in update_data.items():
        setattr(config, key, value)

    await session.commit()

    return {"message": "配置已更新", "id": config_id}


@router.delete("/api/v2/embeddings/{config_id}")
async def delete_embedding(
    config_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """删除 embedding 配置"""
    repo = EmbeddingConfigRepository(session)
    config = await repo.get_by_id(config_id)

    if not config or config.user_id != user["user_id"]:
        raise HTTPException(status_code=404, detail="配置不存在")

    await repo.delete(config_id)
    await session.commit()

    return {"message": "配置已删除"}


@router.post("/api/v2/embeddings/{config_id}/activate")
async def activate_embedding(
    config_id: int,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """激活指定 embedding 配置（取消其他）"""
    repo = EmbeddingConfigRepository(session)
    config = await repo.activate(config_id, user["user_id"])

    if not config:
        raise HTTPException(status_code=404, detail="配置不存在")

    await session.commit()

    return {"message": "配置已激活", "id": config_id, "name": config.name}


@router.post("/api/v2/embeddings/test")
async def test_embedding(
    req: EmbeddingTestRequest,
    user: dict = Depends(get_current_user),
):
    """测试 embedding 配置连通性"""
    from src.core.embedding_factory import create_embedding

    try:
        embedding = create_embedding(
            provider=req.provider,
            model_name=req.model_name,
            api_key=req.api_key,
            base_url=req.base_url,
            dimensions=req.dimensions,
        )
        # 测试向量化
        result = await embedding.aembed_query("测试文本")
        return {
            "success": True,
            "dimensions": len(result),
            "message": "连接成功",
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "message": "连接失败",
        }
