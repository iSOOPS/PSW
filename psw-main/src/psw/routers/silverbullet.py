"""
Silverbullet REST API 路由 - 全局文件管理

- /api/v1/silverbullet/ping           GET  健康检查
- /api/v1/silverbullet/files          GET  列出所有文件
- /api/v1/silverbullet/files/{path}   GET  读取文件内容
- /api/v1/silverbullet/files          POST 写入/创建文件
- /api/v1/silverbullet/files/{path}   DELETE 删除文件

权限：仅 superuser（admin）可访问 — 直接文件系统操作是高权限操作。
"""

from fastapi import APIRouter, Depends
from typing import List
from psw.models.silverbullet_models import User
from psw.schemas.silverbullet import (
    SilverbulletPingResponse,
    SilverbulletListFilesResponse,
    SilverbulletReadFileResponse,
    SilverbulletWriteFileRequest,
    SilverbulletWriteFileResponse,
    SilverbulletDeleteFileRequest,
    SilverbulletDeleteFileResponse,
    SilverbulletFileItem,
)
from psw.services.silverbullet_service import SilverbulletService
from psw.auth.dependencies import get_current_superuser
from psw.core import NotFoundError, ExternalServiceError

router = APIRouter()


def get_silverbullet_service() -> SilverbulletService:
    return SilverbulletService.get_instance()


@router.get("/silverbullet/ping", response_model=SilverbulletPingResponse)
async def ping_silverbullet(
    current_user: User = Depends(get_current_superuser),
    sb_service: SilverbulletService = Depends(get_silverbullet_service)
):
    success = await sb_service.ping()
    return SilverbulletPingResponse(
        status=success,
        message="Silverbullet is healthy" if success else "Silverbullet is unreachable"
    )


@router.get("/silverbullet/files", response_model=SilverbulletListFilesResponse)
async def list_files(
    current_user: User = Depends(get_current_superuser),
    sb_service: SilverbulletService = Depends(get_silverbullet_service)
):
    """
    列出 Silverbullet 全部文件。

    Silverbullet v2 服务端 FileMeta 字段映射：
    - name         → name（同时作为 path 使用，因 v2 没有独立 path 字段）
    - lastModified → lastModified
    - created      → created
    - perm         → permission（兼容旧 permission 字段）
    - size         → size
    - contentType  → contentType
    """
    files = await sb_service.list_files()
    file_items = []
    for f in files:
        name = f.get("name", "")
        file_items.append(SilverbulletFileItem(
            name=name,
            path=name,
            size=f.get("size"),
            contentType=f.get("contentType"),
            lastModified=f.get("lastModified"),
            created=f.get("created"),
            permission=f.get("perm") or f.get("permission"),
        ))
    return SilverbulletListFilesResponse(files=file_items, total=len(file_items))


@router.get("/silverbullet/files/{path:path}", response_model=SilverbulletReadFileResponse)
async def read_file(
    path: str,
    current_user: User = Depends(get_current_superuser),
    sb_service: SilverbulletService = Depends(get_silverbullet_service)
):
    content = await sb_service.read_file(path)
    if content is None:
        raise NotFoundError("File", path)
    return SilverbulletReadFileResponse(
        path=path,
        content=content
    )


@router.post("/silverbullet/files", response_model=SilverbulletWriteFileResponse)
async def write_file(
    request: SilverbulletWriteFileRequest,
    current_user: User = Depends(get_current_superuser),
    sb_service: SilverbulletService = Depends(get_silverbullet_service)
):
    content_size = len(request.content)

    success = await sb_service.write_file(request.path, request.content)
    if not success:
        raise ExternalServiceError("Silverbullet", message=f"Failed to write file '{request.path}'")

    return SilverbulletWriteFileResponse(
        success=True,
        path=request.path,
        message="File written successfully",
        content_size=content_size,
        compressed=False,
    )


@router.delete("/silverbullet/files/{path:path}", response_model=SilverbulletDeleteFileResponse)
async def delete_file(
    path: str,
    current_user: User = Depends(get_current_superuser),
    sb_service: SilverbulletService = Depends(get_silverbullet_service)
):
    success = await sb_service.delete_file(path)
    if not success:
        raise NotFoundError("File", f"{path} (or could not be deleted)")
    return SilverbulletDeleteFileResponse(
        success=True,
        path=path,
        message="File deleted successfully"
    )
