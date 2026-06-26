"""
SilverBullet Repository Classes

基于 SilverBullet JSON 文件存储的 Repository 类集合，
提供针对各实体类型的专用查询方法。
"""

from typing import Optional, List
from psw.repositories.silverbullet_repository import SilverbulletRepository
from psw.models.silverbullet_models import (
    User, Project, UserProject, Service,
    Manifest, Document, DocumentContent,
    LLMUsageLog, Keyword,
)


class UserRepository(SilverbulletRepository[User]):
    """
    User repository for SilverBullet storage.

    File: /psw-data/users.json
    """

    def __init__(self):
        super().__init__("user", "/psw-data/users.json")

    async def get_by_account(self, account: str) -> Optional[User]:
        """
        Get user by account name.

        Args:
            account: User account name

        Returns:
            User object if found, None otherwise
        """
        records = await self.filter_by(account=account)
        return User.from_dict(records[0]) if records else None

    async def get_superusers(self) -> List[User]:
        """
        Get all superusers.

        Returns:
            List of User objects with is_superuser=True
        """
        records = await self.filter_by(is_superuser=True)
        return [User.from_dict(r) for r in records]

    async def get_active_users(self) -> List[User]:
        """
        Get all active users.

        Returns:
            List of User objects with is_active=True
        """
        records = await self.filter_by(is_active=True)
        return [User.from_dict(r) for r in records]

    async def get_by_api_key(self, api_key: str) -> Optional[User]:
        """
        Get user by API key.

        Args:
            api_key: User API key

        Returns:
            User object if found, None otherwise
        """
        if not api_key:
            return None
        records = await self.get_all()
        for record in records:
            if record.get("api_key") == api_key:
                return User.from_dict(record)
        return None


class ProjectRepository(SilverbulletRepository[Project]):
    """
    Project repository for SilverBullet storage.

    File: /psw-data/projects.json
    """

    def __init__(self):
        super().__init__("project", "/psw-data/projects.json")

    async def get_by_name(self, name: str) -> Optional[Project]:
        """
        Get project by name.

        Args:
            name: Project English name

        Returns:
            Project object if found, None otherwise
        """
        records = await self.filter_by(name=name)
        return Project.from_dict(records[0]) if records else None

    async def get_user_projects(self, user_id: int) -> List[Project]:
        """
        Get all projects for a specific user.

        Args:
            user_id: User ID

        Returns:
            List of Project objects owned by the user
        """
        records = await self.filter_by(owner_id=user_id)
        return [Project.from_dict(r) for r in records]

    async def get_public_projects(self) -> List[Project]:
        """
        Get all public projects.

        Returns:
            List of Project objects with is_public=True
        """
        records = await self.filter_by(is_public=True)
        return [Project.from_dict(r) for r in records]


class UserProjectRepository(SilverbulletRepository[UserProject]):
    """
    User-Project association repository for SilverBullet storage.

    File: /psw-data/user_projects.json
    """

    def __init__(self):
        super().__init__("user_project", "/psw-data/user_projects.json")

    async def get_by_user_and_project(
        self, user_id: int, project_id: int
    ) -> Optional[UserProject]:
        """
        Get user-project association by user ID and project ID.

        Args:
            user_id: User ID
            project_id: Project ID

        Returns:
            UserProject object if found, None otherwise
        """
        records = await self.filter_by(user_id=user_id, project_id=project_id)
        return UserProject.from_dict(records[0]) if records else None

    async def get_project_members(self, project_id: int) -> List[UserProject]:
        """
        Get all user-project associations for a project.

        Args:
            project_id: Project ID

        Returns:
            List of UserProject objects for the project
        """
        records = await self.filter_by(project_id=project_id)
        return [UserProject.from_dict(r) for r in records]

    async def get_user_roles(self, user_id: int) -> List[UserProject]:
        """
        Get all project roles for a user.

        Args:
            user_id: User ID

        Returns:
            List of UserProject objects for the user
        """
        records = await self.filter_by(user_id=user_id)
        return [UserProject.from_dict(r) for r in records]


