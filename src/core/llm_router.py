"""LLM 模型工厂 — 优先使用 DB 用户模型配置，回退到 .env + 实例缓存 + 连通性测试"""
from __future__ import annotations
from typing import Optional
from dataclasses import dataclass

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
import structlog

from src.core.database import AsyncSessionLocal
from src.core.key_store import key_store

logger = structlog.get_logger()

# 模型实例缓存
# key = "db:uid{user_id}:{task}:{model}:{temperature}:{base_url}" 或 "env:{model}:{temp}"
_model_cache: dict = {}


def invalidate_user_cache(user_id: int) -> int:
    """★ O1 修复：用户修改模型配置后调用，清除该用户的所有缓存项。
    返回清除的数量。供 model_config_service.update/delete 时调用。"""
    prefix = f"db:uid{user_id}:"
    keys_to_remove = [k for k in _model_cache if k.startswith(prefix)]
    for k in keys_to_remove:
        del _model_cache[k]
    if keys_to_remove:
        logger.info("已清除用户模型缓存", user_id=user_id, count=len(keys_to_remove))
    return len(keys_to_remove)


async def _create_model(model_name: str, temperature: float = 0.1,
                        base_url: str = "", api_key: str = "",
                        max_tokens: int = 0):
    """根据模型名自动识别 provider 并创建实例"""
    from src.config import settings
    effective_max_tokens = max_tokens or settings.MODEL_MAX_TOKENS

    if model_name.startswith("claude"):
        kwargs = {
            "model": model_name,
            "temperature": temperature,
            "max_tokens": effective_max_tokens,
            "anthropic_api_key": api_key or settings.ANTHROPIC_API_KEY or "",
        }
        if base_url:
            kwargs["anthropic_api_url"] = base_url
        return ChatAnthropic(**kwargs)

    kwargs = {
        "model": model_name,
        "temperature": temperature,
        "max_tokens": effective_max_tokens,
        "api_key": api_key or settings.OPENAI_API_KEY,
    }
    effective_base_url = base_url or settings.OPENAI_BASE_URL
    if effective_base_url:
        kwargs["base_url"] = effective_base_url
    return ChatOpenAI(**kwargs)


@dataclass
class _Resolved:
    """已解析的模型参数"""
    model_name: str = ""
    temperature: float = 0.1
    base_url: str = ""
    api_key: str = ""
    max_tokens: int = 0


async def _get_user_model_config(user_id: int, task: str = "general") -> Optional[dict]:
    """从 DB 查询用户的模型配置。

    优先级：
    1. agent_model_routing 中匹配 task(agent_name) 的路由规则
    2. is_default=True 的默认模型
    3. 返回 None（回退到 .env 配置）
    """
    try:
        from src.models.model_config import ModelConfig, AgentModelRouting
        from sqlalchemy import select

        async with AsyncSessionLocal() as session:
            # 1. 先查路由规则
            if task and task != "general":
                routing_stmt = (
                    select(ModelConfig)
                    .join(AgentModelRouting, AgentModelRouting.model_config_id == ModelConfig.id)
                    .where(
                        AgentModelRouting.user_id == user_id,
                        AgentModelRouting.agent_name == task,
                    )
                    .order_by(AgentModelRouting.priority.desc())
                    .limit(1)
                )
                result = await session.execute(routing_stmt)
                model = result.scalar_one_or_none()
                if model:
                    return {
                        "model_name": model.model_name,
                        "base_url": model.base_url,
                        "api_key": key_store.decrypt(model.api_key),
                        "max_tokens": model.max_tokens or 0,
                        "temperature": float(model.temperature or 0.1),
                    }

            # 2. 查默认模型
            default_stmt = (
                select(ModelConfig)
                .where(ModelConfig.user_id == user_id, ModelConfig.is_default == True)
                .limit(1)
            )
            result = await session.execute(default_stmt)
            model = result.scalar_one_or_none()
            if model:
                return {
                    "model_name": model.model_name,
                    "base_url": model.base_url,
                    "api_key": key_store.decrypt(model.api_key),
                    "max_tokens": model.max_tokens or 0,
                    "temperature": float(model.temperature or 0.1),
                }
    except Exception as e:
        logger.warning("查询用户模型配置失败，回退到 .env 配置", user_id=user_id, error=str(e))

    return None


async def get_llm(task: str = "general", temperature: Optional[float] = None,
                  user_id: str = ""):
    """获取模型实例。

    优先使用用户在 DB 中配置的模型（is_default 或路由规则），
    无配置时回退到 .env 的 DEFAULT_MODEL。
    """
    from src.config import settings

    resolved = _Resolved()
    config_id = None

    if user_id and user_id.isdigit():
        db_config = await _get_user_model_config(int(user_id), task)
        if db_config:
            resolved.model_name = db_config["model_name"]
            resolved.base_url = db_config["base_url"]
            resolved.api_key = db_config["api_key"]
            resolved.max_tokens = db_config.get("max_tokens", 0)
            resolved.temperature = db_config.get("temperature", settings.MODEL_TEMPERATURE)
            config_id = f"uid{user_id}:{task}"
            logger.debug("使用用户模型配置", user_id=user_id, model=resolved.model_name)

    # 回退到 .env
    if not resolved.model_name:
        resolved.model_name = settings.DEFAULT_MODEL
        config_id = "env"

    # 温度：显式传入 > DB 配置 > .env
    if temperature is not None:
        resolved.temperature = temperature
    elif resolved.temperature == 0:
        resolved.temperature = settings.MODEL_TEMPERATURE

    # 构建缓存 key
    if config_id == "env":
        cache_key = f"env:{resolved.model_name}:{resolved.temperature}"
    else:
        cache_key = f"db:{config_id}:{resolved.model_name}:{resolved.temperature}:{resolved.base_url}"

    if cache_key not in _model_cache:
        _model_cache[cache_key] = await _create_model(
            resolved.model_name,
            resolved.temperature,
            resolved.base_url,
            resolved.api_key,
            resolved.max_tokens,
        )
    return _model_cache[cache_key]


async def test_connection(base_url: str, api_key: str, model_name: str) -> dict:
    """测试模型连通性（供模型配置 UI 使用）"""
    import time
    try:
        model = await _create_model(model_name, base_url=base_url, api_key=api_key)
        start = time.monotonic()
        response = await model.ainvoke("Say hello in one word.")
        latency = (time.monotonic() - start) * 1000
        return {
            "success": True,
            "latency_ms": round(latency, 1),
            "response_preview": response.content[:100],
        }
    except Exception as e:
        return {"success": False, "error": str(e)[:200]}


def get_metrics() -> dict:
    """基础指标（供 admin 端点使用）"""
    return {
        "cached_models": list(_model_cache.keys()),
    }


# 兼容旧接口
def get_router():
    import types
    return types.SimpleNamespace(
        test_connection=test_connection,
        get_metrics=get_metrics,
    )
