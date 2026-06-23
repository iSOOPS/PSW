"""
=====================================================
psw.core — 系统级核心模块
=====================================================

放跨业务模块共享的基础设施：
- exceptions.py   应用异常类（AppError + 子类）
- sanitizers.py   输入清洗（防 SQL 注入/XSS/路径遍历）

未来如有 config / database / security 等系统级模块，也放这里。
"""
from psw.core.exceptions import (
    AppError,
    NotFoundError,
    ValidationError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    RateLimitError,
    ExternalServiceError,
)
from psw.core.sanitizers import Sanitizer

__all__ = [
    "AppError",
    "NotFoundError",
    "ValidationError",
    "AuthenticationError",
    "AuthorizationError",
    "ConflictError",
    "RateLimitError",
    "ExternalServiceError",
    "Sanitizer",
]
