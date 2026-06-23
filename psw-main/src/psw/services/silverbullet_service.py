import asyncio
import logging
import time
from typing import Any, Dict, List, Optional
import httpx
from psw.config import settings

logger = logging.getLogger(__name__)


_session_state: Dict[str, Any] = {
    "cookies": None,
    "expires_at": 0.0,
    "lock": asyncio.Lock(),
}


class SilverbulletService:
    """
    Silverbullet 集成服务

    负责与 Silverbullet 笔记系统进行交互，包括：
    - 用户认证和令牌管理（进程级单例 + 全局 session 缓存 + 401 自动重认证）
    - 文件列表查询
    - 文件读取、写入、删除操作
    - 支持 Markdown 文件的完整生命周期管理

    Silverbullet 是一个开源的个人知识管理平台，此服务通过 HTTP API 与其通信

    大文件处理策略：
    - 超过 COMPRESS_THRESHOLD 的内容自动 gzip 压缩后传输
    - 超时时间根据内容大小动态计算
    - 超过 MAX_FILE_SIZE 的内容直接拒绝，避免 OOM 或请求超时
    """

    _instance: Optional["SilverbulletService"] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        self.base_url = settings.SILVERBULLET_URL.rstrip("/")
        self.username = settings.SILVERBULLET_USER
        self.password = settings.SILVERBULLET_PASSWORD

        self.max_file_size: int = settings.SILVERBULLET_MAX_FILE_SIZE
        self.base_timeout: int = settings.SILVERBULLET_BASE_TIMEOUT
        self.timeout_per_mb: int = settings.SILVERBULLET_TIMEOUT_PER_MB

    @classmethod
    def get_instance(cls) -> "SilverbulletService":
        """获取进程级单例。

        注：实现为 module-level 函数 get_instance() 而非 classmethod，
        以兼容测试用 monkeypatch.setattr(sb_mod, "SilverbulletService", factory)
        替换整个类的场景（class 被替换后 classmethod 不再可用）。
        """
        return SilverbulletService()

    @classmethod
    def _is_session_valid(cls) -> bool:
        """判断 session 是否有效（且曾成功认证过）"""
        cookies = _session_state.get("cookies")
        if cookies is None:
            return False
        return time.monotonic() < _session_state["expires_at"]

    @classmethod
    async def _ensure_session(cls) -> httpx.Cookies:
        """确保 session 有效（双重检查 + 异步锁，并发安全）

        cookies=None 时返回空 Cookies（下游请求会因缺 cookie 而失败，触发 401 重试）。
        """
        if cls._is_session_valid():
            return _session_state["cookies"]
        async with _session_state["lock"]:
            if cls._is_session_valid():
                return _session_state["cookies"]
            cookies = await cls._authenticate()
            _session_state["cookies"] = cookies
            ttl_seconds = settings.SILVERBULLET_AUTH_CACHE_TTL_HOURS * 3600
            if cookies is None:
                ttl_seconds = 60
            _session_state["expires_at"] = time.monotonic() + ttl_seconds
            if cookies is not None:
                logger.info(
                    f"SilverBullet auth cached, ttl={settings.SILVERBULLET_AUTH_CACHE_TTL_HOURS}h"
                )
            else:
                logger.warning("SilverBullet auth failed, cache for 60s")
            return cookies if cookies is not None else httpx.Cookies()

    @classmethod
    def invalidate(cls) -> None:
        """主动失效缓存（401 重认证、登出等场景）"""
        _session_state["cookies"] = None
        _session_state["expires_at"] = 0.0
        logger.debug("SilverBullet session invalidated")

    @classmethod
    async def _authenticate(cls) -> Optional[httpx.Cookies]:
        """认证并获取 session cookies。

        返回 None 表示认证失败（应触发外层 60s 短期缓存防雪崩）。
        返回 httpx.Cookies 表示成功（外层用 23h 长期缓存）。
        """
        svc = cls.get_instance()
        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{svc.base_url}/.auth",
                    data={
                        "username": svc.username,
                        "password": svc.password,
                        "rememberMe": "true",
                    },
                    follow_redirects=False,
                )
                # 修复 302→200 误判 bug：
                # SilverBullet 鉴权失败时返回 302 → /.auth?error=0，
                # 不应被当作 200 处理。鉴权成功的标志是：
                #   1. 原始响应 200（或 302 且 Location 不是 /.auth?error=*）
                #   2. response.cookies 非空（拿到 session cookie）
                if response.status_code == 200 and response.cookies:
                    return response.cookies
                location = response.headers.get("location", "")
                logger.warning(
                    f"SilverBullet auth failed: status={response.status_code}, "
                    f"location={location!r}, cookies_count={len(response.cookies)}"
                )
                return None
        except httpx.HTTPError as e:
            logger.error(f"SilverBullet auth connection error: {e}")
            return None

    @classmethod
    async def _do_request_with_retry(
        cls,
        method: str,
        url: str,
        timeout: int = 30,
        **kwargs,
    ) -> httpx.Response:
        """执行 HTTP 请求，401/403 时自动重认证一次"""
        for attempt in range(2):
            cookies = await cls._ensure_session()
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.request(method, url, cookies=cookies, **kwargs)
            if resp.status_code not in (401, 403):
                return resp
            if attempt == 0:
                logger.warning(
                    f"SilverBullet {method} {url} got {resp.status_code}, "
                    "re-authenticating and retrying"
                )
                cls.invalidate()
        return resp

    def _calc_timeout(self, content_size: int) -> int:
        extra = (content_size // (1024 * 1024)) * self.timeout_per_mb
        return self.base_timeout + extra

    def _validate_file_size(self, content_size: int, path: str) -> None:
        if content_size > self.max_file_size:
            size_mb = content_size / (1024 * 1024)
            limit_mb = self.max_file_size / (1024 * 1024)
            raise ValueError(
                f"File '{path}' size ({size_mb:.1f} MB) exceeds limit ({limit_mb:.1f} MB). "
                f"Current max_file_size={self.max_file_size} bytes. "
                "Adjust SILVERBULLET_MAX_FILE_SIZE in config if needed."
            )

    def _build_request_kwargs(self, content: Optional[str] = None) -> Dict[str, Any]:
        """
        构建请求参数。

        历史备注：早期版本对 > compress_threshold 的内容启用 gzip 压缩。
        但 Silverbullet 服务端（server/fs.go L97）只做 io.ReadAll(r.Body)，
        不解压 Content-Encoding: gzip — 压缩字节会被原样存储，导致 Markdown
        文件以二进制形式保存、内容损坏。
        因此所有内容现在都以明文字符串发送，宁可牺牲一些带宽也不冒数据损坏风险。

        返回值包含 headers 和可选的 content（始终为字符串）。
        """
        request_kwargs: Dict[str, Any] = {
            "headers": {"X-Sync-Mode": "true"}
        }
        if content is not None:
            request_kwargs["content"] = content
        return request_kwargs

    async def ping(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(f"{self.base_url}/.ping")
                return response.status_code == 200 and response.text == "OK"
        except httpx.HTTPError:
            return False

    async def list_files(self) -> List[Dict[str, Any]]:
        """
        列出 Silverbullet 全部文件。

        关键：必须带 `X-Sync-Mode: true` header。Silverbullet 服务端 (fs.go handleFsList)
        收到该 header 时返回 JSON 列表；否则 302 重定向到 UI，前端解析会失败。
        """
        try:
            response = await self._do_request_with_retry(
                "GET", f"{self.base_url}/.fs",
                timeout=30,
                headers={"X-Sync-Mode": "true"},
            )
            if response.status_code == 200:
                return response.json()
            logger.warning(
                f"SilverBullet list_files failed: status={response.status_code}"
            )
            return []
        except httpx.HTTPError as e:
            logger.error(f"SilverBullet list_files connection error: {e}")
            return []

    async def read_file(self, path: str) -> Optional[str]:
        from psw.core.sanitizers import Sanitizer

        safe_name = Sanitizer.clean_path(path)
        if not safe_name:
            logger.warning(
                f"SilverBullet read_file rejected unsafe path: input={path!r} "
                "（可能含 Sanitizer 不允许的字符段，整段被丢弃）"
            )
            return None
        file_path = f"/{safe_name}"
        try:
            response = await self._do_request_with_retry(
                "GET", f"{self.base_url}/.fs{file_path}", timeout=30
            )
            if response.status_code == 200:
                return response.text
            if response.status_code == 404:
                return None
            logger.warning(
                f"SilverBullet read_file failed: path={file_path}, status={response.status_code}"
            )
            return None
        except httpx.HTTPError as e:
            logger.error(f"SilverBullet read_file connection error: path={file_path}, error={e}")
            return None

    async def write_file(self, path: str, content: str) -> bool:
        """
        写入文件到 Silverbullet。

        Silverbullet 服务端（server/fs.go L23）只注册了 PUT 用于写入。
        历史上代码先发 POST → 收到 405 → 再发 PUT，导致每次写入多发一个
        必定失败的请求，浪费带宽且在代理环境下可能干扰 nginx 路由。

        修复：直接用 PUT（与官方客户端 client/spaces/http_space_primitives.ts 一致）。

        历史备注：早期版本对 > compress_threshold 的内容启用 gzip 压缩，
        但服务端不解压，会导致文件以二进制形式存储、损坏 Markdown 内容。
        修复：移除 gzip 压缩，body 始终以明文字符串发送。
        `_build_request_kwargs` 中已统一处理。

        故障诊断：502 Bad Gateway 通常意味着 nginx 反向代理层拒绝了 PUT/DELETE
        方法（nginx `limit_except` / `if ($request_method)` 等配置问题），
        不是 Silverbullet 应用问题；此类错误需运维修复 nginx 配置。
        """
        from psw.core.sanitizers import Sanitizer

        safe_name = Sanitizer.clean_path(path)
        if not safe_name:
            logger.warning(f"SilverBullet write_file rejected unsafe path: {path!r}")
            return False
        file_path = f"/{safe_name}"
        content_size = len(content)

        self._validate_file_size(content_size, path)

        body_kwargs = self._build_request_kwargs(content)
        timeout = self._calc_timeout(content_size)

        try:
            response = await self._do_request_with_retry(
                "PUT",
                f"{self.base_url}/.fs{file_path}",
                timeout=timeout,
                **body_kwargs,
            )
            if response.status_code == 200:
                return True
            if response.status_code == 502:
                logger.warning(
                    f"SilverBullet write_file failed with 502 Bad Gateway: path={file_path}. "
                    "This usually indicates the reverse proxy (nginx) in front of Silverbullet "
                    "is rejecting PUT/DELETE methods. Check nginx config for limit_except / "
                    "if ($request_method) directives. The Silverbullet app itself supports PUT."
                )
            else:
                logger.warning(
                    f"SilverBullet write_file failed: path={file_path}, status={response.status_code}"
                )
            return False
        except httpx.HTTPError as e:
            logger.error(f"SilverBullet write_file connection error: path={file_path}, error={e}")
            return False

    async def delete_file(self, path: str) -> bool:
        from psw.core.sanitizers import Sanitizer

        safe_name = Sanitizer.clean_path(path)
        if not safe_name:
            logger.warning(f"SilverBullet delete_file rejected unsafe path: {path!r}")
            return False
        file_path = f"/{safe_name}"
        try:
            response = await self._do_request_with_retry(
                "DELETE", f"{self.base_url}/.fs{file_path}", timeout=30
            )
            if response.status_code == 200:
                return True
            logger.warning(
                f"SilverBullet delete_file failed: path={file_path}, status={response.status_code}"
            )
            return False
        except httpx.HTTPError as e:
            logger.error(f"SilverBullet delete_file connection error: path={file_path}, error={e}")
            return False

    async def file_exists(self, path: str) -> bool:
        from psw.core.sanitizers import Sanitizer

        safe_name = Sanitizer.clean_path(path)
        if not safe_name:
            return False
        file_path = f"/{safe_name}"
        try:
            response = await self._do_request_with_retry(
                "GET", f"{self.base_url}/.fs{file_path}", timeout=30
            )
            return response.status_code == 200
        except httpx.HTTPError as e:
            logger.error(f"SilverBullet file_exists connection error: path={file_path}, error={e}")
            return False


def get_instance() -> "SilverbulletService":
    """模块级单例获取函数。

    兼容测试场景: monkeypatch.setattr(sb_mod, "SilverbulletService", factory)
    会替换整个类, 此时 SilverbulletService.get_instance classmethod 失效。
    """
    return SilverbulletService()
