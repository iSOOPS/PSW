---
name: psw-mcp-remote-setup
description: >
  PSW 远程 HTTP MCP 模式在 PSW 仓库下的本地化配置指南（基于
  ~/.config/opencode/skills/psw-mcp/remote/SKILL.md）。
  适用于：运维侧已部署 PSW 服务器（uvicorn + FastAPI + Silverbullet），
  客户端只需 URL + 账号。Authorization Header 自动注入 JWT。
  工具前缀：psw_*（如 psw_login、psw_md_query、psw_md_upsert、psw_md_delete）。
  触发关键词：psw remote、HTTP mcp、psw 远程、psw 服务器、remote mcp server。
---

# PSW 远程 HTTP MCP 模式 — PSW 仓库本地化配置

> **方案 A**：opencode `type: "remote"` 模式连已部署的 PSW 服务器。
> **来源**：本指南基于 `~/.config/opencode/skills/psw-mcp/remote/SKILL.md`，把通用配置映射到 PSW 仓库的具体落地点。
> **何时用此模式**：有运维侧统一部署的 PSW 服务器，多团队共享、跨网络访问、统一鉴权治理。
> **不需要**：本地 psw 仓库、Python venv、Redis（仅需 URL + 账号）。

## 1. 架构

```
opencode (PSW 仓库根)
  ↓
POST <PSW_MCP_URL>
  ├─ 携带 Authorization: Bearer <jwt>（从 psw-cache.json 注入）
  ↓
远程 PSW 服务器（uvicorn + FastAPI）
  ├─ _inject_auth_token() 解析 Header → 写入 arguments.token
  ├─ mcp/server.py → _handle_rpc()
  └─ call_tool() → 业务逻辑 → JSON 响应
  ↓
opencode 解析响应 → 返回给 AI
```

可选 SSE 长连接模式（适合长任务）：
```
GET <PSW_MCP_URL> → 建立 SSE 连接（带 Mcp-Session-Id）
POST <PSW_MCP_URL> + Mcp-Session-Id → 提交 JSON-RPC（202 Accepted）
DELETE <PSW_MCP_URL> + Mcp-Session-Id → 关闭会话
```

## 2. 前置条件

| 条件 | 说明 |
|---|---|
| 远程 PSW 服务 | 运维提供 URL（如 `http://psw.example.com`） |
| Silverbullet | 运维侧已部署，PSW 服务端能访问 |
| 管理员账号 | 运维提供 `ADMIN_ACCOUNT` / `ADMIN_PASSWORD` |
| 客户端工具 | `curl` 或任何 HTTP 客户端 |
| **不需要** | 本地 psw 仓库、Python venv、Redis |

## 3. opencode.jsonc 配置（PSW 仓库版）

编辑 `~/.config/opencode/opencode.jsonc` 的 `mcp` 段：

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://<PSW_HOST>/api/v1/context/mcp",
      "enabled": true,
      "oauth": false
    }
  }
}
```

> **PSW 仓库版关键点**：
> - `<PSW_HOST>` 替换为运维提供的实际域名/IP（**不**含 `/api/v1/context/mcp` 后缀）
> - MCP 端点是**无认证的公开入口**，仅做方法路由；**JWT 由工具内部处理**
> - 重启 opencode 生效

### 与本地 stdio 模式并存

可同时启用两个模式，工具前缀区分：

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://<PSW_HOST>/api/v1/context/mcp",
      "enabled": true
    },
    "psw-local": {
      "type": "local",
      "command": ["...", "-m", "psw.mcp_stdio_server"],
      "enabled": false  // 远程优先时关闭
    }
  }
}
```

| `psw.enabled` | `psw-local.enabled` | 行为 |
|---|---|---|
| `true` | `false` | 仅远程（默认） |
| `false` | `true` | 仅本地（见 `psw-mcp-local-setup.md`） |
| `true` | `true` | 双开并存，工具名前缀区分（`psw_*` vs `psw-local_*`） |

## 4. 凭据与 Token 缓存

### 凭据目录

```bash
mkdir -p ~/.config/opencode/mcp/psw/
```

### `psw.env`（手填，永不进仓库）

