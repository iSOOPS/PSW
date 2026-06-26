"""
鉴权依赖 — apiKey header 校验。

所有 REST API 端点通过 Depends(get_current_user) 或 Depends(get_current_superuser)
获取当前用户。MCP 工具通过 mcp/tools.py 的 _require_user(api_key) 走同一套逻辑。
"""

from fastapi import Depends
from fastapi.security import APIKeyHeader
from psw.models.silverbullet_models import User
from psw.services.user_service import UserService
from psw.core import AuthenticationError, AuthorizationError

# HTTP header 名：apiKey（小驼峰，与用户需求一致）
api_key_header = APIKeyHeader(name="apiKey", auto_error=False)


async def get_current_user(api_key: str = Depends(api_key_header)) -> User:
    """
    从 HTTP header `apiKey` 提取 key，校验并返回 User。

    Raises:
        AuthenticationError: header 缺失 / key 无效 / 用户已停用
    """
    if not api_key:
        raise AuthenticationError("apiKey header is required")
    service = UserService()
    user = await service.authenticate_by_api_key(api_key)
    if user is None:
        raise AuthenticationError("Invalid or inactive apiKey")
    return user


async def get_current_superuser(current_user: User = Depends(get_current_user)) -> User:
    """
    在 get_current_user 基础上额外校验 is_superuser。

    Raises:
        AuthorizationError: 非超级管理员
    """
    if not current_user.is_superuser:
        raise AuthorizationError("Superuser privileges required")
    return current_user
