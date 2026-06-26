# PSW 安装、配置与 opencode 接入使用手册

> **本文档定位**：完整的"从零到用起来"流程指南，覆盖 **3 种方案 × 5 种指引**。
>
> **3 种方案一句话总结**：
> 1. **方案 1（服务器部署）**：在服务器上跑 PSW 完整服务（PSW + Silverbullet ± Redis），本地通过远程 HTTP 接入。
> 2. **方案 2（本地部署）**：服务器只跑 Silverbullet，PSW 在本机以 stdio 或 HTTP 方式运行。
> 3. **方案 3（本地化）**：opencode 客户端侧的接入配置 + skill 安装（**前两方案的必选后续步骤**）。
>
> **5 种指引一句话总结**：
> 1. **指引 1（决策树）**：§0 通过问题树选方案 → 跳到对应章节。
> 2. **指引 2（服务端部署）**：§1 仅给操作步骤，详细配置参考 `server-config/` 下的模板。
> 3. **指引 3（本机部署）**：§2 仅给操作步骤 + 命令，详细配置参考 `psw-main/.env.example`。
> 4. **指引 4（客户端接入）**：§3 强制引导用户填写客户端 psw.env + skill。
> 5. **指引 5（验证 & 排错）**：§4 装完后跑验证清单 + 故障定位。
>
> **如果只看一段**：第 0 章决策树选方案 → 按方案编号跳到对应章节。

---

## 命令行环境说明

本文档命令示例默认 macOS/Linux 环境。Windows 用户请注意：

| 操作 | macOS/Linux | Windows (PowerShell) |
|---|---|---|
| 环境变量 | `export VAR=value` | `$env:VAR="value"` |
| 路径分隔符 | `/` | `\` |
| Python | `python3` | `python` |
| venv 激活 | `source .venv/bin/activate` | `.venv\Scripts\Activate.ps1` |
| 文件路径 | `~/.config/opencode/` | `%USERPROFILE%\.config\opencode\` |
| curl | 预装 | 需安装或用 `curl.exe` / `Invoke-WebRequest` |

---

## ⚡ 5 分钟极简版（只跑通，不深究）

> 想跑起来再说？**只读这一段**，遇到问题再回头看正文章节。

**核心架构（先看这个再选方案）**：

```
┌─────────────────────────┐         MCP / HTTP / stdio          ┌─────────────────────────┐
│   opencode 客户端        │ <────────────────────────────────> │  PSW 服务器             │
│   ~/.config/opencode/   │      apiKey header (HTTP)          │  (docker / 本机进程)    │
│     mcp/psw/psw.env     │      arguments.api_key (stdio)     │                         │
│     opencode.jsonc      │                                     │  psw-main/.env          │
│     skills/psw-mcp/     │                                     │  server-config/.env     │
│   (客户端 env + skill)  │                                     │  (服务端 env)            │
└─────────────────────────┘                                     └─────────────────────────┘
        ↑                                                              ↑
        │                                                              │
        客户端 env                                                      服务端 env
        只含 PSW_API_KEY + URL                                          含 PSW_ADMIN_API_KEY + 存储 + LLM
        永远在 ~/.config/opencode/mcp/psw/psw.env                      跟随 PSW 部署位置
```

**两类 env 必须完全分离**：

| 类别       | 文件路径                                                       | 必含字段                                                                          | 谁读它                              |
| ---------- | -------------------------------------------------------------- | --------------------------------------------------------------------------------- | ----------------------------------- |
| **客户端 env** | `~/.config/opencode/mcp/psw/psw.env`（**所有方案统一此路径**） | `PSW_API_KEY` + `PSW_MCP_URL` + `PSW_REST_URL`                              | opencode SDK / Agent                 |
| **服务端 env** | `psw-main/.env` 或 `server-config/.env.*`                      | `PSW_ADMIN_API_KEY` + `SILVERBULLET_*` + `LLM_*` 等                              | PSW 进程（uvicorn / stdio server） |

**第一步：选方案**（看 §0 决策树或下表）：

| 方案         | 一句话                              | 你在哪        | "PSW 服务器"在哪               | opencode 客户端在哪 | opencode 看到的"PSW 服务器" |
| ------------ | ----------------------------------- | ------------- | -------------------------- | ------------------- | ------------------------- |
| **方案 1**（服务器 PSW）  | PSW 部署在服务器，opencode 远程访问    | 任意电脑      | 服务器                      | 任意电脑            | 远程 HTTP                 |
| **方案 2**（本机 PSW）    | PSW 跑在 opencode 本机，stdio 直连    | 开发者电脑    | 本机进程                    | 本机                | 本地 stdio / 本地 HTTP    |
| **方案 3**（纯客户端接入）| 已有部署好的 PSW 服务器，你只配客户端   | 任意电脑      | 别人已部署                  | 本机                | 远程 HTTP                 |

**第二步：按方案跳章节**：

- 方案 1 → [§1.2 完整指引](#12-完整指引3-步走)
- 方案 2 → [§2.1 完整指引](#21-完整指引3-步走)
- 方案 3（最简单）→ [§3 客户端接入](#3-客户端接入仅需-pswenv--skill)

**第三步（所有方案必做）**：装 skill。

```bash
bash skills-config/install_skills.sh
```

> ⚠️ **不装 skill 后果**：在 opencode 对话框输入"psw模式"无法触发任何行为。
> **装了 skill 效果**：opencode 识别关键词 → 进入 PSW 编排模式（详见 §3.4 A/B/C 三类触发）。

**怎么确认装好了？**（任一方案都看这 3 个）
1. ✅ `~/.config/opencode/mcp/psw/psw.env` 存在且 `PSW_API_KEY` 非空
2. ✅ `tools/list` 返回 3 个工具（`md_query` / `md_upsert` / `md_delete`）
3. ✅ 调 `md_query` 任意 path 返回 MD 内容

详细分章节、故障排查、模式选择 → 继续往下读。

---

## 目录

- [§0. 模式选择决策树（指引 1）](#0-模式选择决策树指引-1)
- [§1. 方案 1（PSW 部署在服务器）](#1-方案-1psw-部署在服务器)
  - [§1.1 选哪种服务器变体？](#11-选哪种服务器变体)
  - [§1.2 完整指引（3 步走）](#12-完整指引3-步走)
  - [§1.3 关键不变量与配置清单](#13-关键不变量与配置清单)
- [§2. 方案 2（PSW 跑在本机）](#2-方案-2psw-跑在本机)
  - [§2.1 完整指引（3 步走）](#21-完整指引3-步走)
  - [§2.2 关键不变量与配置清单](#22-关键不变量与配置清单)
- [§3. 客户端接入（仅需 psw.env + skill）](#3-客户端接入仅需-pswenv--skill)
  - [§3.1 客户端 env 模板](#31-客户端-env-模板)
  - [§3.2 客户端 opencode.jsonc 配置](#32-客户端-opencodejsonc-配置按-0-决策树的-opencode-模式选)
  - [§3.3 skill 安装（所有方案必做）](#33-skill-安装所有方案必做)
  - [§3.4 触发 PSW 模式](#34-触发-psw-模式)
- [§4. 验证 & 故障排查（指引 5）](#4-验证--故障排查指引-5)
- [附录 A. env 字段速查（所有方案通用）](#附录-a-env-字段速查所有方案通用)
- [附录 B. 详细参考链接](#附录-b-详细参考链接)
- [附录 C. LLM 配置快速指南](#附录-c-llm-配置快速指南)

---

## 0. 模式选择决策树（指引 1）

**用 3 个问题锁定你的方案**：

```
Q1. 你要部署 PSW 服务，还是已有 PSW 在跑、只配客户端？

   ├─ 我要自己部署 / 让运维部署 ─→ 走 Q2
   └─ 已有 PSW 在跑，我只配客户端 ─→ 方案 3（最简单，直接跳 §3）

