---
name: psw-mcp-local-setup
description: >
  PSW 本地 stdio MCP 模式在 PSW 仓库下的本地化配置指南（基于
  ~/.config/opencode/skills/psw-mcp/local/SKILL.md）。
  适用于：开发机直接 spawn python -m psw.mcp_stdio_server 子进程，
  零 uvicorn、零 HTTP 桥接、零端口冲突。
  工具前缀：psw-local_*（如 psw-local_md_query）。
  关键差异：3 个工具通过 arguments.api_key 传参（SDK 1.27 强制）。
  触发关键词：psw local、stdio mcp、psw-local、spawn stdio、mcp_stdio_server、本地模式。
  鉴权方式：apiKey（从 psw.env 读取 PSW_API_KEY）。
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
  ├─ 检查 settings.PSW_ADMIN_API_KEY（pydantic-settings 加载 .env，缺失则 main.py lifespan 自动生成）
  └─ 进入 stdio_server() 阻塞循环
  ↓
opencode 通过 stdin 发 JSON-RPC：initialize → tools/list → tools/call
  ↓
server 调 call_tool() → 业务逻辑 → TextContent → stdout
  ↓
opencode 退出 → 发 SIGTERM → server 捕获信号 → sys.exit(0)
```

> **业务代码共享**：与远程模式共用 3 个工具的 schema 与 `call_tool()` 分发器（`psw-main/src/psw/mcp/tools.py`），**0 行业务代码重复**。
> **数据共享**：与远程模式共用同一个外部 Silverbullet URL，数据一致。

## 2. 前置条件（PSW 仓库版）

| 条件 | 说明 |
|---|---|
| **psw 仓库** | `/Users/samuel/Documents/GitForAi/PSW/psw-main/`（含 `src/psw/mcp_stdio_server.py`） |
| **Python venv** | `psw-main/.venv/bin/python`（已装 `mcp>=1.0.0,<2.0.0`） |
| **`.env` 文件** | `psw-main/.env` 含 `SILVERBULLET_URL`（**外部 URL**） |
| **PSW_API_KEY** | `psw.env` 中配置的 apiKey |
| **外部 Silverbullet** | 已部署实例 URL（如 `https://md.nnkcy.com`） |
| **Redis** | **不要求**（`REDIS_URL` 留空 → 自动降级到 Silverbullet 文件缓存） |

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

## 4. 双 env 模板（服务端 + 客户端）

> 📌 **所有方案统一规则**：
> - **服务端 env**：`psw-main/.env`（PSW 进程读，含 `PSW_ADMIN_API_KEY` + SB + LLM）
> - **客户端 env**：`~/.config/opencode/mcp/psw/psw.env`（opencode SDK / Agent 读，仅含 `PSW_API_KEY`）
> - **关键不变量**：`psw.env` 的 `PSW_API_KEY` 必须 == `psw-main/.env` 的 `PSW_ADMIN_API_KEY`（值相同，字段名不同）

### 4.1 服务端 env：`psw-main/.env`（永不进 git）

```env
# ===== PSW 核心配置 =====
PSW_ADMIN_API_KEY=<openssl rand -hex 32>

# ===== Silverbullet 知识库（外部 URL）=====
# 必须是 opencode 进程能访问的外部地址
SILVERBULLET_URL=https://md.nnkcy.com
SILVERBULLET_EXTERNAL_URL=https://md.nnkcy.com
SILVERBULLET_DEFAULT_PATH=psw/notes

# ===== Redis（可选，留空降级到 SB 文件缓存）=====
# REDIS_URL=

# ===== LLM 配置（MCP 工具的语义改写/抽取使用）=====
LLM_PROVIDER=anthropic
LLM_MODEL=your-model-name
LLM_API_KEY=your-llm-api-key
LLM_BASE_URL=https://your-llm-endpoint
```

> **强约束**：
> - `SILVERBULLET_URL` 必须是**外部可达**的 URL，不能是 `localhost`（因为多 Agent 场景下其他 Agent 也要访问）
> - 本文件**不含** `PSW_API_KEY` 字段——它是客户端字段，写在 §4.2

### 4.2 客户端 env：`~/.config/opencode/mcp/psw/psw.env`（永不进 git）

模板文件：`psw-main/.env.client.example`

```env
# ===== opencode 客户端授权 =====
# 值必须等于 psw-main/.env 的 PSW_ADMIN_API_KEY
PSW_API_KEY=<openssl rand -hex 32>

# ===== PSW MCP 端点（stdio 模式下 Agent 用来调 health 等）=====
PSW_MCP_URL=http://localhost:8000/api/v1/context/mcp

# ===== PSW REST 基础 URL（= PSW_MCP_URL 去掉末尾 /context/mcp）=====
PSW_REST_URL=http://localhost:8000/api/v1
```

**安装命令**：

