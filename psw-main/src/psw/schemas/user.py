from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


# API Key 最小长度：secrets.token_urlsafe(32) 生成 43 字符，约束不低于 32 以保证强度
API_KEY_MIN_LENGTH = 32


class UserBase(BaseModel):
    account: str = Field(..., min_length=3, max_length=64)
    username: Optional[str] = Field(None, max_length=128)


class UserCreate(UserBase):
    is_superuser: Optional[bool] = Field(False, description="是否设为超管（仅现有超管可创建超管）")


class UserUpdate(BaseModel):
    username: Optional[str] = Field(None, max_length=128)
    api_key: Optional[str] = Field(
        None,
        min_length=API_KEY_MIN_LENGTH,
        description="API Key（可选，重置时传入新值；不传则保持原值）",
    )
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None


class UserResponse(BaseModel):
    id: int
    account: str
    api_key: str
    username: Optional[str]
    is_superuser: bool
    is_active: bool
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class ApiKeyLogin(BaseModel):
    api_key: str = Field(..., min_length=1, description="API Key 认证凭证")


class LoginResponse(BaseModel):
    valid: bool
    user: Optional[UserResponse] = None
