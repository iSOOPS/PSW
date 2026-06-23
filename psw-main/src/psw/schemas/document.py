from pydantic import BaseModel, Field
from typing import Optional, List, Literal
from datetime import datetime


FileScopeLiteral = Literal["project", "shared", "system"]


class DocumentBase(BaseModel):
    source_path: Optional[str] = Field(None, max_length=1024)
    storage_path: Optional[str] = Field(None, max_length=1024)
    file_path: Optional[str] = Field(None, max_length=512)
    title: Optional[str] = Field(None, max_length=512)
    tags: Optional[List[str]] = None


class DocumentCreate(DocumentBase):
    content: Optional[str] = None
    # 兼容历史 manifest 工作流：可显式指定 manifest_id
    manifest_id: Optional[int] = None
    # 新增 scope 字段：默认为 'project'，保持与原工作流兼容
    scope: FileScopeLiteral = "project"


class DocumentUpdate(BaseModel):
    source_path: Optional[str] = Field(None, max_length=1024)
    storage_path: Optional[str] = Field(None, max_length=1024)
    file_path: Optional[str] = Field(None, max_length=512)
    title: Optional[str] = Field(None, max_length=512)
    tags: Optional[List[str]] = None
    content: Optional[str] = None


class DocumentResponse(BaseModel):
    id: int
    manifest_id: Optional[int]
    source_path: Optional[str]
    storage_path: Optional[str]
    file_path: Optional[str]
    title: Optional[str]
    tags: Optional[List[str]]
    content_id: Optional[int]
    content: Optional[str]
    owner_id: Optional[int] = None
    scope: str = "project"
    file_type: str = "project"
    is_public_read: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ──────────────────────────────────────────
# MD 文件管理专用 schema
# ──────────────────────────────────────────

class FileManagementCreate(BaseModel):
    """文件管理-创建文件请求体。

    对应场景：
    - scope='project'  → manifest_id 必填（项目文件必须挂在某个清单下）
    - scope='shared'   → manifest_id 选填（共享文件可不挂清单；挂则跟随 shared 清单）
    - scope='system'   → 仅 admin 可用；manifest_id 选填
    """
    name: str = Field(..., min_length=1, max_length=512, description="文件名（不带路径）")
    title: Optional[str] = Field(None, max_length=512)
    content: str = Field("", description="Markdown 内容")
    scope: FileScopeLiteral
    manifest_id: Optional[int] = Field(None, description="项目/共享 scope 必填或选填挂载的清单")
    file_path: Optional[str] = Field(
        None, max_length=512, description="自定义存储路径前缀；缺省按 scope 自动分配"
    )
    tags: Optional[List[str]] = None


class FileManagementUpdate(BaseModel):
    """文件管理-更新文件请求体（仅可修改 name/title/content/tags；scope 不可变更）。"""
    name: Optional[str] = Field(None, min_length=1, max_length=512)
    title: Optional[str] = Field(None, max_length=512)
    content: Optional[str] = None
    tags: Optional[List[str]] = None


class FileManagementListItem(BaseModel):
    """文件管理-列表项（不包含 content，便于分页传输）。"""
    id: int
    name: str
    file_path: str
    scope: str
    file_type: str
    manifest_id: Optional[int] = None
    title: Optional[str] = None
    owner_id: Optional[int] = None
    is_public_read: bool = False
    size: int = 0
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class FileManagementListResponse(BaseModel):
    """文件管理-列表响应。"""
    items: List[FileManagementListItem]
    total: int
    scope: str
