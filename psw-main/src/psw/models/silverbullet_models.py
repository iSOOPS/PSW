"""
Pydantic models for SilverBullet JSON storage migration.

These models provide serialization/deserialization support for JSON file storage,
mirroring the SQLAlchemy ORM models but adapted for JSON persistence.
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class ServiceType:
    MARKDOWN = 0
    MEMORY = 1
    SILVERBULLET = 2


class FileScope:
    """
    文件范围常量：用于在 Document / Manifest 上标识"文件属于哪一类"。

    - PROJECT:  项目文件 - 仅限项目成员/创建者读写
    - SHARED:   共享文件 - 所有登录用户只读，创建者可写
    - SYSTEM:   系统文件 - 仅 admin 可写，其他人只读
    """
    PROJECT = "project"
    SHARED = "shared"
    SYSTEM = "system"

    @classmethod
    def all(cls) -> List[str]:
        return [cls.PROJECT, cls.SHARED, cls.SYSTEM]


def _serialize_datetime(value: Optional[datetime]) -> Optional[str]:
    """Serialize datetime to ISO format string."""
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return value.isoformat()


def _deserialize_datetime(value: Optional[str]) -> Optional[datetime]:
    """Deserialize ISO format string to datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


class User(BaseModel):
    """
    User model for SilverBullet storage.

    Fields:
        id: Primary key
        account: Unique account name (max 64 chars, human-readable identifier)
        api_key: API key for authentication (max 64 chars)
        username: Display name (max 128 chars)
        is_superuser: Admin flag (default False)
        is_active: Account active flag (default True)
        created_at: Account creation timestamp
        updated_at: Last update timestamp
    """

    id: Optional[int] = None
    account: str
    api_key: str = ""
    username: Optional[str] = None
    is_superuser: bool = False
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "account": self.account,
            "api_key": self.api_key,
            "username": self.username,
            "is_superuser": self.is_superuser,
            "is_active": self.is_active,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "User":
        """Deserialize from dict storage format.

        兼容历史数据：若 JSON 中存在 password 字段（v3.0 之前版本遗留），会被静默忽略。
        缺失 api_key 的旧数据，api_key 置为空字符串。
        """
        return cls(
            id=data.get("id"),
            account=data["account"],
            api_key=data.get("api_key", ""),
            username=data.get("username"),
            is_superuser=data.get("is_superuser", False),
            is_active=data.get("is_active", True),
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )


class Project(BaseModel):
    """
    Project model for SilverBullet storage.

    Fields:
        id: Primary key
        name: Project English name (unique identifier, max 128 chars)
        name_cn: Project Chinese name for display (max 128 chars)
        description: Project description
        is_public: Public project flag (visible to all logged-in users)
        owner_id: Foreign key to users.id
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """

    id: Optional[int] = None
    name: str
    name_cn: Optional[str] = None
    description: Optional[str] = None
    is_public: bool = False
    owner_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "name": self.name,
            "name_cn": self.name_cn,
            "description": self.description,
            "is_public": self.is_public,
            "owner_id": self.owner_id,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            name=data["name"],
            name_cn=data.get("name_cn"),
            description=data.get("description"),
            is_public=data.get("is_public", False),
            owner_id=data["owner_id"],
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )


class UserProject(BaseModel):
    """
    User-Project association model for SilverBullet storage.

    Fields:
        id: Primary key
        user_id: Foreign key to users.id
        project_id: Foreign key to projects.id
        role: Role in project (default "member")
        created_at: Creation timestamp
    """

    id: Optional[int] = None
    user_id: int
    project_id: int
    role: str = "member"
    created_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "project_id": self.project_id,
            "role": self.role,
            "created_at": _serialize_datetime(self.created_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "UserProject":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            user_id=data["user_id"],
            project_id=data["project_id"],
            role=data.get("role", "member"),
            created_at=_deserialize_datetime(data.get("created_at")),
        )


class Service(BaseModel):
    """
    Service model for SilverBullet storage.

    Fields:
        id: Primary key
        name: Service name (max 128 chars)
        description: Service description
        service_type: Service type (0=markdown, 1=memory)
        abilities: JSON list of ability identifiers (e.g., ["sisyphus", "oracle"])
        project_id: Foreign key to projects.id
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """

    id: Optional[int] = None
    name: str
    description: Optional[str] = None
    service_type: int = 0
    abilities: Optional[List[str]] = None
    project_id: int
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "service_type": self.service_type,
            "abilities": self.abilities,
            "project_id": self.project_id,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Service":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            name=data["name"],
            description=data.get("description"),
            service_type=data.get("service_type", 0),
            abilities=data.get("abilities"),
            project_id=data["project_id"],
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )


