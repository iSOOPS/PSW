"""
=====================================================
PSW MCP Tools — 工具注册与分发
=====================================================

3 个工具（v3.1 apiKey 重构）：
    1. md_query     查询 md 内容（mcp.md）
    2. md_delete    删除 md 内容（mcp.md）
    3. md_upsert    新增或更新 md 内容（mcp.md）

3 个 MD 工具共享 [检索步骤] + [执行步骤] 模式（见 psw.mcp.md.operations）。
鉴权方式：apiKey header（HTTP 模式自动注入）/ arguments.api_key（stdio 模式显式传参）。

注意：MD 操作的 import 在 handler 函数内做（避免 mcp.md ↔ mcp.tools 循环依赖）。
"""

import json
import logging
from typing import Any, Dict, List, Optional

from psw.models.silverbullet_models import User

logger = logging.getLogger(__name__)


# ==================== 工具 schema（3 个） ====================

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "md_query",
        "description": (
            "查询 md 内容。"
            "流程：先按文档路径（项目/业务类型/清单名称）检索到候选清单内容，"
            "再以标题+标签与候选做相似度匹配（标题 60% + 标签 40%，阈值默认 90%），"
            "匹配成功返回唯一 md 内容；匹配失败返回查询不到。"
        ),
        "annotations": {
            "title": "查询 MD",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "api_key": {"type": "string", "description": "PSW 授权 apiKey"},
                "path": {
                    "type": "string",
                    "description": "文档路径：项目/业务类型/清单（项目名小写英文数字下划线，业务类型+清单名自由）",
                    "minLength": 3,
                },
                "title": {
                    "type": "string",
                    "description": "标题（用于相似度匹配，可选但强烈建议传）",
                    "maxLength": 128,
                },
                "tags": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 64,
                        "pattern": "^[a-z][a-z0-9_-]*$",
                    },
                    "description": "标签列表（英文小写，多个用于相似度匹配）",
                },
                "source_path": {
                    "type": "string",
                    "description": "来源路径（进一步缩小候选，可选）",
                    "minLength": 1,
                },
                "threshold": {
                    "type": "number",
                    "description": "相似度阈值（0.0-1.0，默认 0.90）",
                    "default": 0.90,
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
            },
            "required": ["api_key", "path"],
        },
    },
    {
        "name": "md_delete",
        "description": (
            "删除 md 内容。"
            "流程：按路径定位唯一 manifest，再在 manifest 内按 source_path 查 md；"
            "查到 1 个则删除；查不到或路径不存在则返回查询不到。"
        ),
        "annotations": {
            "title": "删除 MD",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "api_key": {"type": "string", "description": "PSW 授权 apiKey"},
                "path": {
                    "type": "string",
                    "description": "文档路径：项目/业务类型/清单",
                    "minLength": 3,
                },
                "source_path": {
                    "type": "string",
                    "description": "来源路径（在 manifest 内唯一定位 md，必填）",
                    "minLength": 1,
                },
            },
            "required": ["api_key", "path", "source_path"],
        },
    },
    {
        "name": "md_upsert",
        "description": (
            "新增或更新 md 内容（合并 create + update）。"
            "流程：[检索步骤] 路径定位 manifest，source_path 在 manifest 内查 md；"
            "0 个 → auto-create 路径节点（项目英文默认不共享 / 业务类型 markdown / 清单默认空）"
            "+ LLM 抽取 title/tags/content 写入新 md；"
            "1 个 → 算法匹配（标题 60% + 标签 40%，阈值 90%）："
            "满足相似度 → LLM 参考旧 md 改写，语义合并式覆盖；"
            "不满足 → 删除原 md + LLM 抽取新内容 + 写入新 md（新 id）。"
            "auto-create 时，调用方可通过 project_name_cn / project_description / "
            "service_description / manifest_description 提供新节点的元数据；"
            "manifest.file_path 由服务端按 path 同形自动生成。"
        ),
        "annotations": {
            "title": "新增或更新 MD",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "api_key": {"type": "string", "description": "PSW 授权 apiKey"},
                "path": {
                    "type": "string",
                    "description": "文档路径：项目/业务类型/清单",
                    "minLength": 3,
                },
                "title": {"type": "string", "description": "标题", "minLength": 1, "maxLength": 128},
                "tags": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "minLength": 1,
                        "maxLength": 64,
                        "pattern": "^[a-z][a-z0-9_-]*$",
                    },
                    "description": "标签列表（英文小写，多个用于相似度匹配）",
                },
                "source_path": {
                    "type": "string",
                    "description": "来源路径（manifest 内定位 md / 缺失时 auto-create 节点）",
                    "minLength": 1,
                },
                "content": {
                    "type": "string",
                    "description": "md 全文内容",
                    "minLength": 1,
                    "maxLength": 100000,
                },
                "threshold": {
                    "type": "number",
                    "description": "相似度阈值（0.0-1.0，默认 0.90）",
                    "default": 0.90,
                    "minimum": 0.0,
                    "maximum": 1.0,
                },
                "project_name_cn": {
                    "type": "string",
                    "description": "项目中文名（可选，仅在 auto-create 新建 project 时使用）",
                    "maxLength": 128,
                },
                "project_description": {
                    "type": "string",
                    "description": "项目描述（可选，仅在 auto-create 新建 project 时使用）",
                    "maxLength": 1000,
                },
                "service_description": {
                    "type": "string",
                    "description": "服务/业务类型描述（可选，仅在 auto-create 新建 service 时使用）",
                    "maxLength": 1000,
                },
                "manifest_description": {
                    "type": "string",
                    "description": "清单描述（可选，仅在 auto-create 新建 manifest 时使用）；清单的 file_path 由服务端按 path 同形自动生成",
                    "maxLength": 1000,
                },
            },
            "required": ["api_key", "path", "title", "content"],
        },
    },
]


