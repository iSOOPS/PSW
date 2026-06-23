from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class ProjectBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128, description="项目英文名（系统唯一标识，英文）")
    name_cn: Optional[str] = Field(None, min_length=1, max_length=128, description="项目中文名（用户展示用，中文）")
    description: Optional[str] = Field(None, description="项目详细描述")
    is_public: bool = Field(False, description="是否设为公共项目（所有登录用户可见）")


class ProjectCreate(ProjectBase):
    pass


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128, description="项目英文名")
    name_cn: Optional[str] = Field(None, min_length=1, max_length=128, description="项目中文名")
    description: Optional[str] = Field(None, description="项目描述")
    is_public: Optional[bool] = Field(None, description="是否公共项目")


class ProjectMemberAdd(BaseModel):
    user_id: int
    role: str = Field(default="member", pattern="^member$")


class ProjectMemberResponse(BaseModel):
    id: int
    user_id: int
    project_id: int
    role: str
    created_at: datetime

    class Config:
        from_attributes = True


class ProjectResponse(BaseModel):
    id: int
    name: str
    name_cn: Optional[str]
    description: Optional[str]
    is_public: bool
    owner_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class ProjectWithMembers(ProjectResponse):
    members: List[ProjectMemberResponse] = []
