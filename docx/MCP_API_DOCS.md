# PSW MCP 接口文档

> **文档定位**：本文档是 PSW **MCP 协议层** 的完整接口参考，包含 4 个工具的 schema、调用示例、错误处理、协议细节。
> **配套文档**：
> - 设计 / 架构 / 存储 / 安全 → [`PSW_DESIGN.md`](./PSW_DESIGN.md)
> - 安装 / 部署 / opencode 接入 → [`../INSTALL.md`](../INSTALL.md)
> - 服务器部署 → [`../server-config/README.md`](../server-config/README.md)
> - opencode skill 本地化 → [`../skills-config/`](../skills-config/)
>
> **读者画像**：
> - 🤖 **Agent 开发者**：要写调用 PSW MCP 的客户端代码 → 看 § 工具详情 + § 调用示例
> - 🔌 **API 集成方**：要把 PSW 集成到自己的系统 → 看 § 协议概述 + § 认证 + § 错误处理
> - 🛠️ **PSW 维护者**：要改 mcp/ 模块 → 看 § 14 子模块结构 + § 15 LLM 集成层

---

## 变更记录

> **v3.0 重构版**（2026-06-14） + **v3.0.1 清理版**（2026-06-15）
> JSON-RPC 2.0 / MCP `2024-11-05` · 端点 `POST /api/v1/context/mcp` · **4 个工具**
>
> **v3.0.1 变更**：
> 1. **stdio 模式崩溃修复**：`config.py::validate_secret_key()` 所有错误/警告 `print(...)` 改用 `file=sys.stderr` 输出，避免 banner 字符串污染 JSON-RPC 流。
> 2. **INITIALIZED_CLIENTS 内存泄漏修复**：原 `set` 永不清空；改为 `Dict[client_id, last_seen_at]`，复用 `_periodic_cleanup_task` 按 `SSE_SESSION_TTL_SECONDS` 过期清理。
> 3. **`mcp_stdio_server.py` 行数**：实际 115 行（§11.1 中"91 行"为 v2.1.2 时代数据，已修正）。
>
> **重大变更（相对 v2.1.x）**：
> 1. **工具集从 28 → 4 个**：精简为 `login + md_query + md_delete + md_upsert`。旧 22 个业务 CRUD 工具（项目/服务/清单/文档 CRUD + 搜索 + Silverbullet + call_llm）已下线 → 这些能力在 REST API + admin.html 中仍然可用。
> 2. **目录 `project_context/` → `mcp/`**：顶层更名。`mcp/` 是 MCP 相关代码的稳定容器，未来新增 mcp 接口（如 timeline / config）也放在这里作为 `mcp/<name>/` 子包。
> 3. **MD 子模块 `mcp/md/`**：拆出 `path_parser`（路径解析）/ `matcher`（相似度算法）/ `retriever`（[检索步骤]）/ `operations`（[执行步骤] query/upsert/delete）四层独立模块，职责单一、可单独测试。
> 4. **LLM 抽象升级 `mcp/llm_controller.py`**：从旧 `mcp/llm.py` 的直 HTTP 客户端重构为基于 **LangChain BaseChatModel** 的统一抽象（支持 Anthropic / OpenAI / OpenAI-兼容三方），自动 Token 计量落 `LLMUsageLogRepository`（admin UI 可查）。
> 5. **关键词管理 `mcp/keywords.py`**：新增 `KeywordService` + `KeywordController`，两级作用域（global / service），喂给 LLM prompt 用。
> 6. **服务端协议层 `mcp/server.py` 升级到 v3.0**：
>    - SSE 会话加 TTL（30 分钟无活动自动清理），并发上限 100
>    - `_inject_auth_token` 支持批量请求
>    - SSE 首事件名 `ready` → 符合 MCP 规范的 `endpoint`
>    - 旧版 `/call` 与 `/call/{tool_name}` 接口移除（统一走 JSON-RPC）
>    - 错误信息脱敏（不再把内部异常原始文本返回）

---

## 协议概述

| 属性 | 值 |
|---|---|
| 服务名 | `psw-mcp` |
| 版本 | `3.0.0` |
| 协议版本 | `MCP 2024-11-05` |
| 端点 | `/api/v1/context/mcp` |
| 传输 | 直接 HTTP POST / SSE 长连接 |
| 方法 | `initialize`, `notifications/initialized`, `ping`, `tools/list`, `tools/call` |

**直接模式**：POST → JSON 响应
**SSE 模式**：
1. `GET /api/v1/context/mcp` → 建立 SSE，收到 `endpoint` 事件（携带 `sessionId` + `uri`）
2. `POST /api/v1/context/mcp` + `Mcp-Session-Id: <sessionId>` header → 结果通过 SSE 推送
3. `DELETE /api/v1/context/mcp` → 终止 SSE 会话

