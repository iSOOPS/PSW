---
name: psw-mcp-local-setup
description: >
  PSW 本地 stdio MCP 模式在 PSW 仓库下的本地化配置指南（基于
  ~/.config/opencode/skills/psw-mcp/local/SKILL.md）。
  适用于：开发机直接 spawn python -m psw.mcp_stdio_server 子进程，
  零 uvicorn、零 HTTP 桥接、零端口冲突。
  工具前缀：psw-local_*（如 psw-local_login、psw-local_md_query）。
  关键差异：3 个需 token 工具必须显式传 arguments.token（SDK 1.27 强制）。
  触发关键词：psw local、stdio mcp、psw-local、spawn stdio、mcp_stdio_server、本地模式。
---

# PSW 本地 stdio MCP 模式 — PSW 仓库本地化配置

> **方案 B**：opencode `type: "local"` 模式 spawn 本地 `psw.mcp_stdio_server` 进程。
> **来源**：本指南基于 `~/.config/opencode/skills/psw-mcp/local/SKILL.md`，把通用配置映射到 PSW 仓库的具体落地点。
> **何时用此模式**：个人开发/离线/内网场景，无远程 PSW 服务器。
> **优势**：启动 < 0.5s、零网络栈、零端口冲突、跟随 opencode 会话启停。

## 1. 架构

```
opencode (PSW 仓库根)
  ↓
spawn `python -m psw.mcp_stdio_server`（按 mcp.<name>.command 配置）
  ↓
stdio server 启动
  ├─ 加载 .env（pydantic-settings，env_file=".env" 相对 cwd）
  ├─ validate_secret_key() — 弱值/缺失立即 sys.exit(1)
  └─ 进入 stdio_server() 阻塞循环
  ↓
opencode 通过 stdin 发 JSON-RPC：initialize → tools/list → tools/call
  ↓
server 调 call_tool() → 业务逻辑 → TextContent → stdout
  ↓
opencode 退出 → 发 SIGTERM → server 捕获信号 → sys.exit(0)
```

> **业务代码共享**：与远程模式共用 4 个工具的 schema 与 `call_tool()` 分发器（`psw-main/src/psw/mcp/tools.py`），**0 行业务代码重复**。
> **数据共享**：与远程模式共用同一个外部 Silverbullet URL，数据一致。

## 2. 前置条件（PSW 仓库版）

| 条件 | 说明 |
|---|---|
| **psw 仓库** | `/Users/samuel/Documents/GitForAi/PSW/psw-main/`（含 `src/psw/mcp_stdio_server.py`） |
| **Python venv** | `psw-main/.venv/bin/python`（已装 `mcp>=1.0.0,<2.0.0`） |
| **`.env` 文件** | `psw-main/.env` 含 `SECRET_KEY`（≥ 32 字符非弱值）+ `SILVERBULLET_URL`（**外部 URL**） |
| **外部 Silverbullet** | 已部署实例 URL（如 `https://md.nnkcy.com`） |
| **Redis** | **不要求**（`REDIS_URL` 留空 → 自动降级到 Silverbullet 文件缓存） |
| **管理员账号** | `.env` 中 `ADMIN_ACCOUNT` / `ADMIN_PASSWORD` |

## 3. opencode.jsonc 配置（PSW 仓库版）

编辑 `~/.config/opencode/opencode.jsonc` 的 `mcp` 段：

```jsonc
{
  "mcp": {
    "psw-local": {
      "type": "local",
      "command": [
        "/Users/samuel/Documents/GitForAi/PSW/psw-main/.venv/bin/python",
        "-m", "psw.mcp_stdio_server"
      ],
      "cwd": "/Users/samuel/Documents/GitForAi/PSW/psw-main",
      "environment": {
        "PYTHONPATH": "/Users/samuel/Documents/GitForAi/PSW/psw-main/src",
        "PYTHONUNBUFFERED": "1"
      },
      "enabled": true
    }
  }
}
```

