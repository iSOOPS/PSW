---
name: psw-mcp-remote-setup
description: >
  PSW 远程 HTTP MCP 模式在 PSW 仓库下的本地化配置指南（基于
  ~/.config/opencode/skills/psw-mcp/remote/SKILL.md）。
  适用于：运维侧已部署 PSW 服务器（uvicorn + FastAPI + Silverbullet），
  客户端只需 URL + apiKey。apiKey header 自动注入。
  工具前缀：psw_*（如 psw_md_query、psw_md_upsert、psw_md_delete）。
  触发关键词：psw remote、HTTP mcp、psw 远程、psw 服务器、remote mcp server。
---

# PSW 远程 HTTP MCP 模式 — PSW 仓库本地化配置

> **方案 A**：opencode `type: "remote"` 模式连已部署的 PSW 服务器。
> **来源**：本指南基于 `~/.config/opencode/skills/psw-mcp/remote/SKILL.md`，把通用配置映射到 PSW 仓库的具体落地点。
> **何时用此模式**：有运维侧统一部署的 PSW 服务器，多团队共享、跨网络访问、统一鉴权治理。
> **不需要**：本地 psw 仓库、Python venv、Redis（仅需 URL + apiKey）。

## 1. 架构

```
opencode (PSW 仓库根)
  ↓
POST <PSW_MCP_URL>
  ├─ 携带 apiKey: <your-api-key>（从 psw.env 注入）
  ↓
远程 PSW 服务器（uvicorn + FastAPI）
  ├─ _inject_api_key() 解析 Header → 写入 arguments.api_key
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
| PSW_API_KEY | 由管理员分配（非账号密码） |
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
      "headers": {
        "apiKey": "{env:PSW_API_KEY}"
      },
      "enabled": true,
      "oauth": false
    }
  }
}
```

> **PSW 仓库版关键点**：
> - `<PSW_HOST>` 替换为运维提供的实际域名/IP（**不**含 `/api/v1/context/mcp` 后缀）
> - MCP 端点是**无认证的公开入口**，仅做方法路由；**apiKey 由工具内部处理**
> - ⚠️ **`headers.apiKey` 是远程模式必填项**（见 §3.1），缺失会导致所有工具调用报 `invalid or inactive api_key`
> - 重启 opencode 生效

### 3.1 apiKey Header 注入（远程模式核心机制）⚠️

opencode SDK 在 `type: "remote"` 模式下**不会**自动从 `psw.env` 读取任何变量，必须在 `headers` 段**显式声明**才能注入到 HTTP 请求里。SDK 支持的占位符：

| 占位符 | 含义 | 读取路径 |
|---|---|---|
| `{env:VAR}` | 替换为**进程环境变量** `VAR` 的值；若不存在则为空字符串 | opencode 进程环境（继承自启动 opencode 的 shell） |
| `{file:/path}` | 替换为指定文件的**完整内容**（不是解析 KEY=value） | 任意文件路径，支持 `~` 与绝对路径 |

**推荐组合**（双保险）：

1. **`~/.zshrc` 启动时 source psw.env**（保证 `PSW_API_KEY` 在进程环境中）：
   ```bash
   # Load PSW MCP credentials
   if [ -f "$HOME/.config/opencode/mcp/psw/psw.env" ]; then
     set -a
     . "$HOME/.config/opencode/mcp/psw/psw.env"
     set +a
   fi
   ```

2. **`opencode.jsonc` 的 `headers.apiKey` 用 `{env:PSW_API_KEY}`**（SDK 在发请求时替换）：
   ```jsonc
   "headers": { "apiKey": "{env:PSW_API_KEY}" }
   ```

**反例（必出错）**：

```jsonc
// ❌ 缺少 headers 段 → opencode 不发送 apiKey header → 服务端 _inject_api_key 拿到 None
{ "mcp": { "psw": { "type": "remote", "url": "...", "enabled": true } } }

// ❌ headers 写死明文 → 凭据进 git 风险
{ "headers": { "apiKey": "0b12be52..." } }

// ❌ headers 引用未 export 的变量 → 替换为空字符串 → 等同缺失
{ "headers": { "apiKey": "{env:PSW_API_KEY}" } }  // 但 zshrc 没 source psw.env
```

> **历史教训（2026-06-25）**：psw-mcp 模板早期版本示例配置漏写 `headers`，导致 `invalid or inactive api_key` 误报根因排查耗时。**新版示例已默认带 `headers.apiKey`。**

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

## 4. 凭据与 apiKey

### 凭据目录

```bash
mkdir -p ~/.config/opencode/mcp/psw/
```