Q2. PSW 部署在哪？

   ├─ 部署在服务器（运维统一管 / 团队共享 / 跨网络）
   │     ├─ 完整生产环境（高 QPS / 分布式 / 多实例）→ 方案 1.1 服务器·完整版（§1.2 完整指引）
   │     └─ 个人/小团队（不想配 Redis / 单机部署）  → 方案 1.2 服务器·轻量版（§1.2 完整指引）
   └─ 部署在我本机（个人开发 / 出差离线 / 改源码调试）
         ├─ 不想装 uvicorn，简单跑 → 方案 2.1 本机·stdio（§2.1 完整指引）
         └─ 想跟生产对齐（uvicorn + 调试）→ 方案 2.2 本机·HTTP（§2.1 完整指引）

Q3. 你 opencode 客户端怎么连"PSW 服务器"？

   ├─ 走远程 HTTP（无论 PSW 在服务器还是本机）→ opencode 看到 PSW 是 HTTP 服务
   └─ 走本地 stdio（仅当 PSW 在本机时）→ opencode 直接 spawn psw.mcp_stdio_server

【必选】不管选哪个方案，最后都必须：
   → §3 客户端接入（仅需 psw.env + skill）
```

**方案速查表**：

| 方案             | 服务端 env 在哪                                            | 客户端 env 在哪                                | opencode 模式 | 工具前缀         |
| ---------------- | --------------------------------------------------------- | ---------------------------------------------- | ------------- | ---------------- |
| 1.1 服务器·完整版 | `server-config/.env.full`                              | `~/.config/opencode/mcp/psw/psw.env` | 远程 HTTP     | `psw_*`          |
| 1.2 服务器·轻量版 | `server-config/.env.lite`                              | `~/.config/opencode/mcp/psw/psw.env` | 远程 HTTP     | `psw_*`          |
| 2.1 本机·stdio   | `psw-main/.env`                                          | `~/.config/opencode/mcp/psw/psw.env` | 本地 stdio    | `psw-local_*`    |
| 2.2 本机·HTTP    | `psw-main/.env`                                          | `~/.config/opencode/mcp/psw/psw.env` | 远程 HTTP     | `psw_*`（localhost） |
| 3 纯客户端接入   | （已有人部署好，你不管）                                       | `~/.config/opencode/mcp/psw/psw.env` | 远程 HTTP     | `psw_*`          |
| §3 本地化（必做） | — | — | `~/.config/opencode/opencode.jsonc` + `~/.config/opencode/mcp/psw/psw.env` + skill | 模板见 §3 |

> 📌 **配置模板速记**：
> - **服务端** env 模板：`server-config/.env.*.example`（docker compose 部署） / `psw-main/.env.example`（本机部署）
> - **客户端** env 模板：`psw-main/.env.client.example`（**所有方案统一复制此文件**）
>
> 客户端模板只含 3 个字段（`PSW_API_KEY` / `PSW_MCP_URL` / `PSW_REST_URL`），没有因部署环境不同而差异的字段，**可以放心直接复制**。

**双开并存**（服务器部署·远程 + 本地部署·stdio 同时启用）也支持，详见 §4.6。

---

## 1. 方案 1（PSW 部署在服务器）

> 📌 **本章定位**：服务端 PSW 的 env + 部署指引。
>
> **本指南的范围**：只覆盖"PSW 服务端 env 怎么填" + "部署命令清单"（给运维参考）。
> 本指南**不会**直接帮你执行 docker / 镜像构建命令——这些由你或运维人员手工执行。
>
> **服务端 env 模板位置**（详情见各文件内注释）：
>
> | 部署变体              | 模板                                            |
> | --------------------- | ----------------------------------------------- |
> | 完整版（PSW+SB+Redis） | `server-config/.env.full.example`              |
> | 轻量版（PSW+SB）       | `server-config/.env.lite.example`              |
> | SB 单独（仅 SB）       | `server-config/.env.sb-only.example`（供 §2 本机 PSW 用） |

### 1.1 选哪种服务器变体？

| 变体    | 组件             | 内存  | 适用                              |
| ------- | ---------------- | ----- | --------------------------------- |
| 完整版  | PSW + SB + **Redis** | 3GB+  | 高 QPS / 分布式 / 完整生产         |
| 轻量版  | PSW + SB         | 2GB+  | 个人/小团队 / 低资源               |
| SB 单独 | SB               | 1GB+  | 配合 §2 本机 PSW（服务器只跑 SB） |

### 1.2 完整指引（3 步走）

#### 步骤 1：填服务端 env（PSW 运维）

按你选的变体复制对应模板并填写：

```bash
# 进入 server-config 目录
cd server-config/