**SSE 会话管理**：
- TTL：`SSE_SESSION_TTL_SECONDS = 30 * 60`（30 分钟无活动自动清理）
- 上限：`SSE_SESSION_MAX_COUNT = 100`（同时活跃会话上限）
- 心跳：`SSE_KEEPALIVE_SECONDS = 15`（空注释帧）

---

## 认证

| 工具 | 是否需要 token |
|---|---|
| `login` | 否（本身是登录接口） |
| `md_query` | ✅ 必填 |
| `md_delete` | ✅ 必填 |
| `md_upsert` | ✅ 必填 |

`AUTH_REQUIRED_TOOLS = {"md_query", "md_delete", "md_upsert"}` 在 `mcp/tools.py` 定义。

**Token 注入方式**：

| 模式 | 说明 |
|---|---|
| **HTTP Header** | `Authorization: Bearer <token>` — `_inject_auth_token()` 自动注入到 `tools/call.arguments.token` |
| **stdio 参数** | `arguments.token` 字段（无 Header 通道，必须参数传） |

`MCP SDK 1.27` 在 stdio 模式的 `call_tool` 入口强制 schema 校验 —— `token` 标了 `required`，缺失会直接 `InvalidParams` 拒绝，业务层不会触发。

**获取 Token**：调用 `login` 工具传入 `account` + `password`（账号密码登录，JWT 签发同 REST 登录链路）。

---

## 工具速查

> 工具顺序与 `src/psw/mcp/tools.py::MCP_TOOLS` 注册顺序一致，共 **4 个**。

| # | 工具 | 认证 | 用途 |
|---|---|---|---|
| 1 | `login` | — | 账号密码登录获取 JWT |
| 2 | `md_query` | ✅ | 查询 md 内容（路径定位 + 算法/LLM 相似度匹配） |
| 3 | `md_delete` | ✅ | 删除 md 内容（按 source_path 在 manifest 内唯一定位） |
| 4 | `md_upsert` | ✅ | 新增或更新 md 内容（合并 create + update，LLM 整理/改写） |

---

## 工具详情

### `login`

| 参数 | 类型 | 必填 |
|---|---|---|
| `account` | string | ✅ |
| `password` | string | ✅ |

**业务链路**：
1. 校验 account / password 非空
2. `UserService.authenticate`（走 `bcrypt.checkpw`）
3. `jwt.encode` 生成 token（payload: `sub`=user_id(str) / `account` / `exp`）
4. 过期时间由 `settings.ACCESS_TOKEN_EXPIRE_MINUTES` 控制（默认 1440 分钟 = 24h）

