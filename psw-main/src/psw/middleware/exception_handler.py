"""
=====================================================
全局异常处理中间件
=====================================================

注意：异常类已拆分到 psw.core.exceptions。
本文件只保留 FastAPI exception_handler 函数 + 状态码映射工具。
"""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import HTTPException as FastAPIHTTPException
from pydantic import ValidationError as PydanticValidationError

from psw.core.exceptions import AppError

logger = logging.getLogger("psw.error")


async def exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    全局异常处理器

    统一捕获并格式化所有异常响应
    """
    request_id = getattr(request.state, "request_id", "unknown")

    if isinstance(exc, FastAPIHTTPException):
        return await _handle_fastapi_exception(request_id, exc)

    if isinstance(exc, AppError):
        return _handle_app_error(request_id, exc)

    if isinstance(exc, PydanticValidationError):
        return _handle_validation_error(request_id, exc)

    logger.error(
        "UNHANDLED_EXCEPTION",
        extra={
            "request_id": request_id,
            "path": request.url.path,
            "method": request.method,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        },
        exc_info=True,
    )

    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {
                    "request_id": request_id,
                },
            }
        },
        headers={"X-Request-ID": request_id},
    )


async def _handle_fastapi_exception(request_id: str, exc: FastAPIHTTPException) -> JSONResponse:
    """处理 FastAPI 内置 HTTP 异常"""

    log_level = logging.WARNING if exc.status_code < 500 else logging.ERROR

    logger.log(
        log_level,
        "FASTAPI_HTTP_EXCEPTION",
        extra={
            "request_id": request_id,
            "status_code": exc.status_code,
            "detail": exc.detail,
        },
    )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": _get_error_code_from_status(exc.status_code),
                "message": exc.detail or "HTTP Error",
                "details": {},
            }
        },
        headers={"X-Request-ID": request_id},
    )


def _handle_app_error(request_id: str, exc: AppError) -> JSONResponse:
    """处理应用自定义异常"""

    logger.warning(
        "APP_ERROR",
        extra={
            "request_id": request_id,
            "error_code": exc.code,
            "error_message": exc.message,
            "status_code": exc.status_code,
        },
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=exc.to_dict(),
        headers={"X-Request-ID": request_id},
    )


def _handle_validation_error(request_id: str, exc: PydanticValidationError) -> JSONResponse:
    """处理 Pydantic 验证错误"""

    errors = []
    for error in exc.errors():
        errors.append({
            "field": ".".join(str(loc) for loc in error["loc"]),
            "message": error["msg"],
            "type": error.get("type", "validation_error"),
        })

    logger.warning(
        "VALIDATION_ERROR",
        extra={
            "request_id": request_id,
            "errors": errors,
        },
    )

    return JSONResponse(
        status_code=422,
        content={
            "error": {
                "code": "REQUEST_VALIDATION_FAILED",
                "message": "Request validation failed",
                "details": {"errors": errors},
            }
        },
        headers={"X-Request-ID": request_id},
    )


def _get_error_code_from_status(status_code: int) -> str:
    """根据状态码返回错误码"""
    codes = {
        400: "BAD_REQUEST",
        401: "UNAUTHORIZED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "METHOD_NOT_ALLOWED",
        406: "NOT_ACCEPTABLE",
        408: "REQUEST_TIMEOUT",
        409: "CONFLICT",
        410: "GONE",
        413: "PAYLOAD_TOO_LARGE",
        415: "UNSUPPORTED_MEDIA_TYPE",
        422: "UNPROCESSABLE_ENTITY",
        423: "LOCKED",
        424: "FAILED_DEPENDENCY",
        425: "TOO_EARLY",
        429: "TOO_MANY_REQUESTS",
        500: "INTERNAL_SERVER_ERROR",
        501: "NOT_IMPLEMENTED",
        502: "BAD_GATEWAY",
        503: "SERVICE_UNAVAILABLE",
        504: "GATEWAY_TIMEOUT",
    }
    return codes.get(status_code, f"HTTP_{status_code}")