# 完整版 / 轻量版 / SB 单独 —— 选一个
cp .env.full.example    .env   # PSW + SB + Redis
# 或
cp .env.lite.example    .env   # PSW + SB（不启用 Redis）
# 或
cp .env.sb-only.example .env   # 仅 SB（PSW 在别处）

# 编辑 .env（详细字段含义见 .env.*.example 文件内注释）
$EDITOR .env
```

**关键字段速查**（详情见各文件内注释）：

| 字段                       | 必填                  | 说明                                                                                                  |
| -------------------------- | --------------------- | ----------------------------------------------------------------------------------------------------- |
| `PSW_ADMIN_API_KEY`        | ✅                    | ≥32 字符强随机；首启写入 admin 用户；客户端 `psw.env` 的 `PSW_API_KEY` 必须等于此值                          |
| `SILVERBULLET_PASSWORD`    | ✅                    | ≥16 字符强随机                                                                                          |
| `SILVERBULLET_EXTERNAL_URL` | ✅                   | SB 外部可达 URL（如 `https://sb.example.com`），不能是 localhost                                            |
| `REDIS_URL`                | 完整版 ✅ / 轻量版 ❌（留空） | 完整版：`redis://:${REDIS_PASSWORD}@redis:6379/0`                                                       |
| `LLM_*`                    | ❌                    | 可选，不配也能跑（详见附录 C）                                                                            |

> ⚠️ **本 env 不含 `PSW_API_KEY`**：服务端不读这个字段，它是**客户端字段**，在 §3 的 `psw.env` 配置。

#### 步骤 2：服务端部署（PSW 运维执行）

> ⚠️ **本指南不直接帮你跑以下命令**，以下是给运维的执行清单参考：

**完整版 / 轻量版**（PSW 在 docker）：

```bash
# 1. 构建并推送 PSW 镜像（开发机 / CI 执行；build context 必须是 psw-main/）
cd ../psw-main/
docker build -t harbor.nnkcy.com/library/psw:latest -f ../server-config/Dockerfile .
docker push harbor.nnkcy.com/library/psw:latest

# 2. 服务器拉镜像 + 启动（按变体选 compose 文件）
docker pull harbor.nnkcy.com/library/psw:latest
docker pull zefhemel/silverbullet:latest
docker pull redis:7-alpine    # 仅完整版
cd ../server-config/
docker compose -f docker-compose.full.yml up -d   # 完整版
# 或
docker compose -f docker-compose.lite.yml up -d   # 轻量版

# 3. 验证
docker compose -f docker-compose.<full|lite>.yml ps   # 容器 healthy
curl http://<PSW_HOST>:8000/health                    # HTTP 200
```

**SB 单独**（仅 SB）：

```bash
docker pull zefhemel/silverbullet:latest
cd server-config/
docker compose -f docker-compose.sb-only.yml up -d

# 验证（用 EXTERNAL_URL 测外部可达性）
docker compose -f docker-compose.sb-only.yml ps   # 1 个容器 healthy
curl https://sb.example.com
```

#### 步骤 3：把 PSW 服务端信息交给 opencode 用户

> 📌 **本步骤交付清单**（运维必须给到 opencode 用户）：
>
> 1. **PSW_MCP_URL**：`<PSW_HOST>` 的 MCP 端点，形如 `http://psw.example.com:8000/api/v1/context/mcp`
> 2. **PSW_ADMIN_API_KEY 的值**（即 admin 用户的 apiKey）
> 3. **PSW admin 后台入口**：`http://<PSW_HOST>:8000/`（admin 用户登录后可创建新用户、分配 apiKey）
>
> ⚠️ opencode 用户拿到 **PSW_ADMIN_API_KEY 值**后，必须先在 admin 后台**新建一个普通用户并分配新 apiKey**（不要直接用 admin apiKey 跑客户端），再把这个新 apiKey 填到 `~/.config/opencode/mcp/psw/psw.env` 的 `PSW_API_KEY` 字段（详见 §3）。
>
> **为什么要新建用户？** 最小权限原则 + 便于审计 / 撤销单个客户端权限。

