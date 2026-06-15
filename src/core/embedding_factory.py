"""Embedding 工厂 — 按 provider 创建 LangChain Embedding 实例"""
from typing import Optional
import structlog

logger = structlog.get_logger()


def create_embedding(
    provider: str,
    model_name: str,
    api_key: Optional[str] = None,
    base_url: Optional[str] = None,
    dimensions: Optional[int] = None,
):
    """根据 provider 创建 embedding 实例"""
    provider = provider.lower()

    if provider == "openai":
        from langchain_openai import OpenAIEmbeddings
        kwargs = {"model": model_name}
        if api_key:
            kwargs["openai_api_key"] = api_key
        if base_url:
            kwargs["openai_api_base"] = base_url
        if dimensions:
            kwargs["dimensions"] = dimensions
        return OpenAIEmbeddings(**kwargs)

    elif provider == "azure":
        from langchain_openai import AzureOpenAIEmbeddings
        kwargs = {"model": model_name}
        if api_key:
            kwargs["openai_api_key"] = api_key
        if base_url:
            kwargs["azure_endpoint"] = base_url
        return AzureOpenAIEmbeddings(**kwargs)

    elif provider == "huggingface":
        from langchain_huggingface import HuggingFaceEmbeddings
        return HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )

    else:
        logger.warning(f"未知的 embedding provider: {provider}，回退到 OpenAI")
        from langchain_openai import OpenAIEmbeddings
        return OpenAIEmbeddings(model=model_name)


def create_embedding_from_config(config: dict):
    """从配置字典创建 embedding 实例"""
    return create_embedding(
        provider=config.get("provider", "openai"),
        model_name=config.get("model_name", "text-embedding-3-small"),
        api_key=config.get("api_key"),
        base_url=config.get("base_url"),
        dimensions=config.get("dimensions"),
    )
