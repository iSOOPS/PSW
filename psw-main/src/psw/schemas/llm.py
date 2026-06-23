"""
=====================================================
LLM 相关的 Pydantic Schemas
=====================================================

- LLMConfigResponse / LLMConfigUpdate：管理后台读写 LLM 配置
- LLMUsageStatsResponse：聚合统计（token 用量 / 调用次数）
- LLMUsageLogResponse：单条使用日志
- DocumentOrganizeRequest / DocumentOrganizeResponse：document simulate 接口
"""

from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field
from datetime import datetime


LLMProviderLiteral = Literal["anthropic", "openai", "openai-compatible"]


class LLMConfigResponse(BaseModel):
    """当前生效的 LLM 配置（敏感字段 api_key 做脱敏）。"""
    provider: str
    model: str
    base_url: Optional[str] = None
    api_key_masked: str = Field("", description="脱敏后的 API Key，仅展示前后 4 位")
    api_key_set: bool = Field(False, description="是否已配置 API Key（不返回值本体）")
    max_tokens: int = 4000
    temperature: float = 0.7
    timeout_seconds: int = 120


class LLMConfigUpdate(BaseModel):
    """admin 写回 LLM 配置。"""
    provider: LLMProviderLiteral = "openai"
    model: str = Field(..., min_length=1, max_length=256)
    base_url: Optional[str] = Field(None, max_length=512)
    api_key: Optional[str] = Field(None, max_length=1024, description="为空则保留现有")
    max_tokens: int = Field(4000, ge=1, le=200000)
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    timeout_seconds: int = Field(120, ge=5, le=3600)


class LLMUsageLogResponse(BaseModel):
    """单条 LLM 使用日志。"""
    id: int
    timestamp: Optional[datetime] = None
    operation: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    user_id: Optional[int] = None
    scope: Optional[str] = None
    scope_id: Optional[int] = None
    duration_ms: int
    status: str
    error: Optional[str] = None


class LLMUsageStatsResponse(BaseModel):
    """聚合统计。"""
    total_calls: int = 0
    ok_calls: int = 0
    error_calls: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    by_model: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    by_operation: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    by_user: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    recent_logs: List[LLMUsageLogResponse] = Field(default_factory=list)


class DocumentOrganizeRequest(BaseModel):
    """
    document.simulate_llm 接口的请求体。
    前端上传 .md 后调用，模型根据"文件名 + 内容 + 关键词"提炼结构化表单，
    供前端回填到"添加文档"弹窗（title / tags / file_path / summary）。
    """
    manifest_id: int = Field(..., description="目标清单 ID（用于取 service 级关键词）")
    file_name: str = Field(..., min_length=1, max_length=512, description="用户上传的 md 文件名")
    content: str = Field("", description="md 全文内容")
    user_id: Optional[int] = Field(None, description="触发调用的用户 ID（写日志用）")


class DocumentOrganizeResponse(BaseModel):
    """
    document.simulate_llm 接口的响应体。
    前端拿到后回填到表单字段。注意 content 不返回（避免重复传输），
    前端直接保留用户上传的原文。
    """
    title: Optional[str] = Field(None, max_length=512, description="提炼的标题")
    tags: List[str] = Field(default_factory=list, description="提炼的标签列表")
    file_path: Optional[str] = Field(None, max_length=512, description="建议的文件路径")
    summary: Optional[str] = Field(None, description="文档摘要（≤300 字）")
    suggested_keywords: List[str] = Field(
        default_factory=list,
        description="从内容中识别到、但尚未在关键词管理中的新词"
    )
    raw_model_output: Optional[str] = Field(
        None, description="LLM 原始输出（用于排查/调试）"
    )
    usage: Optional[Dict[str, Any]] = Field(
        None, description="本次调用的 token 用量 / 耗时"
    )