### `psw.env`（手填，永不进仓库）

```env
PSW_API_KEY=your_api_key_here

# PSW 服务地址
PSW_MCP_URL=http://<PSW_HOST>/api/v1/context/mcp
PSW_REST_URL=http://<PSW_HOST>/api/v1

# Silverbullet 知识库（外部 URL）
SILVERBULLET_URL=http://<SB_HOST>:3000
SILVERBULLET_USER=admin
SILVERBULLET_EXTERNAL_URL=http://<SB_EXTERNAL>
SILVERBULLET_DEFAULT_PATH=psw/notes
```

> Agent 直接从 psw.env 读取 PSW_API_KEY，每个请求通过 apiKey header 传递。
> **凭据目录 `~/.config/opencode/mcp/psw/` 必须在 `.gitignore` 范围内**（不进 `psw-main/`、不进 `server-config/`、不进任何仓库目录）。

## 5. Agent 认证流程

```
1. 读取 psw.env → 取 PSW_API_KEY
2. 每次 MCP 工具调用时，自动注入到 apiKey header
3. 服务端 _inject_api_key() 解析 Header → 写入 arguments.api_key
4. 后续 psw 工具调用统一通过 apiKey 鉴权
```

## 6. apiKey 鉴权

### apiKey Header（推荐）

```http
POST /api/v1/context/mcp HTTP/1.1
apiKey: <your-api-key>
Content-Type: application/json

{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"md_query","arguments":{"path":"psw/notes/api-reference"}}}
```

服务端 `_inject_api_key()`（`psw-main/src/psw/mcp/server.py`）从 Header 提取并写入 `arguments.api_key`。

### 参数传递（仅 3 个需 apiKey 工具）

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "md_query",
    "arguments": { "api_key": "<key>", "path": "psw/notes/api-reference" }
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

**期望**：HTTP 200，返回 **3 个** tools（`md_query` / `md_upsert` / `md_delete`）。

### 测受保护 API

调用任意 `md_query` / `md_upsert` / `md_delete` 工具，验证 Agent 能从 `psw.env` 读到 apiKey 且工具返回成功。

## 8. 工具清单（v3 精简后，3 个）

| 类别 | 工具 | apiKey | opencode 工具名 |
|---|---|---|---|
| MD 操作 | `md_query` | ✅ | `psw_md_query` |
| MD 操作 | `md_upsert` | ✅ | `psw_md_upsert` |
| MD 操作 | `md_delete` | ✅ | `psw_md_delete` |

> ⚠️ **旧 22 个 CRUD 工具已下线**。`create_document` / `list_projects` / `silverbullet_*` / `call_llm` 走 REST API 或 管理后台。

## 9. 远程模式下的 PSW 工作流（PSW 仓库版）

### A 类：查询 md

```bash
curl -X POST "<PSW_MCP_URL>" \
  -H "Content-Type: application/json" \
  -H "apiKey: <your-api-key>" \
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params": {
      "name":"md_query",
      "arguments":{
        "path":"psw/model-desc/auth-api",
        "title":"用户认证模块",
        "tags":["auth","apiKey","user-service"],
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
  -H "apiKey: <your-api-key>" \
  -d '{
    "jsonrpc":"2.0","id":1,"method":"tools/call",
    "params": {
      "name":"md_upsert",
      "arguments":{
        "path":"psw/model-desc/auth-api",
        "title":"用户认证模块",
        "tags":["auth","apiKey","user-service","model-desc"],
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
  -H "apiKey: <your-api-key>" \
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
   - 服务端返回 endpoint 事件 + session_id（X-Accel-Buffering: no）
2. POST <PSW_MCP_URL> + Mcp-Session-Id: <session_id> → 提交 JSON-RPC
   - 服务端通过 SSE 队列推送结果（202 Accepted）
3. DELETE <PSW_MCP_URL> + Mcp-Session-Id: <session_id> → 关闭会话
```

**特性**：
- Session 存储：服务端内存字典 `SESSIONS`（`psw-main/src/psw/mcp/server.py`）
- Keepalive：15s 间隔（`SSE_KEEPALIVE_SECONDS = 15`）

## 11. 故障排查

> ⚠️ **关键警告**：opencode SDK 对服务端返回的 `{"error": "api_key is required for this operation"}` 错误归类为 **`invalid or inactive api_key`** 显示给用户。**真实含义是"未提供"而非"无效"**——不要直接判定 apiKey 失效而去找管理员重发。

### 11.1 错误信息—根因对照表

