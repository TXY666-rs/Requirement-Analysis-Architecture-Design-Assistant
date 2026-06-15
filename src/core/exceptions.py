"""自定义异常体系 — 统一 HTTP 错误响应格式"""
from fastapi import HTTPException


class AppException(HTTPException):
    """应用基础异常"""

    def __init__(self, status_code: int, detail: str, error_code: str = ""):
        super().__init__(status_code=status_code, detail=detail)
        self.error_code = error_code


class AuthenticationError(AppException):
    def __init__(self, detail: str = "认证失败"):
        super().__init__(401, detail, "AUTH_FAILED")


class AuthorizationError(AppException):
    def __init__(self, detail: str = "权限不足"):
        super().__init__(403, detail, "FORBIDDEN")


class NotFoundError(AppException):
    def __init__(self, resource: str = "资源"):
        super().__init__(404, f"{resource}不存在", "NOT_FOUND")


class ConflictError(AppException):
    def __init__(self, detail: str = "资源冲突"):
        super().__init__(409, detail, "CONFLICT")


class RateLimitError(AppException):
    def __init__(self, detail: str = "请求过于频繁"):
        super().__init__(429, detail, "RATE_LIMITED")


class LLMServiceError(AppException):
    """LLM 服务调用失败"""

    def __init__(self, detail: str = "LLM 服务不可用"):
        super().__init__(503, detail, "LLM_UNAVAILABLE")