**响应**：

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "account": "admin",
    "username": "系统管理员",
    "is_superuser": true
  }
}
```

---

### `md_query`

> **路径格式**：`项目名称/业务类型/清单名称`，三级。如 `psw/notes/api-reference`
> **项目名称必须英文**（仅小写字母/数字/下划线，以小写字母开头）

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| `token` | string | ✅ | — | JWT 认证令牌 |
| `path` | string | ✅ | — | 文档路径：`project/service/manifest` |
| `title` | string | ❌ | — | 标题（用于相似度匹配） |
| `tags` | string[] | ❌ | `[]` | 标签列表（用于相似度匹配） |
| `source_path` | string | ❌ | — | 来源路径（进一步缩小候选） |
| `threshold` | number | ❌ | `0.90` | 相似度阈值（0-1） |

**[检索步骤]**（跨 manifest 范围，由 `MDRetriever.resolve_scope` 执行）：
1. 解析 `path` → `(project, service)` 两级
2. 查 project → service → 该 service 下所有 manifests
3. 跨 manifest 范围取所有 documents
4. `source_path` 若有：精确匹配优先，其次包含匹配

**[执行步骤]**（由 `MDQuery.execute` 执行）：

| 候选数 | 流程 |
|---|---|
| `0` | 返回 `found=false` + `reason="no candidate found in scope"` |
| `1` | 直接返回（跳过 matcher） |
| `> 1` | `match_in_manifest` 算法匹配（title 60% + tag 40%，阈值 0.90）<br>命中 → 返回 `source="algorithm"`<br>不命中 → **LLM 降级**（`chat_json` 调 LLM 选最佳匹配，LLM 未配置则放弃） |

**算法层**（`mcp/md/matcher.py`）：
- 标题相似度：`title_similarity` = max(Jaccard tokens, Levenshtein ratio)，归一化（NFKC + 小写 + strip）
- 标签相似度：`tag_similarity` = Jaccard
- 组合：`combined = title * 0.60 + tag * 0.40`
- 阈值：`DEFAULT_THRESHOLD = 0.90`

**响应（命中）**：

```json
{
  "found": true,
  "source": "direct | algorithm | llm_fallback",
  "score": 1.0,
  "title_score": 1.0,
  "tag_score": 1.0,
  "document": {
    "id": 12,
    "manifest_id": 3,
    "title": "...",
    "tags": ["..."],
    "file_path": "/psw/notes/api-reference.md",
    "source_path": "...",
    "content": "完整 md 内容",
    "created_at": "2026-...",
    "updated_at": "2026-..."
  },
  "_user_id": 1
}
```

**响应（未命中）**：

```json
{
  "found": false,
  "reason": "no candidate found in scope",
  "project_id": 1,
  "project_name": "psw",
  "service_id": 1,
  "service_name": "notes",
  "manifests_searched": [1, 2, 3]
}
```

---

### `md_delete`

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `token` | string | ✅ | JWT 认证令牌 |
| `path` | string | ✅ | 文档路径（精确到 manifest） |
| `source_path` | string | ✅ | 在 manifest 内唯一定位 md |

**[检索步骤]**（`MDRetriever.retrieve`，单 manifest 范围）：
1. 解析 `path` 三级 → 唯一定位 manifest
2. 路径任一级缺失 → `deleted=false` + `missing_levels`
3. 取 manifest 下所有 documents
4. `source_path` 精确匹配（如有多个只删第一个，warning 日志记录）

**[执行步骤]**（`MDDelete.execute`）：
- 调 `DocumentService.delete_document` 删除 document + cascade content
- 同步清理 Silverbullet 真实文件

**响应（成功）**：

```json
{
  "deleted": true,
  "deleted_id": 12,
  "deleted_title": "...",
  "manifest_id": 3
}
```

**响应（未命中）**：

```json
{
  "deleted": false,
  "reason": "no candidate found (query returned 0)",
  "manifest_id": 3,
  "manifest_name": "api-reference"
}
```

---

### `md_upsert`

> **合并 create + update**：状态机驱动，单个工具覆盖全部场景。

| 参数 | 类型 | 必填 | 默认 | 说明 |
|---|---|---|---|---|
| `token` | string | ✅ | — | JWT 认证令牌 |
| `path` | string | ✅ | — | 文档路径 |
| `title` | string | ✅ | — | 标题（用于算法匹配 + 创建） |
| `content` | string | ✅ | — | md 全文内容 |
| `tags` | string[] | ❌ | `[]` | 标签列表 |
| `source_path` | string | ❌ | — | manifest 内定位 md / 缺失时用于 auto-create |
| `threshold` | number | ❌ | `0.90` | 相似度阈值 |

**[检索步骤]**（`MDRetriever.retrieve`，单 manifest 范围）：

| 候选数 | 走向 |
|---|---|
| `0` | → [执行步骤-创建]：`auto_create_on_missing=true` 重新拉一次，若仍失败返回错误 |
| `1` | → [执行步骤-匹配] |
| `> 1` | 取第一个（warning 日志记录） |

**[执行步骤-创建]**（`MDUpsert._create_new`）：
1. `llm_organize_markdown`（LLM 整理 markdown）—— LLM 未配或失败 → 用原始 title/tags/content
2. `DocumentService.create_document`（`scope=FileScope.PROJECT`，`file_path=/<project>/<service>/<manifest>.md`）

**[执行步骤-匹配]**（`MDUpsert._match_or_replace`）：
1. 算法匹配（`match_in_manifest`，标题+标签组合）
2. **不满足相似度** → [执行步骤-重建]：LLM 抽取新内容 → 删除原 md → 创建新 md（新 id 重新分配）
3. **满足相似度** → LLM 改写（`llm_rewrite_markdown`）：保留原文档结构，融入新内容，输出合并式新文档 → `update_document` 覆盖（保留原 id / created_at）

**LLM 改写 prompt**（`llm_rewrite_markdown`，失败回退到 [执行步骤-重建]）：

```
你是一个 Markdown 文档合并助手。用户给出现有文档和一份新内容，
请把新内容融合进现有文档，保留现有文档的结构、章节、风格，
新内容中重要的信息要纳入。
严格按 JSON 输出：
{
  "title": "新标题（≤64字）",
  "tags": ["3-6个英文小写标签"],
  "content": "合并后的完整 Markdown 全文"
}
```

**响应（创建）**：

```json
{
  "upserted": true,
  "action": "created",
  "auto_created": {"project": 1, "service": 1, "manifest": 3},
  "document": { "id": 25, "manifest_id": 3, ... }
}
```

**响应（合并）**：

```json
{
  "upserted": true,
  "action": "merged",
  "old_id": 12,
  "old_title": "...",
  "score": 0.93,
  "document": { "id": 12, "manifest_id": 3, ... }
}
```

**响应（重建）**：

```json
{
  "upserted": true,
  "action": "recreated",
  "old_id": 12,
  "old_title": "...",
  "reason": "no candidate reached similarity threshold",
  "document": { "id": 26, "manifest_id": 3, ... }
}
```

**响应（路径不存在）**：

```json
{
  "upserted": false,
  "reason": "path not found",
  "missing_levels": ["manifest"]
}
```

---

## 调用示例

### 直接模式（HTTP）

```http
POST /api/v1/context/mcp
Authorization: Bearer <token>
Content-Type: application/json