class ServiceRepository(SilverbulletRepository[Service]):
    """
    Service repository for SilverBullet storage.

    File: /psw-data/services.json
    """

    def __init__(self):
        super().__init__("service", "/psw-data/services.json")

    async def get_by_project(self, project_id: int) -> List[Service]:
        """
        Get all services for a project.

        Args:
            project_id: Project ID

        Returns:
            List of Service objects belonging to the project
        """
        records = await self.filter_by(project_id=project_id)
        return [Service.from_dict(r) for r in records]

    async def get_by_type(self, service_type: int) -> List[Service]:
        """
        Get all services of a specific type.

        Args:
            service_type: Service type (0=markdown, 1=memory)

        Returns:
            List of Service objects with the specified type
        """
        records = await self.filter_by(service_type=service_type)
        return [Service.from_dict(r) for r in records]


class ManifestRepository(SilverbulletRepository[Manifest]):
    """
    Manifest repository for SilverBullet storage.

    File: /psw-data/manifests.json
    """

    def __init__(self):
        super().__init__("manifest", "/psw-data/manifests.json")

    async def get_by_service(self, service_id: int) -> List[Manifest]:
        """
        Get all manifests for a service.

        Args:
            service_id: Service ID

        Returns:
            List of Manifest objects belonging to the service
        """
        records = await self.filter_by(service_id=service_id)
        return [Manifest.from_dict(r) for r in records]

    async def get_by_service_and_type(
        self, service_id: int, file_type: str
    ) -> List[Manifest]:
        """
        查询某服务下指定 file_type 的清单。

        用于：项目下找 shared 清单 / system 清单。
        """
        records = await self.filter_by(service_id=service_id, file_type=file_type)
        return [Manifest.from_dict(r) for r in records]

    async def get_by_file_type(self, file_type: str) -> List[Manifest]:
        """按 file_type 全量查询（跨服务）。"""
        records = await self.filter_by(file_type=file_type)
        return [Manifest.from_dict(r) for r in records]


class DocumentRepository(SilverbulletRepository[Document]):
    """
    Document metadata repository for SilverBullet storage.

    File: /psw-data/documents.json

    支持按 scope / owner_id / is_public_read 等新字段查询。
    历史 manifest 维度的查询（get_by_manifest）保持兼容。
    """

    def __init__(self):
        super().__init__("document", "/psw-data/documents.json")

    async def get_by_manifest(self, manifest_id: int) -> List[Document]:
        """
        Get all documents for a manifest.

        Args:
            manifest_id: Manifest ID

        Returns:
            List of Document objects belonging to the manifest
        """
        records = await self.filter_by(manifest_id=manifest_id)
        return [Document.from_dict(r) for r in records]

    async def get_by_content_id(self, content_id: int) -> Optional[Document]:
        """
        Get document by content ID.

        Args:
            content_id: Document content ID

        Returns:
            Document object if found, None otherwise
        """
        records = await self.filter_by(content_id=content_id)
        return Document.from_dict(records[0]) if records else None

    async def get_by_scope(self, scope: str) -> List[Document]:
        """按文件范围（project / shared / system）查询文档列表。"""
        records = await self.filter_by(scope=scope)
        return [Document.from_dict(r) for r in records]

    async def get_by_owner(self, owner_id: int, scope: Optional[str] = None) -> List[Document]:
        """
        查询某用户创建的所有文件；可叠加 scope 过滤。

        Args:
            owner_id: 文档创建者用户 ID
            scope:    限定文件范围（project / shared / system），None 表示不限
        """
        if scope is None:
            records = await self.filter_by(owner_id=owner_id)
        else:
            records = await self.filter_by(owner_id=owner_id, scope=scope)
        return [Document.from_dict(r) for r in records]


class DocumentContentRepository(SilverbulletRepository[DocumentContent]):
    """
    Document content repository for SilverBullet storage.

    File: /psw-data/document_contents.json
    """

    def __init__(self):
        super().__init__("document_content", "/psw-data/document_contents.json")

    async def get_by_ids(self, content_ids: List[int]) -> dict:
        """
        批量按 ID 读取文档内容，用于消除 DocumentService 列表的 N+1。

        Args:
            content_ids: 文档内容 ID 列表

        Returns:
            {content_id: content_str} 字典
        """
        if not content_ids:
            return {}
        records = await self.filter_in("id", content_ids)
        return {r.get("id"): r.get("content") for r in records}


