"""
=====================================================
power_strip_wheels 配置文件
=====================================================

项目: power_strip_wheels (psw)
用途: 插线板轮子 - 多租户、多项目组、多服务管理的权限与接口调度平台

依赖环境变量:
- PSW_ADMIN_API_KEY: Admin 用户 API Key（服务端必填，首次启动写入 admin 用户的 api_key）
"""

import os
import sys
import secrets
from typing import Optional
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


def _resolve_env_file() -> str:
    """Return the first existing .env path; fall back to a __file__-derived absolute path.

    pydantic-settings v2 resolves env_file relative to CWD. When uvicorn is launched
    from the repo root (the common INSTALL.md workflow), CWD is not psw-main/ and
    the .env is missed — SILVERBULLET_URL then falls back to the docker-compose
    default (http://base_silverbullet:3000), causing startup to fail with no obvious
    cause. This resolver looks in CWD, beside the package, and the git-root layout
    so the same .env loads regardless of where uvicorn was launched from.
    """
    import subprocess

    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parent.parent.parent / ".env",
    ]
    try:
        git_root = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(Path(__file__).resolve().parent),
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        candidates.append(Path(git_root) / "psw-main" / ".env")
    except Exception:
        pass
    for path in candidates:
        if path.is_file():
            return str(path)
    return ".env"