```env
ADMIN_ACCOUNT=your_account_here
ADMIN_PASSWORD=your_password_here

# LLM 配置（call_llm 工具的默认回退，可选）
DEFAULT_LLM_API_URL=
DEFAULT_LLM_API_KEY=
DEFAULT_LLM_MODEL=gpt-4

# PSW 服务地址
PSW_MCP_URL=http://<PSW_HOST>/api/v1/context/mcp
PSW_REST_URL=http://<PSW_HOST>/api/v1

# Silverbullet 知识库（外部 URL）
SILVERBULLET_URL=http://<SB_HOST>:3000
SILVERBULLET_EXTERNAL_URL=http://<SB_EXTERNAL>
SILVERBULLET_DEFAULT_PATH=psw/notes
```

### `psw-cache.json`（Agent 自动维护）

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_at": "2026-06-15T12:00:00Z",
  "user": {
    "id": 1,
    "account": "admin",
    "username": "系统管理员",
    "is_superuser": true
  }
}
```

> `access_token="xxx"`（占位）时表示未认证，Agent 在首次调用时自动登录 + 写入。
> **凭据目录 `~/.config/opencode/mcp/psw/` 必须在 `.gitignore` 范围内**（不进 `psw-main/`、不进 `server-config/`、不进任何仓库目录）。

## 5. Agent 认证流程

```
1. 读取 psw-cache.json
   → access_token != "xxx" 且 expires_at > now() ? → 跳过登录
2. 否则读取 psw.env → 取 ADMIN_ACCOUNT / ADMIN_PASSWORD
3. 调 login(account, password) 工具 → 得到 access_token + user
4. 写入 psw-cache.json：
   - access_token
   - expires_at = now() + (ACCESS_TOKEN_EXPIRE_MINUTES - 1) 分钟
   - user
5. 后续 psw 工具调用统一从 psw-cache.json 读有效 token
   - opencode 自动注入到 Authorization: Bearer <token> Header
```

## 6. Token 鉴权（两种方式都支持）

### 方式 1：Authorization Header（推荐）

```http
POST /api/v1/context/mcp HTTP/1.1
Authorization: Bearer <jwt>
Content-Type: application/json

{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"md_query","arguments":{"path":"psw/notes/api-reference"}}}
```

服务端 `_inject_auth_token()`（`psw-main/src/psw/mcp/server.py`）从 Header 提取并写入 `arguments.token`。

### 方式 2：参数传递（仅 3 个需 token 工具）

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "md_query",
    "arguments": { "token": "<jwt>", "path": "psw/notes/api-reference" }
  }
}
```

## 7. 连通性验证（PSW 仓库版）

### 测 MCP 端点

```bash
curl -X POST "<PSW_MCP_URL>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

**期望**：HTTP 200，返回 **4 个** tools（`login` / `md_query` / `md_upsert` / `md_delete`）。

### 测受保护 API

调用任意 `md_query` / `md_upsert` / `md_delete` 工具，验证 Agent 能从 `psw-cache.json` 读到 token 且工具返回成功。

### 手动 login

```bash
curl -X POST "<PSW_REST_URL>/auth/login" \
  -H "Content-Type: application/json" \
  -d '{"account": "<ADMIN_ACCOUNT>", "password": "<ADMIN_PASSWORD>"}'
```

**响应**：
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": { "id": 1, "account": "admin", "username": "管理员", "is_superuser": true }
}
```

## 8. 工具清单（v3 精简后，4 个）

| 类别 | 工具 | Token | opencode 工具名 |
|---|---|---|---|
| 认证 | `login` | ❌ | `psw_login` |
| MD 操作 | `md_query` | ✅ | `psw_md_query` |
| MD 操作 | `md_upsert` | ✅ | `psw_md_upsert` |
| MD 操作 | `md_delete` | ✅ | `psw_md_delete` |

> ⚠️ **旧 22 个 CRUD 工具已下线**。`create_document` / `list_projects` / `silverbullet_*` / `call_llm` 走 REST API 或 admin.html。

## 9. 远程模式下的 PSW 工作流（PSW 仓库版）

### A 类：查询 md

```bash
curl -X POST "<PSW_MCP_URL>" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <jwt>" \
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params": {
      "name":"md_query",
      "arguments":{
        "path":"psw/model-desc/auth-api",
        "title":"用户认证模块",
        "tags":["auth","JWT","user-service"],
        "source_path":"psw-main/src/psw/services/user_service.py"
      }
    }
  }'
```

**返回处理**：
- `found: true` → 阅读 `document.content` → **写入当前会话上下文**
- `found: false` → 告知用户，**不强行进入修改流程**

### B 类：新增/更新 md（任务结束前必执行）