> **PSW 仓库版关键参数**：
> - **`cwd`**：**必须**为 `psw-main/`（让 `pydantic-settings` 找到 `.env`）
> - **`environment.PYTHONPATH`**：指向 `psw-main/src/`，让 `import psw.*` 可解析
> - **`command[0]`**：venv 内 python 解释器绝对路径
> - **`PYTHONUNBUFFERED=1`**：禁用 stdout 缓冲，避免 JSON-RPC 帧截断
> - 路径使用绝对路径，不依赖 opencode 的工作目录

### 与远程模式并存

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://<PSW_HOST>/api/v1/context/mcp",
      "enabled": false  // 本地优先时关闭
    },
    "psw-local": {
      "type": "local",
      "command": ["...", "-m", "psw.mcp_stdio_server"],
      "enabled": true
    }
  }
}
```

| `psw.enabled` | `psw-local.enabled` | 行为 |
|---|---|---|
| `true` | `false` | 仅远程（见 `psw-mcp-remote-setup.md`） |
| `false` | `true` | 仅本地（默认本地优先） |
| `true` | `true` | 双开并存，工具名前缀区分（`psw_*` vs `psw-local_*`） |

## 4. psw-main/.env 模板

`psw-main/.env`（**永不进 git**）：

```env
# ===== PSW 核心配置 =====
# JWT 签名密钥，必须 ≥ 32 字符，**不能**用默认值/弱值（如 "secret"、"changeme"）
SECRET_KEY=<至少 32 字符的强随机字符串>

# Token 过期时间（分钟），默认 1440 = 24h
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# ===== Silverbullet 知识库（外部 URL）=====
# 必须是 opencode 进程能访问的外部地址
SILVERBULLET_URL=https://md.nnkcy.com
SILVERBULLET_EXTERNAL_URL=https://md.nnkcy.com
SILVERBULLET_DEFAULT_PATH=psw/notes

# ===== Redis（可选，留空降级到 SB 文件缓存）=====
# REDIS_URL=

# ===== 管理员账号（首次启动自动建）=====
ADMIN_ACCOUNT=admin
ADMIN_PASSWORD=<强密码>

# ===== LLM 配置（call_llm 工具的默认回退，可选）=====
DEFAULT_LLM_API_URL=
DEFAULT_LLM_API_KEY=
DEFAULT_LLM_MODEL=gpt-4
```

> **强约束**：
> - `SECRET_KEY` 必须强随机：`python -c "import secrets; print(secrets.token_urlsafe(48))"`
> - `SILVERBULLET_URL` 必须是**外部可达**的 URL，不能是 `localhost`（因为多 Agent 场景下其他 Agent 也要访问）

## 5. 启动方式

### 方式 A：opencode 自动 spawn（推荐）

```bash
# 1. 编辑 ~/.config/opencode/opencode.jsonc 追加 psw-local 段
# 2. 重启 opencode
# 3. opencode 自动 spawn 进程
```

**验证进程存在**：
```bash
pgrep -f mcp_stdio_server
```

### 方式 B：手动启动（调试用）

```bash
cd /Users/samuel/Documents/GitForAi/PSW/psw-main
PYTHONPATH=src PYTHONUNBUFFERED=1 ./.venv/bin/python -m psw.mcp_stdio_server
# 进程阻塞在 stdio（无端口），等待 JSON-RPC 输入
# 终止: Ctrl+C 或 kill <PID>
```

### 方式 C：单次 JSON-RPC 测试

```bash
cd /Users/samuel/Documents/GitForAi/PSW/psw-main
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}' \
  | PYTHONPATH=src ./.venv/bin/python -m psw.mcp_stdio_server
```

**期望**：stdout 输出 initialize 响应，含 `serverInfo.name: "psw-mcp-local"`，tools/list 返回 **4 个**工具。

## 6. Token 鉴权（关键差异：与远程模式不同）

stdio 模式**没有 HTTP Header 通道**，3 个需鉴权工具（`md_query` / `md_upsert` / `md_delete`）**必须**显式传 `token` 参数：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "md_query",
    "arguments": {
      "token": "<jwt>",
      "path": "psw/model-desc/auth-api"
    }
  }
}
```

