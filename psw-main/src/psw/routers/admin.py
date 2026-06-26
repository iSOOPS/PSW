from fastapi import APIRouter, Depends
from typing import List
from psw.models.silverbullet_models import User
from psw.schemas.user import UserCreate, UserUpdate, UserResponse
from psw.services.user_service import UserService
from psw.auth.dependencies import get_current_superuser
from psw.core import NotFoundError, ConflictError, ValidationError

router = APIRouter()


@router.get("/users", response_model=List[UserResponse])
async def get_users(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_superuser)
):
    service = UserService()
    return await service.get_users(skip=skip, limit=limit)


@router.post("/users", response_model=UserResponse, status_code=201)
async def create_user(
    user_data: UserCreate,
    current_user: User = Depends(get_current_superuser)
):
    service = UserService()
    try:
        user = await service.create_user(
            account=user_data.account,
            username=user_data.username,
            is_superuser=user_data.is_superuser or False,
        )
        return user
    except ValueError as e:
        raise ConflictError(str(e))


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    current_user: User = Depends(get_current_superuser)
):
    service = UserService()
    user = await service.get_user_by_id(user_id)
    if not user:
        raise NotFoundError("User", str(user_id))
    return user


@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    user_data: UserUpdate,
    current_user: User = Depends(get_current_superuser)
):
    service = UserService()
    update_data = user_data.model_dump(exclude_unset=True)
    user = await service.update_user(user_id, **update_data)
    if not user:
        raise NotFoundError("User", str(user_id))
    return user


@router.delete("/users/{user_id}", status_code=204)
async def delete_user(
    user_id: int,
    current_user: User = Depends(get_current_superuser)
):
    if current_user.id == user_id:
        raise ValidationError("Cannot delete yourself")
    
    service = UserService()
    if not await service.delete_user(user_id):
        raise NotFoundError("User", str(user_id))


@router.post("/users/{user_id}/regenerate-api-key")
async def regenerate_api_key(
    user_id: int,
    current_user: User = Depends(get_current_superuser)
):
    service = UserService()
    new_key = await service.regenerate_api_key(user_id)
    if new_key is None:
        raise NotFoundError("User", str(user_id))
    return {"api_key": new_key}
