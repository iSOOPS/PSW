"""
=====================================================
PSW MCP Tools — 工具注册与分发
=====================================================

只保留 4 个工具（v3 重构）：
    1. login        授权（账号密码 → JWT）
    2. md_query     查询 md 内容（mcp.md）
    3. md_delete    删除 md 内容（mcp.md）
    4. md_upsert    新增或更新 md 内容（mcp.md）— 合并了原 create + update

3 个 MD 工具共享 [检索步骤] + [执行步骤] 模式（见 psw.mcp.md.operations）。
旧 22 个业务工具（项目/服务/清单/文档 CRUD + 搜索 + Silverbullet + call_llm）已下线
——这些功能在 REST API 中仍然可用，admin HTML 已经完整支持。

注意：MD 操作的 import 在 handler 函数内做（避免 mcp.md ↔ mcp.tools 循环依赖）。
"""

import json
import logging
from typing import Any, Dict, List, Optional

from psw.config import settings
from psw.auth.jwt_handler import verify_token, create_access_token
from psw.repositories.repositories import UserRepository
from psw.models.silverbullet_models import User
from datetime import timedelta

logger = logging.getLogger(__name__)


# ==================== 工具 schema（4 个） ====================

MCP_TOOLS: List[Dict[str, Any]] = [
    {
        "name": "login",
        "description": "账号密码登录获取 JWT Token。后续所有工具调用必须在 arguments 中传入 token。",
        "annotations": {
            "title": "登录",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "account": {"type": "string", "description": "登录账号（唯一标识，非用户名/昵称）", "minLength": 1},
                "password": {"type": "string", "description": "密码（≥8 字符，满足强度要求）", "minLength": 8},
            },
            "required": ["account", "password"],
        },
    },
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
                "token": {"type": "string", "description": "JWT 认证令牌（通过 login 获取）"},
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
            "required": ["token", "path"],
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
                "token": {"type": "string", "description": "JWT 认证令牌"},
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
            "required": ["token", "path", "source_path"],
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
                "token": {"type": "string", "description": "JWT 认证令牌"},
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
            },
            "required": ["token", "path", "title", "content"],
        },
    },
]


# ==================== 鉴权 ====================

# 需要 token 的工具集合（在 server.py 的 _inject_auth_token 中使用）
AUTH_REQUIRED_TOOLS = {"md_query", "md_delete", "md_upsert"}


async def _verify_token_and_get_user(token: str) -> Optional[User]:
    from psw.config import settings as _s
    payload = verify_token(token)
    if not payload:
        logger.warning(
            f"[_verify_token] verify_token returned None for token={token[:20]}... "
            f"key_len={len(_s.SECRET_KEY)} alg={_s.ALGORITHM}"
        )
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    # 与 REST 鉴权链路对齐：token 必须仍存在于缓存中（登出后会失效）
    # cache 不可用时（backend=None）跳过严格校验，由 JWT 验证兜底
    from psw.cache.redis_cache import get_cache_manager
    try:
        cache_manager = await get_cache_manager()
        cached_token = await cache_manager.get_token(int(user_id))
        if cached_token is not None and cached_token != token:
            logger.warning(f"[_verify_token] token invalidated for user_id={user_id}")
            return None
    except Exception as e:
        logger.warning(f"[_verify_token] cache check failed (non-fatal): {e}")

    user_repo = UserRepository()
    user_data = await user_repo.get_by_id(int(user_id))
    if not user_data:
        logger.warning(f"[_verify_token] user_id={user_id} not found in users.json")
        return None
    user = User.from_dict(user_data)
    if not user.is_active:
        return None
    return user


async def _require_user(token: Optional[str]) -> User:
    if not token:
        raise ValueError("token is required for this operation")
    user = await _verify_token_and_get_user(token)
    if not user:
        raise ValueError("invalid or expired token")
    return user


# ==================== 工具 handler ====================

async def call_login(args: Dict[str, Any]) -> str:
    account = (args.get("account") or "").strip()
    password = args.get("password") or ""
    if not account or not password:
        raise ValueError("account and password are required")

    from psw.services.user_service import UserService
    svc = UserService()
    user = await svc.get_user_by_account(account)
    if not user:
        raise ValueError("invalid account or password")
    if not user.is_active:
        raise ValueError("user is inactive")

    if not svc.verify_password(password, user.password):
        raise ValueError("invalid account or password")

    access_token = create_access_token(
        # sub claim 必须是字符串（PyJWT 严格校验），str(id) 后 _verify_token 再 int()
        data={"sub": str(user.id), "account": user.account},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    # 与 REST 鉴权链路对齐：login 后写入 token cache，后续 _verify_token 才能通过
    # cache 不可用时非致命（fallback 走 JWT 验证），但有 cache 时严格匹配
    try:
        from psw.cache.redis_cache import get_cache_manager
        cache_manager = await get_cache_manager()
        await cache_manager.set_token(user.id, access_token)
    except Exception as e:
        logger.warning(f"[MCP login] cache set_token failed (non-fatal): {e}")

    return json.dumps(
        {
            "access_token": access_token,
            "token_type": "bearer",
            "user": {
                "id": user.id,
                "account": user.account,
                "username": user.username,
                "is_superuser": user.is_superuser,
            },
        },
        ensure_ascii=False,
    )


async def call_md_query(args: Dict[str, Any]) -> str:
    token = args.get("token")
    user = await _require_user(token)

    # 局部 import：避免 mcp.md → mcp.tools 循环依赖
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
    token = args.get("token")
    user = await _require_user(token)

    # 局部 import：避免 mcp.md → mcp.tools 循环依赖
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
    token = args.get("token")
    user = await _require_user(token)

    # 局部 import：避免 mcp.md → mcp.tools 循环依赖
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
    "login": call_login,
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
