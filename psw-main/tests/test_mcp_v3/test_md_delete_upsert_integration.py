"""
MDDelete + MDUpsert 集成测试。

复用 test_md_query_integration 的 _make_docs / _make_mock_services / _patch_services。
"""

import sys
from pathlib import Path
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


# ─────────────────────────────────────────────────────────────────────────────
# 共用工具：和 test_md_query_integration 完全相同
# ─────────────────────────────────────────────────────────────────────────────


def _make_docs() -> Dict[str, Any]:
    """1 project / 1 service / 1 manifest / 2 docs（足够覆盖 delete + upsert）。"""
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
    }
    manifests = {
        1: {"id": 1, "name": "api", "description": None, "service_id": 1,
             "file_path": None, "content": None, "file_type": "project",
             "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"},
    }
    project = {"id": 1, "name": "psw", "name_cn": "PSW",
               "description": None, "is_public": False, "owner_id": 1,
               "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"}
    service = {"id": 1, "name": "notes", "description": None,
               "service_type": 0, "project_id": 1, "abilities": None,
               "created_at": "2024-01-01T00:00:00", "updated_at": "2024-01-01T00:00:00"}
    contents = {1: "# Users API\n...", 2: "# Orders API\n..."}
    return {
        "project": project, "service": service,
        "manifests": manifests, "docs": docs, "contents": contents,
    }


def _make_mock_services(data: Dict[str, Any]):
    from psw.models.silverbullet_models import Project, Service, Manifest, Document
    project_dict = data["project"]
    service_obj = Service.from_dict(data["service"])
    manifests_objs = {k: Manifest.from_dict(v) for k, v in data["manifests"].items()}
    docs_objs = {k: Document.from_dict(v) for k, v in data["docs"].items()}
    contents = data["contents"]

    proj_svc = MagicMock()
    proj_svc.repo.filter_by = AsyncMock(return_value=[project_dict])
    # auto-create 路径会调 proj_service.create_project
    from psw.models.silverbullet_models import Project as _Project
    proj_svc.create_project = AsyncMock(return_value=_Project.from_dict(project_dict))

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

    # MDUpsert 用到 update_document + create_document + delete_document
    doc_svc.update_document = AsyncMock(side_effect=lambda doc_id, **kwargs: get_document_with_content.__wrapped__(doc_id) if hasattr(get_document_with_content, '__wrapped__') else None)

    async def update_doc(doc_id, **kwargs):
        d = docs_objs.get(doc_id)
        if not d:
            return None
        d_dict = d.to_dict()  # Document → dict
        d_dict.update(kwargs)
        d_dict["updated_at"] = "2024-12-01T00:00:00"
        return d_dict

    doc_svc.update_document = AsyncMock(side_effect=update_doc)

    next_id = [100]
    async def create_doc(manifest_id=None, source_path=None, storage_path=None,
                        file_path=None, title=None, tags=None, content=None,
                        owner_id=None, scope="project", **kwargs):
        nid = next_id[0]
        next_id[0] += 1
        new = {
            "id": nid, "manifest_id": manifest_id, "source_path": source_path,
            "storage_path": storage_path, "file_path": file_path,
            "title": title, "tags": tags, "content_id": 99, "owner_id": owner_id,
            "scope": scope, "file_type": "project", "is_public_read": False,
            "created_at": "2024-12-01T00:00:00", "updated_at": "2024-12-01T00:00:00",
        }
        new["content"] = content
        return new

    doc_svc.create_document = AsyncMock(side_effect=create_doc)

    doc_svc.delete_document = AsyncMock(return_value=True)

    return {
        "proj_svc": proj_svc, "svc_svc": svc_svc,
        "mf_svc": mf_svc, "doc_svc": doc_svc,
    }


