"""
Silverbullet REST API 的 Pydantic 模型。

对应全局文件管理 API（/api/v1/silverbullet/*），由 routers/silverbullet.py 使用。
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from datetime import datetime


class SilverbulletPingResponse(BaseModel):
    status: bool
    message: Optional[str] = None


class SilverbulletFileItem(BaseModel):
    """
    Silverbullet 文件元数据。

    字段说明（对应 Silverbullet v2 服务端 FileMeta JSON）：
    - name:         文件名（包含子路径，如 'psw-data/users.json'）。Silverbullet
                    v2 服务端的 FileMeta 没有独立的 path 字段，name 字段本身
                    就是文件相对空间根的路径，可直接用于 GET/PUT/DELETE。
    - size:         文件字节数
    - contentType:  MIME 类型
    - lastModified: 最后修改时间（Unix 毫秒时间戳）
    - created:      创建时间（Unix 毫秒时间戳）
    - perm:         'rw' 或 'ro'
    """
    name: str
    path: str = ""
    size: Optional[int] = None
    contentType: Optional[str] = None
    lastModified: Optional[int] = None
    created: Optional[int] = None
    permission: Optional[str] = None


class SilverbulletListFilesResponse(BaseModel):
    files: List[SilverbulletFileItem]
    total: int


class SilverbulletReadFileResponse(BaseModel):
    path: str
    content: str
    lastModified: Optional[int] = None


class SilverbulletWriteFileRequest(BaseModel):
    path: str = Field(..., description="File path (e.g. /notes/test.md)")
    content: str = Field(..., description="File content")
    append: bool = Field(default=False, description="If true, append content to existing file instead of overwriting")


class SilverbulletDeleteFileRequest(BaseModel):
    path: str = Field(..., description="File path to delete")


class SilverbulletWriteFileResponse(BaseModel):
    success: bool
    path: str
    message: Optional[str] = None
    content_size: Optional[int] = Field(default=None, description="Content length in bytes")
    compressed: Optional[bool] = Field(default=None, description="Whether content was gzip compressed during transfer")


class SilverbulletDeleteFileResponse(BaseModel):
    success: bool
    path: str
    message: Optional[str] = None
