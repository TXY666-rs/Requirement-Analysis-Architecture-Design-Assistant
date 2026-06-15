"""Pydantic 请求/响应模型"""
from src.schemas.auth import UserCreate, LoginRequest, TokenResponse
from src.schemas.project import GenerateRequest, GenerateResponse
from src.schemas.knowledge import KnowledgeDocument, KnowledgeSearchRequest
from src.schemas.model_config import (
    ModelConfigCreate, ModelConfigUpdate, ModelConfigResponse,
    RoutingRule, RoutingUpdate, ModelTestRequest,
)
from src.schemas.common import MessageResponse

__all__ = [
    "UserCreate", "LoginRequest", "TokenResponse",
    "GenerateRequest", "GenerateResponse",
    "KnowledgeDocument", "KnowledgeSearchRequest",
    "ModelConfigCreate", "ModelConfigUpdate", "ModelConfigResponse",
    "RoutingRule", "RoutingUpdate", "ModelTestRequest",
    "MessageResponse",
]
