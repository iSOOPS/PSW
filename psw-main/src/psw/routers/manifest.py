from fastapi import APIRouter, Depends, status
from typing import List
from psw.models.silverbullet_models import User
from psw.schemas.manifest import ManifestCreate, ManifestUpdate, ManifestResponse
from psw.services.manifest_service import ManifestService
from psw.services.service_service import ServiceService
from psw.services.project_service import ProjectService
from psw.auth.dependencies import get_current_user
from psw.core import NotFoundError, AuthorizationError, ValidationError

router = APIRouter()

# 公共权限依赖 — 供 document 等其他 router 复用
__all__ = [
    "router",
    "get_service_for_member",
    "get_service_for_owner",
    "get_manifest_for_member",
    "get_manifest_for_owner",
]


async def get_service_for_member(service_id: int, user_id: int):
    service_service = ServiceService()
    svc = await service_service.get_service_by_id(service_id)
    if not svc:
        raise NotFoundError("Service", str(service_id))

    project_service = ProjectService()
    if not await project_service.is_project_member(svc.project_id, user_id):
        raise AuthorizationError("Not a project member")
    return svc


async def get_service_for_owner(service_id: int, user_id: int):
    svc = await get_service_for_member(service_id, user_id)
    project_service = ProjectService()
    if not await project_service.is_project_owner(svc.project_id, user_id):
        raise AuthorizationError("Only owner can modify manifests")
    return svc


async def get_manifest_for_member(manifest_id: int, user_id: int):
    manifest_service = ManifestService()
    manifest = await manifest_service.get_manifest_by_id(manifest_id)
    if not manifest:
        raise NotFoundError("Manifest", str(manifest_id))

    svc = await get_service_for_member(manifest.service_id, user_id)
    return manifest, svc


async def get_manifest_for_owner(manifest_id: int, user_id: int):
    manifest, svc = await get_manifest_for_member(manifest_id, user_id)
    project_service = ProjectService()
    if not await project_service.is_project_owner(svc.project_id, user_id):
        raise AuthorizationError("Only owner can modify manifests")
    return manifest, svc


@router.get("/services/{service_id}/manifests", response_model=List[ManifestResponse])
async def get_service_manifests(
    service_id: int,
    current_user: User = Depends(get_current_user)
):
    await get_service_for_member(service_id, current_user.id)
    manifest_service = ManifestService()
    return await manifest_service.get_service_manifests(service_id)


@router.post("/services/{service_id}/manifests", response_model=ManifestResponse, status_code=status.HTTP_201_CREATED)
async def create_manifest(
    service_id: int,
    manifest_data: ManifestCreate,
    current_user: User = Depends(get_current_user)
):
    """
    创建清单。

    file_type 语义：
    - 'project' (缺省): 项目清单，仅 service 所属项目 owner 可创建
    - 'shared':         共享清单，仅 admin 可创建 (供全员只读)
    - 'system':         系统清单，仅 admin 可创建
    """
    await get_service_for_owner(service_id, current_user.id)

    file_type = manifest_data.file_type or "project"
    if file_type in ("shared", "system") and not current_user.is_superuser:
        raise AuthorizationError(
            f"Only admin can create '{file_type}' manifests"
        )

    manifest_service = ManifestService()
    try:
        return await manifest_service.create_manifest(
            name=manifest_data.name,
            service_id=service_id,
            description=manifest_data.description,
            file_path=manifest_data.file_path,
            content=manifest_data.content,
            file_type=file_type,
        )
    except ValueError as e:
        raise ValidationError(str(e))


@router.get("/manifests/{manifest_id}", response_model=ManifestResponse)
async def get_manifest(
    manifest_id: int,
    current_user: User = Depends(get_current_user)
):
    manifest, _ = await get_manifest_for_member(manifest_id, current_user.id)
    return manifest


@router.put("/manifests/{manifest_id}", response_model=ManifestResponse)
async def update_manifest(
    manifest_id: int,
    manifest_data: ManifestUpdate,
    current_user: User = Depends(get_current_user)
):
    await get_manifest_for_owner(manifest_id, current_user.id)

    update_data = manifest_data.model_dump(exclude_unset=True)
    if (
        "file_type" in update_data
        and update_data["file_type"] in ("shared", "system")
        and not current_user.is_superuser
    ):
        raise AuthorizationError(
            f"Only admin can change file_type to '{update_data['file_type']}'"
        )

    manifest_service = ManifestService()
    try:
        return await manifest_service.update_manifest(manifest_id, **update_data)
    except ValueError as e:
        raise ValidationError(str(e))


@router.delete("/manifests/{manifest_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_manifest(
    manifest_id: int,
    current_user: User = Depends(get_current_user)
):
    await get_manifest_for_owner(manifest_id, current_user.id)
    manifest_service = ManifestService()
    await manifest_service.delete_manifest(manifest_id)
