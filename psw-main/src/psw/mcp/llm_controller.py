"""
=====================================================
LLM 统一控制器（v2）
=====================================================

设计目标：
1. 统一的"模型无关"抽象 — 内部用 langchain-core 的 BaseChatModel，
   支持 Anthropic / OpenAI / OpenAI-兼容（如 vLLM、Ollama、OneAPI、DeepSeek 等）。
2. 配置驱动 — 通过 .env / Settings 注入，不在业务代码里硬编码。
3. 自动 Token 计量 — 每次调用都把 prompt/completion/total tokens 写入
   LLMUsageLog 仓库（独立 JSON 存储），admin UI 可直接统计展示。
4. 向后兼容 — 暴露同名 LLMClient/LLMConfig/LLMMessage/LLMResponse 类，
   旧代码 (tools.py / context.py) 不用改即可继续工作。

LangChain 选型：
- langchain-core      BaseChatModel、AIMessage、ChatPromptTemplate
- langchain-anthropic ChatAnthropic
- langchain-openai    ChatOpenAI (支持 base_url 参数，可对接任意 OpenAI 协议端点)
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional, Sequence, Union

from pydantic import BaseModel, Field

from psw.config import settings
from psw.models.silverbullet_models import LLMUsageLog
from psw.repositories.repositories import LLMUsageLogRepository

logger = logging.getLogger(__name__)


# ==================== 兼容层：旧 LLMConfig ====================

class LLMConfig(BaseModel):
    """
    LLM 配置模型（兼容旧 API）。
    v2 起推荐使用 Settings.LLM_* 全局字段；本类仍支持手工覆盖。
    """
    provider: str = "openai"  # anthropic | openai | openai-compatible
    api_url: Optional[str] = None
    api_key: Optional[str] = None
    model: str = "gpt-4o"
    base_url: Optional[str] = None
    max_tokens: int = 4000
    temperature: float = 0.7
    timeout_seconds: int = 120

    def resolved_api_url(self) -> Optional[str]:
        """优先 api_url（旧字段），回退 base_url。"""
        return self.api_url or self.base_url


class LLMMessage(BaseModel):
    """LLM 消息模型（兼容旧 API）。"""
    role: str  # "system" | "user" | "assistant"
    content: str


class LLMResponse(BaseModel):
    """LLM 响应模型（兼容旧 API）。"""
    content: str
    finish_reason: Optional[str] = None
    usage: Optional[Dict[str, int]] = None
    error: Optional[str] = None


# ==================== 核心：LLM 客户端 ====================

class LLMClient:
    """
    LLM 统一客户端 — 内部委托给 LangChain ChatModel。

    用法：
        client = LLMClient.from_settings()        # 从全局 env 读取
        client = LLMClient(provider='openai', api_key='sk-xxx', model='gpt-4o')
        client = LLMClient.from_config(LLMConfig(...))

        resp = await client.chat([LLMMessage('user', 'hi')])
        print(resp.content)

    旧代码里的 `client.api_url` / `client.api_key` 属性继续可读，类型为 str|None。
    """

    def __init__(
        self,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        api_url: Optional[str] = None,  # 兼容旧字段
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        timeout_seconds: Optional[int] = None,
    ):
        # 兼容：api_url 当作 base_url 的别名
        if api_url and not base_url:
            base_url = api_url

        # 解析 provider（默认 openai）
        self.provider: str = (provider or settings.LLM_PROVIDER or "openai").lower()
        # 解析 model
        self.model: str = model or settings.LLM_MODEL or "gpt-4o"
        # 解析 api_key（env 优先；显式传入 > env）
        self.api_key: Optional[str] = api_key or settings.LLM_API_KEY or None
        # 兼容旧 DEFAULT_LLM_*
        if not self.api_key:
            self.api_key = settings.DEFAULT_LLM_API_KEY or None
        # base_url
        self.base_url: Optional[str] = base_url or settings.LLM_BASE_URL or None
        if not self.base_url:
            self.base_url = settings.DEFAULT_LLM_API_URL or None
        # 参数
        self.max_tokens: int = max_tokens or settings.LLM_MAX_TOKENS or 4000
        self.temperature: float = (
            temperature if temperature is not None
            else (settings.LLM_TEMPERATURE if settings.LLM_TEMPERATURE is not None else 0.7)
        )
        self.timeout_seconds: int = timeout_seconds or settings.LLM_TIMEOUT_SECONDS or 120

        # === 兼容旧属性名（context.py 用了 client.api_url / client.api_key）===
        self.api_url: Optional[str] = self.base_url

        # === 延迟初始化：第一次 invoke 时再实例化 ChatModel ===
        self._chat_model = None

    # ---------- 工厂方法 ----------

    @classmethod
    def from_config(cls, config: LLMConfig) -> "LLMClient":
        """从 LLMConfig 创建（兼容旧 API）。"""
        return cls(
            provider=config.provider,
            api_key=config.api_key,
            model=config.model,
            base_url=config.base_url,
            api_url=config.api_url,
            max_tokens=config.max_tokens,
            temperature=config.temperature,
            timeout_seconds=config.timeout_seconds,
        )

    @classmethod
    def from_settings(cls) -> "LLMClient":
        """从全局 settings 自动创建。"""
        return cls()

    # ---------- 内部：构建 LangChain ChatModel ----------

    def _build_chat_model(self):
        """
        根据 provider 构建 LangChain ChatModel 实例。
        - anthropic            → ChatAnthropic
        - openai               → ChatOpenAI
        - openai-compatible    → ChatOpenAI（自定义 base_url）
        """
        provider = self.provider
        if provider in ("openai", "openai-compatible"):
            from langchain_openai import ChatOpenAI
            kwargs: Dict[str, Any] = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "timeout": self.timeout_seconds,
            }
            if self.api_key:
                kwargs["api_key"] = self.api_key
            if self.base_url:
                kwargs["base_url"] = self.base_url
            return ChatOpenAI(**kwargs)

        if provider == "anthropic":
            from langchain_anthropic import ChatAnthropic
            kwargs = {
                "model": self.model,
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
                "timeout": self.timeout_seconds,
            }
            if self.api_key:
                kwargs["api_key"] = self.api_key
            if self.base_url:
                kwargs["base_url"] = self.base_url
            return ChatAnthropic(**kwargs)

        raise ValueError(
            f"Unsupported LLM_PROVIDER='{self.provider}'. "
            f"Expected one of: anthropic, openai, openai-compatible."
        )

    def get_chat_model(self):
        """获取或懒构造 ChatModel。"""
        if self._chat_model is None:
            self._chat_model = self._build_chat_model()
        return self._chat_model

    @property
    def is_configured(self) -> bool:
        """是否已完成 API Key 配置（不论是否已实际建链）。"""
        return bool(self.api_key)

    # ---------- 公开 API：聊天 ----------

    async def chat(
        self,
        messages: List[LLMMessage],
        max_tokens: Optional[int] = None,
        temperature: Optional[float] = None,
        operation: str = "unknown",
        user_id: Optional[int] = None,
        scope: Optional[str] = None,
        scope_id: Optional[int] = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """
        发送聊天请求，自动记录 usage 日志。

        Args:
            messages:   消息列表
            max_tokens / temperature: 覆盖默认参数
            operation:  业务标记（如 'context_refine' / 'document_simulate'）
            user_id / scope / scope_id: 写入 usage 日志的上下文
            **kwargs:   透传给 ChatModel.invoke
        """
        if not self.is_configured:
            return LLMResponse(
                content="",
                error="LLM API 未配置：缺少 LLM_API_KEY（或 DEFAULT_LLM_API_KEY）",
            )

        start = time.perf_counter()
        usage_log: Optional[LLMUsageLog] = LLMUsageLog(
            operation=operation,
            provider=self.provider,
            model=self.model,
            user_id=user_id,
            scope=scope,
            scope_id=scope_id,
        )
        try:
            chat_model = self.get_chat_model()
            lc_messages = [(m.role, m.content) for m in messages]
            invoke_kwargs: Dict[str, Any] = dict(kwargs)
            if max_tokens is not None:
                invoke_kwargs["max_tokens"] = max_tokens
            if temperature is not None:
                invoke_kwargs["temperature"] = temperature

            # ChatModel.invoke 是同步的，丢到线程池避免阻塞事件循环
            import asyncio
            from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

            lc_msgs = []
            for role, content in lc_messages:
                if role == "system":
                    lc_msgs.append(SystemMessage(content=content))
                elif role == "assistant":
                    lc_msgs.append(AIMessage(content=content))
                else:
                    lc_msgs.append(HumanMessage(content=content))

            result = await asyncio.to_thread(
                chat_model.invoke, lc_msgs, **invoke_kwargs
            )
            content = result.content if isinstance(result.content, str) else str(result.content)
            usage_meta = self._extract_usage(result)
            usage_log.prompt_tokens = usage_meta.get("prompt_tokens", 0)
            usage_log.completion_tokens = usage_meta.get("completion_tokens", 0)
            usage_log.total_tokens = usage_meta.get("total_tokens", 0)
            usage_log.status = "ok"
            return LLMResponse(
                content=content,
                finish_reason=getattr(result, "response_metadata", {}).get("finish_reason"),
                usage={
                    "prompt_tokens": usage_log.prompt_tokens,
                    "completion_tokens": usage_log.completion_tokens,
                    "total_tokens": usage_log.total_tokens,
                },
            )
        except Exception as e:
            usage_log.status = "error"
            usage_log.error = str(e)[:500]
            logger.exception(f"[LLMClient] 调用失败: {e}")
            return LLMResponse(content="", error=str(e))
        finally:
            usage_log.duration_ms = int((time.perf_counter() - start) * 1000)
            await self._write_usage(usage_log)

    async def chat_completion(
        self,
        system: Optional[str] = None,
        user: str = "",
        context: Optional[str] = None,
        **kwargs: Any,
    ) -> LLMResponse:
        """
        简单聊天补全（兼容旧 API）。

        Args:
            system: system prompt
            user:   user prompt
            context: 上下文内容（会自动拼接到 user prompt 前面）
        """
        messages: List[LLMMessage] = []
        if system:
            messages.append(LLMMessage(role="system", content=system))

        if context:
            user_prompt = f"=== 相关上下文 ===\n{context}\n\n=== 用户需求 ===\n{user}"
        else:
            user_prompt = user
        messages.append(LLMMessage(role="user", content=user_prompt))

        return await self.chat(messages, **kwargs)

    async def generate(
        self,
        prompt: str,
        max_tokens: int = 4000,
        temperature: float = 0.7,
        **kwargs: Any,
    ) -> str:
        """
        简单生成（不带对话历史，兼容旧 API）。
        返回纯文本内容；失败时返回错误摘要字符串。
        """
        messages = [LLMMessage(role="user", content=prompt)]
        response = await self.chat(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            **kwargs,
        )
        if response.error:
            return f"请求失败: {response.error}"
        if not response.content:
            return "LLM API 未配置"
        return response.content

    # ---------- 内部辅助 ----------

    @staticmethod
    def _extract_usage(result: Any) -> Dict[str, int]:
        """
        从 LangChain AIMessage 中提取 token usage。
        不同 provider 的位置：
        - OpenAI:   result.usage_metadata 或 result.response_metadata.token_usage
        - Anthropic: result.usage_metadata (input_tokens / output_tokens)
        """
        try:
            um = getattr(result, "usage_metadata", None)
            if um:
                pt = int(um.get("input_tokens") or 0)
                ct = int(um.get("output_tokens") or 0)
                tt = int(um.get("total_tokens") or (pt + ct))
                return {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}
            rm = getattr(result, "response_metadata", None) or {}
            tu = rm.get("token_usage") or rm.get("usage") or {}
            if tu:
                pt = int(tu.get("prompt_tokens") or tu.get("input_tokens") or 0)
                ct = int(tu.get("completion_tokens") or tu.get("output_tokens") or 0)
                tt = int(tu.get("total_tokens") or (pt + ct))
                return {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}
        except Exception:
            pass
        return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    @staticmethod
    async def _write_usage(log: LLMUsageLog) -> None:
        """写入 LLMUsageLog 仓库（失败仅警告，不影响主流程）。"""
        try:
            from datetime import datetime
            log.timestamp = datetime.utcnow()
            # 必须用 to_dict()（datetime → ISO string），不能用 model_dump()
            # 否则 json.dumps 在 Repository 写文件时会抛 "datetime is not JSON serializable"
            payload = log.to_dict()
            repo = LLMUsageLogRepository()
            await repo.add(payload)
        except Exception as e:
            logger.warning(f"[LLMClient] 写 usage 日志失败: {e}")


# ==================== 全局默认实例 ====================

default_llm_client = LLMClient.from_settings()


# ==================== 便捷工具：结构化 JSON 输出 ====================

async def chat_json(
    client: LLMClient,
    system_prompt: str,
    user_prompt: str,
    *,
    operation: str = "structured_output",
    user_id: Optional[int] = None,
    scope: Optional[str] = None,
    scope_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    调用 LLM 并尝试把返回内容解析为 JSON。
    若解析失败，原文放在 'raw' 字段，方便上层兜底。

    在 Anthropic 上更推荐使用 tool calling（结构化输出更稳），
    但简单 prompt + 严格 JSON 指令也是通用做法。
    """
    json_instruction = (
        "\n\n重要：请严格按 JSON 格式输出，不要包含任何额外解释、"
        "Markdown 代码块标记或前后缀文本。"
    )
    response = await client.chat(
        messages=[
            LLMMessage(role="system", content=system_prompt + json_instruction),
            LLMMessage(role="user", content=user_prompt),
        ],
        operation=operation,
        user_id=user_id,
        scope=scope,
        scope_id=scope_id,
    )
    if response.error:
        return {"_error": response.error, "raw": ""}
    return _safe_parse_json(response.content)


def _safe_parse_json(text: str) -> Dict[str, Any]:
    """尝试从 text 中抠出 JSON；失败时返回 {'raw': text}。"""
    if not text:
        return {"raw": ""}
    text = text.strip()
    # 去掉 ```json ... ``` 包裹
    if text.startswith("```"):
        lines = text.splitlines()
        # 去掉首尾 ``` 行
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].lstrip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 尝试抠出第一个 { ... } 块
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
        return {"raw": text}