{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": { "name": "md_query", "arguments": { "path": "psw/notes/api-reference" } }
}
```

**响应**：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "content": [{ "type": "text", "text": "{\"found\":true,...}" }],
    "isError": false
  }
}
```

### SSE 模式

1. `GET /api/v1/context/mcp` → 建立 SSE，收到 endpoint 事件

```
event: endpoint
data: {"sessionId":"<uuid>","uri":"/api/v1/context/mcp"}

: keepalive
```

2. `POST /api/v1/context/mcp` + `Mcp-Session-Id: <uuid>` → 结果通过 SSE `message` 事件推送

3. `DELETE /api/v1/context/mcp` + `Mcp-Session-Id: <uuid>` → 终止会话，返回 204

### 批量请求

```json
[
  { "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": { "name": "login", "arguments": { "account": "admin", "password": "..." } } },
  { "jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": { "name": "md_query", "arguments": { "path": "psw/notes/api" } } }
]
```

> HTTP 模式下 `_inject_auth_token` 会自动给所有需要 token 的 `tools/call` 注入 `Authorization` Header 中的 token。

### stdio 模式

MCP 客户端（Claude Desktop / Cursor / Zed / opencode 等）以 `type: "local"` 模式 spawn 本地 stdio 进程：

```jsonc
"mcp": {
  "psw-local": {
    "type": "local",
    "command": [
      "<PSW_REPO_ROOT>/.venv/bin/python",
      "-m", "psw.mcp_stdio_server"
    ],
    "cwd": "<PSW_REPO_ROOT>",
    "environment": {
      "PYTHONPATH": "<PSW_REPO_ROOT>/src",
      "PYTHONUNBUFFERED": "1"
    },
    "enabled": true
  }
}
```

> stdio 模式下 token **必须**通过 `arguments.token` 参数传递（无 Header 通道）。

---

## 错误处理

### JSON-RPC 标准码

| 码 | 含义 |
|---|---|
| `-32700` | 解析错误 |
| `-32600` | 无效请求 |
| `-32601` | 方法未找到 |
| `-32602` | 无效参数 |
| `-32603` | 内部错误 |

### 业务错误

业务错误以 `result.content[].text` 返回 JSON 字符串，内含 `error` 字段：

```json
{ "error": "path is required (format: project/service/manifest)" }
```

业务错误**不**返回 `isError: true`（业务可预期的失败路径，如"路径不存在"/"无候选"）。**真正的 protocol-level 异常**（如 `_require_user` 鉴权失败导致 ValueError）才标 `isError: true`。

### HTTP 状态码

| 码 | 说明 |
|---|---|
| 200 | 成功 |
| 202 | SSE 已接受 |
| 204 | 无内容（notification / 终止会话） |
| 400 | 格式错误 |
| 404 | 未知 SSE session |
| 503 | 会话数超限 |
| 500 | 内部错误 |

---

## 数据层级

```
User ──< user_projects >── Project
                              └── Service (0 = Markdown, 1 = Memory)
                                    ├── Manifest (file_type: project/shared/system)
                                    │     └── Document (scope: project/shared/system)
                                    │           └── DocumentContent
                                    ├── Document (scope=shared, 全员只读)
                                    └── Document (scope=system, admin 读写)
```

> MD 文件管理引入三层 scope（`project / shared / system`）：
> - **project**: 仅 owner_id 创建者 + admin 读写（其他人不可见）
> - **shared**: 全员只读；创建者 / admin 可写
> - **system**: 全员只读；仅 admin 可写

---

## 环境变量

| 变量 | 说明 | 默认 |
|---|---|---|
| `SILVERBULLET_URL` | SB 服务地址 | `http://base_silverbullet:3000` |
| `SILVERBULLET_USER` | SB 用户名 | `admin` |
| `SILVERBULLET_PASSWORD` | SB 密码 | — |
| `SILVERBULLET_AUTH_CACHE_TTL_HOURS` | SB 认证缓存 TTL | `23` |
| `SILVERBULLET_MAX_FILE_SIZE` | 单文件最大（字节） | `52428800` (50MB) |
| `SILVERBULLET_BASE_TIMEOUT` | 基础 HTTP 超时（秒） | `60` |
| `SILVERBULLET_TIMEOUT_PER_MB` | 每 MB 额外超时（秒） | `10` |
| `SILVERBULLET_DATA_DIR` | Repository JSON 数据目录 | `/psw-data` |
| `SECRET_KEY` | JWT 密钥（≥32 字符，弱值拒绝） | — 必填 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token 过期（分钟） | `1440` (24h) |
| `LLM_PROVIDER` | LLM 提供方 | `openai` |
| `LLM_MODEL` | LLM 模型 | `gpt-4o` |
| `LLM_API_KEY` | LLM API Key | — |
| `LLM_BASE_URL` | LLM Base URL（兼容 OpenAI 协议） | — |
| `LLM_MAX_TOKENS` | LLM 最大 tokens | `4000` |
| `LLM_TEMPERATURE` | LLM 温度 | `0.7` |
| `LLM_TIMEOUT_SECONDS` | LLM 调用超时 | `120` |

