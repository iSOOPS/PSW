from fastapi import APIRouter, Depends
from typing import List
from psw.models.silverbullet_models import User, ServiceType
from psw.schemas.service import ServiceCreate, ServiceUpdate, ServiceResponse
from psw.schemas.silverbullet import (
    SilverbulletListFilesResponse,
    SilverbulletReadFileResponse,
    SilverbulletWriteFileRequest,
    SilverbulletWriteFileResponse,
    SilverbulletDeleteFileResponse,
    SilverbulletFileItem,
)
from psw.services.service_service import ServiceService
from psw.services.project_service import ProjectService
from psw.services.silverbullet_service import SilverbulletService
from psw.auth.dependencies import get_current_user
from psw.core import NotFoundError, AuthorizationError, ValidationError, ExternalServiceError

router = APIRouter()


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
        raise AuthorizationError("Only owner can modify services")
    
    return svc


@router.get("/projects/{project_id}/services", response_model=List[ServiceResponse])
async def get_project_services(
    project_id: int,
    current_user: User = Depends(get_current_user)
):
    project_service = ProjectService()
    if not await project_service.is_project_member(project_id, current_user.id):
        raise AuthorizationError("Not a project member")

    service = ServiceService()
    return await service.get_project_services(project_id)


@router.post("/projects/{project_id}/services", response_model=ServiceResponse, status_code=201)
async def create_service(
    project_id: int,
    service_data: ServiceCreate,
    current_user: User = Depends(get_current_user)
):
    project_service = ProjectService()
    if not await project_service.is_project_owner(project_id, current_user.id):
        raise AuthorizationError("Only owner can create services")

    service = ServiceService()
    return await service.create_service(
        name=service_data.name,
        project_id=project_id,
        description=service_data.description,
        service_type=service_data.service_type
    )


@router.get("/services/{service_id}", response_model=ServiceResponse)
async def get_service(
    service_id: int,
    current_user: User = Depends(get_current_user)
):
    svc = await get_service_for_member(service_id, current_user.id)
    return svc


@router.put("/services/{service_id}", response_model=ServiceResponse)
async def update_service(
    service_id: int,
    service_data: ServiceUpdate,
    current_user: User = Depends(get_current_user)
):
    await get_service_for_owner(service_id, current_user.id)
    service = ServiceService()
    update_data = service_data.model_dump(exclude_unset=True)
    return await service.update_service(service_id, **update_data)


@router.delete("/services/{service_id}", status_code=204)
async def delete_service(
    service_id: int,
    current_user: User = Depends(get_current_user)
):
    await get_service_for_owner(service_id, current_user.id)
    service = ServiceService()
    await service.delete_service(service_id)


@router.get("/services/{service_id}/files", response_model=SilverbulletListFilesResponse)
async def list_silverbullet_files(
    service_id: int,
    current_user: User = Depends(get_current_user)
):
    svc = await get_service_for_member(service_id, current_user.id)
    if svc.service_type != ServiceType.SILVERBULLET:
        raise ValidationError(
            "This service does not support file operations. Only silverbullet type services support this."
        )
    
    sb_service = SilverbulletService.get_instance()
    files = await sb_service.list_files()
    file_items = [
        SilverbulletFileItem(
            name=f.get("name", ""),
            path=f.get("path", ""),
            lastModified=f.get("lastModified"),
            created=f.get("created"),
            permission=f.get("permission")
        )
        for f in files
    ]
    return SilverbulletListFilesResponse(files=file_items, total=len(file_items))


@router.get("/services/{service_id}/files/{path:path}", response_model=SilverbulletReadFileResponse)
async def read_silverbullet_file(
    service_id: int,
    path: str,
    current_user: User = Depends(get_current_user)
):
    svc = await get_service_for_member(service_id, current_user.id)
    if svc.service_type != ServiceType.SILVERBULLET:
        raise ValidationError(
            "This service does not support file operations. Only silverbullet type services support this."
        )
    
    sb_service = SilverbulletService.get_instance()
    content = await sb_service.read_file(path)
    if content is None:
        raise NotFoundError("File", path)
    
    return SilverbulletReadFileResponse(path=path, content=content)


@router.post("/services/{service_id}/files", response_model=SilverbulletWriteFileResponse)
async def write_silverbullet_file(
    service_id: int,
    request: SilverbulletWriteFileRequest,
    current_user: User = Depends(get_current_user)
):
    svc = await get_service_for_owner(service_id, current_user.id)
    if svc.service_type != ServiceType.SILVERBULLET:
        raise ValidationError(
            "This service does not support file operations. Only silverbullet type services support this."
        )
    
    sb_service = SilverbulletService.get_instance()
    success = await sb_service.write_file(request.path, request.content)
    if not success:
        raise ExternalServiceError("Silverbullet", f"Failed to write file '{request.path}'")
    
    return SilverbulletWriteFileResponse(success=True, path=request.path, message="File written successfully")


@router.delete("/services/{service_id}/files/{path:path}", response_model=SilverbulletDeleteFileResponse)
async def delete_silverbullet_file(
    service_id: int,
    path: str,
    current_user: User = Depends(get_current_user)
):
    svc = await get_service_for_owner(service_id, current_user.id)
    if svc.service_type != ServiceType.SILVERBULLET:
        raise ValidationError(
            "This service does not support file operations. Only silverbullet type services support this."
        )
    
    sb_service = SilverbulletService.get_instance()
    success = await sb_service.delete_file(path)
    if not success:
        raise NotFoundError("File", f"{path} (or could not be deleted)")
    
    return SilverbulletDeleteFileResponse(success=True, path=path, message="File deleted successfully")
