"""请求日志中间件三粒度开关测试。"""

import logging
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from psw.middleware.logging import logging_middleware


@pytest.fixture
def app_with_logging():
    """构造一个启用 logging_middleware 的最小 FastAPI app。"""

    app = FastAPI()

    @app.get("/probe")
    async def probe():
        return {"ok": True}

    @app.post("/echo")
    async def echo(request: Request):
        body = await request.json()
        return {"got": body}

    @app.get("/boom")
    async def boom():
        raise RuntimeError("intentional")

    app.middleware("http")(logging_middleware)
    return app


class TestEnabledFlag:
    def test_disabled_produces_no_request_logs(
        self,
        app_with_logging,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        from psw.config import settings

        monkeypatch.setattr(settings, "REQUEST_LOG_ENABLED", False)
        with caplog.at_level(logging.INFO, logger="psw.request"):
            client = TestClient(app_with_logging)
            r = client.get("/probe")
        assert r.status_code == 200
        request_logs = [rec for rec in caplog.records if rec.name == "psw.request"]
        assert request_logs == [], f"Disabled should produce 0 logs, got {len(request_logs)}"

    def test_enabled_default_produces_logs(
        self,
        app_with_logging,
        caplog: pytest.LogCaptureFixture,
    ):
        from psw.config import settings

        assert settings.REQUEST_LOG_ENABLED is True
        with caplog.at_level(logging.INFO, logger="psw.request"):
            client = TestClient(app_with_logging)
            r = client.get("/probe")
        assert r.status_code == 200
        messages = [rec.getMessage() for rec in caplog.records if rec.name == "psw.request"]
        assert "REQUEST_START" in messages
        assert "REQUEST_END" in messages


class TestLevelFlag:
    def test_level_warning_filters_out_2xx(
        self,
        app_with_logging,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        from psw.config import settings

        monkeypatch.setattr(settings, "REQUEST_LOG_LEVEL", "WARNING")
        # caplog 设为 WARNING: 2xx 用 INFO 级别, 低于 WARNING, 应被过滤
        with caplog.at_level(logging.WARNING, logger="psw.request"):
            client = TestClient(app_with_logging)
            r = client.get("/probe")
        assert r.status_code == 200
        end_records = [rec for rec in caplog.records if rec.getMessage() == "REQUEST_END"]
        assert end_records == [], "2xx at INFO should be filtered when level=WARNING"

    def test_invalid_level_falls_back_to_info(
        self,
        app_with_logging,
        monkeypatch: pytest.MonkeyPatch,
    ):
        from psw.config import settings

        monkeypatch.setattr(settings, "REQUEST_LOG_LEVEL", "BOGUS")
        client = TestClient(app_with_logging)
        r = client.get("/probe")
        assert r.status_code == 200


class TestBodyFlag:
    def test_body_logging_includes_request_body(
        self,
        app_with_logging,
        monkeypatch: pytest.MonkeyPatch,
        caplog: pytest.LogCaptureFixture,
    ):
        from psw.config import settings

        monkeypatch.setattr(settings, "REQUEST_LOG_BODY", True)
        monkeypatch.setattr(settings, "REQUEST_LOG_BODY_MAX_BYTES", 2048)
        with caplog.at_level(logging.INFO, logger="psw.request"):
            client = TestClient(app_with_logging)
            r = client.post("/echo", json={"hello": "world"})
        assert r.status_code == 200
        end_records = [rec for rec in caplog.records if rec.getMessage() == "REQUEST_END"]
        assert len(end_records) == 1
        assert getattr(end_records[0], "request_body", "") == '{"hello":"world"}'
        assert "got" in getattr(end_records[0], "response_body", "")

    def test_body_disabled_no_body_in_extras(
        self,
        app_with_logging,
        caplog: pytest.LogCaptureFixture,
    ):
        from psw.config import settings

        assert settings.REQUEST_LOG_BODY is False
        with caplog.at_level(logging.INFO, logger="psw.request"):
            client = TestClient(app_with_logging)
            client.post("/echo", json={"x": 1})
        end_records = [rec for rec in caplog.records if rec.getMessage() == "REQUEST_END"]
        assert not hasattr(end_records[0], "request_body")

    def test_body_truncation_works(
        self,
        app_with_logging,
        monkeypatch: pytest.MonkeyPatch,
    ):
        from psw.middleware.logging import _truncate

        monkeypatch.setattr("psw.config.settings.REQUEST_LOG_BODY_MAX_BYTES", 10)
        result = _truncate("a" * 100, 10)
        assert result.endswith("...[truncated]")
        assert len(result.encode("utf-8")) < 30

    def test_request_body_preserved_for_handler(
        self,
        app_with_logging,
        monkeypatch: pytest.MonkeyPatch,
    ):
        from psw.config import settings

        monkeypatch.setattr(settings, "REQUEST_LOG_BODY", True)
        client = TestClient(app_with_logging)
        r = client.post("/echo", json={"key": "value"})
        assert r.status_code == 200
        assert r.json() == {"got": {"key": "value"}}


class TestStatusCodeLevel:
    def test_4xx_uses_warning(
        self,
        app_with_logging,
        caplog: pytest.LogCaptureFixture,
    ):
        with caplog.at_level(logging.DEBUG, logger="psw.request"):
            client = TestClient(app_with_logging)
            client.get("/nonexistent")
        end_records = [rec for rec in caplog.records if rec.getMessage() == "REQUEST_END"]
        assert end_records[0].levelno == logging.WARNING
        assert getattr(end_records[0], "status_code", 0) == 404

    def test_5xx_uses_error(
        self,
        app_with_logging,
        caplog: pytest.LogCaptureFixture,
    ):
        with caplog.at_level(logging.DEBUG, logger="psw.request"):
            client = TestClient(app_with_logging, raise_server_exceptions=False)
            client.get("/boom")
        # 无 exception_handler 时, 异常透传到 logging_middleware 的 except 块,
        # 产生 REQUEST_ERROR 而非 REQUEST_END
        error_records = [rec for rec in caplog.records if rec.getMessage() == "REQUEST_ERROR"]
        assert len(error_records) == 1
        assert error_records[0].levelno == logging.ERROR