---

## 11. stdio 直连模式

> **适用场景**：MCP 客户端（Claude Desktop / Cursor / Zed / opencode 等）以 `type: "local"` 模式 spawn 本地 stdio 进程。**无需 uvicorn、无 HTTP 桥接、零端口冲突**。
>
> **入口模块**：`psw.mcp_stdio_server`（`src/psw/mcp_stdio_server.py`，115 行）

### 11.1 与 HTTP 模式的对比

| 维度 | HTTP/SSE 模式（`psw.main:app`） | stdio 模式（`psw.mcp_stdio_server`） |
|---|---|---|
| 启动方式 | `uvicorn psw.main:app` | `python -m psw.mcp_stdio_server` |
| 传输 | HTTP POST + SSE（可选） | stdin/stdout JSON-RPC |
| 启动耗时 | 2-5s（lifespan 跑 SB ping + admin 创建 + 缓存初始化） | < 0.5s（仅 SECRET_KEY 校验） |
| 端口 | 8000（可配） | 无 |
| 进程生命周期 | Docker / 进程管理器 | MCP 客户端会话跟随（spawn → SIGTERM 退出） |
| 业务代码共享 | 共享 `tools.py::call_tool()` | 共享 `tools.py::call_tool()` |
| 工具集 | 4 个 | **同一 4 个**（直接复用 `MCP_TOOLS`） |
| 工具 schema 校验 | 路由层（无 schema 强制） | **MCP SDK 1.27 在 `call_tool` 入口强制**（required 字段缺失会 `InvalidParams` 拒绝） |
| Token 注入 | Header `Authorization: Bearer <token>`（`server.py::_inject_auth_token`） | 参数传递 `arguments.token`（无 Header 通道） |

### 11.2 启动

```bash
# 必须 venv 包含 mcp SDK
.venv/bin/pip install "mcp>=1.0.0,<2.0.0"

# 直接启动（stdio 阻塞读 stdin）
PYTHONPATH=src ./.venv/bin/python -m psw.mcp_stdio_server
# 或从 psw 仓库根
./.venv/bin/python -m psw.mcp_stdio_server
```

**注意**：`pydantic-settings` 的 `env_file=".env"` 是**相对路径**。MCP 客户端必须将 `cwd` 设为 psw 仓库根（或包含 `.env` 的目录），否则 `SECRET_KEY` 加载失败，server 立即退出。

### 11.3 进程模型

```
MCP 客户端启动
  ↓
spawn `python -m psw.mcp_stdio_server`（按 mcp.<name>.command 配置）
  ↓
stdio server 启动
  ├─ 加载 .env（pydantic-settings）
  ├─ validate_secret_key() — 弱值/缺失立即 sys.exit(1)
  └─ 进入 stdio_server() 阻塞循环
  ↓
MCP 客户端通过 stdin 发 JSON-RPC：initialize → tools/list → tools/call
  ↓
server 调 call_tool() → 业务逻辑 → TextContent → stdout
  ↓
MCP 客户端退出 → 发 SIGTERM → server 捕获信号 → sys.exit(0)
```

**实现细节**：
- SIGINT/SIGTERM 注册 `graceful_exit` handler（`src/psw/mcp_stdio_server.py:79-86`），退出码 0
- 复用 HTTP 模式的 4 个工具 schema 与 `call_tool()` 分发器，**0 行业务代码重复**
- 复用 `psw.config.settings` 触发 `.env` 加载
- 复用 `_require_user` async JWT 鉴权链

### 11.4 与 HTTP 模式共存

同一份 `tools.py` 同时被两条路径消费：

```
[HTTP 模式] uvicorn → FastAPI → mcp/server.py → tools.call_tool()
[stdio 模式] mcp.Server → mcp/tools.call_tool()
                ↑
        同一函数，零重复
```

**两模式可同时启用**（例如 stdio 用于本地 MCP 客户端，HTTP 用于远程客户端）。各 MCP 客户端通过 `mcp.<name>` 配置命名空间隔离（`psw-local_*` vs `psw_*`），不会出现工具重名。

### 11.5 关键限制

| 限制 | 说明 |
|---|---|
| **必须 cwd 在 psw 根** | pydantic-settings `env_file=".env"` 相对路径，找不到则 `SECRET_KEY=None` |
| **stdio 不能 print 到 stdout** | 任何 `print(...)` 默认 stdout，会污染 JSON-RPC 流。MCP 客户端解析失败。`psw.config.validate_secret_key` 失败时使用 `print(..., file=sys.stdout)`，**未指定 stderr**，故 SECRET_KEY 缺失/弱值时**stdio 模式会静默崩溃**（实测：banner `====` 字符串污染 initialize 响应） |
| **不能跑 lifespan** | `main.py` 的 lifespan 强制 SB ping → sys.exit(1)。stdio 模式需独立启动路径 |
| **4 个工具全部在 schema 中标 token 必填** | `md_*` 工具标 `required: ["token"]`。MCP SDK 1.27 在协议层强制校验，**未带 token 直接被 `InvalidParams` 拒绝**，业务层不会触发 |