```bash
curl -X POST "<PSW_MCP_URL>" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <jwt>" \
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params": {
      "name":"md_upsert",
      "arguments":{
        "path":"psw/model-desc/auth-api",
        "title":"用户认证模块",
        "tags":["auth","JWT","user-service","model-desc"],
        "source_path":"psw-main/src/psw/services/user_service.py",
        "content":"# 用户认证模块-model-desc\n\n## 模块名称\n用户认证模块\n\n## 模块路径\npsw-main/src/psw/services/user_service.py\n\n## 模块描述\n...\n\n## 文件目录索引\n...\n\n## 引用关系\n...\n\n## 实现逻辑\n..."
      }
    }
  }'
```

**返回处理**：
- `action: "created"` → 新建成功
- `action: "merged"` → LLM 合并改写
- `action: "recreated"` → 删除重建

> 若使用 oh-my-openagent，**应通过 `agent-atlas` 后台执行**该调用，避免阻塞主流程。

### C 类：删除 md（用户明确指示才执行）

```bash
# 仅在用户明确说"删除该模块的模块描述"等指令时执行
curl -X POST "<PSW_MCP_URL>" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <jwt>" \
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params": {
      "name":"md_delete",
      "arguments":{
        "path":"psw/model-desc/auth-api",
        "source_path":"psw-main/src/psw/services/user_service.py"
      }
    }
  }'
```

## 10. SSE 流模式（可选）

opencode 可用 SSE 长连接模式（适合长任务、批量工具调用）：

```
1. GET <PSW_MCP_URL> → 建立 SSE 连接
   - 服务端返回 ready 事件 + session_id（X-Accel-Buffering: no）
2. POST <PSW_MCP_URL> + Mcp-Session-Id: <session_id> → 提交 JSON-RPC
   - 服务端通过 SSE 队列推送结果（202 Accepted）
3. DELETE <PSW_MCP_URL> + Mcp-Session-Id: <session_id> → 关闭会话
```

**特性**：
- Session 存储：服务端内存字典 `SESSIONS`（`psw-main/src/psw/mcp/server.py`）
- Keepalive：15s 间隔（`SSE_KEEPALIVE_SECONDS = 15`）

## 11. 故障排查

| 现象 | 原因 | 解决 |
|---|---|---|
| `Connection refused` | 服务器未启动 / 网络隔离 | 联系运维或切到本地模式（`psw-mcp-local-setup.md`） |
| `Connection timed out` | 网络不通 | 检查 `PSW_HOST` 域名解析 + 防火墙 |
| 401 Unauthorized | Token 过期或无效 | 重调 `login` 刷新 `psw-cache.json` |
| 403 Forbidden | 权限不足（需 Owner） | 切换有权限的账号 |
| `token is required` | Header 缺失且未传参 | 检查 opencode 是否正确传递 `Authorization` |
| `SILVERBULLET ping failed` | 服务器侧 SB 不可达 | 服务器侧问题，需运维介入 |
| `JSON-RPC parse error` | 请求体格式错 | 重读工具 schema |
| 500 Internal Server Error | 服务端异常 | 查看服务端日志 |
| `Mcp-Session-Id` 相关问题 | SSE 模式会话过期 | 重新建立 SSE 连接 |
| `path is required` | path 参数缺失 | 确认 `psw/<业务类型>/<清单>` 格式 |
| `source_path is required for md_delete` | md_delete 缺 source_path | 补充 |
| `title is required for md_upsert` | md_upsert 缺 title | 补充 |
| `content is required for md_upsert` | md_upsert 缺 content | 补充 6 章节 |

## 12. 接入完成标志

- ✅ `~/.config/opencode/opencode.jsonc` 已有 `mcp.psw` 段（type: remote, url 已填）
- ✅ `~/.config/opencode/mcp/psw/psw.env` 凭据已填实际值（非占位）
- ✅ `~/.config/opencode/mcp/psw/psw-cache.json` 缓存了有效 token
- ✅ `curl POST <PSW_MCP_URL>` 返回 **4 个** tools
- ✅ 调任意受保护工具返回成功结果

## 13. 详细参考

- **原始 skill**：`~/.config/opencode/skills/psw-mcp/remote/SKILL.md`
- **编码与会话编排规范**：`psw-mcp-coding-guidelines.md`
- **本地模式**：`psw-mcp-local-setup.md`
- **接入清单**：`install-checklist.md`
- **API 文档**：`psw-main/MCP_API_DOCS.md`
- **源码**：`psw-main/src/psw/mcp/server.py`（JSON-RPC + SSE + 鉴权注入）