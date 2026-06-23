from pydantic import BaseModel, Field
from typing import Optional, Literal
from datetime import datetime


FileTypeLiteral = Literal["project", "shared", "system"]


class ManifestBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None


class ManifestCreate(ManifestBase):
    file_path: Optional[str] = Field(None, max_length=512)
    content: Optional[str] = None
    # 清单文件分类：project(项目清单) / shared(共享清单) / system(系统清单)
    # 兼容历史：缺省视为 'project'
    file_type: FileTypeLiteral = "project"


class ManifestUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = None
    file_path: Optional[str] = Field(None, max_length=512)
    content: Optional[str] = None
    file_type: Optional[FileTypeLiteral] = None


class ManifestResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    service_id: int
    file_path: Optional[str]
    content: Optional[str]
    file_type: str = "project"
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
