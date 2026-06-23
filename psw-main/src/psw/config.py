"""
=====================================================
power_strip_wheels 配置文件
=====================================================

项目: power_strip_wheels (psw)
用途: 插线板轮子 - 多租户、多项目组、多服务管理的权限与接口调度平台

依赖环境变量:
- REDIS_URL: Redis 连接 URL（可选）
- SECRET_KEY: JWT 密钥
- ALGORITHM: JWT 算法 (默认 HS256)
- ACCESS_TOKEN_EXPIRE_MINUTES: Token 过期时间(分钟, 默认1440)
"""

import os
import sys
import secrets
from typing import Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """
    应用配置类
    
    从环境变量读取配置，支持默认值
    """
    
    # ==================== 应用基础配置 ====================
    APP_NAME: str = "power_strip_wheels"
    APP_VERSION: str = "3.0.1"
    DEBUG: bool = False
    ROOT_PATH: str = os.getenv("ROOT_PATH", "")
    SERVER_HOST: str = os.getenv("SERVER_HOST", "localhost")
    SERVER_PORT: int = int(os.getenv("SERVER_PORT", "8000"))
    
    # ==================== Redis 配置（可选） ====================
    REDIS_URL: Optional[str] = os.getenv("REDIS_URL", None)
    REDIS_ENABLED: bool = False  # 运行时根据 REDIS_URL 是否有效动态设置
    
    # ==================== JWT 配置 ====================
    SECRET_KEY: Optional[str] = os.getenv("SECRET_KEY")
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440")  # 24小时
    )

    # ==================== 默认管理员配置 ====================
    ADMIN_ACCOUNT: str = os.getenv("ADMIN_ACCOUNT", "admin")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "QCsszvgMVDubCz7s")
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "系统管理员")
    
    # ==================== 缓存配置 ====================
    CACHE_TOKEN_PREFIX: str = "psw:token:"
    CACHE_USER_PREFIX: str = "psw:user:"

    # 缓存 TTL (秒)
    CACHE_TOKEN_TTL: int = 86400  # 24小时
    CACHE_USER_TTL: int = 3600   # 1小时

    # ==================== API 配置 ====================
    API_V1_PREFIX: str = "/api/v1"
    
    # ==================== 管理后台 UI ====================
    ADMIN_UI_ENABLED: bool = os.getenv("ADMIN_UI_ENABLED", "true").lower() in ("true", "1", "yes")

    # ==================== 请求日志配置 ====================
    REQUEST_LOG_ENABLED: bool = os.getenv("REQUEST_LOG_ENABLED", "true").lower() in ("true", "1", "yes")
    """请求日志总开关。false 时 logging_middleware 完全 no-op（零开销）。"""
    REQUEST_LOG_LEVEL: str = os.getenv("REQUEST_LOG_LEVEL", "INFO").upper()
    """请求日志级别: DEBUG/INFO/WARNING/ERROR。"""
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
    
    class Config:
        env_file = ".env"
        case_sensitive = True
    
    def validate_secret_key(self) -> str:
        """
        验证 SECRET_KEY 配置

        Returns:
            str: 有效的 SECRET_KEY

        Raises:
            SystemExit: 如果 SECRET_KEY 无效或使用了弱密钥
        """
        if not self.SECRET_KEY:
            print("\n" + "="*70, file=sys.stderr)
            print("❌ ERROR: SECRET_KEY environment variable is required!", file=sys.stderr)
            print("="*70, file=sys.stderr)
            print("\nPlease set a strong secret key:", file=sys.stderr)
            print(f"  export SECRET_KEY='{self.generate_strong_key()}'", file=sys.stderr)
            print("\nOr add it to your .env file:", file=sys.stderr)
            print(f"  SECRET_KEY={self.generate_strong_key()}", file=sys.stderr)
            print("\n" + "="*70 + "\n", file=sys.stderr)
            sys.exit(1)

        weak_keys = [
            "your-secret-key-change-in-production",
            "secret",
            "password",
            "admin",
            "test",
            "123456",
            "changeme",
            "default"
        ]

        if self.SECRET_KEY.lower() in [k.lower() for k in weak_keys]:
            print("\n" + "="*70, file=sys.stderr)
            print("❌ ERROR: Using a weak/default SECRET_KEY!", file=sys.stderr)
            print("="*70, file=sys.stderr)
            print("\nCurrent SECRET_KEY is too common and insecure.", file=sys.stderr)
            print("Please generate a strong random secret key:\n", file=sys.stderr)
            print(f"  export SECRET_KEY='{self.generate_strong_key()}'", file=sys.stderr)
            print("\n" + "="*70 + "\n", file=sys.stderr)
            sys.exit(1)

        if len(self.SECRET_KEY) < 32:
            print("\n" + "="*70, file=sys.stderr)
            print(f"⚠️  WARNING: SECRET_KEY is too short ({len(self.SECRET_KEY)} chars)!", file=sys.stderr)
            print("="*70, file=sys.stderr)
            print("\nRecommended length: at least 32 characters.", file=sys.stderr)
            print(f"Current length: {len(self.SECRET_KEY)} characters\n", file=sys.stderr)

        return self.SECRET_KEY
    
    @staticmethod
    def generate_strong_key() -> str:
        """生成强随机密钥（64 字符）"""
        return secrets.token_urlsafe(64)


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