---

## 12. 双模式接入指南

> **决策点**：选择"服务器部署 + 远程访问" 还是 "本地 spawn + 直连"，取决于团队规模、是否需要多客户端共享、是否需要离线开发。

| 场景 | 推荐模式 | 启动方式 |
|---|---|---|
| 多团队共享 PSW 平台 | **HTTP/SSE**（服务器） | `docker stack deploy -c docker-compose.yml apps_psw`，URL 例 `http://20.31.2.77/psw/api/v1/context/mcp` |
| 个人本地开发，无服务器 | **stdio**（本地） | MCP 客户端 `mcp.psw-local.command: [".venv/bin/python", "-m", "psw.mcp_stdio_server"]` |
| 同时存在两种需求 | **双开** | 客户端配置同时配 `mcp.psw`（remote）与 `mcp.psw-local`（local），命名空间不冲突 |
| 服务器不可达临时降级 | **stdio** | 临时将 `mcp.psw.enabled` 改 `false`，启用 `mcp.psw-local.enabled=true` |

### 12.1 服务器模式（HTTP/SSE）

**前提**：PSW 服务端已部署（运维/DevOps 通过 `docker stack deploy -c docker-compose.yml` 或裸机 `uvicorn psw.main:app` 启动）。

客户端侧 5 步配置：
1. MCP 客户端配置加 `mcp.psw: { type: "remote", url: "http://<PSW_HOST>/psw/api/v1/context/mcp" }`（参考 §13.2）
2. 客户端凭据目录（如 opencode 的 `~/.config/opencode/mcp/psw/`）创建
3. `psw.env` 填 ADMIN 账号密码、PSW/Silverbullet URL
4. 调 `login` 工具获取 JWT → 写 `psw-cache.json`
5. 调任意受保护工具验证

### 12.2 本地模式（stdio）

1. **环境前置**：
   - `psw` 仓库存在 `src/psw/mcp_stdio_server.py`
   - `.venv` 已装 `mcp>=1.0.0,<2.0.0`
   - `.env` 中 `SECRET_KEY` ≥ 32 字符非弱值
   - `SILVERBULLET_URL` 指向外部已部署实例（不能是容器内网地址）
2. **MCP 客户端配置**：见 §13.1
3. **重启 MCP 客户端** → `mcp.psw-local` 自动 spawn → AI 工具调用走 stdio

---

## 13. MCP 客户端配置示例

> 本节以 opencode 的 `~/.config/opencode/opencode.jsonc` 为示例格式（其它 MCP 客户端配置方式类似，参考各自文档）。
> 路径中的 `<PSW_REPO_ROOT>` 替换为本仓库绝对路径。

### 13.1 仅本地 stdio（推荐开发场景）

```jsonc
"mcp": {
  "psw-local": {
    "type": "local",
    "command": [
      "<PSW_REPO_ROOT>/.venv/bin/python",
      "-m", "psw.mcp_stdio_server"
    ],
    "cwd": "<PSW_REPO_ROOT>",
    "environment": {
      "PYTHONPATH": "<PSW_REPO_ROOT>/src",
      "PYTHONUNBUFFERED": "1"
    },
    "enabled": true
  }
}
```

**关键参数**：
- `cwd`: **必须**为 psw 仓库根（让 `.env` 找到）
- `environment.PYTHONPATH`: 指向 `src/`，让 `import psw.*` 可解析
- `command[0]`: venv 内 python 解释器绝对路径

### 13.2 仅远程 HTTP

```jsonc
"mcp": {
  "psw": {
    "type": "remote",
    "url": "http://<PSW_HOST>/psw/api/v1/context/mcp",
    "enabled": true,
    "oauth": false
  }
}
```

> `<PSW_HOST>` 替换为已部署的 PSW 服务器域名/IP。**注意**：远程模式需要 PSW 服务端先部署，参考 §12.1。

### 13.3 双模式并存

```jsonc
"mcp": {
  "psw": {
    "type": "remote",
    "url": "http://<PSW_HOST>/psw/api/v1/context/mcp",
    "enabled": true
  },
  "psw-local": {
    "type": "local",
    "command": ["<PSW_REPO_ROOT>/.venv/bin/python", "-m", "psw.mcp_stdio_server"],
    "cwd": "<PSW_REPO_ROOT>",
    "environment": {
      "PYTHONPATH": "<PSW_REPO_ROOT>/src"
    },
    "enabled": false
  }
}
```

**切换方式**：编辑 `enabled` 字段，重启 MCP 客户端。远程工具前缀 `psw_*`，本地工具前缀 `psw-local_*`，互不冲突。

### 13.4 工具调用示例

