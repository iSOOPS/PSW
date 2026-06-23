"""
File Management Router

MD 文件管理 - 统一管理三类 MD 文件的 HTTP API：

- /api/v1/files                GET  按 scope 列出文件（支持模糊搜索）
- /api/v1/files                POST 创建文件
- /api/v1/files/{document_id}  GET  获取文件详情
- /api/v1/files/{document_id}  PUT  更新文件
- /api/v1/files/{document_id}  DELETE 删除文件

权限：
- project tab : 用户仅能查看/管理自己创建的文件；admin 可见全部
- shared tab  : 用户可查看全部；仅创建者 / admin 可写
- system tab  : 用户只读；admin 读写
"""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from psw.models.silverbullet_models import User, FileScope
from psw.schemas.document import (
    FileManagementCreate,
    FileManagementUpdate,
    FileManagementListResponse,
    FileManagementListItem,
    DocumentResponse,
)
from psw.services.document_service import DocumentService
from psw.auth.dependencies import get_current_user
from psw.core import NotFoundError, AuthorizationError, ValidationError

router = APIRouter()


def _validate_scope(scope: str) -> str:
    if scope not in FileScope.all():
        raise ValidationError(
            f"Invalid scope '{scope}'. Allowed: {FileScope.all()}"
        )
    return scope


@router.get("/files", response_model=FileManagementListResponse)
async def list_files(
    scope: str = Query(..., description="project / shared / system"),
    name: Optional[str] = Query(
        None, description="按文件名/标题模糊搜索（不区分大小写）"
    ),
    content: Optional[str] = Query(
        None, description="按文件内容模糊搜索（不区分大小写）"
    ),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
):
    """
    按 scope 列出文件，叠加权限过滤 + 关键词搜索。

    关键词搜索规则：
    - name    : 命中 title 或 file_path
    - content : 命中 content（基于 document_contents.json 中的文本）
    """
    scope = _validate_scope(scope)

    doc_service = DocumentService()
    result = await doc_service.list_by_scope(
        scope=scope,
        current_user_id=current_user.id,
        is_superuser=current_user.is_superuser,
        name_keyword=name,
        content_keyword=content,
        limit=limit,
        offset=offset,
    )
    return FileManagementListResponse(
        items=[FileManagementListItem(**item) for item in result["items"]],
        total=result["total"],
        scope=result["scope"],
    )


@router.post("/files", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def create_file(
    payload: FileManagementCreate,
    current_user: User = Depends(get_current_user),
):
    """创建 MD 文件。"""
    scope = _validate_scope(payload.scope)

    doc_service = DocumentService()
    try:
        result = await doc_service.create_file(
            name=payload.name,
            content=payload.content,
            scope=scope,
            current_user_id=current_user.id,
            is_superuser=current_user.is_superuser,
            title=payload.title,
            manifest_id=payload.manifest_id,
            file_path=payload.file_path,
            tags=payload.tags,
        )
    except PermissionError as e:
        raise AuthorizationError(str(e))

    return DocumentResponse(**result)


@router.get("/files/{document_id}", response_model=DocumentResponse)
async def get_file(
    document_id: int,
    current_user: User = Depends(get_current_user),
):
    doc_service = DocumentService()
    result = await doc_service.get_file(document_id)
    if not result:
        raise NotFoundError("File", str(document_id))

    # 读权限：项目文件仅 owner 可见；共享/系统全员可见
    if result.get("scope") == "project" and not current_user.is_superuser:
        if result.get("owner_id") != current_user.id:
            raise AuthorizationError("No read access to this file")

    return DocumentResponse(**result)


@router.put("/files/{document_id}", response_model=DocumentResponse)
async def update_file(
    document_id: int,
    payload: FileManagementUpdate,
    current_user: User = Depends(get_current_user),
):
    doc_service = DocumentService()
    try:
        result = await doc_service.update_file(
            document_id=document_id,
            current_user_id=current_user.id,
            is_superuser=current_user.is_superuser,
            name=payload.name,
            title=payload.title,
            content=payload.content,
            tags=payload.tags,
        )
    except PermissionError as e:
        raise AuthorizationError(str(e))

    if not result:
        raise NotFoundError("File", str(document_id))
    return DocumentResponse(**result)


@router.delete("/files/{document_id}", status_code=status.HTTP_200_OK)
async def delete_file(
    document_id: int,
    current_user: User = Depends(get_current_user),
):
    doc_service = DocumentService()
    try:
        ok = await doc_service.delete_file(
            document_id=document_id,
            current_user_id=current_user.id,
            is_superuser=current_user.is_superuser,
        )
    except PermissionError as e:
        raise AuthorizationError(str(e))

    if not ok:
        raise NotFoundError("File", str(document_id))
    return {"message": "File deleted successfully", "id": document_id}