完成后 → 跳到 [§3 客户端接入](#3-客户端接入仅需-pswenv--skill)。

### 1.3 关键不变量与配置清单

> 📌 **本章速查清单**：跨机器/跨 env 文件的同一逻辑字段必须保持一致。

| 跨哪两端                                              | 字段                                                                  | 一致性来源                                                       |
| ----------------------------------------------------- | --------------------------------------------------------------------- | ---------------------------------------------------------------- |
| 服务端 `.env` → admin 后台 → 客户端 `psw.env` | `PSW_ADMIN_API_KEY` → 新用户 apiKey → `PSW_API_KEY`                  | 服务端首启生成 → 运维在 admin 后台分配 → 客户端填入                |
| 服务端 `.env` → 客户端 `psw.env`                  | `SILVERBULLET_EXTERNAL_URL`                                           | 运维告知外部可达 URL                                              |

---

## 2. 方案 2（PSW 跑在本机）

> 📌 **本章定位**：本机 PSW 的 env + 启动指引。
>
> **本指南的范围**：只覆盖"PSW 服务端 env 怎么填" + "启动命令清单"（给开发者参考）。
> 本指南**不会**直接帮你执行 uvicorn / stdio server 命令——这些由开发者手工执行。
>
> **服务端 env 模板位置**：`psw-main/.env.example`（PSW 跑在本机时使用）。

### 2.1 完整指引（3 步走）

#### 步骤 1：装依赖 + 填服务端 env（开发者本地执行）

> ⚠️ **本指南不直接帮你跑以下命令**，以下是给开发者的执行清单参考：

```bash
# 进入 psw-main 目录
cd psw-main/

# 装依赖（推荐 uv）
uv sync
# 或
# python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# 复制模板并填写（**详细字段见 .env.example 文件内注释**）
cp .env.example .env
$EDITOR .env
```

**关键字段速查**（详情见 `.env.example` 文件内注释）：

| 字段                    | 必填 | 说明                                                                                  |
| ----------------------- | ---- | ------------------------------------------------------------------------------------- |
| `PSW_ADMIN_API_KEY`     | ✅   | ≥32 字符强随机；客户端 `psw.env` 的 `PSW_API_KEY` 必须等于此值（§3 详述）                  |
| `SILVERBULLET_URL`      | ✅   | 服务器 SB 外部 URL（如 `https://sb.example.com`），不能是 localhost                       |
| `SILVERBULLET_USER`     | ✅   | 通常 `admin`                                                                            |
| `SILVERBULLET_PASSWORD` | ✅   | 与服务端 `.env.sb-only` 的 `SILVERBULLET_PASSWORD` 一致                                  |
| `ROOT_PATH`             | ❌   | 本机部署留空                                                                            |
| `LLM_*`                 | ❌   | 可选，不配也能跑                                                                        |

> ⚠️ **本 env 不含 `PSW_API_KEY`**：服务端不读这个字段。

#### 步骤 2：启动 PSW 服务（开发者本地执行，按 opencode 模式选一种）

> ⚠️ **本指南不直接帮你跑以下命令**，以下是给开发者的执行清单参考：

**2a. 本机 stdio 模式**（opencode 直连，最简单）：

```bash
# 不需要手动启动——opencode 会按 §3 自动 spawn psw.mcp_stdio_server
# 仅用于手动验证：手动跑 5 秒后 Ctrl+C 退出
PYTHONPATH=src ./.venv/bin/python -m psw.mcp_stdio_server
# 期望：进程阻塞在 stdio（无端口），等待 JSON-RPC
# 无输出 = OK；若报 "PSW_ADMIN_API_KEY is required" → 检查 .env
```

**2b. 本机 HTTP 模式**（uvicorn，跟生产对齐）：

```bash
# 方式 A：前台启动（开发调试用，Ctrl+C 停止）
PYTHONPATH=src ./.venv/bin/python -m uvicorn psw.main:app --reload --port 8000
# 访问 http://localhost:8000/docs 看 Swagger UI

# 方式 B：后台启动（生产/长时间运行）
nohup ./.venv/bin/python -m uvicorn psw.main:app --app-dir src --port 8000 \
  > /tmp/psw.log 2>&1 &
echo $! > /tmp/psw.pid

# 验证：curl http://localhost:8000/health
# 期望：HTTP 200 + {"status":"healthy", ...}
```

#### 步骤 3：把 PSW 服务端信息交给 opencode 用户（本机用户即自己）

> 📌 **本步骤交付清单**（开发者自己即 opencode 用户）：
>
> 1. **PSW_MCP_URL**：
>    - stdio 模式：`http://localhost:8000/api/v1/context/mcp`（Agent 用此 URL 调 health 等；MCP 工具调用走 stdio）
>    - HTTP 模式：同上
> 2. **PSW_ADMIN_API_KEY 的值**（即 admin 用户的 apiKey）
> 3. **PSW admin 后台入口**：`/`（建议同样新建普通用户分配 apiKey，不要直接用 admin apiKey 跑客户端）

完成后 → 跳到 [§3 客户端接入](#3-客户端接入仅需-pswenv--skill)。

### 2.2 关键不变量与配置清单

> 📌 **本章速查清单**（本机部署较简单，主要就一处一致性）：

| 跨哪两端                                              | 字段                            | 一致性来源                                                       |
| ----------------------------------------------------- | ------------------------------- | ---------------------------------------------------------------- |
| 本机 `psw-main/.env` → admin 后台 → 客户端 `psw.env` | `PSW_ADMIN_API_KEY` → 新用户 apiKey → `PSW_API_KEY` | 本机启动时生成 → admin 后台分配 → 客户端填入                       |

---

## 3. 客户端接入（仅需 psw.env + skill）

> ⚠️ **本章定位**：所有方案的**统一最后一步**。
>
> **为什么独立成章？** 不管 PSW 部署在哪（服务器 / 本机 / 别人已部署好），opencode 客户端侧的配置都是**完全相同**的两件事：
> 1. 客户端 env：`~/.config/opencode/mcp/psw/psw.env`（**所有方案统一此路径**）
> 2. skill 安装：`bash skills-config/install_skills.sh`
>
> **客户端与服务端彻底分离**：客户端只通过 MCP 协议访问"PSW 服务器"，不知道它部署在哪台机器、用什么 SB / Redis / LLM。客户端 env **只含 3 个字段**（PSW_API_KEY / PSW_MCP_URL / PSW_REST_URL），绝不包含任何服务端配置。

### 3.1 客户端 env 模板

模板文件：`psw-main/.env.client.example`

```bash
# 复制模板
mkdir -p ~/.config/opencode/mcp/psw/
cp psw-main/.env.client.example ~/.config/opencode/mcp/psw/psw.env
chmod 700 ~/.config/opencode/mcp/psw/
chmod 600 ~/.config/opencode/mcp/psw/psw.env
$EDITOR ~/.config/opencode/mcp/psw/psw.env
```

**3 个必填字段**：

| 字段            | 决策点                                | 填法                                                                                                              |
| --------------- | ------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| `PSW_API_KEY`   | **关键不变量**                        | 与 PSW 服务器 `PSW_ADMIN_API_KEY` **完全一致**（方案 1/2）<br>或运维通过 admin 后台分配给你的 apiKey（方案 3）             |
| `PSW_MCP_URL`   | PSW 服务器的 MCP 端点                | `http://<PSW_HOST>:8000/api/v1/context/mcp`（方案 1）<br>`http://localhost:8000/api/v1/context/mcp`（方案 2.1 / 2.2）<br>运维给的地址（方案 3） |
| `PSW_REST_URL`  | 去掉 `/context/mcp` 后缀              | 例：`http://<PSW_HOST>:8000/api/v1` 或 `http://localhost:8000/api/v1`                                                  |

> ⚠️ **路径必须以 `/api/v1/context/mcp` 结尾**（**不带** `/psw` 前缀）。

### 3.2 客户端 opencode.jsonc 配置（按 §0 决策树的 opencode 模式选）

**分支 A1：远程 HTTP 模式**（方案 1.x / 方案 2.2）

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://<PSW_HOST>:8000/api/v1/context/mcp",
      "headers": {
        "apiKey": "{env:PSW_API_KEY}"
      },
      "enabled": true,
      "oauth": false
    }
  }
}
```

> ⚠️ **`headers.apiKey` 是远程模式必填项**——opencode SDK 在 `type: remote` 模式下不会自动从 `psw.env` 读取变量，必须显式声明才能注入到 HTTP 请求里。
>
> 必填 `{env:PSW_API_KEY}` 占位符展开 → opencode 启动时从 `psw.env` 读 `PSW_API_KEY` 并注入到 `apiKey` header。详见 `skills-config/psw-mcp-remote-setup.md`。

**分支 A2：本地 stdio 模式**（方案 2.1）

```jsonc
{
  "mcp": {
    "psw-local": {
      "type": "local",
      "command": [
        "<PSW_REPO>/psw-main/.venv/bin/python",
        "-m", "psw.mcp_stdio_server"
      ],
      "cwd": "<PSW_REPO>/psw-main",
      "environment": {
        "PYTHONPATH": "<PSW_REPO>/psw-main/src",
        "PYTHONUNBUFFERED": "1"
      },
      "enabled": true
    }
  }
}
```

> 📌 **决策点 — `<PSW_REPO>` 怎么填？**
>
> - 替换为实际仓库父目录的绝对路径（如 `/Users/samuel/Documents/GitForAi/PSW`）
> - `command[0]` 是 venv 内 python 解释器绝对路径（`uv sync` → `.venv/bin/python`）
> - `cwd` **必须**为 `psw-main/`，让 pydantic-settings 找到 `.env`
>
> **apiKey 怎么传？** stdio 模式没有 header 通道，Agent 从 `psw.env` 读 `PSW_API_KEY` → 显式写入 `arguments.api_key`。详见 `skills-config/psw-mcp-local-setup.md`。

### 3.3 skill 安装（所有方案必做）

```bash
# 一键安装（推荐）
bash skills-config/install_skills.sh
```

脚本自动创建 `~/.config/opencode/skills/psw-mcp/{remote,local}/` 目录 + 复制 3 个 SKILL.md + 校验 frontmatter。

**无仓库时手动安装**（方案 3 纯客户端用户）：

```bash
mkdir -p ~/.config/opencode/skills/psw-mcp/remote
mkdir -p ~/.config/opencode/skills/psw-mcp/local

