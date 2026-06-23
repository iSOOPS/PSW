from pydantic import BaseModel, Field
from typing import Optional, Any, List, Dict


class SystemFileItem(BaseModel):
    path: str
    label: str
    category: str
    description: str


class SystemFileListResponse(BaseModel):
    items: List[SystemFileItem]
    total: int


class SystemFileContentResponse(BaseModel):
    path: str
    label: str
    category: str
    description: str
    size: int
    is_json: bool
    parsed: Optional[Any] = None
    raw_content: str
    parse_error: Optional[str] = None


class SystemFileUpdateRequest(BaseModel):
    raw_content: Optional[str] = Field(
        None, description="原样写入的文本（与 parsed_payload 二选一）"
    )
    parsed_payload: Optional[Any] = Field(
        None, description="结构化 JSON 对象（推荐，自动格式化）"
    )


class SystemFileUpdateResponse(BaseModel):
    path: str
    size: int
    message: str
