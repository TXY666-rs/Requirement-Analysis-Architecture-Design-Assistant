"""模型配置相关 Schema"""
from typing import Literal, Optional
from pydantic import BaseModel, Field


class ModelConfigCreate(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    provider: Literal["openai", "anthropic", "custom"] = "openai"
    base_url: str = Field(max_length=512)
    api_key: str = Field(min_length=1, max_length=512)
    model_name: str = Field(min_length=1, max_length=128)
    max_tokens: int = Field(default=8192, ge=256, le=128000)
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    is_default: bool = False


class ModelConfigUpdate(BaseModel):
    name: Optional[str] = Field(default=None, max_length=64)
    provider: Optional[Literal["openai", "anthropic", "custom"]] = None
    base_url: Optional[str] = Field(default=None, max_length=512)
    api_key: Optional[str] = Field(default=None, max_length=512)
    model_name: Optional[str] = Field(default=None, max_length=128)
    max_tokens: Optional[int] = Field(default=None, ge=256, le=128000)
    temperature: Optional[float] = Field(default=None, ge=0.0, le=2.0)
    is_default: Optional[bool] = None


class ModelConfigResponse(BaseModel):
    id: int
    name: str
    provider: str
    base_url: str
    model_name: str
    max_tokens: int
    temperature: float
    is_default: bool
    created_at: str


class RoutingRule(BaseModel):
    agent_name: str
    model_config_id: int
    priority: int = 0


class RoutingUpdate(BaseModel):
    rules: list[RoutingRule]


class ModelTestRequest(BaseModel):
    base_url: str = Field(max_length=512)
    api_key: str = Field(min_length=1, max_length=512)
    model_name: str = Field(min_length=1, max_length=128)
