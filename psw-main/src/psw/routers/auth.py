"""
认证路由 — 仅管理后台（static/index.html）登录使用。

apiKey 鉴权模式下：
- POST /login：验证 apiKey 有效性，返回用户信息（无 JWT、无 session token）
- GET  /me  ：通过 apiKey header 获取当前用户信息

旧接口已删除：
- POST /logout        （无 session 概念，前端清 localStorage 即可）
- POST /change-password（apiKey 模式无密码）
"""

from fastapi import APIRouter, Depends
from psw.models.silverbullet_models import User
from psw.schemas.user import ApiKeyLogin, LoginResponse, UserResponse
from psw.services.user_service import UserService
from psw.auth.dependencies import get_current_user
from psw.core import AuthenticationError

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
async def login(credentials: ApiKeyLogin):
    """
    登录接口（仅用于管理后台登录）。

    通过 apiKey 验证用户身份，返回用户信息。
    无 JWT、无 session token，客户端后续请求直接携带 apiKey header。
    """
    service = UserService()
    user = await service.authenticate_by_api_key(credentials.api_key)
    if not user:
        raise AuthenticationError("Invalid apiKey")
    return LoginResponse(
        valid=True,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    return current_user