**stdio 模式**（无 Header 通道，token 必须传参数）：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "md_query",
    "arguments": {
      "token": "<jwt>",
      "path": "psw/notes/api-reference"
    }
  }
}
```

**HTTP 模式**（推荐 Header 方式，server 自动注入到 arguments）：

```http
POST /api/v1/context/mcp HTTP/1.1
Authorization: Bearer <jwt>
Content-Type: application/json

{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"md_query","arguments":{"path":"psw/notes/api-reference"}}}
```

---

## 14. 子模块结构（mcp/）

```
src/psw/mcp/
├── __init__.py         # re-export context_router / MCP_TOOLS / call_tool / LLMClient 等
├── server.py           # MCP 2024-11-05 协议层（JSON-RPC 2.0 + SSE + 鉴权注入 + TTL/限流）
├── tools.py            # 工具注册 + 分发器（4 个工具）
├── llm_controller.py   # 统一 LLM 客户端（LangChain 抽象 + Token 计量 → LLMUsageLog）
├── llm.py              # 兼容层（re-export llm_controller）
├── keywords.py         # 关键词管理（global/service 两级作用域）
└── md/                 # MD 文件管理子模块（4 个核心操作 + 路径解析 + 相似度算法）
    ├── __init__.py     # re-export PathComponents / MDQuery / MDUpsert / MDDelete 等
    ├── path_parser.py  # 路径解析（"project/service/manifest" 三级，纯字符串）
    ├── matcher.py      # 相似度算法（Jaccard + Levenshtein）
    ├── retriever.py    # [检索步骤] 共享执行器（resolve_scope + retrieve）
    └── operations.py   # [执行步骤] MDQuery / MDUpsert / MDDelete + LLM 整理/改写
```

### 子模块依赖关系

```
tools.py
  ├─→ mcp.md.*         (MD 子模块：path_parser / matcher / retriever / operations)
  ├─→ mcp.llm_controller (LLM 客户端，operations.py 内调用)
  └─→ repositories + models + services  (业务层)

mcp/md/operations.py
  ├─→ mcp/md/path_parser.py  (路径解析)
  ├─→ mcp/md/matcher.py      (相似度)
  ├─→ mcp/md/retriever.py    (检索步骤)
  └─→ mcp/llm_controller.py  (LLM 整理/改写)

