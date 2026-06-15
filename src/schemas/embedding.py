"""Embedding 配置 Schema"""
from typing import Optional
from pydantic import BaseModel, Field


class EmbeddingConfigBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    provider: str = Field(..., pattern="^(openai|azure|huggingface|local)$")
    model_name: str = Field(..., min_length=1, max_length=128)
    base_url: Optional[str] = None
    dimensions: Optional[int] = Field(default=None, ge=1, le=4096)


class EmbeddingConfigCreate(EmbeddingConfigBase):
    api_key: Optional[str] = None


class EmbeddingConfigUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    provider: Optional[str] = Field(default=None, pattern="^(openai|azure|huggingface|local)$")
    model_name: Optional[str] = Field(default=None, min_length=1, max_length=128)
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    dimensions: Optional[int] = Field(default=None, ge=1, le=4096)


class EmbeddingConfigResponse(BaseModel):
    id: int
    name: str
    provider: str
    model_name: str
    base_url: Optional[str]
    dimensions: Optional[int]
    is_active: bool
    created_at: str

    class Config:
        from_attributes = True


class EmbeddingTestRequest(BaseModel):
    provider: str
    model_name: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    dimensions: Optional[int] = None
