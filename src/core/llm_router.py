"""LLM 模型工厂 — 按模型名自动识别 provider + 实例缓存 + 连通性测试"""
from __future__ import annotations
from typing import Optional

from langchain_openai import ChatOpenAI
from langchain_anthropic import ChatAnthropic
import structlog

logger = structlog.get_logger()

# 模型实例缓存
_model_cache: dict = {}


def _create_model(model_name: str, temperature: float = 0.1,
                  base_url: str = "", api_key: str = ""):
    """根据模型名自动识别 provider 并创建实例"""
    from src.config import settings

    if model_name.startswith("claude"):
        kwargs = {
            "model": model_name,
            "temperature": temperature,
            "max_tokens": settings.MODEL_MAX_TOKENS,
            "anthropic_api_key": api_key or settings.ANTHROPIC_API_KEY or "",
        }
        if base_url:
            kwargs["anthropic_api_url"] = base_url
        return ChatAnthropic(**kwargs)

    kwargs = {
        "model": model_name,
        "temperature": temperature,
        "max_tokens": settings.MODEL_MAX_TOKENS,
        "api_key": api_key or settings.OPENAI_API_KEY,
    }
    effective_base_url = base_url or settings.OPENAI_BASE_URL
    if effective_base_url:
        kwargs["base_url"] = effective_base_url
    return ChatOpenAI(**kwargs)


def get_llm(task: str = "general", temperature: Optional[float] = None):
    """获取默认模型实例（所有任务共用同一模型）"""
    from src.config import settings
    model_name = settings.DEFAULT_MODEL
    temp = temperature if temperature is not None else settings.MODEL_TEMPERATURE

    cache_key = f"{model_name}:{temp}"
    if cache_key not in _model_cache:
        _model_cache[cache_key] = _create_model(model_name, temp)
    return _model_cache[cache_key]


async def test_connection(base_url: str, api_key: str, model_name: str) -> dict:
    """测试模型连通性（供模型配置 UI 使用）"""
    import time
    try:
        model = _create_model(model_name, base_url=base_url, api_key=api_key)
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
