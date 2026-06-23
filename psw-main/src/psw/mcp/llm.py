"""
=====================================================
LLM 客户端（兼容层 / shim）
=====================================================

v2 起真正的实现在 psw.mcp.llm_controller。
本文件仅做 re-export，保持对历史 import 路径的兼容：
    from psw.mcp.llm import LLMClient, LLMConfig, LLMMessage, LLMResponse
"""

from psw.mcp.llm_controller import (
    LLMClient,
    LLMConfig,
    LLMMessage,
    LLMResponse,
    default_llm_client,
    chat_json,
)

__all__ = [
    "LLMClient",
    "LLMConfig",
    "LLMMessage",
    "LLMResponse",
    "default_llm_client",
    "chat_json",
]
