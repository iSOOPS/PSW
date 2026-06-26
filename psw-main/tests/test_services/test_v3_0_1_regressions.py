"""v3.0.1 关键安全 / 行为回归测试。

聚焦 4 个 P0/P1 修复点，防止未来重构再次回退：
1. POST /auth/login 响应不再返回 user.password（bcrypt 哈希）
2. schemas/service.ServiceBase 接受 service_type=2（SILVERBULLET）
3. env_writer.update_env_fields 原子写（写失败时不应破坏原文件）
4. llm_controller.chat_json 正确剥离 markdown 代码块标记
"""
import inspect
import json
from pathlib import Path

import pytest
from pydantic import ValidationError


class TestLoginUsesApiKeyAuth:
    """v3.1 重构：登录改为 apiKey 鉴权，不再有 password 泄露风险。"""

    def test_login_uses_apikey_not_password(self):
        from psw.routers import auth
        src = inspect.getsource(auth.login)
        assert "ApiKeyLogin" in src
        assert "LoginResponse" in src
        assert "password" not in src.lower()

    def test_login_authenticates_by_api_key(self):
        from psw.routers import auth
        src = inspect.getsource(auth.login)
        assert "authenticate_by_api_key" in src


class TestSilverbulletServiceTypeAccepted:
    """v3.0.1 P1 修复：service_type=2 校验通过。"""

    def test_service_create_accepts_silverbullet(self):
        from psw.schemas.service import ServiceCreate
        for t in (0, 1, 2):
            s = ServiceCreate(name=f"svc-{t}", service_type=t)
            assert s.service_type == t

    def test_service_create_rejects_out_of_range(self):
        from psw.schemas.service import ServiceCreate
        with pytest.raises(ValidationError):
            ServiceCreate(name="bad", service_type=3)
        with pytest.raises(ValidationError):
            ServiceCreate(name="bad", service_type=-1)

    def test_service_update_accepts_silverbullet(self):
        from psw.schemas.service import ServiceUpdate
        u = ServiceUpdate(service_type=2)
        assert u.service_type == 2


class TestEnvWriterAtomic:
    """v3.0.1 回归测试：env_writer.update_env_fields 原子写语义。"""

    def test_update_existing_field(self, tmp_path: Path):
        from psw.routers.env_writer import update_env_fields
        env_file = tmp_path / ".env"
        env_file.write_text(
            "# existing comment\n"
            "LLM_API_KEY=old-key\n"
            "OTHER_VAR=keep\n",
            encoding="utf-8",
        )
        result = update_env_fields({"LLM_API_KEY": "new-key"}, path=env_file)
        assert result["LLM_API_KEY"] == "new-key"
        assert result["OTHER_VAR"] == "keep"
        text = env_file.read_text(encoding="utf-8")
        assert "new-key" in text
        assert "old-key" not in text

    def test_atomic_write_preserves_on_failure(self, tmp_path: Path, monkeypatch):
        """模拟写入失败：原 .env 不应被破坏。"""
        from psw.routers import env_writer
        env_file = tmp_path / ".env"
        original = "LLM_API_KEY=original\nOTHER=x\n"
        env_file.write_text(original, encoding="utf-8")

        def _fail_replace(*_args, **_kwargs):
            raise OSError("disk full")

        monkeypatch.setattr(env_writer.os, "replace", _fail_replace)
        with pytest.raises(OSError):
            env_writer.update_env_fields({"LLM_API_KEY": "rolled-back"}, path=env_file)
        assert env_file.read_text(encoding="utf-8") == original

    def test_create_when_file_missing(self, tmp_path: Path):
        from psw.routers.env_writer import update_env_fields
        env_file = tmp_path / ".env"
        assert not env_file.exists()
        result = update_env_fields({"NEW_KEY": "v1"}, path=env_file)
        assert result["NEW_KEY"] == "v1"
        assert env_file.exists()