# 从任何有 PSW 仓库的机器拷贝（重命名为 SKILL.md）：
cp psw-mcp-coding-guidelines.md  ~/.config/opencode/skills/psw-mcp/SKILL.md
cp psw-mcp-remote-setup.md       ~/.config/opencode/skills/psw-mcp/remote/SKILL.md
cp psw-mcp-local-setup.md        ~/.config/opencode/skills/psw-mcp/local/SKILL.md
```

**验证 skill 安装**：

```bash
for f in ~/.config/opencode/skills/psw-mcp/SKILL.md \
         ~/.config/opencode/skills/psw-mcp/remote/SKILL.md \
         ~/.config/opencode/skills/psw-mcp/local/SKILL.md; do
    [ -f "$f" ] && head -1 "$f" | grep -q "^---$" && echo "✅ $f" || echo "❌ $f"
done
# 重启 opencode → 输入"psw模式" → 应进入 PSW 编排模式
```

### 3.4 触发 PSW 模式

在 opencode 对话框输入以下任一关键词：

| 中文     | 英文         |
| -------- | ------------ |
| psw模式  | PSW mode     |
| 启用psw  | enable PSW   |
| 开启psw  | activate PSW |
| 进入psw  | enter PSW    |

**触发后自动执行 2 步 BLOCKING 前置验证**（任一失败 → 终止）：

```
Step 1 验证客户端 env 凭据
  - 远程 / stdio：grep -E "^PSW_API_KEY=" ~/.config/opencode/mcp/psw/psw.env 长度 ≥ 16
  ↓
Step 2 校验 MCP 工具列表
  - tools/list 返回 md_query / md_upsert / md_delete 共 3 个
```

**触发后整个会话期间所有修改/分析类操作都必须遵循 PSW 编排规范（A/B/C 三类触发）**：

| 类型  | 触发时机                | 工具        | 规范                                                                                                |
| ----- | ----------------------- | ----------- | --------------------------------------------------------------------------------------------------- |
| **A** | 修改/分析前（必读）     | `md_query`  | `path: {一级}/{业务类型}/{层级}` + `tags` + `source_path`                                              |
| **B** | 任务结束前（必写）     | `md_upsert` | content 必含 6 章节：模块名/路径/描述/目录索引/引用关系/实现逻辑；tags 追加 `model-desc`                  |
| **C** | 用户**明确指示**删除时 | `md_delete` | 模糊表述（"清理一下"）**不触发**                                                                       |

> 完整 A/B/C 规范见 `skills-config/psw-mcp-coding-guidelines.md`。

---

## 4. 验证 & 故障排查（指引 5）

### 4.1 装完后必跑验证清单

**所有方案通用**（按章节顺序跑）：

```bash
# 1. 客户端 env 文件存在（所有方案必填）
test -f ~/.config/opencode/mcp/psw/psw.env && echo "✅ 客户端 psw.env" || echo "❌ 缺失 psw.env（所有方案都需要，详见 §3.1）"

# 2. 服务端 env 文件存在（按方案）
test -f psw-main/.env && echo "✅ 服务端 psw-main/.env（方案 2）" || echo "ℹ️  方案 1 服务端 env 在服务器（不在这台机器）"

