import time
import uuid
import json
import logging
from fastapi import Request, Response
from typing import Callable, Awaitable

from psw.config import settings

logger = logging.getLogger("psw.request")

_LEVEL_MAP = {
    "DEBUG": logging.DEBUG,
    "INFO": logging.INFO,
    "WARNING": logging.WARNING,
    "ERROR": logging.ERROR,
    "CRITICAL": logging.CRITICAL,
}


def _resolve_level(name: str) -> int:
    """解析日志级别字符串，未知值回退 INFO。"""
    return _LEVEL_MAP.get(name.upper(), logging.INFO)


def _truncate(text: str, max_bytes: int) -> str:
    """按字节截断文本（utf-8 安全），超过追加省略号。"""
    encoded = text.encode("utf-8", errors="replace")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="replace") + "...[truncated]"


async def _safe_read_body(request: Request) -> str:
    """读取并回填 request body，确保下游 handler 仍能正常读取。"""
    body_bytes = await request.body()
    return body_bytes.decode("utf-8", errors="replace")


async def logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """
    请求日志中间件

    通过 env 三粒度控制：
    - REQUEST_LOG_ENABLED=false: 完全 no-op（零开销）
    - REQUEST_LOG_LEVEL=INFO: 只记录 INFO 及以上级别
    - REQUEST_LOG_BODY=true: 额外记录 request/response body（截断到 REQUEST_LOG_BODY_MAX_BYTES）

    记录字段：request_id、方法、路径、状态码、耗时、客户端 IP、用户信息（如已认证）。
    """

    if not settings.REQUEST_LOG_ENABLED:
        return await call_next(request)

    request_id = str(uuid.uuid4())[:8]
    start_time = time.time()

    client_ip = request.client.host if request.client else "unknown"
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()

    request.state.request_id = request_id

    log_level = _resolve_level(settings.REQUEST_LOG_LEVEL)

    logger.log(
        log_level,
        "REQUEST_START",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "query_string": str(request.query_params) if request.query_params else "",
            "client_ip": client_ip,
            "user_agent": request.headers.get("user-agent", ""),
        },
    )

    request_body_excerpt = None
    if settings.REQUEST_LOG_BODY and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        try:
            raw = await _safe_read_body(request)
            request_body_excerpt = _truncate(raw, settings.REQUEST_LOG_BODY_MAX_BYTES)
        except Exception as e:  # noqa: BLE001
            logger.debug(f"Failed to read request body for logging: {e}")

    try:
        response = await call_next(request)

        process_time = (time.time() - start_time) * 1000
        response.headers["X-Request-ID"] = request_id

        if response.status_code >= 500:
            end_level = logging.ERROR
        elif response.status_code >= 400:
            end_level = logging.WARNING
        elif log_level == logging.DEBUG:
            end_level = logging.DEBUG
        else:
            end_level = logging.INFO

        end_extra: dict = {
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "process_time_ms": round(process_time, 2),
            "client_ip": client_ip,
        }
        if request_body_excerpt is not None:
            end_extra["request_body"] = request_body_excerpt

        if settings.REQUEST_LOG_BODY:
            try:
                resp_chunks = []
                async for chunk in response.body_iterator:
                    resp_chunks.append(chunk if isinstance(chunk, bytes) else chunk.encode("utf-8"))
                resp_bytes = b"".join(resp_chunks)
                resp_text = resp_bytes.decode("utf-8", errors="replace")
                end_extra["response_body"] = _truncate(resp_text, settings.REQUEST_LOG_BODY_MAX_BYTES)
                response = Response(
                    content=resp_bytes,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    media_type=response.media_type,
                )
                response.headers["X-Request-ID"] = request_id
            except Exception as e:  # noqa: BLE001
                logger.debug(f"Failed to read response body for logging: {e}")

        logger.log(end_level, "REQUEST_END", extra=end_extra)

        return response

    except Exception as e:
        process_time = (time.time() - start_time) * 1000
        logger.error(
            "REQUEST_ERROR",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "error": str(e),
                "process_time_ms": round(process_time, 2),
                "client_ip": client_ip,
                "request_body": request_body_excerpt,
            } if request_body_excerpt is not None else {
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "error": str(e),
                "process_time_ms": round(process_time, 2),
                "client_ip": client_ip,
            },
            exc_info=True,
        )
        raise


class RequestLogger:
    """请求日志记录器（供业务代码调用以记录自定义动作）"""

    @staticmethod
    def get_request_id(request: Request) -> str:
        return getattr(request.state, "request_id", "unknown")

    @staticmethod
    def log_api_call(
        request: Request,
        action: str,
        details: dict = None,
        level: int = logging.INFO,
    ):
        """记录 API 调用详情。

        受 REQUEST_LOG_ENABLED 控制（与 logging_middleware 一致）：
        - enabled=false 时调用 no-op
        - level 低于 REQUEST_LOG_LEVEL 时跳过
        """
        if not settings.REQUEST_LOG_ENABLED:
            return
        configured = _resolve_level(settings.REQUEST_LOG_LEVEL)
        if level < configured:
            return

        request_id = RequestLogger.get_request_id(request)
        log_data = {
            "request_id": request_id,
            "action": action,
            "user_id": getattr(request.state, "user_id", None),
            "client_ip": request.client.host if request.client else None,
        }
        if details:
            log_data.update(details)
        logger.log(level, "API_CALL", extra=log_data)