# ==================== 鉴权 ====================

# 需要 apiKey 的工具集合（在 server.py 的 _inject_api_key 中使用）
AUTH_REQUIRED_TOOLS = {"md_query", "md_delete", "md_upsert"}


async def _verify_apikey_and_get_user(api_key: str) -> Optional[User]:
    from psw.services.user_service import UserService
    service = UserService()
    return await service.authenticate_by_api_key(api_key)


async def _require_user(api_key: Optional[str]) -> User:
    if not api_key:
        raise ValueError("api_key is required for this operation")
    user = await _verify_apikey_and_get_user(api_key)
    if not user:
        raise ValueError("invalid or inactive api_key")
    return user


# ==================== 工具 handler ====================

async def call_md_query(args: Dict[str, Any]) -> str:
    api_key = args.get("api_key")
    user = await _require_user(api_key)

    from psw.mcp.md import MDQuery, parse_md_path

    path = args.get("path") or ""
    pc = parse_md_path(path)
    if pc.levels < 1:
        raise ValueError("path is required (format: project/service/manifest)")

    op = MDQuery()
    result = await op.execute(
        path=path,
        title=args.get("title"),
        tags=args.get("tags") or [],
        source_path=args.get("source_path"),
        threshold=float(args.get("threshold", 0.90)),
    )
    result["_user_id"] = user.id
    return json.dumps(result, ensure_ascii=False)


async def call_md_delete(args: Dict[str, Any]) -> str:
    api_key = args.get("api_key")
    user = await _require_user(api_key)

    from psw.mcp.md import MDDelete, parse_md_path

    path = args.get("path") or ""
    pc = parse_md_path(path)
    if pc.levels < 1:
        raise ValueError("path is required (format: project/service/manifest)")
    source_path = args.get("source_path")
    if not source_path:
        raise ValueError("source_path is required for md_delete")

    op = MDDelete()
    result = await op.execute(
        path=path,
        source_path=source_path,
    )
    result["_user_id"] = user.id
    return json.dumps(result, ensure_ascii=False)


async def call_md_upsert(args: Dict[str, Any]) -> str:
    api_key = args.get("api_key")
    user = await _require_user(api_key)

    from psw.mcp.md import MDUpsert, parse_md_path

    path = args.get("path") or ""
    pc = parse_md_path(path)
    if pc.levels < 1:
        raise ValueError("path is required (format: project/service/manifest)")

    title = args.get("title") or ""
    content = args.get("content") or ""
    if not title:
        raise ValueError("title is required for md_upsert")
    if not content:
        raise ValueError("content is required for md_upsert")

    op = MDUpsert()
    result = await op.execute(
        path=path,
        title=title,
        content=content,
        tags=args.get("tags") or [],
        source_path=args.get("source_path"),
        threshold=float(args.get("threshold", 0.90)),
        owner_id=user.id,
        project_name_cn=args.get("project_name_cn"),
        project_description=args.get("project_description"),
        service_description=args.get("service_description"),
        manifest_description=args.get("manifest_description"),
    )
    result["_user_id"] = user.id
    return json.dumps(result, ensure_ascii=False)


# ==================== 工具分发 ====================

class ToolNotFoundError(ValueError):
    """未知工具名：协议层应返回 -32602 InvalidParams。"""
    def __init__(self, tool_name: str):
        super().__init__(f"Unknown tool: {tool_name}")
        self.tool_name = tool_name


TOOL_HANDLERS: Dict[str, Any] = {
    "md_query": call_md_query,
    "md_delete": call_md_delete,
    "md_upsert": call_md_upsert,
}


async def call_tool(tool_name: str, arguments: Dict[str, Any]) -> str:
    """
    统一工具调用入口。

    Raises:
        ToolNotFoundError: 未知工具名（协议层 → -32602 InvalidParams）
        ValueError:        业务可预期错误（协议层 → isError=True + content JSON）
        Exception:         内部错误（协议层 → isError=True + 脱敏 + 记录日志）

    Returns:
        成功时的 JSON 字符串（协议层会包到 content[0].text）
    """
    handler = TOOL_HANDLERS.get(tool_name)
    if not handler:
        raise ToolNotFoundError(tool_name)
    return await handler(arguments or {})