class LLMUsageLogRepository(SilverbulletRepository[LLMUsageLog]):
    """
    LLM 使用日志仓库 — 持久化到 /psw-data/llm_usage_logs.json

    每次 LLM 调用都会写入一条记录（即便失败也会记录 status='error'）。
    用于：
    - admin UI 展示调用次数 / Token 用量
    - 后续按用户 / 服务维度核算 / 限额
    """

    def __init__(self):
        super().__init__("llm_usage_log", "/psw-data/llm_usage_logs.json", cache_ttl=10)

    async def get_recent(self, limit: int = 100) -> List[LLMUsageLog]:
        """返回最近 N 条日志（按 id 倒序）。"""
        records = await self.get_all()
        records.sort(key=lambda r: r.get("id") or 0, reverse=True)
        return [LLMUsageLog.from_dict(r) for r in records[:limit]]

    async def aggregate_stats(self) -> Dict[str, Any]:
        """
        聚合统计：调用次数、Token 总量、按模型/用户/operation 拆分。

        Returns:
            dict 形如:
            {
              "total_calls": int,
              "ok_calls": int,
              "error_calls": int,
              "total_prompt_tokens": int,
              "total_completion_tokens": int,
              "total_tokens": int,
              "by_model": { "gpt-4o": {...}, ... },
              "by_operation": { "context_refine": {...}, ... },
              "by_user": { "1": {...}, ... },
            }
        """
        records = await self.get_all()
        stats: Dict[str, Any] = {
            "total_calls": len(records),
            "ok_calls": 0,
            "error_calls": 0,
            "total_prompt_tokens": 0,
            "total_completion_tokens": 0,
            "total_tokens": 0,
            "by_model": {},
            "by_operation": {},
            "by_user": {},
        }
        for r in records:
            if r.get("status") == "error":
                stats["error_calls"] += 1
            else:
                stats["ok_calls"] += 1
            p = int(r.get("prompt_tokens") or 0)
            c = int(r.get("completion_tokens") or 0)
            t = int(r.get("total_tokens") or 0)
            stats["total_prompt_tokens"] += p
            stats["total_completion_tokens"] += c
            stats["total_tokens"] += t

            model = r.get("model") or "unknown"
            b = stats["by_model"].setdefault(model, {"calls": 0, "tokens": 0})
            b["calls"] += 1
            b["tokens"] += t

            op = r.get("operation") or "unknown"
            b = stats["by_operation"].setdefault(op, {"calls": 0, "tokens": 0})
            b["calls"] += 1
            b["tokens"] += t

            uid = r.get("user_id")
            if uid is not None:
                key = str(uid)
                b = stats["by_user"].setdefault(key, {"calls": 0, "tokens": 0})
                b["calls"] += 1
                b["tokens"] += t
        return stats


class KeywordRepository(SilverbulletRepository[Keyword]):
    """
    关键词仓库 — 持久化到 /psw-data/keywords.json

    关键词分两种 scope：
    - 'global'   : 全局共享，所有 service 自动继承
    - 'service'  : 服务级覆盖，仅在调用所属 service 的 LLM prompt 时替换/补充
    """

    def __init__(self):
        super().__init__("keyword", "/psw-data/keywords.json")

    async def get_global(self) -> List[Keyword]:
        records = await self.filter_by(scope="global")
        return [Keyword.from_dict(r) for r in records]

    async def get_for_service(self, service_id: int) -> List[Keyword]:
        """获取某个 service 专属的关键词（不含 global）。"""
        records = await self.filter_by(scope="service", service_id=service_id)
        return [Keyword.from_dict(r) for r in records]

    async def get_combined(self, service_id: Optional[int] = None) -> List[Keyword]:
        """
        返回 service 级 + global 级关键词的并集（service 在前，global 在后）。

        业务上 service 级优先级更高（更贴近当前业务域），但 prompt 拼接时
        全部喂给 LLM，让 LLM 自行判断权重。
        """
        result: List[Keyword] = []
        if service_id is not None:
            result.extend(await self.get_for_service(service_id))
        result.extend(await self.get_global())
        return result
