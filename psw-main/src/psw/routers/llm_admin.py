"""
=====================================================
LLM 管理 REST 路由（仅 admin）
=====================================================

- GET  /admin/llm/config         读取当前生效的 LLM 配置（API Key 脱敏）
- PUT  /admin/llm/config         更新配置（写回 .env，运行时通过 Settings 读取）
- GET  /admin/llm/stats          读取 token 用量 / 调用次数 / 最近 N 条日志
- POST /admin/llm/test            健康检查（发送一个小 prompt 验证连通性）

权限：所有端点都需要 superuser。
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from psw.config import settings
from psw.auth.dependencies import get_current_superuser
from psw.models.silverbullet_models import User
from psw.repositories.repositories import LLMUsageLogRepository
from psw.schemas.llm import (
    LLMConfigResponse,
    LLMConfigUpdate,
    LLMUsageStatsResponse,
    LLMUsageLogResponse,
)
from psw.routers.env_writer import update_env_fields

router = APIRouter()


# ---------- 工具：脱敏 API Key ----------

def _mask_key(key: Optional[str]) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "****"
    return f"{key[:4]}{'*' * max(4, len(key) - 8)}{key[-4:]}"


def _resolve_current_config() -> LLMConfigResponse:
    """从 settings 读取当前生效的 LLM 配置。"""
    return LLMConfigResponse(
        provider=settings.LLM_PROVIDER or "openai",
        model=settings.LLM_MODEL or "gpt-4o",
        base_url=settings.LLM_BASE_URL or settings.DEFAULT_LLM_API_URL,
        api_key_masked=_mask_key(settings.LLM_API_KEY or settings.DEFAULT_LLM_API_KEY),
        api_key_set=bool(settings.LLM_API_KEY or settings.DEFAULT_LLM_API_KEY),
        max_tokens=settings.LLM_MAX_TOKENS or 4000,
        temperature=settings.LLM_TEMPERATURE if settings.LLM_TEMPERATURE is not None else 0.7,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS or 120,
    )


# ---------- 端点 ----------

@router.get("/llm/config", response_model=LLMConfigResponse)
async def get_llm_config(
    current_user: User = Depends(get_current_superuser),
):
    """读取当前 LLM 配置（API Key 脱敏）。"""
    return _resolve_current_config()


@router.put("/llm/config", response_model=LLMConfigResponse)
async def update_llm_config(
    data: LLMConfigUpdate,
    current_user: User = Depends(get_current_superuser),
):
    """
    更新 LLM 配置。
    - 立即写回 .env 文件
    - pydantic-settings 在下次请求时会自动重读（lru_cache 缓存需 clear 才能立即生效，但业务上从下一次请求开始生效）
    """
    updates: dict[str, str] = {
        "LLM_PROVIDER": data.provider,
        "LLM_MODEL": data.model,
        "LLM_MAX_TOKENS": str(data.max_tokens),
        "LLM_TEMPERATURE": str(data.temperature),
        "LLM_TIMEOUT_SECONDS": str(data.timeout_seconds),
    }
    if data.base_url:
        updates["LLM_BASE_URL"] = data.base_url
    if data.api_key:
        updates["LLM_API_KEY"] = data.api_key

    update_env_fields(updates)

    # 让本次进程内 Settings 立即生效（清掉 lru_cache）
    try:
        from psw.config import get_settings
        get_settings.cache_clear()  # type: ignore[attr-defined]
    except Exception:
        pass

    return _resolve_current_config()


@router.get("/llm/stats", response_model=LLMUsageStatsResponse)
async def get_llm_stats(
    recent_limit: int = Query(20, ge=0, le=200),
    current_user: User = Depends(get_current_superuser),
):
    """读取 LLM 用量统计 + 最近 N 条日志。"""
    repo = LLMUsageLogRepository()
    stats = await repo.aggregate_stats()
    recent_logs: list[LLMUsageLogResponse] = []
    if recent_limit > 0:
        records = await repo.get_recent(limit=recent_limit)
        recent_logs = [
            LLMUsageLogResponse(
                id=r.id or 0,
                timestamp=r.timestamp,
                operation=r.operation,
                provider=r.provider,
                model=r.model,
                prompt_tokens=r.prompt_tokens,
                completion_tokens=r.completion_tokens,
                total_tokens=r.total_tokens,
                user_id=r.user_id,
                scope=r.scope,
                scope_id=r.scope_id,
                duration_ms=r.duration_ms,
                status=r.status,
                error=r.error,
            )
            for r in records
        ]
    return LLMUsageStatsResponse(
        total_calls=stats["total_calls"],
        ok_calls=stats["ok_calls"],
        error_calls=stats["error_calls"],
        total_prompt_tokens=stats["total_prompt_tokens"],
        total_completion_tokens=stats["total_completion_tokens"],
        total_tokens=stats["total_tokens"],
        by_model=stats["by_model"],
        by_operation=stats["by_operation"],
        by_user=stats["by_user"],
        recent_logs=recent_logs,
    )


# ---------- 健康检查 ----------

class LLMTestRequest(BaseModel):
    prompt: str = "你好，请用一句话自我介绍。"


class LLMTestResponse(BaseModel):
    ok: bool
    content: str = ""
    error: Optional[str] = None
    usage: Optional[dict] = None
    duration_ms: int = 0
    provider: str = ""
    model: str = ""


@router.post("/llm/test", response_model=LLMTestResponse)
async def test_llm(
    data: LLMTestRequest,
    current_user: User = Depends(get_current_superuser),
):
    """发送一个小 prompt 验证 LLM 连通性，并记入 usage 日志。"""
    from psw.mcp.llm import LLMClient, LLMMessage
    import time

    client = LLMClient.from_settings()
    start = time.perf_counter()
    response = await client.chat(
        messages=[LLMMessage(role="user", content=data.prompt)],
        operation="admin_test",
        user_id=current_user.id,
        scope="admin",
    )
    duration = int((time.perf_counter() - start) * 1000)
    return LLMTestResponse(
        ok=not response.error and bool(response.content),
        content=response.content,
        error=response.error,
        usage=response.usage,
        duration_ms=duration,
        provider=client.provider,
        model=client.model,
    )