class Settings(BaseSettings):
    """
    应用配置类

    从环境变量读取配置，支持默认值
    """

    # ==================== 应用基础配置 ====================
    APP_NAME: str = "power_strip_wheels"
    APP_VERSION: str = "3.1.0"
    DEBUG: bool = False
    ROOT_PATH: str = os.getenv("ROOT_PATH", "")
    SERVER_HOST: str = os.getenv("SERVER_HOST", "localhost")
    SERVER_PORT: int = int(os.getenv("SERVER_PORT", "8000"))

    # ==================== Redis 配置（可选） ====================
    REDIS_URL: Optional[str] = os.getenv("REDIS_URL", None)
    REDIS_ENABLED: bool = False  # 运行时根据 REDIS_URL 是否有效动态设置

    # ==================== Admin API Key 配置 ====================
    PSW_ADMIN_API_KEY: str = os.getenv("PSW_ADMIN_API_KEY", "")

    # ==================== 缓存配置 ====================
    CACHE_USER_PREFIX: str = "psw:user:"
    CACHE_USER_TTL: int = 3600   # 1小时

    # ==================== API 配置 ====================
    API_V1_PREFIX: str = "/api/v1"

    # ==================== 管理后台 UI ====================
    ADMIN_UI_ENABLED: bool = os.getenv("ADMIN_UI_ENABLED", "true").lower() in ("true", "1", "yes")

    # ==================== 日志配置 ====================
    # 总开关：所有 psw.* / 第三方 logger 的级别统一收敛在这里，
    # 避免 logging.basicConfig 只设 root 导致 httpx / httpcore 大量刷屏。
    LOG_LEVEL_DEFAULT: str = os.getenv("LOG_LEVEL_DEFAULT", "INFO").upper()
    """root logger 默认级别；同时也是 psw.* 未显式配置时的回退级别。"""
    LOG_LEVEL_HTTPX: str = os.getenv("LOG_LEVEL_HTTPX", "WARNING").upper()
    """httpx / httpcore / urllib3 级别。默认 WARNING 屏蔽每次 HTTP 调用的 INFO 日志刷屏。"""
    LOG_LEVEL_REQUEST: str = os.getenv("LOG_LEVEL_REQUEST", "INFO").upper()
    """psw.request logger 级别（请求中间件）。"""
    LOG_LEVEL_ERROR: str = os.getenv("LOG_LEVEL_ERROR", "INFO").upper()
    """psw.error logger 级别（异常处理）。"""
    LOG_LEVEL_MCP: str = os.getenv("LOG_LEVEL_MCP", "INFO").upper()
    """psw.mcp.* logger 级别（MCP 工具/服务）。"""
    LOG_LEVEL_CACHE: str = os.getenv("LOG_LEVEL_CACHE", "INFO").upper()
    """psw.cache.* logger 级别（Redis / Silverbullet 缓存）。"""
    LOG_LEVEL_REPO: str = os.getenv("LOG_LEVEL_REPO", "INFO").upper()
    """psw.repositories.* logger 级别（仓储层）。"""
    LOG_LEVEL_SERVICE: str = os.getenv("LOG_LEVEL_SERVICE", "INFO").upper()
    """psw.services.* logger 级别（业务服务层）。"""
    LOG_LEVEL_KEYWORDS: str = os.getenv("LOG_LEVEL_KEYWORDS", "INFO").upper()
    """psw.mcp.keywords logger 级别。"""
    LOG_LEVEL_LLM: str = os.getenv("LOG_LEVEL_LLM", "INFO").upper()
    """psw.mcp.llm* logger 级别。"""
    LOG_LEVEL_OPS: str = os.getenv("LOG_LEVEL_OPS", "INFO").upper()
    """psw.main logger 级别（启动 / 关停 / 路由等运维事件）。"""
    LOG_LEVEL_STDIO: str = os.getenv("LOG_LEVEL_STDIO", "INFO").upper()
    """psw.mcp.stdio logger 级别（stdio MCP 进程）。"""

    # ==================== 请求日志配置 ====================
    REQUEST_LOG_ENABLED: bool = os.getenv("REQUEST_LOG_ENABLED", "true").lower() in ("true", "1", "yes")
    """请求日志总开关。false 时 logging_middleware 完全 no-op（零开销）。"""
    REQUEST_LOG_LEVEL: str = os.getenv("REQUEST_LOG_LEVEL", "INFO").upper()
    """请求日志级别: DEBUG/INFO/WARNING/ERROR（与 LOG_LEVEL_REQUEST 联动）。"""
    REQUEST_LOG_BODY: bool = os.getenv("REQUEST_LOG_BODY", "false").lower() in ("true", "1", "yes")
    """是否记录 request/response body（可能含敏感信息，生产慎开）。"""
    REQUEST_LOG_BODY_MAX_BYTES: int = int(os.getenv("REQUEST_LOG_BODY_MAX_BYTES", "2048"))
    """Body 日志截断长度（字节），防止过大 body 刷屏。"""

    # ==================== Silverbullet 配置 ====================
    SILVERBULLET_URL: str = os.getenv("SILVERBULLET_URL", "http://base_silverbullet:3000")
    SILVERBULLET_USER: str = os.getenv("SILVERBULLET_USER", "admin")
    SILVERBULLET_PASSWORD: str = os.getenv("SILVERBULLET_PASSWORD", "pAG0FG3hvxJiw62shlqCjHSDyENYcXYYIMYKiqAyYWKBwdSz0R4qQQ0lM8")
    # SilverBullet 认证缓存有效期（小时）。Silverbullet rememberMe=true 默认 24h+ 有效，
    # 此处留 1h 余量提前重认证，避免服务侧突然失效。401/403 会触发即时重认证。
    SILVERBULLET_AUTH_CACHE_TTL_HOURS: int = int(os.getenv("SILVERBULLET_AUTH_CACHE_TTL_HOURS", "23"))

    # Silverbullet 大文件上传配置
    # 最大文件大小（字节），默认 50MB — 超过此大小直接拒绝写入
    SILVERBULLET_MAX_FILE_SIZE: int = int(os.getenv("SILVERBULLET_MAX_FILE_SIZE", str(50 * 1024 * 1024)))
    # 启用 gzip 压缩的阈值（字节），默认 100KB — 超过此大小自动压缩后传输
    SILVERBULLET_COMPRESS_THRESHOLD: int = int(os.getenv("SILVERBULLET_COMPRESS_THRESHOLD", str(100 * 1024)))
    # 基础超时（秒），默认 60s — 用于小文件写入
    SILVERBULLET_BASE_TIMEOUT: int = int(os.getenv("SILVERBULLET_BASE_TIMEOUT", "60"))
    # 每 MB 额外超时（秒），默认 10s — 大文件累加超时，超过 10MB 的文件自动获得 60+10*10=160s
    SILVERBULLET_TIMEOUT_PER_MB: int = int(os.getenv("SILVERBULLET_TIMEOUT_PER_MB", "10"))

    # Silverbullet 数据存储目录（用于 Repository 模式）
    SILVERBULLET_DATA_DIR: str = os.getenv("SILVERBULLET_DATA_DIR", "/psw-data")

    # ==================== LLM 配置 ====================
    # 新版统一配置（v2.2 起生效）
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai")  # anthropic | openai | openai-compatible
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o")
    LLM_API_KEY: Optional[str] = os.getenv("LLM_API_KEY")
    LLM_BASE_URL: Optional[str] = os.getenv("LLM_BASE_URL")
    LLM_MAX_TOKENS: int = int(os.getenv("LLM_MAX_TOKENS", "4000"))
    LLM_TEMPERATURE: float = float(os.getenv("LLM_TEMPERATURE", "0.7"))
    LLM_TIMEOUT_SECONDS: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "120"))

    # 兼容旧版字段（仅在未设置 LLM_* 时回退到这些）
    DEFAULT_LLM_API_URL: Optional[str] = os.getenv("DEFAULT_LLM_API_URL")
    DEFAULT_LLM_API_KEY: Optional[str] = os.getenv("DEFAULT_LLM_API_KEY")
    DEFAULT_LLM_MODEL: str = os.getenv("DEFAULT_LLM_MODEL", "gpt-4")

    # ==================== 第三方接口配置 ====================
    DEFAULT_TIMEOUT: int = 30  # 默认超时时间(秒)
    MAX_RETRIES: int = 3       # 最大重试次数

    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache()  # 单例模式，避免重复创建
def get_settings() -> Settings:
    """
    获取配置单例

    Returns:
        Settings: 配置实例
    """
    return Settings()


# 全局配置实例
settings = get_settings()
