"""认证服务 — 注册/登录/Token"""
from passlib.context import CryptContext
from sqlalchemy.ext.asyncio import AsyncSession

from src.repositories.user_repo import UserRepository
from src.repositories.audit_repo import AuditLogRepository
from src.core.auth import create_token
from src.core.exceptions import ConflictError, AuthenticationError
from src.schemas.auth import UserCreate, LoginRequest, TokenResponse
from src.config import settings


class AuthService:

    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_repo = UserRepository(session)
        self.audit_repo = AuditLogRepository(session)
        self.pwd_context = CryptContext(schemes=["bcrypt"])

    async def register(self, req: UserCreate, ip: str = "") -> TokenResponse:
        existing = await self.user_repo.get_by_username(req.username)
        if existing:
            raise ConflictError(f"用户名 '{req.username}' 已存在")

        hashed = self.pwd_context.hash(req.password)
        user = await self.user_repo.create(
            username=req.username,
            email=req.email,
            password_hash=hashed,
        )

        await self.audit_repo.log(user.id, "register", "/api/v2/auth/register", ip=ip)

        token = create_token(user.id, user.username)
        return TokenResponse(
            access_token=token,
            expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        )

    async def login(self, req: LoginRequest, ip: str = "") -> TokenResponse:
        user = await self.user_repo.get_by_username(req.username)
        if not user or not self.pwd_context.verify(req.password, user.password_hash):
            raise AuthenticationError("用户名或密码错误")

        await self.user_repo.update_last_login(user)
        await self.audit_repo.log(user.id, "login", "/api/v2/auth/login", ip=ip)

        token = create_token(user.id, user.username)
        return TokenResponse(
            access_token=token,
            expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        )
