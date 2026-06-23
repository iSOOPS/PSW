from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class UserBase(BaseModel):
    account: str = Field(..., min_length=3, max_length=64)
    username: Optional[str] = Field(None, max_length=128)


class UserCreate(UserBase):
    password: str = Field(..., min_length=6, max_length=128)
    is_superuser: Optional[bool] = Field(False, description="是否设为超管（仅现有超管可创建超管）")


class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, max_length=128)
    password: Optional[str] = Field(None, min_length=6, max_length=128)
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None


class UserResponse(BaseModel):
    id: int
    account: str
    username: Optional[str]
    is_superuser: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class UserLogin(BaseModel):
    account: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Optional[dict] = Field(
        default=None,
        description="登录用户信息（id/account/username/is_superuser/is_active）"
    )
