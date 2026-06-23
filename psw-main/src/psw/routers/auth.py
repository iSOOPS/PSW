from fastapi import APIRouter, Depends
from datetime import timedelta
from pydantic import BaseModel, Field
from psw.models.silverbullet_models import User
from psw.schemas.user import UserLogin, TokenResponse
from psw.services.user_service import UserService
from psw.auth.jwt_handler import create_access_token
from psw.auth.dependencies import get_current_user
from psw.cache.redis_cache import get_cache_manager
from psw.config import settings
from psw.core import AuthenticationError, ValidationError

router = APIRouter()


class ChangePasswordRequest(BaseModel):
    old_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=64)


@router.post("/login", response_model=TokenResponse)
async def login(credentials: UserLogin):
    """
    登录接口。

    响应中除 access_token 外，还在 user 字段返回当前用户信息
    (id / account / username / is_superuser)，便于前端在登录后立即拿到
    admin 标识进行权限分支渲染（无需再发 /auth/me）。
    """
    service = UserService()
    user = await service.authenticate(credentials.account, credentials.password)
    if not user:
        raise AuthenticationError("Invalid account or password")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id), "account": user.account},
        expires_delta=access_token_expires
    )

    # v3.0.1 安全修复：登录响应不再返回 user.password（bcrypt 哈希）
    # 旧版本将哈希塞进响应会导致客户端可离线爆破，与 /auth/me 行为不一致
    # 修复：仅返回非敏感字段；客户端如需 password 重置请走专门接口
    user_payload = {
        "id": user.id,
        "account": user.account,
        "username": user.username,
        "is_superuser": user.is_superuser,
        "is_active": user.is_active,
    }

    cache_manager = await get_cache_manager()
    await cache_manager.set_token(user.id, access_token)
    await cache_manager.set_user(user.id, user_payload)

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=user_payload,
    )


@router.post("/logout")
async def logout(current_user: User = Depends(get_current_user)):
    cache_manager = await get_cache_manager()
    await cache_manager.delete_token(current_user.id)
    await cache_manager.delete_user(current_user.id)
    return {"message": "Logout successful"}


@router.get("/me")
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    return {
        "id": current_user.id,
        "account": current_user.account,
        "username": current_user.username,
        "is_superuser": current_user.is_superuser,
        "is_active": current_user.is_active,
    }


@router.post("/change-password")
async def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_user)
):
    if not UserService.verify_password(request.old_password, current_user.password):
        raise ValidationError("Old password is incorrect", field="old_password")

    try:
        UserService.validate_password_strength(request.new_password)
    except ValueError as e:
        raise ValidationError(str(e), field="new_password")

    service = UserService()
    await service.update_user(
        current_user.id,
        password=request.new_password,
    )

    return {
        "message": "Password changed successfully",
        "status": "ok"
    }