mcp/md/retriever.py
  └─→ services/*  (ProjectService / ServiceService / ManifestService / DocumentService)
```

> **循环依赖规避**：`mcp/md/` → `mcp/tools.py` 的循环通过**局部 import**（handler 函数体内 import `MDQuery` / `MDUpsert` / `MDDelete`）解决（见 `tools.py:223, 247, 271`）。

---

## 15. LLM 集成层（`mcp/llm_controller.py`）

> v3.0 起从 `mcp/llm.py` 的直 HTTP 客户端重构为基于 **LangChain `BaseChatModel`** 的统一抽象。

### 15.1 支持的 Provider

| Provider | LangChain Class | Base URL 参数 |
|---|---|---|
| `anthropic` | `ChatAnthropic` | ✅ |
| `openai` | `ChatOpenAI` | ✅ |
| `openai-compatible` | `ChatOpenAI`（自定义 base_url） | ✅ 必填 |

> `openai-compatible` 兼容 vLLM / Ollama / OneAPI / DeepSeek 等所有 OpenAI 协议端点。

### 15.2 配置优先级

`LLMClient` 解析顺序：`显式构造参数 > Settings.LLM_* > DEFAULT_LLM_*`

```python
LLM_PROVIDER=anthropic
LLM_MODEL=MiniMax-M3
LLM_API_KEY=sk-cp-...
LLM_BASE_URL=https://api.minimaxi.com/anthropic
LLM_MAX_TOKENS=4000
LLM_TEMPERATURE=0.7
LLM_TIMEOUT_SECONDS=120
```

### 15.3 Token 计量

每次 `client.chat()` 调用结束都会**自动写入 `LLMUsageLog`** 仓库（`/psw-data/llm_usage_logs.json`）：

| 字段 | 类型 | 说明 |
|---|---|---|
| `operation` | str | 业务标记（`md_query_llm_fallback` / `md_upsert_create` / `document_simulate` 等） |
| `provider` | str | `anthropic` / `openai` / `openai-compatible` |
| `model` | str | 模型名 |
| `prompt_tokens` | int | 输入 token |
| `completion_tokens` | int | 输出 token |
| `total_tokens` | int | 总和 |
| `user_id` | int | 触发用户 |
| `scope` | str | 业务作用域（`md_query` / `md_upsert` / `md_organize`） |
| `scope_id` | int | 范围对应的 ID |
| `duration_ms` | int | 耗时（毫秒） |
| `status` | str | `ok` / `error` |
| `error` | str | 失败摘要（≤500 字符） |

> **admin 查询端点**：`GET /api/v1/admin/llm/stats?recent_limit=20`（admin 权限）返回聚合 + 最近 N 条日志。

### 15.4 结构化 JSON 输出

`chat_json(client, system_prompt, user_prompt, ...)`：

1. 自动追加 `\n\n严格按 JSON 输出...` 指令到 system prompt
2. 解析 LLM 返回内容为 dict
3. 解析失败时回退到原文（`{"raw": text}`）
4. 自动剥离 ```json ... ``` 代码块标记

### 15.5 LLM 异常处理

| 场景 | 行为 |
|---|---|
| `LLM_API_KEY` 未配置 | `LLMResponse(error="LLM API 未配置...")` → 业务层走 fallback（保留原始 title/tags/content） |
| HTTP 调用失败 | 异常被 catch → `LLMResponse(error=str(e))` → usage log `status="error"` |
| ChatModel 不支持 provider | 立即 `ValueError("Unsupported LLM_PROVIDER=...")` |

---

## 16. 关键词管理（`mcp/keywords.py`）

### 16.1 数据模型

```
Keyword:
  id: int
  scope: 'global' | 'service'
  service_id: int | None (scope='service' 必填)
  keyword: str (小写归一化)
  weight: float (0.0-10.0, 默认 1.0)
  category: str | None  (tech / product / domain)
  description: str | None
  created_at / updated_at
```

### 16.2 服务接口

| 类 | 方法 | 说明 |
|---|---|---|
| `KeywordService.list_all` | scope / service_id 过滤 | 合并查询 |
| `KeywordService.get` | 按 ID | 单条查询 |
| `KeywordService.create` | 新增 | 校验 scope + service_id |
| `KeywordService.update` | 更新 | 不允许改 scope / service_id |
| `KeywordService.delete` | 删除 | |
| `KeywordController.build_prompt_block` | 生成 LLM prompt 文本块 | service 在前 + global 在后，按 weight desc |

### 16.3 REST 路由（`/api/v1/keywords`）

| 方法 | 路径 | 权限 |
|---|---|---|
| GET | `/keywords` | 任意登录用户 |
| GET | `/keywords/{id}` | 任意登录用户 |
| POST | `/keywords` | **superuser**（关键词是 LLM 行为的"指挥棒"） |
| PUT | `/keywords/{id}` | **superuser** |
| DELETE | `/keywords/{id}` | **superuser** |

### 16.4 业务用法

喂给 LLM 时直接拼接：

```python
from psw.mcp.keywords import default_keyword_controller

keyword_block = await default_keyword_controller.build_prompt_block(service_id=manifest.service_id)
system_prompt = (
    "你是一个文档整理助手...\n"
    + (f"\n{keyword_block}\n" if keyword_block else "")
)
```

输出形如：

```
业务关键词参考（按相关性排列）：
- [service] React / TypeScript / FastAPI   (tech)
  说明：本服务主要使用 React+TypeScript 前端、FastAPI 后端
- [global] 用户 / 订单 / 支付
  说明：业务核心实体
```

---

## 17. 历史版本（v2.1.x → v3.0 重构摘要）

| 阶段 | 工具数 | 目录 | 备注 |
|---|---|---|---|
| v2.1.0 | 24 | `project_context/` | 文档管理 + 中间件 + 异常体系 + 输入清洗 + MCP 工具集 |
| v2.1.1 | 24 | `project_context/` | 清理 dead code + Repository 写锁 + `_require_user` async + Sanitizer.clean_path 落点 |
| v2.1.2 | **28**（修正） | `project_context/` | stdio MCP 直连 + `mcp` SDK 依赖 |
| **v3.0** | **4** | **`mcp/`** | **MD 子模块化** + **LangChain LLM 抽象** + **关键词管理** + **SSE TTL/限流/endpoint 事件名** + **批量 token 注入** + **批量请求支持** + **错误脱敏** + **文件 management 路由** + **document.scope 三层分类** + **manifest.file_type 三层分类** |

### 旧 22 个工具去向

| 旧工具 | 当前能力 |
|---|---|
| `get_context` / `call_llm` | 已下线 → 业务用 REST API + LangChain 直调 |
| `search_projects` / `search_services` / `search_manifests` / `search_documents` | 已下线 → REST API 列表端点 |
| `login` | **保留**（唯一鉴权入口） |
| `silverbullet_ping` / `silverbullet_list_files` / `silverbullet_read_file` / `silverbullet_write_file` | 已下线 → REST `/api/v1/silverbullet/*` + `/api/v1/services/{sid}/files/*` |
| `list_projects` / `create_project` / `update_project` / `delete_project` | 已下线 → REST `/api/v1/projects` |
| `list_services` / `create_service` / `update_service` / `delete_service` | 已下线 → REST `/api/v1/services` |
| `list_manifests` / `create_manifest` / `update_manifest` / `delete_manifest` | 已下线 → REST `/api/v1/manifests` |
| `list_documents` / `create_document` / `update_document` / `delete_document` / `get_document` | 已下线 → REST `/api/v1/documents` + `/api/v1/files` |
