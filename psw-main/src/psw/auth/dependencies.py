from typing import Optional
from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from psw.models.silverbullet_models import User
from psw.repositories.repositories import UserRepository
from psw.auth.jwt_handler import verify_token
from psw.cache.redis_cache import get_cache_manager
from psw.core import AuthenticationError, AuthorizationError

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> User:
    token = credentials.credentials
    payload = verify_token(token)
    if payload is None:
        raise AuthenticationError("Invalid or expired token")

    user_id = payload.get("sub")
    if user_id is None:
        raise AuthenticationError("Invalid token payload")

    cache_manager = await get_cache_manager()
    cached_token = await cache_manager.get_token(int(user_id))
    if cached_token != token:
        raise AuthenticationError("Token is invalidated or has been logged out")

    # 优先用缓存的 user dict（login 时已 set_user），避免每次请求都 read users.json。
    # 缓存不可用 / 缺失时回退到 Silverbullet Repository。
    cached_user = await cache_manager.get_user(int(user_id))
    if cached_user is not None:
        user = User.from_dict(cached_user)
        if not user.is_active:
            raise AuthenticationError("User is inactive")
        return user

    user_repo = UserRepository()
    user_data = await user_repo.get_by_id(int(user_id))
    if user_data is None:
        raise AuthenticationError("User not found")

    user = User.from_dict(user_data)

    if not user.is_active:
        raise AuthenticationError("User is inactive")

    await cache_manager.set_user(int(user_id), user_data)
    return user


async def get_current_superuser(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_superuser:
        raise AuthorizationError("Superuser privileges required")
    return current_user
