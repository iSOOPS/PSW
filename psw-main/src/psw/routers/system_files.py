"""
System Files Router

管理"系统底层数据文件" - 仅 admin 可见可写。

挂载在 /api/v1/system-files：
- GET  /              列出所有白名单文件
- GET  /{path:path}   读取某个文件（已解析 JSON）
- PUT  /{path:path}   写回（带 JSON 校验）
"""

from fastapi import APIRouter, Depends, status
from psw.models.silverbullet_models import User
from psw.schemas.system_files import (
    SystemFileListResponse,
    SystemFileItem,
    SystemFileContentResponse,
    SystemFileUpdateRequest,
    SystemFileUpdateResponse,
)
from psw.services.system_files_service import (
    SystemFilesService,
    SystemFileNotFoundError,
)
from psw.auth.dependencies import get_current_superuser
from psw.core import NotFoundError, ValidationError, ExternalServiceError

router = APIRouter()


@router.get("", response_model=SystemFileListResponse)
async def list_system_files(
    _current_user: User = Depends(get_current_superuser),
):
    service = SystemFilesService()
    items = service.list_files()
    return SystemFileListResponse(
        items=[SystemFileItem(**it) for it in items],
        total=len(items),
    )


@router.get("/{path:path}", response_model=SystemFileContentResponse)
async def read_system_file(
    path: str,
    _current_user: User = Depends(get_current_superuser),
):
    full_path = f"/{path}"
    service = SystemFilesService()
    try:
        data = await service.read_file(full_path)
    except SystemFileNotFoundError as e:
        raise NotFoundError("SystemFile", str(e))
    return SystemFileContentResponse(**data)


@router.put(
    "/{path:path}",
    response_model=SystemFileUpdateResponse,
    status_code=status.HTTP_200_OK,
)
async def write_system_file(
    path: str,
    payload: SystemFileUpdateRequest,
    _current_user: User = Depends(get_current_superuser),
):
    if payload.raw_content is None and payload.parsed_payload is None:
        raise ValidationError(
            "Either raw_content or parsed_payload must be provided"
        )

    full_path = f"/{path}"
    service = SystemFilesService()
    try:
        result = await service.write_file(
            full_path,
            raw_content=payload.raw_content or "",
            parsed_payload=payload.parsed_payload,
        )
    except SystemFileNotFoundError as e:
        raise NotFoundError("SystemFile", str(e))
    except ValueError as e:
        raise ValidationError(str(e))
    except IOError as e:
        raise ExternalServiceError("Silverbullet", str(e))

    return SystemFileUpdateResponse(**result)