# 3. 客户端 PSW_API_KEY 非占位
grep -E "^PSW_API_KEY=.{16,}" ~/.config/opencode/mcp/psw/psw.env && echo "✅ 客户端 PSW_API_KEY 非空" || echo "❌ 客户端 PSW_API_KEY 缺失或太短"

# 4. 服务端 PSW_ADMIN_API_KEY 非占位（方案 2）
grep -E "^PSW_ADMIN_API_KEY=.{16,}" psw-main/.env && echo "✅ 服务端 PSW_ADMIN_API_KEY 非空" || echo "❌ 服务端 PSW_ADMIN_API_KEY 缺失或太短"

# 5. skill 安装
ls ~/.config/opencode/skills/psw-mcp/SKILL.md \
   ~/.config/opencode/skills/psw-mcp/remote/SKILL.md \
   ~/.config/opencode/skills/psw-mcp/local/SKILL.md

# 6. 重启 opencode → 输入"psw模式" → 验证 2 步 BLOCKING
#    - Step 1 通过
#    - Step 2 tools/list 返回 3 个工具
#    - 调 md_query 任意 path → 返回 MD
```

**§1 服务器部署额外验证**（运维侧）：

```bash
docker compose -f docker-compose.full.yml ps  # 3 容器 healthy
curl http://<PSW_HOST>:8000/health            # HTTP 200
```

**§2 本地部署额外验证**：

```bash
# §2.1 stdio：opencode 自动 spawn 后
pgrep -f "psw.mcp_stdio_server"               # 应看到 PID

# §2.2 HTTP：手动起 uvicorn 后
curl http://localhost:8000/health             # HTTP 200
```

### 4.2 故障排查（按症状）

| 症状 | 可能原因 | 跳到哪 |
| --- | --- | --- |
| `tools/list` 返回 0 个 | URL 路径错（带了 `/psw` 前缀） | URL 必须是 `/api/v1/context/mcp`（不带 `/psw`） |
| `tools/list` 返回 0 个但服务器在跑 | 客户端 URL 指向错误主机 | §3.1 重新核对 `PSW_MCP_URL` |
| `Invalid or inactive apiKey` | `PSW_API_KEY` 与 `PSW_ADMIN_API_KEY` 不一致 | §3.1 决策点 `PSW_API_KEY` 行 |
| `401 Unauthorized` (SB) | `SILVERBULLET_PASSWORD` 不一致 | 服务端 env 配置校对（运维侧） |
| `SILVERBULLET ping failed` | `SILVERBULLET_URL` 用了容器服务名 | 改用外部可达 URL（如 `https://sb.example.com`） |
| `PSW_ADMIN_API_KEY environment variable is required` | 本地 `.env` 缺失/弱值 | §2.1 重新生成并填入 |
| `python3` 报 `command not found` | 未装 Python 或 PATH 不对 | ENVIRONMENT.md 升级到 3.10+ |
| `Connection refused` | 远程服务器不可达 | §1 检查 docker compose；或切到 §2 本地部署 |
| `Address already in use`（§2.2 uvicorn） | 8000 端口被占 | `lsof -i :8000` 找进程 kill |
| 改 `psw.env` 后没生效 | SDK 缓存旧值 | 重启 opencode 或重新触发 PSW 模式 |
| 改 `psw-main/.env` 后没生效 | stdio server 启动时一次性加载 | `pkill -f mcp_stdio_server` 让 opencode 自动重启 |
| 改 `server-config/.env` 后没生效 | 容器启动时一次性加载 | `docker compose restart <service>` |
| "psw模式"无触发 | skill 没装 | §3.3 重跑 `install_skills.sh` |
| `uvicorn` 启动后立即退出 | `psw-main/.env` 缺 `PSW_ADMIN_API_KEY` | §2.1 重新填 |
| stdio spawn 后立刻退出 | `PSW_ADMIN_API_KEY` 弱值 | §2.1 用 `openssl rand -hex 32` 重新生成 |

### 4.3 env 一致性专题（跨方案踩坑重灾区）

> **核心规则**：跨机器/跨 env 文件的同一逻辑字段必须保持一致。
>
> **关键不变量**：`PSW_API_KEY`（客户端 psw.env） == `PSW_ADMIN_API_KEY`（服务端 env）

| 跨哪两端                                                  | 字段                                                                  | 一致性来源                                                       |
| --------------------------------------------------------- | --------------------------------------------------------------------- | ---------------------------------------------------------------- |
| 服务端 `.env.full/lite` → admin 后台 → 客户端 `psw.env` | `PSW_ADMIN_API_KEY` → 新用户 apiKey → `PSW_API_KEY`                  | 服务端首启生成 → 运维在 admin 后台分配新用户 → 客户端填入           |
| 本机 `psw-main/.env` → admin 后台 → 客户端 `psw.env` | `PSW_ADMIN_API_KEY` → 新用户 apiKey → `PSW_API_KEY`                  | 本机启动时生成 → admin 后台分配新用户 → 客户端填入                  |
| 服务端 `.env.sb-only` → 本机 `psw-main/.env` | `SILVERBULLET_PASSWORD` | 运维生成 → 告诉本机开发者                                          |

### 4.4 改了 env 怎么办

| env 文件                                       | 改完后是否要重启                                                                 |
| ---------------------------------------------- | -------------------------------------------------------------------------------- |
| `server-config/.env`                           | 是 → `docker compose restart <service>`                                          |
| `psw-main/.env`                                | 是 → 杀掉 stdio 进程（`pkill -f mcp_stdio_server`，opencode 重启自动）或 kill uvicorn |
| `~/.config/opencode/mcp/psw/psw.env`           | **否** → 下次工具调用时 SDK 自动重读                                              |
| `opencode.jsonc`                               | **是** → 必须重启 opencode                                                        |

### 4.5 三种 PSW 接入方式对照