**login 取 token**：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "login",
    "arguments": { "account": "admin", "password": "..." }
  }
}
```

**Token 缓存**（建议与远程模式共享）：

```
~/.config/opencode/mcp/psw/psw-cache.json
```

格式：
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_at": "2026-06-15T12:00:00Z",
  "user": { "id": 1, "account": "admin", "username": "系统管理员" }
}
```

> ⚠️ **关键警告**：MCP SDK 1.27 在协议层强制校验 `required` 字段，**未传 `token` 直接被 `InvalidParams` 拒绝**。
> 不会像 HTTP 模式那样降级到 401 业务错误。

## 7. 工具清单（v3 精简后，4 个）

| 类别 | 工具 | Token | opencode 工具名 |
|---|---|---|---|
| 认证 | `login` | ❌ | `psw-local_login` |
| MD 操作 | `md_query` | ✅ | `psw-local_md_query` |
| MD 操作 | `md_upsert` | ✅ | `psw-local_md_upsert` |
| MD 操作 | `md_delete` | ✅ | `psw-local_md_delete` |

> ⚠️ **旧 22 个 CRUD 工具已下线**。

## 8. 本地模式下的 PSW 工作流（PSW 仓库版）

### A 类：查询 md

```python
# 前置：token 已从 psw-cache.json 读取
call_tool("md_query", {
    "token": "<jwt>",
    "path": "psw/model-desc/auth-api",          # 项目/业务类型/清单
    "title": "用户认证模块",                    # 模块名称（强烈建议）
    "tags": ["auth", "JWT", "user-service"],  # 多个标签
    "source_path": "psw-main/src/psw/services/user_service.py"
})
```

**返回处理**：
- `found: true` → 阅读 `document.content` → **写入当前会话上下文**
- `found: false` → 候选不足或匹配失败 → 告知用户，**不强行进入修改流程**

### B 类：新增/更新 md（任务结束前必执行）

```python
call_tool("md_upsert", {
    "token": "<jwt>",
    "path": "psw/model-desc/auth-api",
    "title": "用户认证模块",
    "tags": ["auth", "JWT", "user-service", "model-desc"],
    "source_path": "psw-main/src/psw/services/user_service.py",
    "content": """# 用户认证模块-model-desc

## 模块名称
用户认证模块

## 模块路径
psw-main/src/psw/services/user_service.py

## 模块描述
...

## 文件目录索引
...

## 引用关系
...

## 实现逻辑
..."""
})
```

**返回处理**：
- `action: "created"` → 新建成功
- `action: "merged"` → LLM 合并改写
- `action: "recreated"` → 删除重建

> 若使用 oh-my-openagent，**应通过 `agent-atlas` 后台执行**该调用，避免阻塞主流程。

### C 类：删除 md（用户明确指示才执行）

```python
# 仅在用户明确说"删除该模块的模块描述"等指令时执行
call_tool("md_delete", {
    "token": "<jwt>",
    "path": "psw/model-desc/auth-api",
    "source_path": "psw-main/src/psw/services/user_service.py"
})
```

## 9. 故障排查

| 现象 | 原因 | 解决 |
|---|---|---|
| `SECRET_KEY environment variable is required` | .env 缺失或弱值 | 检查 `psw-main/.env` 中 `SECRET_KEY` ≥ 32 字符非默认值 |
| `ModuleNotFoundError: No module named 'mcp'` | SDK 未装 | `psw-main/.venv/bin/pip install "mcp>=1.0.0,<2.0.0"` |
| `InvalidParams: token` | SDK 1.27 强制 schema 校验 | 必须在 `arguments` 显式传 `token` |
| 工具返回 `token is required` | 未登录 | 先调 `login` 拿 JWT |
| 工具返回 401 | JWT 过期 | 重调 `login` |
| 工具返回 403 | 权限不足（需 Owner） | 切换有权限的账号 |
| 进程残留 | opencode 异常退出 | `pgrep -f mcp_stdio_server` → `kill <PID>` |
| `initialize` 响应含 `====` 横幅 | `validate_secret_key` 失败时 print 污染 stdout | 修复 `.env` 后重启（stdio 模式严禁污染 stdout） |
| Silverbullet ping 失败 | `SILVERBULLET_URL` 不可达 | 改用外部 URL，curl 测试可达性 |
| 端口冲突 | 不可能（stdio 模式无端口） | — |
| 工具返回 `path is required` | path 参数缺失 | 确认 `psw/<业务类型>/<清单>` 格式 |
| 工具返回 `source_path is required for md_delete` | md_delete 缺 source_path | 补充 |
| 工具返回 `title is required for md_upsert` | md_upsert 缺 title | 补充 |
| 工具返回 `content is required for md_upsert` | md_upsert 缺 content | 补充 6 章节 |

