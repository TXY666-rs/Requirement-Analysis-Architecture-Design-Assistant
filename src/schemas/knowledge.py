"""知识库相关 Schema"""
from pydantic import BaseModel, Field


class KnowledgeDocument(BaseModel):
    content: str = Field(min_length=1, max_length=50000)
    source: str = Field(default="api", max_length=256)
    metadata: dict = Field(default_factory=dict)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    collection: str = Field(default="tech_docs", max_length=64)
    top_k: int = Field(default=5, ge=1, le=20)