```bash
mkdir -p ~/.config/opencode/mcp/psw/
cp psw-main/.env.client.example ~/.config/opencode/mcp/psw/psw.env
chmod 700 ~/.config/opencode/mcp/psw/
chmod 600 ~/.config/opencode/mcp/psw/psw.env
$EDITOR ~/.config/opencode/mcp/psw/psw.env
```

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

**期望**：stdout 输出 initialize 响应，含 `serverInfo.name: "psw-mcp-local"`，tools/list 返回 **3 个**工具。

## 6. apiKey 鉴权（关键差异：与远程模式不同）

stdio 模式**没有 HTTP Header 通道**，3 个需鉴权工具（`md_query` / `md_upsert` / `md_delete`）**必须**显式传 `api_key` 参数：

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "tools/call",
  "params": {
    "name": "md_query",
    "arguments": {
      "api_key": "<your-api-key>",
      "path": "psw/model-desc/auth-api"
    }
  }
}
```

> ⚠️ **关键警告**：MCP SDK 1.27 在协议层强制校验 `required` 字段，**未传 `api_key` 直接被 `InvalidParams` 拒绝**。
> 不会像 HTTP 模式那样降级到 403 业务错误。

## 7. 工具清单（v3 精简后，3 个）

| 类别 | 工具 | apiKey | opencode 工具名 |
|---|---|---|---|
| MD 操作 | `md_query` | ✅ | `psw-local_md_query` |
| MD 操作 | `md_upsert` | ✅ | `psw-local_md_upsert` |
| MD 操作 | `md_delete` | ✅ | `psw-local_md_delete` |

> ⚠️ **旧 22 个 CRUD 工具已下线**。

## 8. 本地模式下的 PSW 工作流（PSW 仓库版）

### A 类：查询 md

```python
# 前置：api_key 已从 psw.env 读取
call_tool("md_query", {
    "api_key": "<your-api-key>",
    "path": "psw/model-desc/auth-api",          # 项目/业务类型/清单
    "title": "用户认证模块",                    # 模块名称（强烈建议）
    "tags": ["auth", "apiKey", "user-service"],  # 多个标签
    "source_path": "psw-main/src/psw/services/user_service.py"
})
```

**返回处理**：
- `found: true` → 阅读 `document.content` → **写入当前会话上下文**
- `found: false` → 候选不足或匹配失败 → 告知用户，**不强行进入修改流程**

### B 类：新增/更新 md（任务结束前必执行）

```python
call_tool("md_upsert", {
    "api_key": "<your-api-key>",
    "path": "psw/model-desc/auth-api",
    "title": "用户认证模块",
    "tags": ["auth", "apiKey", "user-service", "model-desc"],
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
    "api_key": "<your-api-key>",
    "path": "psw/model-desc/auth-api",
    "source_path": "psw-main/src/psw/services/user_service.py"
})
```

## 9. 故障排查

> ⚠️ **stdio 模式 vs 远程模式的错误信息对比**：
> - **远程模式**：opencode SDK 把"未提供"误归类为 `invalid or inactive api_key`（详见 `psw-mcp-remote-setup.md` §11.1）
> - **stdio 模式**：MCP SDK 1.27 协议层直接抛 `InvalidParams: api_key`，错误信息明确，不会误归类
>
> **stdio 模式下 apiKey 失败只有 3 种可能**：① 没传 arguments.api_key ② env 真的没这个值 ③ apiKey 真无效。按顺序排查即可。

| 现象 | 原因 | 解决 |
|---|---|---|
| `ModuleNotFoundError: No module named 'mcp'` | SDK 未装 | `psw-main/.venv/bin/pip install "mcp>=1.0.0,<2.0.0"` |
| `InvalidParams: api_key`（最常见） | SDK 1.27 协议层强制 schema 校验 | 必须在 `arguments` 显式传 `api_key`（stdio 模式无 Header 通道） |
| `apiKey is required`（服务端业务错误） | `arguments.api_key` 为空字符串或 None | 检查 psw.env 中 PSW_API_KEY 是否非空，并确认 Agent 真的把它写进 `arguments.api_key` |
| `Invalid or inactive apiKey` | apiKey 真无效或用户被停用 | 对照 `psw-main/.env` 的 `PSW_ADMIN_API_KEY` 校验；联系管理员重发 |
| `env 缺 PSW_API_KEY`（spawn 时进程崩溃） | `cwd` 错（不是 `psw-main/`）→ pydantic-settings 找不到 `.env` → `PSW_API_KEY=None` → server 启动失败 | 确认 `opencode.jsonc` 中 `cwd: "/Users/samuel/Documents/GitForAi/PSW/psw-main"` |
| 进程残留 | opencode 异常退出 | `pgrep -f mcp_stdio_server` → `kill <PID>` |
| `initialize` 响应含 `====` 横幅 | v3.0 时代 `validate_secret_key` print 污染 stdout（v3.1 已修，函数已删除） | 修复 `.env` 后重启（stdio 模式严禁污染 stdout） |
| Silverbullet ping 失败 | `SILVERBULLET_URL` 不可达 | 改用外部 URL，curl 测试可达性 |
| 端口冲突 | 不可能（stdio 模式无端口） | — |
| 工具返回 `path is required` | path 参数缺失 | 确认 `psw/<业务类型>/<清单>` 格式 |
| 工具返回 `source_path is required for md_delete` | md_delete 缺 source_path | 补充 |
| 工具返回 `title is required for md_upsert` | md_upsert 缺 title | 补充 |
| 工具返回 `content is required for md_upsert` | md_upsert 缺 content | 补充 6 章节 |

> **stdio 模式鉴权 3 步排查法**（无需 opencode.jsonc headers，鉴权在工具调用层）：
> ```bash
> # Step 1: psw.env 检查（来源是 ~/.config/opencode/mcp/psw/psw.env，不是 psw-main/.env）
> grep -c '^PSW_API_KEY=.\{10,\}' ~/.config/opencode/mcp/psw/psw.env  # 期望: 1
> # Step 2: 单次 JSON-RPC 测试带 api_key 参数
> echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}' \
>   | PYTHONPATH=src /Users/samuel/Documents/GitForAi/PSW/psw-main/.venv/bin/python -m psw.mcp_stdio_server
> # Step 3: tools/call 带 api_key 测试
> echo '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"md_query","arguments":{"api_key":"'"$(grep ^PSW_API_KEY= ~/.config/opencode/mcp/psw/psw.env | cut -d= -f2)"'","path":"psw/notes/test"}}}' \
>   | PYTHONPATH=src /Users/samuel/Documents/GitForAi/PSW/psw-main/.venv/bin/python -m psw.mcp_stdio_server
> ```

## 10. 与远程模式切换

修改 `opencode.jsonc` 的 `mcp.psw-local.enabled = false`，重启 opencode 即回退到远程模式（如果已配 `mcp.psw`）。

**双开并存**（同时使用两个模式）：两个 `enabled` 都为 `true`，opencode 通过工具前缀（`psw_*` vs `psw-local_*`）自动区分。

## 11. 关键限制

| 限制 | 说明 |
|---|---|
| **必须 cwd 在 psw-main** | pydantic-settings `env_file=".env"` 相对路径，找不到则 `PSW_API_KEY=None`，server 立即退出 |
| **stdio 不能 print 到 stdout** | 任何 `print(...)` 默认 stdout，会污染 JSON-RPC 流（v3.0.1 已修：`config.py` 改用 `file=sys.stderr`） |
| **不能跑 lifespan** | `psw-main/src/psw/main.py` 的 lifespan 强制 SB ping → sys.exit(1)。stdio 模式走独立启动路径 |
| **3 个工具全部标 api_key 必填** | MCP SDK 1.27 协议层强制校验，未传 `InvalidParams` |
| **stdin/stdout 必须是 raw 流** | 任何调试输出都进 stderr，不要进 stdout |

## 12. 实现细节

- **进程管理**：SIGINT/SIGTERM 注册 `graceful_exit` handler（`psw-main/src/psw/mcp_stdio_server.py:101-108`），退出码 0
- **业务代码共享**：复用 HTTP 模式的 3 个工具 schema 与 `call_tool()` 分发器（`psw-main/src/psw/mcp/tools.py`），**0 行业务代码重复**
- **配置加载**：复用 `psw.config.settings` 触发 `.env` 加载
- **鉴权链**：复用 `_require_user` async apiKey 鉴权链
- **协议版本**：`MCP_VERSION = "2024-11-05"`（与 HTTP 模式一致）

## 13. 测试与验证

### 单元测试

`psw-main/tests/test_mcp_stdio_server/test_stdio_server.py`（已存在）

### 手动验证清单

- [ ] `psw-main/.venv/bin/python -c "import mcp; print(mcp.__version__)"` 不报错
- [ ] `ls psw-main/src/psw/mcp_stdio_server.py` 文件存在
- [ ] 单次 `echo '...' | python -m psw.mcp_stdio_server` 返回 **3 个**工具
- [ ] `ls ~/.config/opencode/skills/psw-mcp/local/SKILL.md` 存在
- [ ] 重启 opencode 后 `pgrep -f mcp_stdio_server` 看到进程

## 14. 详细参考

- **原始 skill**：`~/.config/opencode/skills/psw-mcp/local/SKILL.md`
- **编码与会话编排规范**：`psw-mcp-coding-guidelines.md`
- **远程模式**：`psw-mcp-remote-setup.md`
- **API 文档**：`docx/MCP_API_DOCS.md` §11（stdio 模式章节）+ §12（双模式指南）+ §13（OpenCode 客户端配置示例）
- **源码**：
  - `psw-main/src/psw/mcp_stdio_server.py`（113 行）
  - `psw-main/src/psw/mcp/tools.py`（3 工具 + 分发器）
  - `psw-main/src/psw/mcp/md/operations.py`（MDQuery / MDUpsert / MDDelete）