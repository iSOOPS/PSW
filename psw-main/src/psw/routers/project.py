from fastapi import APIRouter, Depends, status
from typing import List
from psw.models.silverbullet_models import User
from psw.schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse,
    ProjectMemberAdd, ProjectMemberResponse
)
from psw.services.project_service import ProjectService
from psw.services.user_service import UserService
from psw.auth.dependencies import get_current_user
from psw.core import NotFoundError, AuthorizationError, ConflictError, ValidationError

router = APIRouter()


async def _require_owner_or_superuser(
    service: ProjectService, project_id: int, current_user: User
) -> None:
    """校验当前用户是项目 owner 或超管；否则抛 AuthorizationError。

    超管豁免让管理员在 owner 失联/移交场景下仍能维护项目。
    """
    if current_user.is_superuser:
        return
    if not await service.is_project_owner(project_id, current_user.id):
        raise AuthorizationError("Only owner or superuser can perform this action")


@router.get("", response_model=List[ProjectResponse])
async def get_projects(
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    return await service.get_user_projects(current_user.id)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    try:
        project = await service.create_project(
            name=project_data.name,
            owner_id=current_user.id,
            description=project_data.description,
            name_cn=project_data.name_cn,
            is_public=project_data.is_public
        )
    except ValueError as e:
        raise ConflictError(str(e))
    return project


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    if not await service.is_project_member(project_id, current_user.id):
        raise AuthorizationError("Not a project member")
    project = await service.get_project_by_id(project_id)
    if not project:
        raise NotFoundError("Project", str(project_id))
    return project


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    project_data: ProjectUpdate,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    await _require_owner_or_superuser(service, project_id, current_user)
    update_data = project_data.model_dump(exclude_unset=True)
    try:
        project = await service.update_project(project_id, **update_data)
    except ValueError as e:
        raise ConflictError(str(e))
    if not project:
        raise NotFoundError("Project", str(project_id))
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: int,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    await _require_owner_or_superuser(service, project_id, current_user)
    if not await service.delete_project(project_id):
        raise NotFoundError("Project", str(project_id))


@router.post("/{project_id}/members", response_model=ProjectMemberResponse, status_code=status.HTTP_201_CREATED)
async def add_project_member(
    project_id: int,
    member_data: ProjectMemberAdd,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    await _require_owner_or_superuser(service, project_id, current_user)

    user_service = UserService()
    if not await user_service.get_user_by_id(member_data.user_id):
        raise NotFoundError("User", str(member_data.user_id))

    try:
        member = await service.add_member(project_id, member_data.user_id, member_data.role)
        return member
    except ValueError as e:
        raise ConflictError(str(e))


@router.delete("/{project_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_project_member(
    project_id: int,
    user_id: int,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    await _require_owner_or_superuser(service, project_id, current_user)
    if current_user.id == user_id:
        raise ValidationError("Cannot remove yourself")
    try:
        removed = await service.remove_member(project_id, user_id)
    except ValueError as e:
        raise ValidationError(str(e))
    if not removed:
        raise NotFoundError("Member", str(user_id))


@router.get("/{project_id}/members", response_model=List[ProjectMemberResponse])
async def get_project_members(
    project_id: int,
    current_user: User = Depends(get_current_user)
):
    service = ProjectService()
    if not await service.is_project_member(project_id, current_user.id):
        raise AuthorizationError("Not a project member")
    return await service.get_project_members(project_id)
