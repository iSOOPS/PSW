"""
System Files Service

负责查看/管理"底层数据文件"：即所有持久化系统状态的 JSON 文件。
仅 admin 可见可写。

白名单固定为 9 个文件：
- /psw-data/users.json
- /psw-data/user_projects.json
- /psw-data/projects.json
- /psw-data/services.json
- /psw-data/manifests.json
- /psw-data/documents.json
- /psw-data/document_contents.json
- /.psw-cache/tokens.json
- /.psw-cache/users.json

所有访问通过 SilverbulletService（HTTP API 走 .fs），
文件名先过白名单再过 Sanitizer.clean_path 双重校验。
"""

import json
import logging
from typing import Dict, List, Optional
from psw.services.silverbullet_service import SilverbulletService
from psw.core.sanitizers import Sanitizer

logger = logging.getLogger(__name__)


SYSTEM_FILE_REGISTRY: List[Dict[str, str]] = [
    {
        "path": "/psw-data/users.json",
        "category": "user",
        "label": "用户账户",
        "description": "系统所有用户账户信息（密码已哈希）",
    },
    {
        "path": "/psw-data/user_projects.json",
        "category": "permission",
        "label": "用户-项目关联",
        "description": "用户与项目的成员/角色绑定",
    },
    {
        "path": "/psw-data/projects.json",
        "category": "project",
        "label": "项目元数据",
        "description": "项目本身（名称、公开性、owner）",
    },
    {
        "path": "/psw-data/services.json",
        "category": "service",
        "label": "服务定义",
        "description": "服务列表（type / abilities）",
    },
    {
        "path": "/psw-data/manifests.json",
        "category": "manifest",
        "label": "清单定义",
        "description": "清单列表（含 file_type 字段）",
    },
    {
        "path": "/psw-data/documents.json",
        "category": "document",
        "label": "文档元数据",
        "description": "文档列表（scope / owner_id / file_type）",
    },
    {
        "path": "/psw-data/document_contents.json",
        "category": "document",
        "label": "文档内容",
        "description": "文档 Markdown 实际内容（按 content_id 关联）",
    },
    {
        "path": "/.psw-cache/tokens.json",
        "category": "auth",
        "label": "鉴权 Token",
        "description": "用户 JWT token 持久化（Redis 不可用时的 fallback）",
    },
    {
        "path": "/.psw-cache/users.json",
        "category": "auth",
        "label": "用户缓存",
        "description": "用户信息快照（Redis 不可用时的 fallback）",
    },
]


class SystemFileNotFoundError(Exception):
    pass


class SystemFilesService:
    """系统底层数据文件的元数据服务。"""

    def __init__(self):
        self.sb = SilverbulletService.get_instance()
        self._allowed: Dict[str, Dict[str, str]] = {
            entry["path"]: entry for entry in SYSTEM_FILE_REGISTRY
        }

    def is_allowed(self, path: str) -> bool:
        return path in self._allowed

    def list_files(self) -> List[Dict[str, str]]:
        return list(SYSTEM_FILE_REGISTRY)

    def _validate_path(self, path: str) -> str:
        """校验：必须在白名单内 + 必须能通过 Sanitizer。返回 normalized 路径。"""
        if path not in self._allowed:
            raise SystemFileNotFoundError(f"Path '{path}' is not in the allowlist")
        safe = Sanitizer.clean_path(path)
        if not safe:
            raise SystemFileNotFoundError(f"Path '{path}' failed sanitizer check")
        normalized = f"/{safe}"
        if normalized not in self._allowed:
            raise SystemFileNotFoundError(
                f"Normalized path '{normalized}' not in allowlist"
            )
        return normalized

    async def read_file(self, path: str) -> Dict[str, object]:
        """
        读取系统文件并尝试解析为 JSON。

        包含大小、解析后结构、原始文本（用于不可解析或文本格式时回退展示）。
        """
        normalized = self._validate_path(path)
        content = await self.sb.read_file(normalized)
        if content is None:
            content = ""

        size = len(content.encode("utf-8"))
        is_json = False
        parsed = None
        parse_error: Optional[str] = None
        if content.strip():
            try:
                parsed = json.loads(content)
                is_json = True
            except json.JSONDecodeError as e:
                parse_error = str(e)

        meta = self._allowed[normalized]
        return {
            "path": normalized,
            "label": meta["label"],
            "category": meta["category"],
            "description": meta["description"],
            "size": size,
            "is_json": is_json,
            "parsed": parsed,
            "raw_content": content,
            "parse_error": parse_error,
        }

    async def write_file(
        self,
        path: str,
        raw_content: str,
        parsed_payload: Optional[object] = None,
    ) -> Dict[str, object]:
        """
        写回系统文件。

        策略：
        1. 若提供 parsed_payload（前端以 JSON 对象形式回传），优先用 json.dumps 重新序列化
        2. 否则按 raw_content 原样写入
        3. 写入前对 content 做 JSON 解析校验（白名单内的 .json 文件），失败则拒绝
        """
        normalized = self._validate_path(path)
        meta = self._allowed[normalized]

        if parsed_payload is not None:
            try:
                payload_text = json.dumps(
                    parsed_payload, ensure_ascii=False, indent=2
                )
            except (TypeError, ValueError) as e:
                raise ValueError(f"Invalid JSON payload: {e}")
        else:
            payload_text = raw_content

        if meta["category"] in (
            "user", "permission", "project", "service",
            "manifest", "document", "auth",
        ) and not normalized.endswith(".json"):
            pass

        if normalized.endswith(".json"):
            try:
                json.loads(payload_text)
            except json.JSONDecodeError as e:
                raise ValueError(
                    f"Refusing to write non-JSON content to {normalized}: {e}"
                )

        ok = await self.sb.write_file(normalized, payload_text)
        if not ok:
            raise IOError(f"Failed to write {normalized} to Silverbullet")

        return {
            "path": normalized,
            "size": len(payload_text.encode("utf-8")),
            "message": "written",
        }
