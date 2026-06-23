"""
MDQuery 集成测试 v2：跨 manifest 范围 + 算法匹配 + LLM 降级。

策略：不启动 HTTP server，直接 patch 业务服务层（DocumentService / ProjectService 等）
让 MDQuery 在不连真实 SB 的情况下完成完整流程。
"""

import json
import sys
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


# ─────────────────────────────────────────────────────────────────────────────
# 数据准备：3 个 manifest / 6 个文档
# ─────────────────────────────────────────────────────────────────────────────


def _make_docs() -> Dict[str, Any]:
    """返回文档 / manifest / project / service 的内存表示，足够 MDQuery 跑完整流程。"""
    docs = {
        1: {"id": 1, "manifest_id": 1, "source_path": "/src/api/users.py",
            "file_path": "/api/users.md", "title": "Users API",
            "tags": ["api", "users"], "content_id": 1, "owner_id": 1,
            "scope": "project", "file_type": "project", "is_public_read": False,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        2: {"id": 2, "manifest_id": 1, "source_path": "/src/api/orders.py",
            "file_path": "/api/orders.md", "title": "Orders API",
            "tags": ["api", "orders"], "content_id": 2, "owner_id": 1,
            "scope": "project", "file_type": "project", "is_public_read": False,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        3: {"id": 3, "manifest_id": 2, "source_path": "/docs/quickstart.md",
            "file_path": "/guide/quickstart.md", "title": "Quickstart Guide",
            "tags": ["guide", "tutorial"], "content_id": 3, "owner_id": 1,
            "scope": "project", "file_type": "project", "is_public_read": False,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        4: {"id": 4, "manifest_id": 2, "source_path": "/docs/install.md",
            "file_path": "/guide/install.md", "title": "Install Guide",
            "tags": ["guide", "install"], "content_id": 4, "owner_id": 1,
            "scope": "project", "file_type": "project", "is_public_read": False,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        5: {"id": 5, "manifest_id": 3, "source_path": "/spec/openapi.yaml",
            "file_path": "/spec/openapi.md", "title": "OpenAPI Spec",
            "tags": ["spec", "openapi"], "content_id": 5, "owner_id": 1,
            "scope": "project", "file_type": "project", "is_public_read": False,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        6: {"id": 6, "manifest_id": 3, "source_path": "/spec/auth.yaml",
            "file_path": "/spec/auth.md", "title": "Auth Spec",
            "tags": ["spec", "auth"], "content_id": 6, "owner_id": 1,
            "scope": "project", "file_type": "project", "is_public_read": False,
            "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
    }
    manifests = {
        1: {"id": 1, "name": "api", "description": None, "service_id": 1,
             "file_path": None, "content": None, "file_type": "project",
             "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        2: {"id": 2, "name": "guide", "description": None, "service_id": 1,
             "file_path": None, "content": None, "file_type": "project",
             "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
        3: {"id": 3, "name": "spec", "description": None, "service_id": 1,
             "file_path": None, "content": None, "file_type": "project",
             "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
    }
    project = {"id": 1, "name": "psw", "name_cn": "PSW",
               "description": None, "is_public": False, "owner_id": 1,
               "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"}
    service = {"id": 1, "name": "notes", "description": None,
               "service_type": 0, "project_id": 1, "abilities": None,
               "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"}
    contents = {
        1: "# Users API\n...", 2: "# Orders API\n...", 3: "# Quickstart\n...",
        4: "# Install\n...", 5: "# OpenAPI\n...", 6: "# Auth\n...",
    }
    return {
        "project": project, "service": service,
        "manifests": manifests, "docs": docs, "contents": contents,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 工具：构造已经 mock 好的 ProjectService / ServiceService / ManifestService /
#      DocumentService（不连真实 SB）
# ─────────────────────────────────────────────────────────────────────────────


def _make_mock_services(data: Dict[str, Any]):
    """返回 dict with keys: proj_svc, svc_svc, mf_svc, doc_svc — 都已 mock。

    Mock 行为贴合真实代码的 from_dict 转换：
    - proj_svc.repo.filter_by  → 返回 dict 列表（retriever 内部 from_dict）
    - svc_svc.get_project_services → 返回 Service 对象
    - mf_svc.get_service_manifests → 返回 Manifest 对象
    - doc_svc.get_manifest_documents → 返回 Document 对象
    - doc_svc.get_document_with_content → 返回 dict（含 content）
    """
    from psw.models.silverbullet_models import Project, Service, Manifest, Document
    project_dict = data["project"]
    service_obj = Service.from_dict(data["service"])
    manifests_objs = {k: Manifest.from_dict(v) for k, v in data["manifests"].items()}
    docs_objs = {k: Document.from_dict(v) for k, v in data["docs"].items()}
    contents = data["contents"]

    proj_svc = MagicMock()
    proj_svc.repo.filter_by = AsyncMock(return_value=[project_dict])

    svc_svc = MagicMock()
    svc_svc.get_project_services = AsyncMock(return_value=[service_obj])

    mf_svc = MagicMock()
    mf_svc.get_service_manifests = AsyncMock(return_value=list(manifests_objs.values()))

    async def get_manifest_documents(mf_id: int):
        return [d for d in docs_objs.values() if d.manifest_id == mf_id]

    doc_svc = MagicMock()
    doc_svc.get_manifest_documents = AsyncMock(side_effect=get_manifest_documents)

    async def get_document_with_content(doc_id: int):
        d = docs_objs.get(doc_id)
        if not d:
            return None
        d_dict = d.to_dict()
        d_dict["content"] = contents.get(d.content_id, "")
        return d_dict

    doc_svc.get_document_with_content = AsyncMock(side_effect=get_document_with_content)

    return {
        "proj_svc": proj_svc, "svc_svc": svc_svc,
        "mf_svc": mf_svc, "doc_svc": doc_svc,
    }


def _patch_services(monkeypatch, services: Dict[str, Any]):
    """把 MDRetriever / MDQuery 内部用的 Service 实例替换成 mocks。

    注意：MDQuery.doc_service 属性走 psw.mcp.md.operations.DocumentService，
    retriever 内部走 psw.mcp.md.retriever.DocumentService，两者都要 patch。
    """
    from psw.mcp.md import retriever as retriever_mod
    from psw.mcp.md import operations as ops_mod

    monkeypatch.setattr(retriever_mod, "ProjectService", lambda: services["proj_svc"])
    monkeypatch.setattr(retriever_mod, "ServiceService", lambda: services["svc_svc"])
    monkeypatch.setattr(retriever_mod, "ManifestService", lambda: services["mf_svc"])
    monkeypatch.setattr(retriever_mod, "DocumentService", lambda: services["doc_svc"])
    monkeypatch.setattr(ops_mod, "DocumentService", lambda: services["doc_svc"])


# ─────────────────────────────────────────────────────────────────────────────
# 场景
# ─────────────────────────────────────────────────────────────────────────────


class TestSingleCandidate:
    """source_path 过滤后只剩 1 个候选 → 直接返回。"""

    @pytest.mark.asyncio
    async def test_source_path_exact_match(self, monkeypatch):
        from psw.mcp.md import MDQuery
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDQuery()
        result = await op.execute(
            path="psw/notes",
            title="Users API",
            tags=["api", "users"],
            source_path="/src/api/users.py",
        )
        assert result["found"] is True
        assert result["source"] == "direct"
        assert result["document"]["id"] == 1
        assert result["score"] == 1.0

    @pytest.mark.asyncio
    async def test_source_path_partial_match(self, monkeypatch):
        from psw.mcp.md import MDQuery
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDQuery()
        result = await op.execute(
            path="psw/notes",
            title="Users API",
            tags=["api", "users"],
            source_path="users.py",
        )
        assert result["found"] is True
        assert result["source"] == "direct"
        assert result["document"]["id"] == 1


class TestAlgorithmMatch:
    """多个候选 → 算法匹配。"""

    @pytest.mark.asyncio
    async def test_no_source_path_picks_algorithm_match(self, monkeypatch):
        from psw.mcp.md import MDQuery
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDQuery()
        result = await op.execute(
            path="psw/notes",
            title="Users API",
            tags=["api", "users"],
            source_path=None,
        )
        assert result["found"] is True
        assert result["source"] == "algorithm"
        assert result["document"]["id"] == 1
        assert result["score"] >= 0.9
        assert result["title_score"] is not None
        assert result["tag_score"] is not None

    @pytest.mark.asyncio
    async def test_partial_source_path_two_candidates(self, monkeypatch):
        """partial source_path 留下 2 个候选，算法挑 title 最匹配的。"""
        from psw.mcp.md import MDQuery
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDQuery()
        # "/src/" 匹配 doc 1, 2（manifest 1 下）→ 算法挑 Users API（title 匹配）
        result = await op.execute(
            path="psw/notes",
            title="Users API",
            tags=["api", "users"],
            source_path="/src/",
        )
        assert result["found"] is True
        assert result["source"] == "algorithm"
        assert result["document"]["id"] == 1


class TestLLMFallback:
    """算法不命中 → LLM 降级。"""

    @pytest.mark.asyncio
    async def test_no_llm_configured_returns_not_found(self, monkeypatch):
        from psw.mcp.md import MDQuery
        from psw.mcp.llm_controller import LLMClient
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        with patch.object(LLMClient, "from_settings") as mock_from_settings:
            mock_client = MagicMock()
            mock_client.is_configured = False
            mock_from_settings.return_value = mock_client

            op = MDQuery()
            result = await op.execute(
                path="psw/notes",
                title="ZZZ 无关",
                tags=["xyz"],
                source_path=None,
            )
        assert result["found"] is False
        assert "no candidate matched" in result["reason"]

    @pytest.mark.asyncio
    async def test_llm_hit_returns_llm_fallback(self, monkeypatch):
        from psw.mcp.md import MDQuery
        from psw.mcp.llm_controller import LLMClient
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        async def fake_chat_json(client, system_prompt, user_prompt, **kwargs):
            return {"matched_id": 3, "confidence": 0.95, "reason": "mock"}

        with patch("psw.mcp.llm_controller.chat_json", side_effect=fake_chat_json), \
             patch.object(LLMClient, "from_settings") as mock_from_settings:
            mock_client = MagicMock()
            mock_client.is_configured = True
            mock_from_settings.return_value = mock_client

            op = MDQuery()
            result = await op.execute(
                path="psw/notes",
                title="ZZZ 无关",
                tags=["xyz"],
                source_path=None,
            )
        assert result["found"] is True
        assert result["source"] == "llm_fallback"
        assert result["document"]["id"] == 3
        assert result["score"] == 0.95

    @pytest.mark.asyncio
    async def test_llm_low_confidence(self, monkeypatch):
        from psw.mcp.md import MDQuery
        from psw.mcp.llm_controller import LLMClient
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        async def fake_chat_json(client, system_prompt, user_prompt, **kwargs):
            return {"matched_id": 1, "confidence": 0.3, "reason": "low"}

        with patch("psw.mcp.llm_controller.chat_json", side_effect=fake_chat_json), \
             patch.object(LLMClient, "from_settings") as mock_from_settings:
            mock_client = MagicMock()
            mock_client.is_configured = True
            mock_from_settings.return_value = mock_client

            op = MDQuery()
            result = await op.execute(
                path="psw/notes",
                title="ZZZ 无关",
                tags=["xyz"],
                source_path=None,
                threshold=0.9,
            )
        assert result["found"] is False

    @pytest.mark.asyncio
    async def test_llm_returns_no_match(self, monkeypatch):
        from psw.mcp.md import MDQuery
        from psw.mcp.llm_controller import LLMClient
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        async def fake_chat_json(client, system_prompt, user_prompt, **kwargs):
            return {"matched_id": None, "confidence": 0.0, "reason": "no match"}

        with patch("psw.mcp.llm_controller.chat_json", side_effect=fake_chat_json), \
             patch.object(LLMClient, "from_settings") as mock_from_settings:
            mock_client = MagicMock()
            mock_client.is_configured = True
            mock_from_settings.return_value = mock_client

            op = MDQuery()
            result = await op.execute(
                path="psw/notes",
                title="ZZZ 无关",
                tags=["xyz"],
                source_path=None,
            )
        assert result["found"] is False


class TestNotFound:
    """路径不存在 / 候选为 0 / 部分路径缺失。"""

    @pytest.mark.asyncio
    async def test_path_not_found(self, monkeypatch):
        from psw.mcp.md import MDQuery
        # 不 mock：默认 mock 返回空列表 → 路径找不到
        data = _make_docs()
        services = _make_mock_services(data)
        # 改 proj mock：name 找不到
        services["proj_svc"].repo.filter_by = AsyncMock(return_value=[])
        _patch_services(monkeypatch, services)

        op = MDQuery()
        result = await op.execute(
            path="nonexistent_project/notes",
            title="x", tags=["y"],
        )
        assert result["found"] is False
        assert result["reason"] == "path not found"
        # path="nonexistent_project/notes" 解析出 project + service，缺 manifest
        assert "manifest" in result["missing_levels"]

    @pytest.mark.asyncio
    async def test_no_candidate_in_scope(self, monkeypatch):
        from psw.mcp.md import MDQuery
        data = _make_docs()
        services = _make_mock_services(data)
        # 改 mf mock：返回空（无 manifest）
        services["mf_svc"].get_service_manifests = AsyncMock(return_value=[])
        _patch_services(monkeypatch, services)

        op = MDQuery()
        result = await op.execute(
            path="psw/notes", title="x", tags=["y"],
        )
        assert result["found"] is False
        assert result["reason"] == "no candidate found in scope"

    @pytest.mark.asyncio
    async def test_partial_path_project_only(self, monkeypatch):
        from psw.mcp.md import MDQuery
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDQuery()
        result = await op.execute(
            path="psw",
            title="x", tags=["y"],
        )
        assert result["found"] is False
        assert "service" in result["missing_levels"]