def _patch_services(monkeypatch, services: Dict[str, Any]):
    from psw.mcp.md import retriever as retriever_mod
    from psw.mcp.md import operations as ops_mod

    monkeypatch.setattr(retriever_mod, "ProjectService", lambda: services["proj_svc"])
    monkeypatch.setattr(retriever_mod, "ServiceService", lambda: services["svc_svc"])
    monkeypatch.setattr(retriever_mod, "ManifestService", lambda: services["mf_svc"])
    monkeypatch.setattr(retriever_mod, "DocumentService", lambda: services["doc_svc"])
    monkeypatch.setattr(ops_mod, "DocumentService", lambda: services["doc_svc"])


# ─────────────────────────────────────────────────────────────────────────────
# MDDelete
# ─────────────────────────────────────────────────────────────────────────────


class TestMDDelete:
    @pytest.mark.asyncio
    async def test_delete_one_match(self, monkeypatch):
        from psw.mcp.md import MDDelete
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDDelete()
        result = await op.execute(
            path="psw/notes/api",
            source_path="/src/api/users.py",
        )
        assert result["deleted"] is True
        assert result["deleted_id"] == 1
        assert result["deleted_title"] == "Users API"

    @pytest.mark.asyncio
    async def test_delete_no_match(self, monkeypatch):
        """manifest 内 0 个匹配（retriever 保留全量时也算 0 删）。"""
        from psw.mcp.md import MDDelete
        data = _make_docs()
        # 把 docs 改为空 — 模拟 manifest 下无任何文档
        data["docs"] = {}
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        op = MDDelete()
        result = await op.execute(
            path="psw/notes/api",
            source_path="/src/api/users.py",
        )
        assert result["deleted"] is False
        assert "no candidate" in result["reason"]

    @pytest.mark.asyncio
    async def test_delete_path_not_found(self, monkeypatch):
        from psw.mcp.md import MDDelete
        data = _make_docs()
        services = _make_mock_services(data)
        # 让 proj_svc 查不到
        services["proj_svc"].repo.filter_by = AsyncMock(return_value=[])
        _patch_services(monkeypatch, services)

        op = MDDelete()
        result = await op.execute(
            path="nonexistent/notes/api",
            source_path="/x.py",
        )
        assert result["deleted"] is False
        assert result["reason"] == "path not found"


# ─────────────────────────────────────────────────────────────────────────────
# MDUpsert
# ─────────────────────────────────────────────────────────────────────────────