| 维度              | 远程 HTTP（方案 1.x / 方案 2.2） | 本地 stdio（方案 2.1）     | 本地 HTTP（方案 2.2） |
| ----------------- | --------------------------------- | --------------------------- | --------------------- |
| PSW 服务位置      | 服务器（方案 1）/ 本机（方案 2.2） | 本机 stdio 进程            | 本机 uvicorn           |
| opencode 工具前缀 | `psw_*`                           | `psw-local_*`               | `psw_*`               |
| Token 传递        | 自动 `apiKey` Header              | 显式 `arguments.api_key`    | 自动 `apiKey` Header  |
| 启动速度          | 依赖网络                          | < 0.5s（无网络栈）          | < 1s                  |
| 进程管理          | 服务器常驻（方案 1）/ 本机起 uvicorn（方案 2.2） | opencode 启停时跟着启停 | 手动起 uvicorn         |
| 适合              | 团队共享 / 跨网络                 | 个人开发 / 出差离线         | 改源码调试             |

### 4.6 双开并存（远程 + 本地同时启用）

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
      "enabled": true
    }
  }
}
```

工具名前缀区分：
- `psw_*`（远程，方案 1.x）
- `psw-local_*`（本地 stdio，方案 2.1）

**使用建议**：
- ✅ **优先用远程** — 多端共享、断点续传、统一鉴权治理
- 🔧 **本地作为 fallback** — 远程不可达时降级
- ⚠️ **不要混用**：同一会话不要既 `psw_md_query` 又 `psw-local_md_query`，两边 SB 状态独立

---

## 附录 A. env 字段速查（所有方案通用）

> **本附录只是字段含义对照表，不重复模板中的注释**。所有字段详细说明都在模板文件里。
>
> **核心架构**：`客户端 env（psw.env）` ↔ `MCP` ↔ `服务端 env（.env.*）`，两类 env **完全不重叠**。

### A.1 三种 env 文件的角色

| env 文件                                          | 谁读它                  | 在哪台机器  | 何时加载                         | 适用              |
| ------------------------------------------------- | ----------------------- | ----------- | -------------------------------- | ----------------- |
| `server-config/.env.full` / `.env.lite`           | **docker compose**      | 服务器      | `docker compose up` 时一次性     | §1 服务器部署      |
| `server-config/.env.sb-only`                      | **docker compose**      | 服务器      | `docker compose up` 时一次性     | §1 SB 单独        |
| `psw-main/.env`                                   | **本地 PSW 进程**        | 本机        | 进程启动时一次性                  | §2 本机部署        |
| `~/.config/opencode/mcp/psw/psw.env`              | **opencode MCP SDK / Agent** | 本机        | 每次工具调用前读取，变更无需重启 | §3 客户端接入（**所有方案统一**） |

### A.2 字段职责对比

> 📌 **核心规则**：服务端 env **不含** `PSW_API_KEY`；客户端 env **不含** `PSW_ADMIN_API_KEY` / `SILVERBULLET_PASSWORD` / `REDIS_*` 等服务端字段。

| 字段                        | 出现在哪                              | 由谁配         | 谁读它                                  |
| --------------------------- | ------------------------------------- | -------------- | --------------------------------------- |
| `PSW_ADMIN_API_KEY`         | 服务端 env（`server-config/.env*` + `psw-main/.env`） | 部署方 / 本地   | PSW 服务端（apiKey 校验）                  |
| `PSW_API_KEY`               | 仅客户端 `psw.env`                    | 客户端          | opencode SDK 注入 header / arguments     |
| `PSW_MCP_URL`               | 仅客户端 `psw.env` + `opencode.jsonc` 的 `url` | 客户端          | opencode 找 PSW 端点                       |
| `PSW_REST_URL`              | 仅客户端 `psw.env`                    | 客户端          | SDK 调 health                             |
| `SILVERBULLET_URL`          | 服务端 env                            | 部署方 / 本地   | PSW 连 SB（用容器服务名或外部 URL）         |
| `SILVERBULLET_PASSWORD`     | 服务端 env                            | 部署方 / 本地   | PSW 连 SB 鉴权                            |
| `REDIS_URL` / `REDIS_PASSWORD` | 服务端 env                            | 部署方 / 本地   | PSW 缓存层                                |
| `LLM_*`                     | 服务端 env                            | 部署方 / 本地   | MCP 工具的语义改写/抽取                    |

### A.3 镜像构建

```bash
# build context 必须是 psw-main/
cd psw-main/
docker build -t harbor.nnkcy.com/library/psw:latest -f ../server-config/Dockerfile .
docker push harbor.nnkcy.com/library/psw:latest
```

> 详细 Dockerfile 内容请读 `server-config/Dockerfile`。

---

## 附录 B. 详细参考链接

### 设计 / 接口文档
- [PSW 设计文档](./PSW_DESIGN.md) — 架构 / 存储 / API / 安全 / 部署 / 测试
- [MCP 接口文档](./MCP_API_DOCS.md) — 工具 schema + 调用示例

### 服务端 env 模板（详细字段见模板文件注释）
- `server-config/.env.full.example` — §1 方案 1.1 服务器·完整版
- `server-config/.env.lite.example` — §1 方案 1.2 服务器·轻量版
- `server-config/.env.sb-only.example` — §1 方案 1.3 服务器·SB 单独
- `psw-main/.env.example` — §2 本机部署模板
- `server-config/Dockerfile` — 镜像构建

### 客户端 env 模板
- `psw-main/.env.client.example` — §3 客户端 psw.env 模板（**所有方案统一**）

### opencode skill 配置
- `skills-config/psw-mcp-coding-guidelines.md` — 编排规范（A/B/C + 强约束段）
- `skills-config/psw-mcp-remote-setup.md` — 远程模式本地化
- `skills-config/psw-mcp-local-setup.md` — 本地模式本地化

### 全局 skill 源（§3.3 安装后位置）
- `~/.config/opencode/skills/psw-mcp/SKILL.md` — 总入口
- `~/.config/opencode/skills/psw-mcp/remote/SKILL.md` — 远程模式
- `~/.config/opencode/skills/psw-mcp/local/SKILL.md` — 本地模式

---

## 附录 C. LLM 配置快速指南

> **LLM 在 PSW 中的作用**：MCP 工具的语义改写/抽取——`md_upsert` 的 LLM 整理 markdown + `md_query` 的 LLM 降级匹配。
> **不配 LLM 会怎样**：MCP 工具仍可正常使用，但 md_upsert 跳过 LLM 整理（用原始 content），md_query 匹配降级为纯算法。
> **所以 LLM 是"推荐配置"而非"必填"**——但配了效果显著更好。

### C.1 PSW 支持的 3 种 LLM Provider

通过 LangChain 抽象层（`psw-main/src/psw/mcp/llm_controller.py`）支持：

| `LLM_PROVIDER` | 说明 | `LLM_BASE_URL` | LangChain 类 |
|---|---|---|---|
| `anthropic` | Claude 系列 | 可选（有默认） | `ChatAnthropic` |
| `openai` | GPT 系列 | 可选（有默认） | `ChatOpenAI` |
| `openai-compatible` | 任何兼容 OpenAI 协议的端点 | **必填** | `ChatOpenAI`（自定义 base_url） |

> `openai-compatible` 兼容：vLLM / Ollama / OneAPI / DeepSeek / 智谱 GLM / 通义千问 / Kimi 等所有 OpenAI 协议端点。

### C.2 推荐选项（按成本/易获取性排序）

#### 选项 A：本地 Ollama（免费 / 离线）

> **适合**：不想花钱、不介意本地跑模型、需要离线使用。

```env
LLM_PROVIDER=openai-compatible
LLM_BASE_URL=http://localhost:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=llama3
```

**获取方式**：
1. 安装 Ollama：https://ollama.ai/（`curl -fsSL https://ollama.ai/install.sh | sh`）
2. 拉模型：`ollama pull llama3`（约 4GB）
3. 验证：`curl http://localhost:11434/v1/models`