class Manifest(BaseModel):
    """
    Manifest model for SilverBullet storage.

    Fields:
        id: Primary key
        name: Manifest name (max 128 chars)
        description: Manifest description
        service_id: Foreign key to services.id
        file_path: File path (max 512 chars)
        content: Manifest content (text)
        file_type: 文件分类 - 'project' (项目清单) / 'shared' (共享清单) / 'system' (系统清单)
            - 兼容历史数据: 缺省时按 'project' 处理
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """

    id: Optional[int] = None
    name: str
    description: Optional[str] = None
    service_id: int
    file_path: Optional[str] = None
    content: Optional[str] = None
    file_type: str = FileScope.PROJECT
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "service_id": self.service_id,
            "file_path": self.file_path,
            "content": self.content,
            "file_type": self.file_type,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Manifest":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            name=data["name"],
            description=data.get("description"),
            service_id=data["service_id"],
            file_path=data.get("file_path"),
            content=data.get("content"),
            file_type=data.get("file_type", FileScope.PROJECT),
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )


class Document(BaseModel):
    """
    Document metadata model for SilverBullet storage.

    设计要点：
    - Document 既服务于"清单(manifest)下的文档"，也直接承担"MD 文件管理"中
      三类文件（项目 / 共享 / 系统）的元信息载体。
    - scope:     文档所属业务域。可为 'project' (项目文件) / 'shared' (共享文件) /
                 'system' (系统文件)。当 scope == 'project' 时，manifest_id 必须指向
                 同一个 project 下的 manifest。兼容历史数据：缺省按 'project'。
    - owner_id:  文档创建者用户 ID。用于"项目文件/共享文件"中的写权限判定
                 (仅 owner_id == current_user.id 或 admin 可写)。
    - is_public_read: 共享文件场景下，对所有登录用户开放只读访问；项目/系统文件
                 不受此标志影响（项目文件受 manifest/service/member 控制）。
    - file_type: 与 scope 同步冗余存储，方便按业务筛选/统计。前端 UI 用该字段
                 决定 tab 渲染。

    Fields:
        id: Primary key
        manifest_id: Foreign key to manifests.id (兼容历史 project scope)
        source_path: Source path in project (max 1024 chars)
        storage_path: Storage path for external service (max 1024 chars)
        file_path: Logical file path for the markdown source (max 512 chars)
        title: Document title (max 512 chars)
        tags: JSON list of tag strings
        content_id: Foreign key to document_contents.id
        owner_id: 创建者用户 ID（系统文件缺省 0，代表系统内置）
        scope: 'project' | 'shared' | 'system'
        file_type: 与 scope 同步冗余的字符串值
        is_public_read: 是否对所有登录用户开放只读（共享文件恒为 True）
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """

    id: Optional[int] = None
    manifest_id: Optional[int] = None
    source_path: Optional[str] = None
    storage_path: Optional[str] = None
    file_path: Optional[str] = None
    title: Optional[str] = None
    tags: Optional[List[str]] = None
    content_id: Optional[int] = None
    owner_id: Optional[int] = None
    scope: str = FileScope.PROJECT
    file_type: str = FileScope.PROJECT
    is_public_read: bool = False
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "manifest_id": self.manifest_id,
            "source_path": self.source_path,
            "storage_path": self.storage_path,
            "file_path": self.file_path,
            "title": self.title,
            "tags": self.tags,
            "content_id": self.content_id,
            "owner_id": self.owner_id,
            "scope": self.scope,
            "file_type": self.file_type,
            "is_public_read": self.is_public_read,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Document":
        """Deserialize from dict storage format.

        兼容历史数据：若 JSON 中缺少 scope/file_type/owner_id 字段，
        按缺省值处理（旧数据默认视为 project scope）。
        """
        scope = data.get("scope", FileScope.PROJECT)
        return cls(
            id=data.get("id"),
            manifest_id=data.get("manifest_id"),
            source_path=data.get("source_path"),
            storage_path=data.get("storage_path"),
            file_path=data.get("file_path"),
            title=data.get("title"),
            tags=data.get("tags"),
            content_id=data.get("content_id"),
            owner_id=data.get("owner_id"),
            scope=scope,
            file_type=data.get("file_type", scope),
            is_public_read=data.get("is_public_read", scope == FileScope.SHARED),
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )


