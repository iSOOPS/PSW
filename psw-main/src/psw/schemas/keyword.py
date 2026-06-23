"""
=====================================================
关键词（Keyword）相关 Schemas
=====================================================

支持两级作用域：
- scope='global'    全局关键词，所有服务/项目共享
- scope='service'   服务级关键词，覆盖所属 service 下的清单
"""

from typing import Optional, List, Literal
from pydantic import BaseModel, Field
from datetime import datetime


KeywordScopeLiteral = Literal["global", "service"]


class KeywordCreate(BaseModel):
    keyword: str = Field(..., min_length=1, max_length=128)
    scope: KeywordScopeLiteral = "global"
    service_id: Optional[int] = Field(None, description="scope='service' 时必填")
    weight: float = Field(1.0, ge=0.0, le=10.0)
    category: Optional[str] = Field(None, max_length=64)
    description: Optional[str] = Field(None, max_length=512)


class KeywordUpdate(BaseModel):
    keyword: Optional[str] = Field(None, min_length=1, max_length=128)
    weight: Optional[float] = Field(None, ge=0.0, le=10.0)
    category: Optional[str] = Field(None, max_length=64)
    description: Optional[str] = Field(None, max_length=512)


class KeywordResponse(BaseModel):
    id: int
    scope: str
    service_id: Optional[int] = None
    keyword: str
    weight: float
    category: Optional[str] = None
    description: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class KeywordListResponse(BaseModel):
    """关键词列表响应（合并 global + service 级）。"""
    items: List[KeywordResponse]
    total: int
    service_id: Optional[int] = None
