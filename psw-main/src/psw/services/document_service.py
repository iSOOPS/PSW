"""
Document Service using SilverBullet Repository

基于 SilverBullet JSON 文件存储的文档服务。

设计要点：
- 文档隶属清单(Manifest)，用于管理清单下的 Markdown 知识条目。
- 文档同时承担"MD 文件管理"中三类文件（项目 / 共享 / 系统）的元信息载体，
  通过 scope / file_type 字段区分。
- 文档内容存储策略（由 file_type 决定）：
    * project / shared / system 三类文件，content 仍统一存入
      document_contents.json（保持向后兼容）。
    * 同时把"内容"也写入 Silverbullet 真实文件（按 scope 分类的目录）：
        - project  -> /psw-data/files/project/<file_path>
        - shared   -> /psw-data/files/shared/<file_path>
        - system   -> /psw-data/files/system/<file_path>
      这样 MD 文件管理界面可以直接通过 Silverbullet 真实文件路径读写，
      也便于后续以文件方式批量导入导出。
- 文档的增删改查（CRUD）
- 清单下文档列表查询
- 元信息 (Document) + 内容 (DocumentContent) 分离存储
"""

import logging
from typing import Optional, List, Dict, Any
from psw.repositories.repositories import DocumentRepository, DocumentContentRepository
from psw.models.silverbullet_models import Document, FileScope
from psw.services.silverbullet_service import SilverbulletService

logger = logging.getLogger(__name__)


# 三类文件在 Silverbullet 中的根目录
_SCOPE_DIR: Dict[str, str] = {
    FileScope.PROJECT: "/psw-data/files/project",
    FileScope.SHARED: "/psw-data/files/shared",
    FileScope.SYSTEM: "/psw-data/files/system",
}


def _scope_dir(scope: str) -> str:
    """根据 scope 返回对应的 Silverbullet 根目录。"""
    if scope not in _SCOPE_DIR:
        raise ValueError(f"Invalid scope: {scope}")
    return _SCOPE_DIR[scope]


def _safe_name(name: str) -> str:
    """构造安全的 Silverbullet 文件名（防路径穿越）。"""
    if not name:
        return "untitled.md"
    # 去除路径分隔符
    name = name.replace("/", "_").replace("\\", "_").strip()
    if not name:
        return "untitled.md"
    if not (name.endswith(".md") or name.endswith(".markdown")):
        name = f"{name}.md"
    return name


def _full_file_path(scope: str, file_path: str, name: str) -> str:
    """组合 scope 根目录 + file_path + name 形成完整 Silverbullet 路径。"""
    base = _scope_dir(scope)
    safe_name = _safe_name(name)
    if file_path:
        # file_path 形如 '/foo/bar' 或 'foo/bar'，统一处理
        file_path = file_path.strip().strip("/")
        if file_path:
            return f"{base}/{file_path}/{safe_name}"
    return f"{base}/{safe_name}"


