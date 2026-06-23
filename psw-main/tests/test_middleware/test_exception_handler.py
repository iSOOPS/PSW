"""异常体系测试。"""

import pytest

# 异常类已从 psw.middleware.exception_handler 迁移到 psw.core.exceptions
from psw.core.exceptions import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    ExternalServiceError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)


class TestAppErrorHierarchy:
    def test_not_found_error(self):
        e = NotFoundError("User", "42")
        assert e.status_code == 404
        assert e.code == "USER_NOT_FOUND"
        assert "42" in e.message
        d = e.to_dict()
        assert d["error"]["code"] == "USER_NOT_FOUND"

    def test_authentication_error(self):
        e = AuthenticationError("bad token")
        assert e.status_code == 401
        assert e.code == "AUTH_FAILED"

    def test_authorization_error(self):
        e = AuthorizationError("forbidden")
        assert e.status_code == 403
        assert e.code == "FORBIDDEN"

    def test_conflict_error(self):
        e = ConflictError("already exists")
        assert e.status_code == 409

    def test_validation_error(self):
        e = ValidationError("invalid", field="name")
        assert e.status_code == 422
        assert e.details == {"field": "name"}

    def test_rate_limit_error(self):
        e = RateLimitError()
        assert e.status_code == 429
        assert e.details["retry_after"] == 60

    def test_external_service_error(self):
        e = ExternalServiceError("Silverbullet", "timeout", original_error="HTTP 504")
        assert e.status_code == 502
        assert e.details["service"] == "Silverbullet"
        assert e.details["original_error"] == "HTTP 504"

    def test_to_dict_structure(self):
        e = AppError("boom", code="BOOM", status_code=418, details={"k": "v"})
        assert e.to_dict() == {
            "error": {
                "code": "BOOM",
                "message": "boom",
                "details": {"k": "v"},
            }
        }

    def test_inheritance(self):
        assert issubclass(NotFoundError, AppError)
        assert issubclass(AuthenticationError, AppError)
        assert issubclass(ValidationError, AppError)