#### 选项 B：国内 LLM API（低成本 / 免联网到墙外）

> **适合**：国内网络环境、想要好的中文理解能力。

以**智谱 GLM** 为例：

```env
LLM_PROVIDER=openai-compatible
LLM_BASE_URL=https://open.bigmodel.cn/api/paas/v4
LLM_API_KEY=your-zhipu-api-key
LLM_MODEL=glm-4-flash
```

**获取方式**：
1. 注册：https://open.bigmodel.cn/
2. 创建 API Key（控制台 → API Keys）
3. `glm-4-flash` 是免费模型（有速率限制），`glm-4` 是付费模型

**其他国内选项**：

| 平台 | `LLM_BASE_URL` | `LLM_MODEL` 推荐 | 注册地址 |
|---|---|---|---|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` | https://platform.deepseek.com/ |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-turbo` | https://dashscope.console.aliyun.com/ |
| Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` | https://platform.moonshot.cn/ |

#### 选项 C：OpenAI GPT（高质量 / 需翻墙）

> **适合**：追求最佳效果、有 OpenAI 账号。

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o
LLM_API_KEY=sk-your-openai-key
# LLM_BASE_URL=（留空，使用 OpenAI 默认）
```

**获取方式**：
1. 注册：https://platform.openai.com/
2. 创建 API Key（API Keys → Create new secret key）
3. 充值（按 token 计费，gpt-4o 约 $5/1M input tokens）

#### 选项 D：Anthropic Claude（高质量 / 需翻墙）

```env
LLM_PROVIDER=anthropic
LLM_MODEL=claude-sonnet-4-20250514
LLM_API_KEY=sk-ant-your-anthropic-key
# LLM_BASE_URL=（留空，使用 Anthropic 默认）
```

**获取方式**：
1. 注册：https://console.anthropic.com/
2. 创建 API Key（Settings → API Keys）
3. 充值（按 token 计费）

### C.3 配置字段完整对照

| 字段 | 必填 | 默认 | 说明 |
|---|---|---|---|
| `LLM_PROVIDER` | ✅ | `anthropic` | `anthropic` / `openai` / `openai-compatible` |
| `LLM_MODEL` | ✅ | — | 模型名（各平台不同） |
| `LLM_API_KEY` | ✅ | — | API 密钥 |
| `LLM_BASE_URL` | openai-compatible 必填 | — | 端点 URL |
| `LLM_MAX_TOKENS` | ❌ | `4000` | 最大输出 tokens |
| `LLM_TEMPERATURE` | ❌ | `0.7` | 温度 |
| `LLM_TIMEOUT_SECONDS` | ❌ | `120` | 调用超时（秒） |

### C.4 配置位置

| 部署方案 | LLM 配置写在哪里 |
|---|---|
| §1.2 / §1.3 服务器部署 | `server-config/.env`（与 PSW_ADMIN_API_KEY 同文件） |
| §2.1 / §2.2 本地部署 | `psw-main/.env` |

> ⚠️ LLM 配置是**服务端配置**（PSW 进程调用 LLM），不是客户端配置（不写 `psw.env`）。

### C.5 验证 LLM 连通性

**方式 1：通过管理后台**（服务器/本地 HTTP 部署）

```
http://<PSW_HOST>:8000/ → LLM 管理 → 连通性测试
```

**方式 2：通过 REST API**

```bash
curl -X POST "http://<PSW_HOST>:8000/api/v1/admin/llm/test" \
  -H "apiKey: <PSW_ADMIN_API_KEY>"
```

**期望**：返回 `{"status": "ok", "model": "...", "response_time_ms": ...}`。

**方式 3：不配 LLM 也能验证 MCP 工具**

```bash
# md_query 不依赖 LLM（纯算法匹配也能返回结果）
curl -X POST "http://<PSW_HOST>:8000/api/v1/context/mcp" \
  -H "apiKey: <PSW_API_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"md_query","arguments":{"path":"psw/notes/api-reference"}}}'
```

> 如果 LLM 未配置，`md_query` 的多候选场景走纯算法匹配（Jaccard + Levenshtein），`md_upsert` 跳过 LLM 整理直接用原始 content。功能不受阻，仅质量降级。

---

> 📌 **本文档版本**：`v5.0.0`（重构：3 种方案 × 5 种指引）
> **最后更新**：2026-06-24
> **反馈**：发现错误或缺失请直接修改本文档或对应专项文档。