---
name: psw-mcp-coding-guidelines
description: >
  PSW 会话级编排规范（基于 ~/.config/opencode/skills/psw-mcp/SKILL.md 的本地化版）。
  在 PSW 仓库下进入"psw模式"后，会话全程遵循 A/B/C 三类触发的强制执行流程：
  修改代码前先 md_query、任务结束前必 md_upsert、删除需用户明确指示。
  本指南是全局 skill 在 PSW 项目下的落地方案，含具体的路径/标签/工具前缀规范。
  触发关键词：psw模式、启用psw、PSW mode、A类触发、B类触发、C类触发、
  md_query、md_upsert、md_delete、model-desc、Coding-Guidelines、sisyphus 上下文。
---

# PSW MCP 编码与会话编排规范（PSW 项目本地化）

> **来源**：本指南基于 `~/.config/opencode/skills/psw-mcp/SKILL.md`，把"通用规范"映射到 PSW 仓库的具体落地点。
> **适用范围**：当前工作目录是 PSW 仓库根（含 `psw-main/`）时，进入 PSW 模式即触发本指南。
> **前置**：先确定使用远程 HTTP 模式还是本地 stdio 模式（见 `README.md` 决策树），并阅读对应 setup 指南。

## 1. 会话开关触发

### 触发词（任一即可）

| 中文 | 英文 |
|---|---|
| psw模式 | PSW mode |
| 启用psw | enable PSW |
| 开启psw | activate PSW |
| 进入psw | enter PSW |

**一旦触发，整个会话期间所有修改/分析类操作都必须遵循 PSW 编排规范**（不只是当前任务）。

### 触发后 BLOCKING 前置流程

```
[触发]
  ↓
Step 1 验证 PSW 可用性
  - 远程：curl POST <PSW_MCP_URL>，期望 HTTP 200 + 返回 4 个 tools
  - 本地：pgrep -f mcp_stdio_server，期望有进程
  ↓
Step 2 验证凭据
  - test -f ~/.config/opencode/mcp/psw/psw.env
  - grep -E "^(ADMIN_ACCOUNT|ADMIN_PASSWORD)=" psw.env 都有非占位值
  ↓
Step 3 登录拿 Token
  - 调 login(account, password) 工具
  - 写入 ~/.config/opencode/mcp/psw/psw-cache.json
  ↓
Step 4 校验工具列表
  - tools/list 返回 login / md_query / md_upsert / md_delete 共 4 个
  ↓
[任一失败 → 拒绝进入 PSW 模式，向用户报告]
```

### sisyphus Agent 联动

若当前会话使用 `agents-sisyphus`，把下面的"🔒 强约束段"整段追加到 sisyphus 系统提示，所有派生子任务都继承。

## 2. 4 个工具（v3 精简后）

| 工具 | Token | 用途 | opencode 前缀 |
|---|---|---|---|
| `login` | ❌ | 账号密码 → JWT | `psw_*` 或 `psw-local_*` |
| `md_query` | ✅ | 查询 md（路径+标题+标签匹配） | 同上 |
| `md_upsert` | ✅ | 新增/更新 md（auto-create / 合并 / 重建） | 同上 |
| `md_delete` | ✅ | 删除 md（**用户明确指示才可触发**） | 同上 |

> ⚠️ **旧 22 个 CRUD 工具已下线**（`list_projects`、`create_document`、`search_xxx`、`silverbullet_*`、`call_llm` 等）。
> 这些功能请改用 REST API `http://<HOST>/api/v1/...` 或 admin.html。

### 工具前缀双开并存

| 模式 | 前缀 | 启用段 |
|---|---|---|
| 远程 HTTP | `psw_login` / `psw_md_query` / ... | `mcp.psw.enabled = true` |
| 本地 stdio | `psw-local_login` / `psw-local_md_query` / ... | `mcp.psw-local.enabled = true` |

## 3. A/B/C 三类触发（PSW 仓库下的落地方案）

### A 类：查询 md（修改前必读）

**触发条件**（任一）：
- 修改 `psw-main/src/...` 下任何代码
- 修改 `psw-main/src/psw/` 下任何模块
- 分析业务逻辑、模块功能、调用流程

**必传入参**（PSW 仓库固定规范）：

| 入参 | 必填 | PSW 仓库下的约定值 |
|---|---|---|
| `path` | ✅ | `psw/<业务类型>/<清单名称>`（三级路径） |
| `title` | 强烈建议 | 模块名，如 `用户认证模块`、`MCP 服务器`、`MD 路由层` |
| `tags` | ✅ | 核心功能 + 技术点，如 `["auth", "JWT", "user-service"]` |
| `source_path` | ✅ | 相对路径，如 `psw-main/src/psw/services/user_service.py` |
| `token` | ✅ | 从 `psw-cache.json` 读取 |