class DocumentService:
    """
    SilverBullet-based document service.

    文档是清单的子资源，用于组织和管理 Markdown 知识条目。
    同时文档本身也可作为"MD 文件管理"中的独立资源存在。
    """

    def __init__(self):
        """初始化服务"""
        self.repo = DocumentRepository()
        self.content_repo = DocumentContentRepository()
        self.sb_service: Optional[SilverbulletService] = None

    def _sb(self) -> SilverbulletService:
        """获取 SilverbulletService 单例（延迟以避免循环 import 风险）。"""
        if self.sb_service is None:
            self.sb_service = SilverbulletService.get_instance()
        return self.sb_service

    # ──────────────────────────────────────────
    # 兼容历史 manifest 工作流的 API
    # ──────────────────────────────────────────

    async def get_document_by_id(self, document_id: int) -> Optional[Document]:
        record = await self.repo.get_by_id(document_id)
        return Document.from_dict(record) if record else None

    async def get_document_with_content(self, document_id: int) -> Optional[dict]:
        doc = await self.get_document_by_id(document_id)
        if not doc:
            return None

        content = None
        if doc.content_id:
            content_record = await self.content_repo.get_by_id(doc.content_id)
            if content_record:
                content = content_record.get("content")
        return self._doc_to_dict(doc, content)

    async def get_manifest_documents(self, manifest_id: int) -> List[Document]:
        records = await self.repo.get_by_manifest(manifest_id)
        return records

    async def list_manifest_documents_with_content(self, manifest_id: int) -> List[dict]:
        """兼容历史 manifest 维度列表。"""
        documents = await self.repo.get_by_manifest(manifest_id)
        if not documents:
            return []
        content_ids = [d.content_id for d in documents if d.content_id]
        contents_map = await self.content_repo.get_by_ids(content_ids)
        result = []
        for doc in documents:
            content = contents_map.get(doc.content_id) if doc.content_id else None
            result.append(self._doc_to_dict(doc, content))
        return result

    async def create_document(
        self,
        manifest_id: Optional[int] = None,
        source_path: Optional[str] = None,
        storage_path: Optional[str] = None,
        file_path: Optional[str] = None,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
        content: Optional[str] = None,
        owner_id: Optional[int] = None,
        scope: str = FileScope.PROJECT,
    ) -> dict:
        """
        创建新文档（兼容 manifest 工作流 + 新增 scope/owner 字段）。

        Args:
            manifest_id: 所属清单ID（兼容历史）
            source_path, storage_path, file_path, title, tags, content: 字段同原签名
            owner_id:    创建者用户ID（可选）
            scope:       'project' / 'shared' / 'system'
        """
        if scope not in FileScope.all():
            raise ValueError(f"Invalid scope: {scope}")

        content_id = None
        if content is not None:
            content_record = await self.content_repo.add({"content": content})
            content_id = content_record.get("id")

        document_data = {
            "manifest_id": manifest_id,
            "source_path": source_path,
            "storage_path": storage_path,
            "file_path": file_path,
            "title": title,
            "tags": tags,
            "content_id": content_id,
            "owner_id": owner_id,
            "scope": scope,
            "file_type": scope,
            "is_public_read": scope == FileScope.SHARED,
        }
        record = await self.repo.add(document_data)
        doc = Document.from_dict(record)

        # 同步写入 Silverbullet 真实文件（按 scope 目录）
        await self._write_to_silverbullet(doc, content or "")

        return self._doc_to_dict(doc, content)

    async def update_document(
        self,
        document_id: int,
        **kwargs
    ) -> Optional[dict]:
        """更新文档（兼容旧签名）。"""
        doc = await self.get_document_by_id(document_id)
        if not doc:
            return None

        content_value = kwargs.pop("content", None)

        if kwargs:
            await self.repo.update(document_id, **kwargs)

        if content_value is not None:
            if doc.content_id:
                await self.content_repo.update(doc.content_id, content=content_value)
            else:
                content_record = await self.content_repo.add({"content": content_value})
                await self.repo.update(document_id, content_id=content_record.get("id"))

        # 重新获取最新 doc 并同步到 Silverbullet
        fresh = await self.get_document_by_id(document_id)
        if fresh:
            full_content = content_value
            if full_content is None and fresh.content_id:
                crc = await self.content_repo.get_by_id(fresh.content_id)
                full_content = crc.get("content") if crc else ""
            await self._write_to_silverbullet(fresh, full_content or "")

        return await self.get_document_with_content(document_id)

    async def delete_document(self, document_id: int) -> bool:
        """删除文档（同时清理 Silverbullet 真实文件 + content 记录）。"""
        doc = await self.get_document_by_id(document_id)
        if not doc:
            return False

        content_id = doc.content_id

        result = await self.repo.delete(document_id)
        if content_id:
            await self.content_repo.delete(content_id)

        # 尝试清理 Silverbullet 真实文件（失败不阻断主流程）
        try:
            fp = self._silverbullet_path_for(doc)
            await self._sb().delete_file(fp)
        except Exception as e:
            logger.warning(f"Failed to delete Silverbullet file for doc {document_id}: {e}")

        return result

    # ──────────────────────────────────────────
    # 新增：MD 文件管理专用 API（按 scope）
    # ──────────────────────────────────────────

    async def list_by_scope(
        self,
        scope: str,
        current_user_id: int,
        is_superuser: bool,
        name_keyword: Optional[str] = None,
        content_keyword: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Dict[str, Any]:
        """
        按 scope 列出文件，叠加权限过滤 + 关键词搜索。

        权限语义：
        - scope='project' : 仅返回 owner_id == current_user_id 的文件
                            (admin 不受此限，可看所有项目文件)
        - scope='shared'  : 返回所有 is_public_read=True 的文件
                            (创建者可写；其他用户只读)
        - scope='system'  : 返回全部
                            (仅 admin 可写，其他用户只读)
        """
        records = await self.repo.get_by_scope(scope)
        # 内存层做权限过滤
        filtered: List[Document] = []
        for r in records:
            if scope == FileScope.PROJECT and not is_superuser:
                if r.owner_id != current_user_id:
                    continue
            filtered.append(r)

        # 关键词过滤（文件名 / 标题）
        if name_keyword:
            kw = name_keyword.lower()
            filtered = [
                d for d in filtered
                if (d.title and kw in d.title.lower())
                or (d.file_path and kw in d.file_path.lower())
            ]

        # 内容关键词过滤（读取 content 后过滤）
        if content_keyword:
            kw = content_keyword.lower()
            content_ids = [d.content_id for d in filtered if d.content_id]
            contents_map = await self.content_repo.get_by_ids(content_ids)
            keep: List[Document] = []
            for d in filtered:
                c = contents_map.get(d.content_id) if d.content_id else ""
                if c and kw in c.lower():
                    keep.append(d)
                elif d.title and kw in d.title.lower():
                    keep.append(d)
            filtered = keep

        # 计算每条 size
        content_ids_all = [d.content_id for d in filtered if d.content_id]
        contents_map_all = await self.content_repo.get_by_ids(content_ids_all)
        items: List[Dict[str, Any]] = []
        for d in filtered:
            content_str = contents_map_all.get(d.content_id) if d.content_id else ""
            items.append({
                "id": d.id,
                "name": (d.title or d.file_path or f"doc-{d.id}") if d.title else (
                    (d.file_path or "").rsplit("/", 1)[-1] or f"doc-{d.id}"
                ),
                "file_path": d.file_path or "",
                "scope": d.scope,
                "file_type": d.file_type,
                "manifest_id": d.manifest_id,
                "title": d.title,
                "owner_id": d.owner_id,
                "is_public_read": d.is_public_read,
                "size": len(content_str) if content_str else 0,
                "created_at": d.created_at,
                "updated_at": d.updated_at,
            })

        total = len(items)
        items = items[offset:offset + limit]
        return {"items": items, "total": total, "scope": scope}

    async def get_file(self, document_id: int) -> Optional[Dict[str, Any]]:
        """文件管理-获取单文件详情（含 content）。"""
        return await self.get_document_with_content(document_id)

    async def create_file(
        self,
        name: str,
        content: str,
        scope: str,
        current_user_id: int,
        is_superuser: bool,
        title: Optional[str] = None,
        manifest_id: Optional[int] = None,
        file_path: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        文件管理-创建文件。

        权限：
        - project: 任何登录用户可创建（owner_id=current_user_id）
        - shared:  任何登录用户可创建（owner_id=current_user_id, is_public_read=True）
        - system:  仅 admin 可创建（owner_id=current_user_id）
        """
        if scope not in FileScope.all():
            raise ValueError(f"Invalid scope: {scope}")

        if scope == FileScope.SYSTEM and not is_superuser:
            raise PermissionError("Only admin can create system files")

        # system 场景: 缺省 owner_id 设为 0 表示系统
        owner_id = current_user_id if scope != FileScope.SYSTEM else (current_user_id or 0)

        return await self.create_document(
            manifest_id=manifest_id,
            source_path=None,
            storage_path=None,
            file_path=file_path or _safe_name(name),
            title=title or name,
            tags=tags,
            content=content,
            owner_id=owner_id,
            scope=scope,
        )

    async def update_file(
        self,
        document_id: int,
        current_user_id: int,
        is_superuser: bool,
        name: Optional[str] = None,
        title: Optional[str] = None,
        content: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        文件管理-更新文件（按权限判定）：
        - project:  仅 owner_id == current_user_id 或 admin 可写
        - shared:   仅 owner_id == current_user_id 或 admin 可写
        - system:   仅 admin 可写
        """
        doc = await self.get_document_by_id(document_id)
        if not doc:
            return None

        if not self._can_write(doc, current_user_id, is_superuser):
            raise PermissionError(
                f"User {current_user_id} cannot write document {document_id} (scope={doc.scope})"
            )

        update_data: Dict[str, Any] = {}
        if title is not None:
            update_data["title"] = title
        if name is not None:
            # name 变化时同步更新 file_path 末段
            update_data["file_path"] = _safe_name(name)
            if title is None:
                update_data["title"] = name
        if tags is not None:
            update_data["tags"] = tags

        if update_data or content is not None:
            await self.update_document(document_id, content=content, **update_data)

        return await self.get_document_with_content(document_id)

    async def delete_file(
        self,
        document_id: int,
        current_user_id: int,
        is_superuser: bool,
    ) -> bool:
        """文件管理-删除文件（按权限判定）。"""
        doc = await self.get_document_by_id(document_id)
        if not doc:
            return False

        if not self._can_write(doc, current_user_id, is_superuser):
            raise PermissionError(
                f"User {current_user_id} cannot delete document {document_id} (scope={doc.scope})"
            )

        return await self.delete_document(document_id)

    # ──────────────────────────────────────────
    # 内部工具
    # ──────────────────────────────────────────

    def _can_write(
        self,
        doc: Document,
        current_user_id: int,
        is_superuser: bool,
    ) -> bool:
        """统一写权限判定。"""
        if is_superuser:
            return True
        if doc.scope == FileScope.SYSTEM:
            return False
        # project / shared: 仅 owner 可写
        return doc.owner_id == current_user_id

    def _silverbullet_path_for(self, doc: Document) -> str:
        """根据 document 计算对应的 Silverbullet 文件路径。"""
        return _full_file_path(
            doc.scope,
            doc.file_path or "",
            (doc.title or (doc.file_path or "")).rsplit("/", 1)[-1],
        )

    async def _write_to_silverbullet(self, doc: Document, content: str) -> None:
        """把内容同步到 Silverbullet 真实文件（失败仅警告，不影响元数据写入）。"""
        try:
            fp = self._silverbullet_path_for(doc)
            ok = await self._sb().write_file(fp, content)
            if not ok:
                logger.warning(f"Failed to write Silverbullet file: {fp}")
        except Exception as e:
            logger.warning(
                f"Failed to sync doc {doc.id} to Silverbullet: {e}"
            )

    @staticmethod
    def _doc_to_dict(doc: Document, content: Optional[str]) -> dict:
        """统一的文档转字典格式。"""
        return {
            "id": doc.id,
            "manifest_id": doc.manifest_id,
            "source_path": doc.source_path,
            "storage_path": doc.storage_path,
            "file_path": doc.file_path,
            "title": doc.title,
            "tags": doc.tags,
            "content_id": doc.content_id,
            "content": content,
            "owner_id": doc.owner_id,
            "scope": doc.scope,
            "file_type": doc.file_type,
            "is_public_read": doc.is_public_read,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
        }