## 10. 与远程模式切换

修改 `opencode.jsonc` 的 `mcp.psw-local.enabled = false`，重启 opencode 即回退到远程模式（如果已配 `mcp.psw`）。

**双开并存**（同时使用两个模式）：两个 `enabled` 都为 `true`，opencode 通过工具前缀（`psw_*` vs `psw-local_*`）自动区分。

## 11. 关键限制

| 限制 | 说明 |
|---|---|
| **必须 cwd 在 psw-main** | pydantic-settings `env_file=".env"` 相对路径，找不到则 `SECRET_KEY=None`，server 立即退出 |
| **stdio 不能 print 到 stdout** | 任何 `print(...)` 默认 stdout，会污染 JSON-RPC 流 |
| **不能跑 lifespan** | `psw-main/src/psw/main.py` 的 lifespan 强制 SB ping → sys.exit(1)。stdio 模式走独立启动路径 |
| **3 个工具全部标 token 必填** | MCP SDK 1.27 协议层强制校验，未传 `InvalidParams` |
| **stdin/stdout 必须是 raw 流** | 任何调试输出都进 stderr，不要进 stdout |

## 12. 实现细节

- **进程管理**：SIGINT/SIGTERM 注册 `graceful_exit` handler（`psw-main/src/psw/mcp_stdio_server.py:78-80`），退出码 0
- **业务代码共享**：复用 HTTP 模式的 4 个工具 schema 与 `call_tool()` 分发器（`psw-main/src/psw/mcp/tools.py`），**0 行业务代码重复**
- **配置加载**：复用 `psw.config.settings` 触发 `.env` 加载
- **鉴权链**：复用 `_require_user` async JWT 鉴权链
- **协议版本**：`MCP_VERSION = "2024-11-05"`（与 HTTP 模式一致）

## 13. 测试与验证

### 单元测试

`psw-main/tests/test_mcp_stdio_server/test_stdio_server.py`（已存在）

### 手动验证清单

- [ ] `psw-main/.venv/bin/python -c "import mcp; print(mcp.__version__)"` 不报错
- [ ] `ls psw-main/src/psw/mcp_stdio_server.py` 文件存在
- [ ] 单次 `echo '...' | python -m psw.mcp_stdio_server` 返回 **4 个**工具
- [ ] 单次 `login` 调用返回 JWT access_token
- [ ] `ls ~/.config/opencode/skills/psw-mcp/local/SKILL.md` 存在
- [ ] 重启 opencode 后 `pgrep -f mcp_stdio_server` 看到进程

## 14. 详细参考

- **原始 skill**：`~/.config/opencode/skills/psw-mcp/local/SKILL.md`
- **编码与会话编排规范**：`psw-mcp-coding-guidelines.md`
- **远程模式**：`psw-mcp-remote-setup.md`
- **接入清单**：`install-checklist.md`
- **API 文档**：`psw-main/MCP_API_DOCS.md` §11（stdio 模式章节）+ §12（双模式指南）+ §13（OpenCode 客户端配置示例）
- **源码**：
  - `psw-main/src/psw/mcp_stdio_server.py`（90 行）
  - `psw-main/src/psw/mcp/tools.py`（4 工具 + 分发器）
  - `psw-main/src/psw/mcp/md/operations.py`（MDQuery / MDUpsert / MDDelete）