| opencode 显示的错误 | 服务端真实返回 | 真实含义 | 根因 | 解决 |
|---|---|---|---|---|
| `invalid or inactive api_key` | `{"error": "api_key is required for this operation"}` | **未提供 apiKey**（SDK 误归类） | ① `opencode.jsonc` 缺 `headers.apiKey`<br>② `{env:PSW_API_KEY}` 替换为空字符串（zshrc 没 source psw.env）<br>③ opencode 重启前缓存了旧配置 | ① 加 `headers.apiKey`<br>② zshrc 加 source<br>③ 重启 opencode |
| `invalid or inactive api_key` | `{"error": "invalid or inactive api_key"}` | apiKey 真的无效或用户被停用 | apiKey 值不对 / admin 用户被停用 | 对照 `psw-main/.env` 的 `PSW_ADMIN_API_KEY` 校验；联系管理员重发 |
| `apiKey is required`（opencode 直显） | 同左 | 未提供（与上同义但 SDK 路径不同） | 同上 | 同上 |
| `Invalid or inactive apiKey`（首字母大写变体） | 服务端错误 | apiKey 无效或被停用 | apiKey 错误或用户 inactive | 联系管理员重新分配 apiKey |

### 11.2 完整故障排查表

| 现象 | 原因 | 解决 |
|---|---|---|
| `Connection refused` | 服务器未启动 / 网络隔离 | 联系运维或切到本地模式（`psw-mcp-local-setup.md`） |
| `Connection timed out` | 网络不通 | 检查 `PSW_HOST` 域名解析 + 防火墙 |
| `invalid or inactive api_key`（**最常见误报**） | `headers.apiKey` 缺失 / 替换为空 / 配置未生效 | 见 §11.1 第 1 行 + §3.1 「反例」 |
| `Invalid or inactive apiKey`（首字母大写） | apiKey 真无效或用户被停用 | 对照 `psw-main/.env` 的 `PSW_ADMIN_API_KEY` 校验；联系管理员重发 |
| 403 Forbidden | 权限不足（需 Owner） | 联系管理员调整权限 |
| `SILVERBULLET ping failed` | 服务器侧 SB 不可达 | 服务器侧问题，需运维介入 |
| `JSON-RPC parse error` | 请求体格式错 | 重读工具 schema |
| 500 Internal Server Error | 服务端异常 | 查看服务端日志 |
| `Mcp-Session-Id` 相关问题 | SSE 模式会话过期 | 重新建立 SSE 连接 |
| `path is required` | path 参数缺失 | 确认 `psw/<业务类型>/<清单>` 格式 |
| `source_path is required for md_delete` | md_delete 缺 source_path | 补充 |
| `title is required for md_upsert` | md_upsert 缺 title | 补充 |
| `content is required for md_upsert` | md_upsert 缺 content | 补充 6 章节 |

### 11.3 apiKey 鉴权问题快速排查 3 步法

```bash
# Step 1: 验证 env 文件存在且 PSW_API_KEY 非空
grep '^PSW_API_KEY=' ~/.config/opencode/mcp/psw/psw.env | cut -d= -f2 | wc -c
# 期望: 65（64 字符 hex + 换行）

# Step 2: 验证 opencode 进程环境里有 PSW_API_KEY（需重启后才有）
ps -p <opencode_pid> -o environ 2>/dev/null | tr ' ' '\n' | grep PSW_API_KEY
# 或在 shell 里: env | grep PSW_API_KEY

# Step 3: 直接 curl 模拟 opencode 客户端发请求，绕过 SDK 验证服务端
export PSW_API_KEY=$(grep '^PSW_API_KEY=' ~/.config/opencode/mcp/psw/psw.env | cut -d= -f2)
curl -sX POST "$PSW_MCP_URL" \
  -H "Content-Type: application/json" \
  -H "apiKey: $PSW_API_KEY" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
# 期望: 200 OK，返回 3 个工具
```

## 12. 接入完成标志

- ✅ `~/.config/opencode/opencode.jsonc` 已有 `mcp.psw` 段（type: remote, url 已填）
- ✅ `~/.config/opencode/mcp/psw/psw.env` 凭据已填实际值（非占位）
- ✅ `curl POST <PSW_MCP_URL>` 返回 **3 个** tools
- ✅ 调任意受保护工具返回成功结果

## 13. 详细参考

- **原始 skill**：`~/.config/opencode/skills/psw-mcp/remote/SKILL.md`
- **编码与会话编排规范**：`psw-mcp-coding-guidelines.md`
- **本地模式**：`psw-mcp-local-setup.md`
- **API 文档**：`docx/MCP_API_DOCS.md`
- **源码**：`psw-main/src/psw/mcp/server.py`（JSON-RPC + SSE + 鉴权注入）