**业务类型常用值**：
- `model-desc` — 模块描述（**最常用**）
- `Coding-Guidelines` — 编码规范
- `api-reference` — API 参考
- `data-models` — 数据模型

**关键逻辑**：
> 若 `md_query` 返回 `found: true`，**必须**阅读返回的 `document.content` 并**写入当前会话上下文**，作为后续修改的知识基础。
> 若 `found: false` → 告知用户，**不强行进入修改流程**。

### B 类：新增/更新 md（任务结束前必写）

**触发条件**：完成用户意图操作后，**所有任务结束前**强制执行。

**必传入参**：

| 入参 | 必填 | 说明 |
|---|---|---|
| `path` | ✅ | `psw/model-desc/<清单名称>` |
| `title` | ✅ | 模块名（与 A 类一致） |
| `content` | ✅ | **必须包含 6 个章节**（见下方） |
| `tags` | ✅ | 在 A 类 tags 基础上追加 `model-desc` 标签 |
| `source_path` | 建议 | 同 A 类 |
| `token` | ✅ | 同 A 类 |

**content 6 个必含章节**（md 文档结构规范）：

```markdown
# <模块名>-model-desc

## 模块名称
<中文模块名>

## 模块路径
psw-main/src/psw/...（相对仓库根）

## 模块描述
<一段话说明模块职责>

## 文件目录索引
- `xxx.py` — 简述
- `yyy.py` — 简述

## 引用关系
- 被谁调用：`module_a`、`module_b`
- 调用谁：`module_c`、`module_d`

## 实现逻辑
<核心算法/流程/设计模式说明>
```

**文件名规范**：`<模块名>-model-desc.md`

**关键逻辑**：
> 该触发为**最终任务结束前**操作。
> 若当前使用 oh-my-openagent，**应通过 `agent-atlas` 后台执行**，避免阻塞主流程。

### C 类：删除 md（用户明确指示才可触发）

**严格触发条件**（任一）：

| 中文 | 英文 |
|---|---|
| 删除该模块的模块描述 | delete model-desc for this module |
| 删除模块记录 | delete module record |
| 删除 psw 记录 | delete psw record |

> ⚠️ **模糊表述不触发**（如"清理一下"、"删掉旧的"、"重做"）。

**必传入参**：

| 入参 | 必填 | 说明 |
|---|---|---|
| `path` | ✅ | `psw/model-desc/<清单名称>` |
| `source_path` | ✅ | 相对路径（manifest 内唯一定位 md） |
| `token` | ✅ | 同上 |

## 4. 命名解释（PSW 仓库版）

### path 三级路径

```
项目名称 / 业务类型 / 清单名称
   ↓         ↓          ↓
  psw     model-desc   user-service
  psw     Coding-Guidelines  python-style
  psw     api-reference     auth-api
```

### title

修改目标文件的**文件夹名/目录名/模块名**（中文或英文皆可，但要稳定）。

### tags

阅读目标文件夹下所有文件后汇总的**核心功能 + 技术点标签**。
**B 类触发时必须追加 `model-desc` 标签**用于筛选。

### source_path

修改目标文件的**相对仓库根路径**：
- `psw-main/src/psw/services/user_service.py`（不是 `src/psw/...`）
- `psw-main/src/psw/mcp/server.py`

## 5. 🔒 强约束段（追加到 sisyphus 上下文）

```
[PSW_MODE=ACTIVE]

本会话已启用 PSW 编排模式，作用于 PSW 仓库（psw-main/）下的所有修改/分析类操作。
所有派生子任务都继承此约束。

1. 修改 psw-main/ 下任何代码/功能/分析业务/分析模块/分析流程 →
   必须先调用 md_query 读取相关 md 文档并将内容写入当前任务上下文。
2. 完成任务后、所有任务结束前 →
   必须调用 md_upsert 写入或更新 model-desc 文档（6 个必含章节）。
3. 删除 md 内容 →
   仅在用户明确指示（"删除该模块的模块描述"等）时方可调用 md_delete，
   模糊表述一律不触发。
4. 调用 MD 工具前必须确保：
   psw 服务可用 + token 已缓存（~/.config/opencode/mcp/psw/psw-cache.json）
   + 工具名是 login/md_query/md_upsert/md_delete 之一。
5. 文档路径必须是 psw/<业务类型>/<清单名称> 三级路径，
   业务类型常用值：model-desc、Coding-Guidelines、api-reference、data-models。
6. md_upsert 的 content 必须包含 6 个章节：
   模块名称 / 模块路径 / 模块描述 / 文件目录索引 / 引用关系 / 实现逻辑。
7. md_upsert 操作：若当前使用 oh-my-openagent，
   应交给 agent-atlas 后台执行，避免阻塞主流程。
8. source_path 必须是相对仓库根的路径（psw-main/...），
   不能是 psw-main/src/psw/... 之外的奇怪相对路径。
```