class TestChatJsonMarkdownStripping:
    """v3.0.1 回归测试：chat_json 正确剥离 LLM 返回的 ```json 代码块。"""

    def test_strips_json_code_block(self):
        from psw.mcp.llm_controller import _safe_parse_json

        raw = "```json\n{\"title\": \"x\", \"tags\": [\"a\"]}\n```"
        parsed = _safe_parse_json(raw)
        assert parsed == {"title": "x", "tags": ["a"]}

    def test_strips_plain_code_block(self):
        from psw.mcp.llm_controller import _safe_parse_json

        raw = "```\n{\"k\": 1}\n```"
        parsed = _safe_parse_json(raw)
        assert parsed == {"k": 1}

    def test_passes_through_pure_json(self):
        from psw.mcp.llm_controller import _safe_parse_json

        parsed = _safe_parse_json('{"k": 2}')
        assert parsed == {"k": 2}

    def test_falls_back_to_raw_on_parse_error(self):
        from psw.mcp.llm_controller import _safe_parse_json

        parsed = _safe_parse_json("not json at all")
        assert parsed == {"raw": "not json at all"}

    def test_extracts_first_json_object(self):
        from psw.mcp.llm_controller import _safe_parse_json

        raw = "Some preamble text. Then {\"a\": 1} and trailing noise."
        parsed = _safe_parse_json(raw)
        assert parsed == {"a": 1}


class TestInitialVersioningAndLeftoverCleanup:
    """v3.1.0 清理验证：版本号对齐 + 死代码删除。"""

    def test_package_version_is_3_1_0(self):
        import psw
        assert psw.__version__ == "3.1.0"

    def test_pyproject_version_is_3_1_0(self):
        import tomllib
        with open(Path(__file__).resolve().parents[2] / "pyproject.toml", "rb") as f:
            data = tomllib.load(f)
        assert data["project"]["version"] == "3.1.0"

    def test_settings_app_version_is_3_1_0(self):
        from psw.config import settings
        assert settings.APP_VERSION == "3.1.0"

    def test_redis_cache_no_dead_methods(self):
        with open(Path(__file__).resolve().parents[2] / "src/psw/cache/redis_cache.py") as f:
            src = f.read()
        for dead in ("async def set_data", "async def get_data", "async def delete_data", "get_redis_cache",
                     "async def set_token", "async def get_token", "async def delete_token"):
            assert dead not in src, f"死代码 {dead} 仍存在"

    def test_silverbullet_cache_no_dead_token_methods(self):
        """v3.1.0 清理：silverbullet_cache 中 set_token/get_token/delete_token 死代码已删除。"""
        with open(Path(__file__).resolve().parents[2] / "src/psw/cache/silverbullet_cache.py") as f:
            src = f.read()
        for dead in ("async def set_token", "async def get_token", "async def delete_token"):
            assert dead not in src, f"死代码 {dead} 仍存在"

    def test_silverbullet_service_no_zlib(self):
        with open(Path(__file__).resolve().parents[2] / "src/psw/services/silverbullet_service.py") as f:
            src = f.read()
        assert "import zlib" not in src
        assert "_compress_gzip" not in src
        assert "self.compress_threshold" not in src

    def test_config_no_dead_cache_constants(self):
        with open(Path(__file__).resolve().parents[2] / "src/psw/config.py") as f:
            src = f.read()
        for c in (
            "CACHE_PROJECT_PREFIX",
            "CACHE_SERVICE_PREFIX",
            "CACHE_MANIFEST_PREFIX",
            "CACHE_DOCUMENT_PREFIX",
            "CACHE_DOCUMENT_CONTENT_PREFIX",
            "CACHE_DATA_TTL",
            "CACHE_NULL_TTL",
            "CACHE_TOKEN_PREFIX",
            "CACHE_TOKEN_TTL",
        ):
            assert c not in src, f"死常量 {c} 仍存在"

    def test_validate_secret_key_removed(self):
        """v3.1 重构：validate_secret_key 已废除（apiKey 鉴权无需 SECRET_KEY）。"""
        from psw import config
        assert not hasattr(config.Settings, "validate_secret_key")

    def test_validate_admin_api_key_removed(self):
        """v3.1.0 清理：validate_admin_api_key 弱密钥校验已废除（PSW_DESIGN §10.1 同步更新）。"""
        from psw import config
        assert not hasattr(config.Settings, "validate_admin_api_key")