class TestMDUpsert:
    """新增或更新 md 内容的状态机。"""

    # ---------- 创建路径：候选数 = 0 ----------

    @pytest.mark.asyncio
    async def test_create_no_existing_match(self, monkeypatch):
        """manifest 内 0 个候选 → 走 auto-create（节点已存在）+ 创建。"""
        from psw.mcp.md import MDUpsert
        data = _make_docs()
        # 把 docs 设为空 — 0 个候选 → 走创建路径
        data["docs"] = {}
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        with patch("psw.mcp.md.operations.llm_organize_markdown", AsyncMock(return_value={})):
            op = MDUpsert()
            result = await op.execute(
                path="psw/notes/api",
                title="New Doc",
                content="# New Doc Content",
                tags=["new", "doc"],
                source_path="/src/api/anything.py",
            )
        assert result["upserted"] is True
        assert result["action"] == "created"
        assert result["document"]["title"] == "New Doc"

    @pytest.mark.asyncio
    async def test_create_path_auto_create_entire_chain(self, monkeypatch):
        """v3.1.0 auto_create：path 完全不存在（project 都没有）→ 自动创建 project+service+manifest → action=created。"""
        from psw.mcp.md import MDUpsert
        data = _make_docs()
        data["docs"] = {}
        services = _make_mock_services(data)
        services["proj_svc"].repo.filter_by = AsyncMock(return_value=[])
        _patch_services(monkeypatch, services)

        with patch("psw.mcp.md.operations.llm_organize_markdown", AsyncMock(return_value={})):
            op = MDUpsert()
            result = await op.execute(
                path="nonexistent/notes/api",
                title="Brand New Doc",
                content="# Brand new",
                source_path="/x.py",
            )
        assert result["upserted"] is True
        assert result["action"] == "created"
        assert "project" in result["auto_created"]

    # ---------- 匹配路径：候选数 = 1 + 算法命中 ----------

    @pytest.mark.asyncio
    async def test_match_overwrite(self, monkeypatch):
        """1 个候选 + 算法匹配 + LLM 改写成功 → 覆盖原 md。"""
        from psw.mcp.md import MDUpsert
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        # LLM 改写：返回新 title/content
        async def fake_rewrite(existing_content, new_content, existing_title="", new_title=""):
            return {
                "title": "Users API (rewritten)",
                "tags": ["api", "users", "new"],
                "content": new_content + "\n\n## 旧文\n" + existing_content,
            }

        # LLM 抽取（创建路径）— 这次不走，但保险起见 mock
        async def fake_organize(content, title="", tags=None, **kwargs):
            return {"title": title, "tags": tags, "content": content}

        with patch("psw.mcp.md.operations.llm_rewrite_markdown", side_effect=fake_rewrite), \
             patch("psw.mcp.md.operations.llm_organize_markdown", side_effect=fake_organize):
            op = MDUpsert()
            result = await op.execute(
                path="psw/notes/api",
                title="Users API",
                tags=["api", "users"],
                source_path="/src/api/users.py",
                content="# New Content",
            )
        assert result["upserted"] is True
        assert result["action"] == "merged"
        assert result["old_id"] == 1
        assert result["old_title"] == "Users API"
        # 覆盖后内容是 rewrite 后的
        assert "New Content" in result["document"]["title"] or "rewritten" in result["document"]["title"]

    @pytest.mark.asyncio
    async def test_match_no_match_then_recreate(self, monkeypatch):
        """1 个候选 + 算法不命中 → 删除 + 重建（新 id）。"""
        from psw.mcp.md import MDUpsert
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        async def fake_organize(content, title="", tags=None, **kwargs):
            return {"title": title, "tags": tags, "content": content}

        # 不 mock llm_rewrite：默认未配 → 走"删除+重建"
        with patch("psw.mcp.md.operations.llm_organize_markdown", side_effect=fake_organize):
            op = MDUpsert()
            result = await op.execute(
                path="psw/notes/api",
                title="完全无关的标题",
                tags=["nonexistent_tag_xyz"],
                source_path="/src/api/users.py",
                content="# Different Content",
            )
        assert result["upserted"] is True
        assert result["action"] == "recreated"
        assert result["old_id"] == 1
        # 新文档 id != 1
        assert result["document"]["id"] != 1

    @pytest.mark.asyncio
    async def test_match_overwrite_llm_fails_fallback_recreate(self, monkeypatch):
        """算法命中 + LLM rewrite 失败 → 退回到 delete+recreate。"""
        from psw.mcp.md import MDUpsert
        data = _make_docs()
        services = _make_mock_services(data)
        _patch_services(monkeypatch, services)

        async def fake_organize(content, title="", tags=None, **kwargs):
            return {"title": title, "tags": tags, "content": content}

        # rewrite 失败：返回空 dict
        with patch("psw.mcp.md.operations.llm_rewrite_markdown", AsyncMock(return_value={})), \
             patch("psw.mcp.md.operations.llm_organize_markdown", side_effect=fake_organize):
            op = MDUpsert()
            result = await op.execute(
                path="psw/notes/api",
                title="Users API",
                tags=["api", "users"],
                source_path="/src/api/users.py",
                content="# Brand New",
            )
        # 算法命中 → 试图 rewrite → LLM 返 {} → 走 recreate
        assert result["upserted"] is True
        assert result["action"] == "recreated"
        assert result["old_id"] == 1
        assert result["reason"] == "llm rewrite failed"