## 6. PSW 模式标准工作流

```
会话开始
  ↓
[用户输入含 "psw模式"/"启用psw"] → 触发会话开关
  ↓
[BLOCKING] 前置验证（4 步，任一失败则终止）
  ↓
[成功] 进入 PSW 模式 → 追加强约束段到 sisyphus 上下文
  ↓
用户意图触发 → 是否属于 A 类？
  ├─ 是 → md_query → 写回上下文
  └─ 否 → 跳过
  ↓
执行核心任务（修改代码 / 分析逻辑）
  ↓
[任务结束前 BLOCKING] 是否属于 B 类？
  ├─ 是 → md_upsert 写/更新 model-desc（oh-my-openagent 走 agent-atlas）
  └─ 否 → 跳过
  ↓
[可选] 用户明确指示删除 → md_delete
  ↓
会话结束
```

## 7. PSW 仓库下的故障排查

| 现象 | 可能原因 | 解决 |
|---|---|---|
| `Connection refused` / `ECONNREFUSED` | 远程 PSW 服务器不可达 | 切到本地模式（见 `psw-mcp-local-setup.md`） |
| `SECRET_KEY environment variable is required` | 本地 `.env` 缺失/弱值 | 检查 `psw-main/.env` 中 `SECRET_KEY` ≥ 32 字符 |
| `ModuleNotFoundError: No module named 'mcp'` | SDK 未装 | `psw-main/.venv/bin/pip install "mcp>=1.0.0,<2.0.0"` |
| `token is required` | 未登录或 token 过期 | 重调 `login` |
| `InvalidParams: token` | SDK 1.27 强制 schema 校验（仅 stdio） | 必须在 `arguments` 显式传 `token` |
| 401 Unauthorized | JWT 过期 | 重调 `login` |
| 403 Forbidden | 权限不足（需 Owner） | 切换有权限的账号 |
| `SILVERBULLET ping failed` | SB 服务不可达 | 检查 `SILVERBULLET_URL` 配置 |
| `path is required` | path 参数缺失 | 确认 `psw/<业务类型>/<清单>` 格式 |
| `source_path is required for md_delete` | md_delete 缺 source_path | 补充来源路径 |
| `title is required for md_upsert` | md_upsert 缺 title | 补充标题 |
| `content is required for md_upsert` | md_upsert 缺 content | 补充 6 章节内容 |

## 8. PSW 仓库特有注意

- **source_path 一定要带 `psw-main/` 前缀**（项目代码已迁入此目录），例如：
  - ❌ `src/psw/services/user_service.py`（已过时）
  - ✅ `psw-main/src/psw/services/user_service.py`
- **path 一级固定用 `psw`**（PSW 是项目名），不要混用 `LangChain-Sets` 或其他历史名
- **B 类触发时**，若该模块在 `psw-main/src/psw/...` 有多个子目录，建议给每个子目录都写一份 model-desc
- **凭据与 token 永远不进仓库**（不放 `skills-config/`、不放 `psw-main/`、不放 `server-config/`），统一在 `~/.config/opencode/mcp/psw/`

## 9. 详细参考

- **原始 skill**：`~/.config/opencode/skills/psw-mcp/SKILL.md`
- **远程模式本地化**：`psw-mcp-remote-setup.md`
- **本地模式本地化**：`psw-mcp-local-setup.md`
- **接入清单**：`install-checklist.md`
- **MCP API 完整文档**：`psw-main/MCP_API_DOCS.md`
- **设计文档**：`PSW_DESIGN.md`
- **源码**：
  - HTTP 模式：`psw-main/src/psw/mcp/server.py`
  - stdio 模式：`psw-main/src/psw/mcp_stdio_server.py`
  - 共享业务：`psw-main/src/psw/mcp/tools.py`（4 工具 schema + call_tool 分发器）
  - MD 操作：`psw-main/src/psw/mcp/md/operations.py`（MDQuery / MDUpsert / MDDelete）