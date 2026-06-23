from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class ServiceBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    description: Optional[str] = None
    service_type: int = Field(default=0, ge=0, le=2)  # 0=markdown, 1=memory, 2=silverbullet


class ServiceCreate(ServiceBase):
    pass


class ServiceUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=128)
    description: Optional[str] = None
    service_type: Optional[int] = Field(None, ge=0, le=2)


class ServiceResponse(BaseModel):
    id: int
    name: str
    description: Optional[str]
    service_type: int
    project_id: int
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
