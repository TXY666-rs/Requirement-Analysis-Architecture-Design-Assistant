"""认证路由 — /api/v2/auth"""
from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.auth import create_token, get_current_user
from src.services.auth_service import AuthService
from src.schemas.auth import UserCreate, LoginRequest, TokenResponse
from src.config import settings

router = APIRouter(prefix="/api/v2/auth", tags=["认证"])


@router.post("/register", response_model=TokenResponse)
async def register(
    req: UserCreate,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    service = AuthService(session)
    return await service.register(req, ip=request.client.host)


@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    service = AuthService(session)
    return await service.login(req, ip=request.client.host)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(user: dict = Depends(get_current_user)):
    token = create_token(user["user_id"], user["username"])
    return TokenResponse(
        access_token=token,
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
    )
