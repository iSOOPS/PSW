"""
=====================================================
应用异常类（核心层）
=====================================================

放在 psw.core/ 而非历史遗留的 psw.shared/：
- "shared" 不描述内容，社区共识认为这是命名失败
- "core" 更准确——异常类是系统级基础设施，跨所有模块共享

从原 psw/middleware/exception_handler.py 拆分出来：
- 异常类 → core/exceptions.py
- 异常 handler 函数 → middleware/exception_handler.py
"""

import logging
from typing import Optional


logger = logging.getLogger("psw.error")


class AppError(Exception):
    """应用基础异常"""

    def __init__(
        self,
        message: str = "Internal server error",
        code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: Optional[dict] = None,
    ):
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)

    def to_dict(self) -> dict:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            }
        }


class NotFoundError(AppError):
    """资源不存在"""

    def __init__(self, resource: str = "Resource", resource_id: str = None):
        detail = f"{resource} not found"
        if resource_id:
            detail += f": {resource_id}"

        super().__init__(
            message=detail,
            code=f"{resource.upper()}_NOT_FOUND",
            status_code=404,
        )


class ValidationError(AppError):
    """验证错误"""

    def __init__(self, message: str = "Validation failed", field: str = None, details: dict = None):
        error_details: dict = {"field": field} if field else {}
        if details:
            error_details.update(details)

        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=422,
            details=error_details,
        )


class AuthenticationError(AppError):
    """认证失败"""

    def __init__(self, message: str = "Authentication failed"):
        super().__init__(
            message=message,
            code="AUTH_FAILED",
            status_code=401,
        )


class AuthorizationError(AppError):
    """授权失败"""

    def __init__(self, message: str = "Permission denied", details: dict = None):
        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=403,
            details=details,
        )


class ConflictError(AppError):
    """资源冲突"""

    def __init__(self, message: str = "Resource conflict"):
        super().__init__(
            message=message,
            code="CONFLICT",
            status_code=409,
        )


class RateLimitError(AppError):
    """速率限制"""

    def __init__(self, message: str = "Too many requests", retry_after: int = 60):
        super().__init__(
            message=message,
            code="RATE_LIMITED",
            status_code=429,
            details={"retry_after": retry_after},
        )


class ExternalServiceError(AppError):
    """外部服务调用失败"""

    def __init__(
        self,
        service: str = "External service",
        message: str = "Service call failed",
        original_error: str = None,
    ):
        details = {"service": service}
        if original_error:
            details["original_error"] = original_error

        super().__init__(
            message=f"{service}: {message}",
            code="EXTERNAL_SERVICE_ERROR",
            status_code=502,
            details=details,
        )


__all__ = [
    "AppError",
    "NotFoundError",
    "ValidationError",
    "AuthenticationError",
    "AuthorizationError",
    "ConflictError",
    "RateLimitError",
    "ExternalServiceError",
]