class DocumentContent(BaseModel):
    """
    Document content model for SilverBullet storage.

    Fields:
        id: Primary key
        content: Document actual content (text)
        created_at: Creation timestamp
        updated_at: Last update timestamp
    """

    id: Optional[int] = None
    content: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "content": self.content,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DocumentContent":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            content=data.get("content"),
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )


class LLMUsageLog(BaseModel):
    """
    LLM 使用日志模型 — 持久化到 /psw-data/llm_usage_logs.json

    用于统计 LLM 调用次数、Token 用量、用户/服务维度核算。

    Fields:
        id: Primary key
        timestamp: 调用时间（ISO 格式）
        operation: 调用方标记，如 'context_refine' / 'document_simulate' / 'document_organize'
        provider: 模型提供方 'anthropic' | 'openai' | 'openai-compatible'
        model: 模型名，如 'claude-3-5-sonnet-20241022' / 'gpt-4o'
        prompt_tokens: 提示 token 数
        completion_tokens: 输出 token 数
        total_tokens: 总 token 数
        user_id: 触发该调用的用户 ID（可空）
        scope: 调用上下文范围 (project|service|manifest)，便于排查
        scope_id: 范围对应的 ID
        duration_ms: 调用耗时（毫秒）
        status: 'ok' | 'error'
        error: 失败时的错误摘要
    """

    id: Optional[int] = None
    timestamp: Optional[datetime] = None
    operation: str = "unknown"
    provider: str = "openai"
    model: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    user_id: Optional[int] = None
    scope: Optional[str] = None
    scope_id: Optional[int] = None
    duration_ms: int = 0
    status: str = "ok"
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "timestamp": _serialize_datetime(self.timestamp),
            "operation": self.operation,
            "provider": self.provider,
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "user_id": self.user_id,
            "scope": self.scope,
            "scope_id": self.scope_id,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "LLMUsageLog":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            timestamp=_deserialize_datetime(data.get("timestamp")),
            operation=data.get("operation", "unknown"),
            provider=data.get("provider", "openai"),
            model=data.get("model", ""),
            prompt_tokens=int(data.get("prompt_tokens") or 0),
            completion_tokens=int(data.get("completion_tokens") or 0),
            total_tokens=int(data.get("total_tokens") or 0),
            user_id=data.get("user_id"),
            scope=data.get("scope"),
            scope_id=data.get("scope_id"),
            duration_ms=int(data.get("duration_ms") or 0),
            status=data.get("status", "ok"),
            error=data.get("error"),
        )


class Keyword(BaseModel):
    """
    关键词模型 — 持久化到 /psw-data/keywords.json

    支持两级作用域：
    - scope='global'   全局关键词，所有服务/项目可共享
    - scope='service'  服务级关键词，仅覆盖 service_id 所属清单

    Fields:
        id: Primary key
        scope: 'global' | 'service'
        service_id: 当 scope='service' 时必填
        keyword: 关键词文本（小写归一化）
        weight: 权重 0.0-10.0（影响喂给 LLM 时的排序/优先级，可选）
        category: 分类标签（可选），如 'tech' / 'product' / 'domain'
        description: 关键词的说明（可选，喂给 LLM 时作为语义补充）
        created_at: 创建时间
        updated_at: 更新时间
    """

    id: Optional[int] = None
    scope: str = "global"  # 'global' | 'service'
    service_id: Optional[int] = None
    keyword: str
    weight: float = Field(default=1.0, ge=0.0, le=10.0)
    category: Optional[str] = None
    description: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for JSON storage."""
        return {
            "id": self.id,
            "scope": self.scope,
            "service_id": self.service_id,
            "keyword": self.keyword,
            "weight": self.weight,
            "category": self.category,
            "description": self.description,
            "created_at": _serialize_datetime(self.created_at),
            "updated_at": _serialize_datetime(self.updated_at),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Keyword":
        """Deserialize from dict storage format."""
        return cls(
            id=data.get("id"),
            scope=data.get("scope", "global"),
            service_id=data.get("service_id"),
            keyword=data.get("keyword", ""),
            weight=float(data.get("weight") or 1.0),
            category=data.get("category"),
            description=data.get("description"),
            created_at=_deserialize_datetime(data.get("created_at")),
            updated_at=_deserialize_datetime(data.get("updated_at")),
        )
