# PSW 安装、配置与 opencode 接入使用手册

> **本文档定位**：完整的"从零到用起来"流程指南，覆盖 5 种部署 + 接入方案。
>
> **5 种方案一句话总结**：
> 1. **方案 1**：服务器部署 **PSW + Silverbullet + Redis** 完整版（高 QPS / 分布式）
> 2. **方案 2**：服务器部署 **PSW + Silverbullet** 轻量版（个人/小团队）
> 3. **方案 3**：本地直接使用 + 服务器部署 Silverbullet（**opencode stdio 接入**）
> 4. **方案 4**：本地源码运行 + 服务器部署 Silverbullet（**opencode 远程 HTTP 接入**）
> 5. **方案 5**：**运维已部署好**，客户端只需配置 opencode skill + 远程 HTTP（**零服务器操作**）
>
> **如果只看一段**：第 0 章决策树选方案 → 按方案编号跳到对应章节。

---

## ⚡ 5 分钟极简版（只跑通，不深究）

> 想跑起来再说？**只读这一段**，遇到问题再回头看正文章节。

**先选方案**（看第 0 章决策树）：

| 方案 | 你想干嘛 | 一句话命令 | **最后必做** |
| --- | --- | --- | --- |
| **1** 完整版 | 服务器全栈，团队共享 | `cd server-config && cp .env.full.example .env && vim .env && docker compose -f docker-compose.full.yml up -d` | `bash skills-config/install_skills.sh` |
| **2** 轻量版 | 服务器全栈，个人/小团队 | `cd server-config && cp .env.lite.example .env && vim .env && docker compose -f docker-compose.lite.yml up -d` | `bash skills-config/install_skills.sh` |
| **3** 简单版 | 服务器只跑 SB，PSW 走本地 stdio | 服务器：`docker compose -f docker-compose.sb-only.yml up -d`<br>本地：`cd psw-main && uv sync && cp .env.example .env && vim .env` | `bash skills-config/install_skills.sh` |
| **4** 研发版 | 服务器只跑 SB，本地起 PSW 改源码 | 服务器：同方案 3<br>本地：`uvicorn psw.main:app --app-dir src` | `bash skills-config/install_skills.sh` |
| **5** 客户端版 | 运维已部署，**只配客户端** | **无需服务器操作**；本地：编辑 `opencode.jsonc` + 写 `psw.env` → 重启 opencode | `bash skills-config/install_skills.sh`（详见 [§0.6](#06-安装-opencode-skill所有方案必做)） |

> ⚠️ **5 个方案都需要安装 skill**：不装 skill，"psw模式"关键词不会触发任何行为。详见 [§0.6](#06-安装-opencode-skill所有方案必做)。

**怎么确认装好了？**（任一路径都看这 3 个）
1. ✅ `tools/list` 返回 4 个工具（`login` / `md_query` / `md_upsert` / `md_delete`）
2. ✅ `login` 返回 JWT token
3. ✅ 调 `md_query` 任意 path 返回 MD 内容

详细分章节、故障排查、模式选择 → 继续往下读。

---

## 目录

- [0. 模式选择决策树](#0-模式选择决策树)
- [0.5. env 文件速查（所有方案通用）](#05-env-文件速查所有方案通用)
- [0.6. 安装 opencode skill（所有方案必做）](#06-安装-opencode-skill所有方案必做)
- [1. 方案 1：服务器部署 PSW + Silverbullet + Redis 完整版](#1-方案-1服务器部署-psw--silverbullet--redis-完整版)
- [2. 方案 2：服务器部署 PSW + Silverbullet 轻量版](#2-方案-2服务器部署-psw--silverbullet-轻量版)
- [3. 方案 3：本地直接使用 + 服务器 SB（stdio 接入）](#3-方案-3本地直接使用--服务器-sbstdio-接入)
- [4. 方案 4：本地源码运行 + 服务器 SB（HTTP 接入）](#4-方案-4本地源码运行--服务器-sbhttp-接入)
- [5. 方案 5：运维已部署，客户端零服务器操作（仅配 skill）](#5-方案-5运维已部署客户端零服务器操作仅配-skill)
- [6. 本地 Python 环境检查（方案 3/4 通用）](#6-本地-python-环境检查方案-34-通用)
- [7. PSW 模式使用流程](#7-psw-模式使用流程)
- [8. 故障排查索引](#8-故障排查索引)
- [9. 详细参考链接](#9-详细参考链接)

---

## 0. 模式选择决策树

**问题 1：你想把 PSW 服务跑在哪里？**

```
├── A. 服务器（运维统一部署、团队共享、跨网络访问）
│   ├── Q1.1 PSW 服务**已经由运维部署好了**吗？
│   │   ├── 是（运维已部署，你只需要接入）     → 方案 5（**零服务器操作**）
│   │   └── 否（需要你/运维自己部署）
│   │       ├── Q1.1.1 需要 Redis 分布式缓存吗？
│   │       │   ├── 是（高 QPS / 分布式 / 想要完整生产级）   → 方案 1
│   │       │   └── 否（个人/小团队 / 不想多配一个组件）     → 方案 2
│   │
│   └── → 服务器端配置（方案 1/2）：
│       ├── 详见 §1 / §2
│       ├── docker 配置文件在 server-config/ 目录
│       └── opencode 客户端统一用"远程 HTTP"模式
│
└── B. 本地（个人开发 / 出差离线 / 改源码调试）
    ├── Q1.1 PSW 用什么方式接入 opencode？
    │   ├── 本地 stdio 进程（零 HTTP、零端口、启动快）     → 方案 3
    │   └── 本地 HTTP 服务（走 uvicorn，能改源码调试）     → 方案 4
    │
    └── → 服务器只跑 Silverbullet，配置共享：
        ├── 详见 §3 / §4
        ├── docker 配置文件：server-config/docker-compose.sb-only.yml
        └── 本地 Python 环境检查：§6
```

**问题 2：方案选定后，对应的 docker / opencode 配置在哪里？**

| 方案 | 服务器配置文件 | **需配置的 env 文件** | opencode 客户端模式 | 本章 |
| --- | --- | --- | --- | --- |
| 1 | `server-config/docker-compose.full.yml` + `.env.full.example` | `server-config/.env` + `~/.config/opencode/mcp/psw/psw.env` | 远程 HTTP（无需本地 py 环境） | §1 |
| 2 | `server-config/docker-compose.lite.yml` + `.env.lite.example` | `server-config/.env` + `~/.config/opencode/mcp/psw/psw.env` | 远程 HTTP（无需本地 py 环境） | §2 |
| 3 | `server-config/docker-compose.sb-only.yml` + `.env.sb-only.example` | `server-config/.env.sb-only` + **`psw-main/.env`** | **本地 stdio** | §3 |
| 4 | `server-config/docker-compose.sb-only.yml` + `.env.sb-only.example` | `server-config/.env.sb-only` + **`psw-main/.env`** + `~/.config/opencode/mcp/psw/psw.env` | **远程 HTTP**（请求本地 PSW） | §4 |
| 5 | **不需要**（运维已部署） | `~/.config/opencode/mcp/psw/psw.env` | **远程 HTTP**（无需本地 py 环境） | §5 |

> 📌 **env 配置速记**：
> - **方案 1/2**(远程 HTTP):**2 个 env** = 服务器 `server-config/.env` + 客户端 `psw.env`
> - **方案 3**(本地 stdio):**2 个 env** = 服务器 `server-config/.env.sb-only` + 本地 `psw-main/.env`(**不**用 `psw.env`)
> - **方案 4**(本地 HTTP):**3 个 env** = 服务器 `server-config/.env.sb-only` + 本地 `psw-main/.env` + 客户端 `psw.env`
> - **方案 5**(纯客户端):**1 个 env** = 客户端 `psw.env`
>
> 详细字段说明见各方案章节。

**双开并存**（方案 1/2/5 远程 + 方案 3 本地同时启用）也支持，详见 §7.4。

---

## 0.5. env 文件速查（所有方案通用）

> **本节是给"急着配 env 的人"准备的速查表**。每个方案章节都有详细步骤,本节只列**位置 + 必填字段**。

### 0.5.1 三种 env 文件的角色

| env 文件 | 谁读它 | 在哪台机器 | 何时加载 | 适用方案 |
| --- | --- | --- | --- | --- |
| `server-config/.env` (或 `.env.full` / `.env.lite` / `.env.sb-only`) | **docker compose** 启动 PSW/SB/Redis 容器 | **服务器** | `docker compose up` 时一次性加载 | 1 / 2 / 3 / 4 |
| `psw-main/.env` | **本地 PSW 进程**(stdio server 或 uvicorn) | **本机** | 进程启动时一次性加载(pydantic-settings) | 3 / 4 |
| `~/.config/opencode/mcp/psw/psw.env` | **opencode MCP SDK** 给 PSW HTTP 调用注入 Header | **本机** | 每次工具调用前读取,变更**无需重启 opencode** | 1 / 2 / 4 / 5 |

### 0.5.2 字段职责对比(易混淆项)

| 字段名 | 出现在哪 | 由谁配 | 谁读它 |
| --- | --- | --- | --- |
| `SECRET_KEY` | `server-config/.env*` + `psw-main/.env` | 部署方 / 本地开发者 | PSW 服务端(JWT 签名/校验) |
| `ADMIN_ACCOUNT` | `server-config/.env*` + `psw-main/.env` + `psw.env` | 部署方 / 客户端 | 服务端建账号 / 客户端登录 |
| `ADMIN_PASSWORD` | `server-config/.env*` + `psw-main/.env` + `psw.env` | 部署方 / 客户端 | 服务端校验 / 客户端登录 |
| `SILVERBULLET_URL` | `server-config/.env*` + `psw-main/.env` + `psw.env` | 部署方 / 客户端 | PSW 连 SB / agent 客户端 |
| `SILVERBULLET_PASSWORD` | `server-config/.env*` + `psw-main/.env` | 部署方 / 客户端 | PSW 连 SB 鉴权 |
| `SILVERBULLET_EXTERNAL_URL` | `psw.env` + `psw-main/.env` | 部署方 / 客户端 | 客户端访问 SB |
| `REDIS_URL` | `server-config/.env.full` + `psw-main/.env` | 部署方 / 客户端 | PSW 缓存层 |
| `REDIS_PASSWORD` | `server-config/.env.full` | 部署方 | Redis 鉴权 |
| `PSW_MCP_URL` | `psw.env` + `opencode.jsonc` 的 `url` 字段 | 客户端 | opencode 找到 PSW 端点 |
| `PSW_REST_URL` | `psw.env` | 客户端 | SDK 调 login/health |
| `LLM_*` | `server-config/.env*` + `psw-main/.env` | 部署方 / 客户端 | MCP 工具的语义改写/抽取 |

### 0.5.3 env 一致性约束(踩坑重灾区)

| 方案 | 必须保持一致的字段 | 一致性来源 |
| --- | --- | --- |
| 1 | `ADMIN_PASSWORD` 在 `server-config/.env.full` 和 `psw.env` 一致 | 运维生成密码 → 复制给客户端 |
| 2 | 同方案 1 | 同上 |
| 3 | `SILVERBULLET_PASSWORD` 在 `server-config/.env.sb-only` 和 `psw-main/.env` 一致 | 运维生成 → 告诉本地开发者 |
| 4 | (a) `SILVERBULLET_PASSWORD` 在 `server-config/.env.sb-only` 和 `psw-main/.env` 一致; (b) `ADMIN_PASSWORD` 在 `psw-main/.env` 和 `psw.env` 一致 | (a) 运维→本地; (b) 本地两处都自己填 |
| 5 | 全部由运维提供,直接复制 `psw.env` 即可 | 运维生成 → 私发给客户端 |

### 0.5.4 改了 env 怎么办

| env 文件 | 改完后是否要重启 |
| --- | --- |
| `server-config/.env` | 是 → `docker compose restart <service>` |
| `psw-main/.env` | 是 → 杀掉 stdio 进程(opencode 重启自动)或 `kill <uvicorn PID>` |
| `psw.env` | **否** → 下次工具调用时 SDK 自动重读 |
| `opencode.jsonc` | **是** → 必须重启 opencode |

---

## 0.6. 安装 opencode skill（所有方案必做）

> ⚠️ **本节是所有 5 个方案的共同最后一步**：完成 §1-§5 任一方案的基础配置后，**必须**执行本节安装 skill。
> **不装 skill 的后果**：在 opencode 对话框输入"psw模式"无法触发任何行为——opencode 根本不知道这个关键词。
> **装了 skill 的效果**：opencode 识别关键词 → 进入 PSW 编排模式 → 整个会话按 A/B/C 三类流程强制执行（详见 §7.3）。

### 0.6.1 为什么需要 skill？

| 没有 skill | 有 skill |
| --- | --- |
| opencode 不认识"psw模式"关键词 | 关键词触发后会话自动进入 PSW 编排模式 |
| Agent 不知道要在改代码前 `md_query` | A 类触发：修改前自动查询相关 md |
| Agent 不知道任务结束要 `md_upsert` | B 类触发：任务结束前自动写入 model-desc |
| 4 个 MCP 工具虽然能调，但缺编排纪律 | C 类触发：仅用户明确指示才删除 |

### 0.6.2 skill 目录结构

3 个 skill 文件（已在仓库 `skills-config/` 下提供）需要复制到 opencode 的全局 skill 目录：

```
~/.config/opencode/skills/psw-mcp/         ← opencode 全局 skill 目录
├── SKILL.md                                ← 来源：skills-config/psw-mcp-coding-guidelines.md
├── remote/                                    （根 skill：触发关键词 + A/B/C 编排规范）
│   └── SKILL.md                            ← 来源：skills-config/psw-mcp-remote-setup.md
└── local/                                     （远程 HTTP 模式配置指南）
    └── SKILL.md                            ← 来源：skills-config/psw-mcp-local-setup.md
                                                 （本地 stdio 模式配置指南）
```

> **文件名必须是 `SKILL.md`**（大写）：opencode 只识别这个文件名作为 skill 入口。源文件名不同，复制时重命名。

### 0.6.3 安装方式 A：一键脚本（推荐，需克隆仓库）

适用于**任何已克隆 PSW 仓库**的场景（方案 1/2/3/4 部署者 + 方案 5 客户端开发者）：

```bash
# 在 PSW 仓库根目录执行
bash skills-config/install_skills.sh
```

脚本会自动：
1. 创建 `~/.config/opencode/skills/psw-mcp/{remote,local}/` 目录
2. 把 3 个 `.md` 文件按上表重命名复制
3. 校验 frontmatter（确保 opencode 能识别）
4. 输出验证结果

**预期输出**：
```
✅ 3 个 skill 文件已安装：
   ~/.config/opencode/skills/psw-mcp/SKILL.md
   ~/.config/opencode/skills/psw-mcp/remote/SKILL.md
   ~/.config/opencode/skills/psw-mcp/local/SKILL.md
```

### 0.6.4 安装方式 B：手动复制（方案 5 无仓库时用）

适用于**未克隆 PSW 仓库**的纯客户端用户（方案 5）：

```bash
# 1. 创建目录
mkdir -p ~/.config/opencode/skills/psw-mcp/remote
mkdir -p ~/.config/opencode/skills/psw-mcp/local

# 2. 从任何有 PSW 仓库的机器拷贝 3 个文件（或让运维发给你），重命名为 SKILL.md：
#    源文件                                      → 目标文件名
#    psw-mcp-coding-guidelines.md               → ~/.config/opencode/skills/psw-mcp/SKILL.md
#    psw-mcp-remote-setup.md                    → ~/.config/opencode/skills/psw-mcp/remote/SKILL.md
#    psw-mcp-local-setup.md                     → ~/.config/opencode/skills/psw-mcp/local/SKILL.md

# 例：从内网 git 拉取后复制
git clone <PSW_REPO_URL> /tmp/psw && \
  cp /tmp/psw/skills-config/psw-mcp-coding-guidelines.md ~/.config/opencode/skills/psw-mcp/SKILL.md && \
  cp /tmp/psw/skills-config/psw-mcp-remote-setup.md      ~/.config/opencode/skills/psw-mcp/remote/SKILL.md && \
  cp /tmp/psw/skills-config/psw-mcp-local-setup.md       ~/.config/opencode/skills/psw-mcp/local/SKILL.md && \
  rm -rf /tmp/psw
```

### 0.6.5 验证 skill 安装成功

```bash
# 1. 确认 3 个文件都存在且开头是 frontmatter（---）
for f in ~/.config/opencode/skills/psw-mcp/SKILL.md \
         ~/.config/opencode/skills/psw-mcp/remote/SKILL.md \
         ~/.config/opencode/skills/psw-mcp/local/SKILL.md; do
    if [ -f "$f" ] && head -1 "$f" | grep -q "^---$"; then
        echo "✅ $f"
    else
        echo "❌ $f （缺失或格式错）"
    fi
done

# 2. 重启 opencode（让 skill 被加载）

# 3. 在对话框输入 "psw模式" → 应看到 Agent 进入 PSW 编排模式
#    （会自动执行 §7.2 的 4 步 BLOCKING 前置验证）
```

### 0.6.6 卸载 skill

```bash
rm -rf ~/.config/opencode/skills/psw-mcp
# 重启 opencode 后 "psw模式" 关键词失效
```

### 0.6.7 skill 与方案的关系

| 方案 | 需要的 skill | 原因 |
| --- | --- | --- |
| 1 / 2 / 5 | `SKILL.md` + `remote/SKILL.md` | 远程 HTTP 模式 → 加载 `remote/` 子 skill |
| 3 | `SKILL.md` + `local/SKILL.md` | 本地 stdio 模式 → 加载 `local/` 子 skill |
| 4 | `SKILL.md` + `remote/SKILL.md` | 本地 HTTP 模式 → 按远程 HTTP 协议处理 |
| **全部** | **3 个都装**（推荐） | opencode 会按当前 mcp 配置自动选择对应子 skill |

> **建议**：无论用哪个方案，**3 个文件全部安装**。opencode 按实际 mcp 配置（`type: remote` 还是 `local`）自动加载对应子 skill，多装不影响行为。

---

## 1. 方案 1：服务器部署 PSW + Silverbullet + Redis 完整版

> **适用**：高 QPS / 分布式 / 完整生产环境
> **服务器配置**：[`./server-config/README.full.md`](./server-config/README.full.md)
> **docker 文件**：`server-config/docker-compose.full.yml` + `server-config/.env.full.example`
> **opencode 模式**：远程 HTTP（无需本地 Python 环境）

### 1.1 一句话部署流程

```bash
# 1. 服务器端
cd server-config/
cp .env.full.example .env
vim .env  # 填 SECRET_KEY / ADMIN_PASSWORD / SILVERBULLET_PASSWORD / REDIS_PASSWORD

# 2. 启动
docker compose -f docker-compose.full.yml up -d

# 3. 验证
curl http://<PSW_HOST>:8000/health
```

### 1.2 镜像构建与推送（开发机 / CI）

```bash
# 4. 在开发机或 CI 上构建 PSW 镜像
cd psw-main/
docker build \
  -t harbor.nnkcy.com/library/psw:latest \
  -f ../server-config/Dockerfile .

docker push harbor.nnkcy.com/library/psw:latest

# 5. 服务器上拉取
docker pull harbor.nnkcy.com/library/psw:latest
docker pull zefhemel/silverbullet:latest
docker pull redis:7-alpine
```

### 1.3 opencode 客户端配置（远程 HTTP）

> ⚠️ **必读：方案 1 需要配置 2 个 env 文件**：
> 1. **服务器侧**：`server-config/.env`（已由 §1.1-1.2 部署时填好，**本机无需操作**）
> 2. **客户端侧**：`~/.config/opencode/mcp/psw/psw.env`（**本节填写**，含 PSW_MCP_URL + **设置 PSW 账号+密码**）
>
> 这两个 env **完全独立**，分属不同机器（服务器 vs 你的电脑），但里面的 `ADMIN_PASSWORD` **必须保持一致**。

#### 1.3.1 编辑 `~/.config/opencode/opencode.jsonc`

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://<PSW_HOST>:8000/api/v1/context/mcp",
      "enabled": true,
      "oauth": false
    }
  }
}
```

#### 1.3.2 准备凭据目录 + 写 `psw.env`

```bash
mkdir -p ~/.config/opencode/mcp/psw/
chmod 700 ~/.config/opencode/mcp/psw/

# 写 ~/.config/opencode/mcp/psw/psw.env
cat > ~/.config/opencode/mcp/psw/psw.env <<'EOF'
ADMIN_ACCOUNT=admin
ADMIN_PASSWORD=<与服务器 .env 中一致>

PSW_MCP_URL=http://<PSW_HOST>:8000/api/v1/context/mcp
PSW_REST_URL=http://<PSW_HOST>:8000/api/v1
SILVERBULLET_URL=http://<PSW_HOST>:3000
SILVERBULLET_EXTERNAL_URL=http://<PSW_HOST>:3000
SILVERBULLET_DEFAULT_PATH=psw/notes
EOF
chmod 600 ~/.config/opencode/mcp/psw/psw.env
```

#### 1.3.3 `psw.env` 字段说明（必填项）

> 📌 **填写 SILVERBULLET 的地址、账号、密码**（对应表中的 `SILVERBULLET_URL` / `SILVERBULLET_EXTERNAL_URL` / `SILVERBULLET_DEFAULT_PATH`）。

| 字段 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- |
| `ADMIN_ACCOUNT` | ✅ | `admin` | 与服务器 `server-config/.env` 中 `ADMIN_ACCOUNT` 一致 |
| `ADMIN_PASSWORD` | ✅ | `<强随机>` | **必须**与服务器 `server-config/.env` 中 `ADMIN_PASSWORD` 完全一致 |
| `PSW_MCP_URL` | ✅ | `http://<PSW_HOST>:8000/api/v1/context/mcp` | 与 `opencode.jsonc` 的 `url` 字段一致 |
| `PSW_REST_URL` | ✅ | `http://<PSW_HOST>:8000/api/v1` | 登录/健康检查等 REST 接口基址 |
| `SILVERBULLET_URL` | ✅ | `http://<PSW_HOST>:3000` | SB 容器内网地址（仅 PSW 内部使用） |
| `SILVERBULLET_EXTERNAL_URL` | ✅ | `http://<PSW_HOST>:3000` | SB 外部访问地址（agent 客户端用） |
| `SILVERBULLET_DEFAULT_PATH` | ⭕ | `psw/notes` | SB 默认文档路径（不填则用 `psw/notes`） |

> ⚠️ **常见错误**：`ADMIN_PASSWORD` 和服务器 `.env` 不一致 → 登录 401。
> **必填字段任何一个空值都触发** §7.2 BLOCKING Step 2 失败。

> 📌 **Token 生成机制**：第一次触发 PSW 模式 → §7 BLOCKING Step 3 自动调 `login()` → JWT 写入 `~/.config/opencode/mcp/psw/psw-cache.json`。后续 `psw_*` 工具自动从 cache 注入 `Authorization: Bearer`。
> Token 过期（24h）→ SDK 自动重调 `login()` 刷新，全程无感。
> 强制重置：删 `psw-cache.json` 后重新触发。

### 1.4 验证

```bash
# 1. 重启 opencode
# 2. 在对话框输入"psw模式"或"启用psw"触发
# 3. 验证 4 步 BLOCKING：
#    - Step 1: curl POST PSW_MCP_URL 返回 4 个 tools
#    - Step 2: psw.env 凭据已填
#    - Step 3: psw_login 返回 JWT，写入 psw-cache.json
#    - Step 4: tools/list 看到 4 个工具
# 4. 调 psw_md_query 任意 path → 返回 MD
```

### 1.5 安装 opencode skill（必做）

> 完成上面 §1.1-§1.4 后，**必须**执行此步骤，否则"psw模式"关键词无法触发。

详见 [§0.6 安装 opencode skill](#06-安装-opencode-skill所有方案必做)，一键命令：

```bash
bash skills-config/install_skills.sh
```

### 1.6 完成标志

- [ ] `docker compose -f docker-compose.full.yml ps` 看到 `psw` / `psw_silverbullet` / `psw_redis` 三个容器 `healthy`
- [ ] `tools/list` 返回 4 个工具
- [ ] admin 登录返回 JWT
- [ ] `opencode.jsonc` 中 `mcp.psw` 段已配
- [ ] `~/.config/opencode/mcp/psw/psw.env` 已填非占位值
- [ ] **`~/.config/opencode/skills/psw-mcp/SKILL.md` 已安装**（§0.6）
- [ ] 重启 opencode 后 `psw_md_query` 调用成功
- [ ] 输入"psw模式"触发后会话进入 PSW 编排模式

---

## 2. 方案 2：服务器部署 PSW + Silverbullet 轻量版

> **适用**：个人/小团队 / 不想配 Redis / 单机部署
> **服务器配置**：[`./server-config/README.lite.md`](./server-config/README.lite.md)
> **docker 文件**：`server-config/docker-compose.lite.yml` + `server-config/.env.lite.example`
> **opencode 模式**：远程 HTTP（无需本地 Python 环境）

### 2.1 与方案 1 的差异

| 维度 | 方案 1（完整版） | 方案 2（轻量版） |
| --- | --- | --- |
| 启动组件 | PSW + SB + **Redis** | PSW + SB |
| 内存需求 | 3GB+ | 2GB+ |
| `.env` 必填项 | 4 个密码 | 3 个密码 |
| `.env` 中 `REDIS_URL` | **必填** | **必须留空** |
| 缓存层 | Redis | SB 文件缓存（自动降级） |
| 性能 | 高 QPS | 低/中 QPS |
| 何时升级到方案 1 | — | QPS > 100、需分布式时 |

### 2.2 一句话部署流程

```bash
# 1. 服务器端
cd server-config/
cp .env.lite.example .env
vim .env  # 填 SECRET_KEY / ADMIN_PASSWORD / SILVERBULLET_PASSWORD
         # ⚠️ 不要填 REDIS_URL，保持留空

# 2. 启动
docker compose -f docker-compose.lite.yml up -d

# 3. 验证
curl http://<PSW_HOST>:8000/health
```

### 2.3 镜像构建与推送

```bash
# 与方案 1 步骤 1.2 完全一致
cd psw-main/
docker build -t harbor.nnkcy.com/library/psw:latest -f ../server-config/Dockerfile .
docker push harbor.nnkcy.com/library/psw:latest
```

### 2.4 opencode 客户端配置

> ⚠️ **必读：方案 2 需要配置 2 个 env 文件**：
> 1. **服务器侧**：`server-config/.env`（已由 §2.2 部署时填好，**本机无需操作**）
> 2. **客户端侧**：`~/.config/opencode/mcp/psw/psw.env`（**本节填写**，含 PSW_MCP_URL + **设置 PSW 账号+密码**）
>
> 与方案 1 的**唯一区别**：服务器侧 `.env` 中 `REDIS_URL` 必须保持**留空**(否则 PSW 会尝试连接不存在的 Redis)。
> 客户端 `psw.env` 配置与方案 1 **完全相同**。

#### 2.4.1 编辑 `~/.config/opencode/opencode.jsonc`

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://<PSW_HOST>:8000/api/v1/context/mcp",
      "enabled": true,
      "oauth": false
    }
  }
}
```

#### 2.4.2 准备凭据目录 + 写 `psw.env`

```bash
mkdir -p ~/.config/opencode/mcp/psw/
chmod 700 ~/.config/opencode/mcp/psw/

cat > ~/.config/opencode/mcp/psw/psw.env <<'EOF'
ADMIN_ACCOUNT=admin
ADMIN_PASSWORD=<与服务器 .env 中 ADMIN_PASSWORD 一致>

PSW_MCP_URL=http://<PSW_HOST>:8000/api/v1/context/mcp
PSW_REST_URL=http://<PSW_HOST>:8000/api/v1
SILVERBULLET_URL=http://<PSW_HOST>:3000
SILVERBULLET_EXTERNAL_URL=http://<PSW_HOST>:3000
SILVERBULLET_DEFAULT_PATH=psw/notes
EOF
chmod 600 ~/.config/opencode/mcp/psw/psw.env
```

#### 2.4.3 `psw.env` 字段说明

字段含义与方案 1 §1.3.3 **完全相同**,详见 [§1.3.3](#133-pswenv-字段说明必填项)。

**与方案 1 的关键差异**：

| 字段 | 方案 1 (server .env) | 方案 2 (server .env) |
| --- | --- | --- |
| `REDIS_URL` | **必填** | **留空** |
| `REDIS_PASSWORD` | **必填** | 不存在 |
| `ADMIN_PASSWORD` | 必填 | 必填（与方案 1 完全一致） |

> 客户端 `psw.env` 不需要写 `REDIS_URL` —— 客户端只调 MCP 接口，缓存由服务端处理。

### 2.5 安装 opencode skill（必做）

> 完成上面 §2.1-§2.4 后，**必须**执行此步骤，否则"psw模式"关键词无法触发。

详见 [§0.6 安装 opencode skill](#06-安装-opencode-skill所有方案必做)，一键命令：

```bash
bash skills-config/install_skills.sh
```

### 2.6 完成标志

- [ ] `docker compose -f docker-compose.lite.yml ps` 看到 `psw` / `psw_silverbullet` 两个容器 `healthy`
- [ ] `tools/list` 返回 4 个工具
- [ ] admin 登录返回 JWT
- [ ] opencode 远程 HTTP 调用 `psw_md_query` 成功
- [ ] **`~/.config/opencode/skills/psw-mcp/SKILL.md` 已安装**（§0.6）
- [ ] 输入"psw模式"触发后会话进入 PSW 编排模式

### 2.7 升级到方案 1

当 QPS 升高需要启用 Redis 时：

```bash
docker compose -f docker-compose.lite.yml down
cp .env.full.example .env
# 把现有 SECRET_KEY / ADMIN_PASSWORD / SILVERBULLET_PASSWORD 复制到新 .env
# 新增 REDIS_PASSWORD + REDIS_URL
docker compose -f docker-compose.full.yml up -d
```

---

## 3. 方案 3：本地直接使用 + 服务器 SB（stdio 接入）

> **适用**：个人开发 / 出差离线 / 不想在本地装 uvicorn
> **服务器配置**：[`./server-config/README.sb-only.md`](./server-config/README.sb-only.md)
> **服务器 docker**：`server-config/docker-compose.sb-only.yml` + `server-config/.env.sb-only.example`
> **opencode 模式**：**本地 stdio**（spawn `python -m psw.mcp_stdio_server`）
> **前置**：本机 Python 3.10+（详见 §6）

### 3.1 架构

```
┌──────────────────────────────────────────────────────────────┐
│ 你的电脑                                                       │
│  ┌─────────────┐      ┌──────────────────┐                  │
│  │  opencode   │ spawn│ psw.mcp_stdio_   │  → SILVERBULLET_URL
│  │  TUI / CLI  │ ───→ │ server (Python)  │ ─────────────┐   │
│  └─────────────┘      └──────────────────┘              │   │
│         ↓                                                │   │
│   tools 前缀 psw-local_*                                  │   │
└──────────────────────────────────────────────────────────────┼───┘
                                                               │
                                            ┌──────────────────▼─────────────┐
                                            │  服务器                          │
                                            │  ┌──────────────────────┐      │
                                            │  │ Silverbullet :3000   │      │
                                            │  └──────────────────────┘      │
                                            └─────────────────────────────────┘
```

### 3.2 步骤 1：服务器部署 Silverbullet

```bash
# 在服务器上
cd server-config/
cp .env.sb-only.example .env
vim .env
# 必填：
#   SILVERBULLET_PASSWORD=$(openssl rand -hex 16)
#   SILVERBULLET_EXTERNAL_URL=https://sb.example.com  # 必须外部可达

docker compose -f docker-compose.sb-only.yml up -d

# 验证
curl http://<SB_EXTERNAL>
```

### 3.3 步骤 2：本地检查 Python 环境（详见 §6）

```bash
python3 --version        # 必须 3.10+
which python             # ⚠️ macOS 默认指向 2.7
which python3            # ✅ 必须是 3.10+
```

### 3.4 步骤 3：本地安装 PSW 依赖

```bash
cd psw-main/

# 方式 A：uv（推荐）
uv sync

# 方式 B：pip + venv
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3.5 步骤 4：配置本地 `.env`

> ⚠️ **必读：方案 3 只需要配置 1 个 env 文件**：
> 1. **本地侧**：`psw-main/.env`（**本节填写**，含 SECRET_KEY + SILVERBULLET_URL + ADMIN_PASSWORD）
> 2. ❌ **不需要** `~/.config/opencode/mcp/psw/psw.env` —— 方案 3 走本地 stdio,不走客户端 HTTP 凭据。
>
> **关键**:本地 `.env` 中的 `ADMIN_PASSWORD` 由你**自己定**(不需与任何服务器同步,因为 PSW 进程是本地 spawn 的)。但 `SILVERBULLET_PASSWORD` 必须与服务器 `server-config/.env.sb-only` 中的一致。

```bash
cd psw-main/
cp .env.example .env
vim .env
```

**最小配置**：

```env
# 必填：JWT 签名密钥（本地 stdio server 启动时强校验）
SECRET_KEY=<openssl rand -hex 32>

# 必填：服务器 SB 的外部 URL（不能是 localhost）
SILVERBULLET_URL=https://sb.example.com
SILVERBULLET_EXTERNAL_URL=https://sb.example.com
SILVERBULLET_USER=admin
SILVERBULLET_PASSWORD=<与服务器 .env.sb-only 中 SILVERBULLET_PASSWORD 一致>

# 必填：本地管理员账号（你自己定，与服务器无关）
ADMIN_ACCOUNT=admin
ADMIN_PASSWORD=<你的密码>

# 留空：Redis（方案 3 不使用）
# REDIS_URL=

# 本地 stdio 模式无需 ROOT_PATH
# ROOT_PATH=

DEBUG=true  # 本地开发模式

# LLM 配置（MCP 工具的语义改写）
LLM_PROVIDER=anthropic
LLM_MODEL=your-model-name
LLM_API_KEY=your-llm-api-key
LLM_BASE_URL=https://your-llm-endpoint
```

#### `psw-main/.env` 字段说明（方案 3 必填项）

> 📌 **填写 SILVERBULLET 的地址、账号、密码**（对应表中的 `SILVERBULLET_URL` / `SILVERBULLET_EXTERNAL_URL` / `SILVERBULLET_USER` / `SILVERBULLET_PASSWORD`）。

| 字段 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- |
| `SECRET_KEY` | ✅ | `<openssl rand -hex 32>` | **本地** JWT 签名密钥，**不能用默认值/弱值**，否则 stdio server 启动即 `sys.exit(1)` |
| `SILVERBULLET_URL` | ✅ | `https://sb.example.com` | 服务器 SB 外部 URL,**不能是 localhost** |
| `SILVERBULLET_EXTERNAL_URL` | ✅ | `https://sb.example.com` | 同上(给 agent 客户端使用) |
| `SILVERBULLET_USER` | ✅ | `admin` | SB 用户名 |
| `SILVERBULLET_PASSWORD` | ✅ | `<强随机>` | **必须**与服务器 `server-config/.env.sb-only` 中一致 |
| `ADMIN_ACCOUNT` | ✅ | `admin` | 本地 PSW 管理员账号(自己定) |
| `ADMIN_PASSWORD` | ✅ | `<强密码>` | 本地 PSW 管理员密码(自己定,无需与服务器同步) |
| `REDIS_URL` | ❌ | 留空 | 方案 3 不使用 Redis |
| `ROOT_PATH` | ❌ | 留空 | 本地 stdio 不需要 |
| `DEBUG` | ⭕ | `true` | 本地开发模式默认 true |
| `LLM_*` | ⭕ | — | 可选,缺省时 MCP 工具的语义改写降级 |

### 3.6 步骤 5：opencode 客户端配置（本地 stdio）

> ⚠️ **必读：方案 3 不需要 `~/.config/opencode/mcp/psw/psw.env`**！
>
> 方案 3 是本地 stdio 模式,所有配置(**设置 PSW 账号+密码** + SB URL)都集中在 `psw-main/.env`(§3.5 已填)。
> opencode 通过 `command` 直接 spawn `psw.mcp_stdio_server` 子进程,进程从 cwd 读 `.env`,不经过 HTTP 通道。
>
> **如果之前为方案 1/2 写过 `psw.env`,在方案 3 中会被忽略**——放心留着,不影响。
> **如果想清理**:`rm -rf ~/.config/opencode/mcp/psw/`(小心,会清掉 psw-cache.json)

**编辑 `~/.config/opencode/opencode.jsonc`**：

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

> **路径占位符**：
> - `<PSW_REPO>` 替换为实际仓库父目录（如 `/Users/samuel/Documents/GitForAi/PSW`）
> - `command[0]` 是 venv 内 python 解释器绝对路径
> - `uv sync` → `.venv/bin/python`；`venv`（小写）→ `venv/bin/python`；自定义名字相应替换
> - `cwd` **必须**为 `psw-main/`,让 pydantic-settings 找到 `.env`

### 3.7 步骤 6：重启 + 验证

```bash
# 重启 opencode
# 触发：对话框输入"psw模式"或"启用psw"
# 验证 4 步 BLOCKING：
#   - Step 1: pgrep -f mcp_stdio_server 看到进程
#   - Step 2: psw-main/.env 已填
#   - Step 3: psw-local_login 返回 JWT
#   - Step 4: tools/list 看到 4 个工具
```

### 3.8 关键差异（vs 方案 1/2 远程 HTTP）

| 维度 | 方案 1/2 远程 HTTP | 方案 3 本地 stdio |
| --- | --- | --- |
| opencode 工具前缀 | `psw_*` | `psw-local_*` |
| Token 传递 | 自动 `Authorization: Bearer` Header | **必须**显式传 `arguments.token` |
| SDK 校验 | HTTP 层降级到 401 | SDK 1.27 强制 schema，缺 token 直接 `InvalidParams` |
| 网络依赖 | 服务器网络 | 服务器 SB 可达即可（HTTP） |
| 启动速度 | 依赖网络 | < 0.5s（无网络栈） |
| 进程管理 | 服务器常驻 | opencode 启停时跟着启停 |

### 3.9 手动验证 stdio

```bash
cd /Users/samuel/Documents/GitForAi/PSW/psw-main
PYTHONPATH=src ./.venv/bin/python -m psw.mcp_stdio_server
# 进程阻塞在 stdio（无端口），等待 JSON-RPC

# 单次测试
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"test","version":"1.0"}}}' \
  | PYTHONPATH=src ./.venv/bin/python -m psw.mcp_stdio_server
# 期望：stdout 输出 initialize 响应 + tools/list 返回 4 个工具
```

### 3.10 安装 opencode skill（必做）

> 完成上面 §3.1-§3.9 后，**必须**执行此步骤，否则"psw模式"关键词无法触发。

详见 [§0.6 安装 opencode skill](#06-安装-opencode-skill所有方案必做)，一键命令：

```bash
bash skills-config/install_skills.sh
```

### 3.11 完成标志

- [ ] 服务器 `docker compose -f docker-compose.sb-only.yml ps` 看到 `psw_silverbullet` healthy
- [ ] 本地 `python3 --version` ≥ 3.10
- [ ] `psw-main/.venv/bin/python -c "import mcp; print(mcp.__version__)"` 不报错
- [ ] `psw-main/.env` 中 `SECRET_KEY` / `SILVERBULLET_URL` / `SILVERBULLET_PASSWORD` 已填
- [ ] `opencode.jsonc` 中 `mcp.psw-local` 段已配
- [ ] 重启 opencode 后 `pgrep -f mcp_stdio_server` 看到进程
- [ ] 触发 PSW 模式后，4 步 BLOCKING 全部通过
- [ ] `psw-local_md_query` 调用成功
- [ ] **`~/.config/opencode/skills/psw-mcp/SKILL.md` 已安装**（§0.6）
- [ ] 输入"psw模式"触发后会话进入 PSW 编排模式

---

## 4. 方案 4：本地源码运行 + 服务器 SB（HTTP 接入）

> **适用**：改 PSW 源码 / 调试 HTTP 全栈 / 想跟生产环境对齐
> **服务器配置**：[`./server-config/README.sb-only.md`](./server-config/README.sb-only.md)（与方案 3 **完全相同**）
> **服务器 docker**：`server-config/docker-compose.sb-only.yml`
> **opencode 模式**：**远程 HTTP**（请求本地运行的 PSW 服务）
> **前置**：本机 Python 3.10+（详见 §6）

### 4.1 与方案 3 的差异

| 维度 | 方案 3（stdio） | 方案 4（HTTP） |
| --- | --- | --- |
| PSW 启动 | `python -m psw.mcp_stdio_server` | `uvicorn psw.main:app` |
| opencode 工具前缀 | `psw-local_*` | `psw_*` |
| 需本地 uvicorn 进程 | ❌ | ✅ |
| Token 传递 | 显式 `arguments.token` | 自动 `Authorization: Bearer` |
| 服务器可访问 PSW 吗 | 不需要 | 不需要（opencode 和 PSW 都在本地） |
| 适合场景 | 只想用、别装 uvicorn | 改源码调试、想测 HTTP 全栈 |

### 4.2 步骤 1：服务器部署 Silverbullet

**与方案 3 §3.2 完全相同**。

### 4.3 步骤 2：本地检查 Python 环境（详见 §6）

```bash
python3 --version
which python3
```

### 4.4 步骤 3：本地安装 PSW 依赖

**与方案 3 §3.4 完全相同**（`uv sync` 或 `pip install`）。

### 4.5 步骤 4：配置本地 `.env`

> ⚠️ **必读：方案 4 需要配置 2 个 env 文件**：
> 1. **本地侧**：`psw-main/.env`（**本节填写**,本地 PSW HTTP 服务的运行配置）
> 2. **客户端侧**：`~/.config/opencode/mcp/psw/psw.env`（§4.7 填写,opencode 调本地 HTTP 用）
>
> 两个 env 都在**本机**。`psw-main/.env` 决定本地 uvicorn 进程行为;`psw.env` 决定 opencode 客户端怎么找到本地 PSW。

**与方案 3 §3.5 完全相同**,但有 1 个差异：

```env
# 方案 4 启动 HTTP 服务，需要 ROOT_PATH 与方案 1/2 一致（或留空）
ROOT_PATH=
DEBUG=true
```

#### `psw-main/.env` 字段说明(方案 4 必填项)

> 📌 **填写 SILVERBULLET 的地址、账号、密码**（对应表中的 `SILVERBULLET_URL` / `SILVERBULLET_EXTERNAL_URL` / `SILVERBULLET_USER` / `SILVERBULLET_PASSWORD`）。

| 字段 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- |
| `SECRET_KEY` | ✅ | `<openssl rand -hex 32>` | 本地 JWT 签名密钥 |
| `SILVERBULLET_URL` | ✅ | `https://sb.example.com` | 服务器 SB 外部 URL(本机进程要去连) |
| `SILVERBULLET_EXTERNAL_URL` | ✅ | `https://sb.example.com` | 同上(给 agent 客户端用) |
| `SILVERBULLET_USER` | ✅ | `admin` | SB 用户名 |
| `SILVERBULLET_PASSWORD` | ✅ | `<强随机>` | **必须**与服务器 `server-config/.env.sb-only` 中一致 |
| `ADMIN_ACCOUNT` | ✅ | `admin` | 本地 PSW 管理员账号(自己定) |
| `ADMIN_PASSWORD` | ✅ | `<强密码>` | **必须**与 §4.7 中 `psw.env` 的 `ADMIN_PASSWORD` 一致(因为都是本机) |
| `ROOT_PATH` | ⭕ | 留空 | 方案 4 调 localhost,可留空 |
| `DEBUG` | ⭕ | `true` | 本地开发默认 true |
| `LLM_*` | ⭕ | — | 可选 |

### 4.6 步骤 5：启动本地 PSW HTTP 服务

**两种方式**：

**方式 A：前台启动（开发调试用）**

```bash
cd psw-main/
uvicorn psw.main:app --reload --app-dir src --port 8000
# 访问 http://localhost:8000/docs 看 Swagger UI
# Ctrl+C 停止
```

**方式 B：后台启动（生产/长时间运行）**

```bash
cd psw-main/
nohup ./.venv/bin/python -m uvicorn psw.main:app --app-dir src --port 8000 \
  > /tmp/psw.log 2>&1 &
echo $! > /tmp/psw.pid

# 查看状态
ps -p $(cat /tmp/psw.pid)
cat /tmp/psw.log | tail -50

# 停止
kill $(cat /tmp/psw.pid)
```

**验证**：

```bash
# 健康检查（本地 ROOT_PATH 默认留空）
curl http://localhost:8000/health

# 列出 MCP 工具
curl -X POST http://localhost:8000/api/v1/context/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

### 4.7 步骤 6：opencode 客户端配置（远程 HTTP 调本地）

> ⚠️ **必读：方案 4 需要配置 2 个 env 文件**(都在本机)：
> 1. **本地 PSW 服务**：`psw-main/.env`（§4.5 已填）
> 2. **opencode 客户端**：`~/.config/opencode/mcp/psw/psw.env`（**本节填写**）
>
> 两个 env 中的 `ADMIN_PASSWORD` **必须保持一致**(同机本地账号)。
> `psw.env` 中的 `PSW_MCP_URL` 指向 `http://localhost:8000/...`,**不是**远程服务器。

**编辑 `~/.config/opencode/opencode.jsonc`**：

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "http://localhost:8000/api/v1/context/mcp",
      "enabled": true,
      "oauth": false
    }
  }
}
```

> **关键**：URL 是 `http://localhost:8000/...`，**不是**远程服务器地址。
> opencode 与本地 uvicorn 进程走 loopback 通信，不走外部网络。

**准备凭据目录 + 写 `psw.env`**：

```bash
mkdir -p ~/.config/opencode/mcp/psw/
chmod 700 ~/.config/opencode/mcp/psw/

cat > ~/.config/opencode/mcp/psw/psw.env <<'EOF'
ADMIN_ACCOUNT=admin
ADMIN_PASSWORD=<与 psw-main/.env 中 ADMIN_PASSWORD 一致>

PSW_MCP_URL=http://localhost:8000/api/v1/context/mcp
PSW_REST_URL=http://localhost:8000/api/v1
SILVERBULLET_URL=https://sb.example.com
SILVERBULLET_EXTERNAL_URL=https://sb.example.com
SILVERBULLET_DEFAULT_PATH=psw/notes
EOF
chmod 600 ~/.config/opencode/mcp/psw/psw.env
```

#### `psw.env` 字段说明(方案 4 必填项)

> 📌 **填写 SILVERBULLET 的地址、账号、密码**（对应表中的 `SILVERBULLET_URL` / `SILVERBULLET_EXTERNAL_URL` / `SILVERBULLET_DEFAULT_PATH`）。

| 字段 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- |
| `ADMIN_ACCOUNT` | ✅ | `admin` | 与 `psw-main/.env` 中 `ADMIN_ACCOUNT` 一致 |
| `ADMIN_PASSWORD` | ✅ | `<强密码>` | **必须**与 `psw-main/.env` 中 `ADMIN_PASSWORD` 一致(同机本地账号) |
| `PSW_MCP_URL` | ✅ | `http://localhost:8000/api/v1/context/mcp` | 本地 uvicorn 端点,**不是**远程 |
| `PSW_REST_URL` | ✅ | `http://localhost:8000/api/v1` | 本地 REST 基址 |
| `SILVERBULLET_URL` | ✅ | `https://sb.example.com` | 服务器 SB URL(供 agent 客户端查) |
| `SILVERBULLET_EXTERNAL_URL` | ✅ | `https://sb.example.com` | 同上 |
| `SILVERBULLET_DEFAULT_PATH` | ⭕ | `psw/notes` | 默认 SB 文档路径 |

### 4.9 安装 opencode skill（必做）

> 完成上面 §4.1-§4.8 后，**必须**执行此步骤，否则"psw模式"关键词无法触发。

详见 [§0.6 安装 opencode skill](#06-安装-opencode-skill所有方案必做)，一键命令：

```bash
bash skills-config/install_skills.sh
```

### 4.10 完成标志

- [ ] 服务器 `psw_silverbullet` healthy
- [ ] `psw-main/.env` 已填（SECRET_KEY / SILVERBULLET_URL / SILVERBULLET_PASSWORD）
- [ ] `opencode.jsonc` 中 `mcp.psw` 段指向 `http://localhost:8000/...`
- [ ] **`~/.config/opencode/skills/psw-mcp/SKILL.md` 已安装**（§0.6）
- [ ] 重启 opencode 后 `psw_md_query` 调通
- [ ] 输入"psw模式"触发后会话进入 PSW 编排模式

> ⚠️ **部署完成后，请手动启动本地 PSW 服务**（方案 4 不会自动拉起 uvicorn）：
>
> ```bash
> cd psw-main/
> uvicorn psw.main:app --reload --app-dir src --port 8000
> ```
>
> 启动成功后访问 http://localhost:8000/docs 看 Swagger UI。
> 停止服务：在终端按 `Ctrl+C`。
> 验证进程：`pgrep -f "uvicorn psw.main:app"` 应看到 PID。
> 健康检查：`curl http://localhost:8000/health` 应返回 200。

---

## 5. 方案 5：运维已部署，客户端零服务器操作（仅配 skill）

> **适用**：运维 / 平台团队已经把 PSW 服务（方案 1 或 方案 2 任意一种）部署到服务器上跑起来了。
> **你只需要**：在本地电脑配置 opencode skill + 远程 HTTP MCP 接入即可。
> **不需要**：服务器操作 / Python 环境 / 拉代码 / 改配置。
>
> **典型角色**：业务开发者、AI Agent 用户、临时接入 PSW 知识库的同事。

### 5.1 方案 5 vs 方案 1/2/3/4

| 维度 | 方案 1/2 | 方案 3 | 方案 4 | **方案 5（本节）** |
| --- | --- | --- | --- | --- |
| 部署 PSW | 自己部署 | 本地 stdio | 本地 HTTP | **运维已部署** |
| 服务器操作 | ✅ 必做 | ✅ 部署 SB | ✅ 部署 SB | **❌ 无** |
| 本地 Python | ❌ 不需要 | ✅ 必装 | ✅ 必装 | **❌ 不需要** |
| opencode 模式 | 远程 HTTP | 本地 stdio | 远程 HTTP（请求本地） | **远程 HTTP** |
| 工具前缀 | `psw_*` | `psw-local_*` | `psw_*` | **`psw_*`** |
| 适合谁 | 运维 | 个人开发/出差 | 改源码调试 | **普通用户** |
| 接入耗时 | 30-60min | 15-20min | 15-20min | **5-10min** |

### 5.2 前置条件（运维应提供）

| 条件 | 说明 | 示例 |
| --- | --- | --- |
| **PSW 服务 URL** | MCP 端点，路径必须是 `/api/v1/context/mcp` | `http://psw.nnkcy.com` 或 `http://10.0.0.5:8000` |
| **admin 账号** | 登录用的账户名 | `admin` |
| **admin 密码** | 登录密码（运维私发给你，**别进 git**） | 强随机字符串 |
| **HTTPS?** | 生产环境必须有（HTTP 仅限内网） | `https://psw.nnkcy.com` |
| **可访问性** | 你的电脑能 curl 到 PSW 服务 | `curl <PSW_MCP_URL>` 不超时 |

> ⚠️ **如果运维没给你密码 / URL 不通**：联系运维，不要自己改 server-config（你碰不到服务器）。

### 5.3 快速验证 PSW 服务是否就绪

在本地终端跑：

```bash
# 1. 健康检查（<PSW_BASE_URL> 是去 /context/mcp 后缀的 REST 基址）
curl <PSW_BASE_URL>/health
# 期望输出：{"status":"healthy","service":"..."} 或类似

# 2. 列出 MCP 工具
curl -X POST <PSW_MCP_URL> \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
# 期望：HTTP 200，返回 4 个 tools（login / md_query / md_upsert / md_delete）

# 3. 登录测试
curl -X POST <PSW_BASE_URL>/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"account":"<ADMIN_ACCOUNT>","password":"<ADMIN_PASSWORD>"}'
# 期望：返回 {"access_token":"eyJ...","token_type":"bearer",...}
```

> 任何一步失败 → 联系运维修服务器，不要进 §5.4。
> 全部成功 → 直接进 §5.4 配置本地客户端。

### 5.4 opencode 客户端配置（远程 HTTP）

> ⚠️ **必读：方案 5 只需要配置 1 个 env 文件**：
> 1. **客户端侧**：`~/.config/opencode/mcp/psw/psw.env`（**本节填写**,所有 PSW 服务器相关凭据/URL 都靠运维提供）
> 2. ❌ **不需要** 服务器侧操作 —— 运维已部署
> 3. ❌ **不需要** `psw-main/.env` —— 方案 5 客户端无本地 PSW 进程

#### 5.4.1 编辑 `~/.config/opencode/opencode.jsonc`

```jsonc
{
  "mcp": {
    "psw": {
      "type": "remote",
      "url": "<PSW_MCP_URL>",
      "enabled": true,
      "oauth": false
    }
  }
}
```

> **`<PSW_MCP_URL>` 填法**：
> - 运维给的示例是 `http://psw.nnkcy.com`（不含 `/api/v1/context/mcp`）
> - 完整填法：`http://psw.nnkcy.com/api/v1/context/mcp`
> - 路径必须以 `/api/v1/context/mcp` 结尾（**不带** `/psw` 前缀，PSW 服务端路由本身不含 `/psw`）

#### 5.4.2 准备凭据目录

```bash
mkdir -p ~/.config/opencode/mcp/psw/
chmod 700 ~/.config/opencode/mcp/psw/
```

#### 5.4.3 写 `~/.config/opencode/mcp/psw/psw.env`

```bash
cat > ~/.config/opencode/mcp/psw/psw.env <<'EOF'
ADMIN_ACCOUNT=<运维给的账号>
ADMIN_PASSWORD=<运维给的密码>

# PSW 服务地址（必填，从 opencode.jsonc 的 url 复制过来）
PSW_MCP_URL=<PSW_MCP_URL>
PSW_REST_URL=<PSW_BASE_URL>/api/v1

# Silverbullet 地址（运维会同时告诉你，端口 3000）
SILVERBULLET_URL=<SB_URL>:3000
SILVERBULLET_EXTERNAL_URL=<SB_EXTERNAL_URL>
SILVERBULLET_DEFAULT_PATH=psw/notes
EOF

chmod 600 ~/.config/opencode/mcp/psw/psw.env
```

#### 5.4.4 `psw.env` 字段说明(方案 5 必填项)

> 📌 **填写 SILVERBULLET 的地址、账号、密码**（对应表中的 `SILVERBULLET_URL` / `SILVERBULLET_EXTERNAL_URL` / `SILVERBULLET_DEFAULT_PATH`）。

| 字段 | 必填 | 示例 | 说明 |
| --- | --- | --- | --- |
| `ADMIN_ACCOUNT` | ✅ | `admin` | 运维给的 PSW 登录账号 |
| `ADMIN_PASSWORD` | ✅ | `<运维私发>` | 运维给的 PSW 登录密码(**不要进 git/聊天记录**) |
| `PSW_MCP_URL` | ✅ | `http://psw.nnkcy.com/api/v1/context/mcp` | 与 `opencode.jsonc` 的 `url` 字段一致 |
| `PSW_REST_URL` | ✅ | `http://psw.nnkcy.com/api/v1` | REST 接口基址(去 `/context/mcp` 后缀) |
| `SILVERBULLET_URL` | ✅ | `http://sb.nnkcy.com:3000` | SB 容器内网地址(运维会告诉) |
| `SILVERBULLET_EXTERNAL_URL` | ✅ | `https://sb.nnkcy.com` | SB 外部访问 URL(给 agent 用) |
| `SILVERBULLET_DEFAULT_PATH` | ⭕ | `psw/notes` | 默认 SB 文档路径(不填用 `psw/notes`) |

> 📌 **Token 生成机制**（JWT 在哪？怎么用？）：
> - 你**不需要**手动管理 token。
> - 流程：第一次触发 PSW 模式 → §7.2 BLOCKING Step 3 自动调 `login()` → JWT 写入 `~/.config/opencode/mcp/psw/psw-cache.json`。
> - 后续 `psw_*` 工具调用 → SDK 自动从 cache 读 token 注入 `Authorization: Bearer <jwt>` 头。
> - Token 过期（默认 24h）→ SDK 自动重调 `login()` 刷新，**全程无感**。
> - 想强制重置 token：删除 `psw-cache.json` 后重新触发 PSW 模式。
>
> ⚠️ **安全约束**：
> - `psw.env` 含明文密码，`chmod 600` 已设
> - `psw-cache.json` 含 JWT，同样会被 SDK 设为 `chmod 600`
> - 两个文件**永不进 git**（已在全局 `.gitignore` 排除）

#### 5.4.5 重启 opencode

```bash
# opencode TUI/CLI 完全退出再重新打开
# 让 MCP 配置重新加载
```

### 5.5 安装 opencode skill（必做）

> 完成 §5.4 后，**必须**执行此步骤，否则"psw模式"关键词无法触发。
> 方案 5 用户如未克隆仓库，用 [§0.6.4 手动复制方式](#064-安装方式-b方案-5-无仓库时用)。

详见 [§0.6 安装 opencode skill](#06-安装-opencode-skill所有方案必做)，一键命令（需仓库）：

```bash
bash skills-config/install_skills.sh
```

### 5.6 验证（4 步 BLOCKING）

> 完整 BLOCKING 验证规范见 §7.2。

1. **Step 1 - PSW 可用性**：触发"psw模式" → curl 验证 PSW 服务返回 4 个 tools
2. **Step 2 - 凭据有效**：`psw.env` 中 `ADMIN_ACCOUNT` / `ADMIN_PASSWORD` 有非占位值
3. **Step 3 - 登录拿 Token**：调 `psw_login` → JWT 写入 `psw-cache.json`
4. **Step 4 - 工具列表**：`psw_tools/list` 返回 `login` / `md_query` / `md_upsert` / `md_delete` 共 4 个

**手动验证**（不进 opencode）：

```bash
# 1. 健康检查（健康端点在 <PSW_BASE_URL>/health，不带 /psw 前缀）
curl <PSW_BASE_URL>/health
# 或直接 POST MCP 端点
curl <PSW_MCP_URL>  # POST 空请求看是否返回 JSON-RPC 错误而非 404

# 2. 登录
curl -X POST <PSW_REST_URL>/auth/login \
  -H "Content-Type: application/json" \
  -d '{"account":"<ADMIN_ACCOUNT>","password":"<ADMIN_PASSWORD>"}'

# 3. 带 token 调工具
TOKEN="<上一步拿到的 access_token>"
curl -X POST <PSW_MCP_URL> \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

### 5.7 触发 PSW 模式

在 opencode 对话框输入以下任一关键词：

| 中文 | 英文 |
| --- | --- |
| psw模式 | PSW mode |
| 启用psw | enable PSW |
| 开启psw | activate PSW |
| 进入psw | enter PSW |

**触发后整个会话期间所有修改/分析类操作都必须遵循 PSW 编排规范**（详见 §7）。

### 5.8 完成标志

- [ ] 运维提供 PSW 服务 URL、admin 账号、admin 密码
- [ ] `curl <PSW_MCP_URL>` 返回 4 个 tools（手动验证 §5.3）
- [ ] `~/.config/opencode/opencode.jsonc` 中 `mcp.psw` 段已配（type: remote, url 已填）
- [ ] `~/.config/opencode/mcp/psw/psw.env` 已写实际值（`chmod 600`）
- [ ] **`~/.config/opencode/skills/psw-mcp/SKILL.md` 已安装**（§0.6 / §5.5）
- [ ] 重启 opencode 后 `tools/list` 返回 4 个工具
- [ ] 触发 PSW 模式后 4 步 BLOCKING 全部通过
- [ ] 调 `psw_md_query` 任意 path → 返回 MD 内容
- [ ] `psw-cache.json` 已生成（首次登录后由 SDK 写入）

### 5.9 常见问题

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `curl <PSW_MCP_URL>` 超时 | 服务器不可达 / 防火墙 / DNS | 检查网络；联系运维 |
| `404 Not Found` | URL 路径错（带了 `/psw` 前缀） | 确认 URL 是 `/api/v1/context/mcp`（不带 `/psw`） |
| `401 Unauthorized` | 密码错 / JWT 过期 | 重调 `login`；检查 `psw.env` |
| `tools/list` 返回 0 个 | URL 错 / 服务未启 MCP 路由 | 确认 URL 是 `/api/v1/context/mcp`（不带 `/psw`） |
| `ECONNREFUSED` (本地) | opencode 不知道服务地址 | 检查 `opencode.jsonc` 的 `url` |
| 想看 token 过期时间 | `cat ~/.config/opencode/mcp/psw/psw-cache.json` | — |
| 强制重置 token | `rm ~/.config/opencode/mcp/psw/psw-cache.json` 后重新触发 PSW 模式 | — |

### 5.10 与方案 1/2 部署方协作清单

如果你是方案 5 用户，希望运维帮你加个功能 / 修个 bug，沟通清单：

```markdown
## 给运维的工单模板

**我是**：方案 5 用户（无服务器权限）
**PSW 服务 URL**：
**问题描述**：
**重现步骤**：
**期望行为**：
**实际行为**：
**时间窗**：什么时候我能用上？
```

> 运维侧排期参考 `server-config/README.full.md` / `server-config/README.lite.md`。

---

## 6. 本地 Python 环境检查（方案 3/4 通用）

> **本节仅方案 3 和方案 4 需要**。方案 1/2 的 PSW 在服务器上运行，本地无需 Python 环境。

### 6.1 系统要求

| 组件 | 最低版本 | 推荐 | 检查命令 |
| --- | --- | --- | --- |
| **Python** | 3.10 | 3.11+ | `python3 --version` |
| **pip** | 21+ | 最新 | `pip --version` |
| **uv**（推荐） | 0.1+ | 最新 | `uv --version` |
| **磁盘空间** | 500MB | 1GB+ | `df -h .` |
| **内存** | 1GB | 2GB+ | `free -h`（Linux）/`vm_stat`（macOS） |

### 6.2 跨平台 Python 检查

#### macOS（最常见的坑）

> ⚠️ **系统默认 `python` 仍指向 Python 2.7**（`/Library/Frameworks/Python.framework/...`），
> 本项目要求 **Python 3.10+**。请全程使用 `python3`。

```bash
# ❌ 不要用
which python   # → /Library/Frameworks/Python.framework/.../python (2.7)

# ✅ 用 python3
which python3  # → /opt/homebrew/bin/python3 (Homebrew) 或 ~/.pyenv/shims/python3

# 验证版本
python3 --version  # 必须 Python 3.10+

# 如果版本过低：
# 方式 A：Homebrew
brew install python@3.11

# 方式 B：pyenv（推荐，可多版本切换）
brew install pyenv
pyenv install 3.11
pyenv global 3.11

# 方式 C：官方安装包
# https://www.python.org/downloads/macos/
```

#### Linux（Ubuntu/Debian）

```bash
python3 --version
# 如果 < 3.10：
sudo apt update
sudo apt install python3.11 python3.11-venv python3-pip
```

#### Windows

```powershell
python --version
# 推荐用 pyenv-win 或官方安装包
# https://www.python.org/downloads/windows/
```

### 6.3 包管理器选择

| 工具 | 优势 | 适用 |
| --- | --- | --- |
| **uv**（推荐） | 极快（10-100x pip）、自动管理 venv、锁文件 | 现代项目、新机器 |
| **pip + venv** | 标准工具、兼容性好 | 老项目、CI 环境 |

**推荐安装 uv**（macOS/Linux）：

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# 重新登录 shell
uv --version
```

### 6.4 一次性环境验证脚本

把以下内容保存为 `psw-main/scripts/check_env.sh`（手动复制）：

```bash
#!/bin/bash
# PSW 本地环境检查脚本

set -e
echo "=== PSW 本地环境检查 ==="

# 1. Python 版本
echo -n "Python 版本: "
if command -v python3 &> /dev/null; then
  PY_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
  echo "$PY_VERSION"
  if (( $(echo "$PY_VERSION < 3.10" | bc -l) )); then
    echo "❌ Python 版本过低，需要 ≥ 3.10"
    exit 1
  fi
else
  echo "❌ python3 未找到"
  exit 1
fi

# 2. pip / uv
echo -n "pip: "
if command -v pip &> /dev/null; then
  pip --version
else
  echo "未找到（uv 会自带 pip）"
fi

echo -n "uv: "
if command -v uv &> /dev/null; then
  uv --version
  UV_AVAILABLE=1
else
  echo "未找到（将使用 pip）"
  UV_AVAILABLE=0
fi

# 3. 必需模块（仅当 venv 已存在时）
if [ -d "psw-main/.venv" ]; then
  echo "=== 虚拟环境检查 ==="
  source psw-main/.venv/bin/activate
  python -c "import fastapi, mcp, langchain_core; print('✅ 核心依赖已安装')" || echo "❌ 核心依赖缺失，重新 sync"
  python -c "import jwt, bcrypt, httpx; print('✅ 鉴权/网络依赖已安装')" || echo "❌ 鉴权依赖缺失"
fi

# 4. 端口检查（方案 4 需要）
echo "=== 端口检查 ==="
if lsof -i :8000 &> /dev/null; then
  echo "⚠️  8000 端口已被占用："
  lsof -i :8000
  echo "方案 4 启动 uvicorn 会失败，请先停掉占用进程"
else
  echo "✅ 8000 端口空闲"
fi

echo "=== 检查完成 ==="
```

**运行**：

```bash
chmod +x psw-main/scripts/check_env.sh
./psw-main/scripts/check_env.sh
```

### 6.5 修复常见问题

| 现象 | 原因 | 修复 |
| --- | --- | --- |
| `python3: command not found` | 未安装或 PATH 不对 | 装 Python 3.10+，确保 `python3` 可执行 |
| Python 3.9 / 3.8 | 系统默认版本过低 | 装 3.11+ 并用绝对路径或 pyenv 切换 |
| `pip install` 报 `externally-managed-environment` | PEP 668 保护 | 用 venv：`python3 -m venv .venv && source .venv/bin/activate` |
| `uv sync` 报 `No interpreter` | uv 找不到 3.10+ | `uv python install 3.11` 后重试 |
| `mcp` 包安装失败 | pip 源问题 | 换源：`pip install -i https://mirrors.aliyun.com/pypi/simple/ mcp` |
| `lsof: command not found` (Linux) | 缺少 lsof | `sudo apt install lsof` |
| macOS 上 `python` 指向 2.7 | 系统遗留 | **始终用 `python3`**，不要用 `python` |

### 6.6 验证 PSW Python 环境就绪

```bash
cd psw-main/

# 1. 安装依赖
uv sync          # 或 pip install -r requirements.txt

# 2. 验证关键依赖
.venv/bin/python -c "
import fastapi
import mcp
import langchain_core
import jwt
import bcrypt
import httpx
import pydantic
print('✅ PSW 核心依赖全部就绪')
print(f'  fastapi:     {fastapi.__version__}')
print(f'  mcp:         (Python SDK 1.0+)')
print(f'  pydantic:    {pydantic.VERSION}')
"

# 3. 验证 PSW 包可导入
PYTHONPATH=src .venv/bin/python -c "
from psw.config import settings
print(f'✅ PSW 包可导入: SECRET_KEY={\"已配置\" if settings.SECRET_KEY and len(settings.SECRET_KEY) >= 32 else \"❌ 未配置或太短\"}')
"
```

> 如果第 3 步报 `SECRET_KEY environment variable is required`，说明 `psw-main/.env` 中 `SECRET_KEY` 缺失或为占位符，回到 §3.5（方案 3）或 §4.5（方案 4）配置。

---

## 7. PSW 模式使用流程

> **本节是 A/B/C 三类触发的精简版**，完整版见 [`skills-config/psw-mcp-coding-guidelines.md`](./skills-config/psw-mcp-coding-guidelines.md)。

### 7.1 触发 PSW 模式

在 opencode 对话框输入以下任一关键词：

| 中文 | 英文 |
| --- | --- |
| psw模式 | PSW mode |
| 启用psw | enable PSW |
| 开启psw | activate PSW |
| 进入psw | enter PSW |

**触发后整个会话期间所有修改/分析类操作都必须遵循 PSW 编排规范**。

### 7.2 BLOCKING 前置验证（4 步，任一失败则终止）

```
Step 1 验证 PSW 可用性
  - 远程：curl POST <PSW_MCP_URL>，期望 HTTP 200 + 返回 4 个 tools
  - 本地：pgrep -f mcp_stdio_server，期望有进程
  ↓
Step 2 验证凭据
  - 远程：test -f ~/.config/opencode/mcp/psw/psw.env
          grep -E "^(ADMIN_ACCOUNT|ADMIN_PASSWORD)=" 有非占位值
  - 本地：test -f psw-main/.env
         grep -E "^SECRET_KEY=" 长度 ≥ 32
  ↓
Step 3 登录拿 Token
  - 调 login(account, password) → 写入 psw-cache.json
  ↓
Step 4 校验工具列表
  - tools/list 返回 login / md_query / md_upsert / md_delete 共 4 个
```

**失败后如何重试**（任一步失败 → 修复后无需重启 opencode）：

1. 改对错的值（`psw.env` / `psw-main/.env` / `opencode.jsonc`）
2. 删旧 token：`rm -f ~/.config/opencode/mcp/psw/psw-cache.json`
3. 重新输入"psw模式"或"启用psw" → BLOCKING 4 步自动重跑
4. **仅在改了 `opencode.jsonc` 时**才需要重启 opencode

### 7.3 A/B/C 三类触发

| 类型 | 触发时机 | 工具 | PSW 仓库下的固定规范 |
| --- | --- | --- | --- |
| **A** | 修改/分析前（必读） | `md_query` | `path: psw/<业务类型>/<清单名称>` <br> `tags: 核心功能 + 技术点` <br> `source_path: psw-main/src/psw/...` |
| **B** | 任务结束前（必写） | `md_upsert` | content **必须包含 6 个章节**：模块名称 / 模块路径 / 模块描述 / 文件目录索引 / 引用关系 / 实现逻辑 <br> tags 追加 `model-desc` |
| **C** | 用户**明确指示**删除时（仅此时） | `md_delete` | 模糊表述（"清理一下"、"删掉旧的"）**不触发** |

### 7.4 双开并存（方案 1/2/5 远程 + 方案 3 本地同时启用）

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
- `psw_login` / `psw_md_query` / `psw_md_upsert` / `psw_md_delete`（远程）
- `psw-local_login` / `psw-local_md_query` / `psw-local_md_upsert` / `psw-local_md_delete`（本地）

**使用建议**：
- ✅ **优先用远程**（`psw_*`）— 多端共享、断点续传、统一鉴权治理、跨网络访问
- 🔧 **本地作为 fallback**（`psw-local_*`）— 远程服务器不可达时降级到本地（如出差、离线开发）
- ⚠️ **不要混用**：同一个会话不要既 `psw_md_query` 又 `psw-local_md_query`，两边的 `psw-cache.json` 和 SB 状态完全独立，混用会导致上下文割裂
- 💡 **建议配置**：平时只开远程；远程不可达时手动把 `psw-local` 段 `enabled: true`

### 7.5 典型工作流

```
会话开始
  ↓
[用户输入含 "psw模式"] → 触发会话开关
  ↓
[BLOCKING] 前置验证（4 步）
  ↓
用户意图触发 → A 类？→ md_query → 写回上下文
  ↓
执行核心任务（修改代码 / 分析逻辑）
  ↓
[任务结束前 BLOCKING] B 类？→ md_upsert 写 model-desc
  ↓
[可选] 用户明确指示删除 → md_delete
  ↓
会话结束
```

### 7.6 PSW 仓库下的 source_path 约定

源码已迁入 `psw-main/`，所以所有 `source_path` 必须带前缀：

- ❌ `src/psw/services/user_service.py`（过时）
- ✅ `psw-main/src/psw/services/user_service.py`

path 一级固定 `psw`（PSW 项目名）。

---

## 8. 故障排查索引

### 8.1 通用（5 个方案都可能遇到）

| 现象 | 可能原因 | 跳转 |
| --- | --- | --- |
| `Connection refused` | 远程服务器不可达 | §1 方案 1；或切到 §3 方案 3 |
| `SECRET_KEY environment variable is required` | 本地 `.env` 缺失/弱值 | §3.5 / §4.5 |
| `ModuleNotFoundError: No module named 'mcp'` | SDK 未装 | §3.4 / §4.4 |
| `token is required` | 未登录或 token 过期 | 重调 `login` 刷新 `psw-cache.json` |
| `InvalidParams: token` | SDK 1.27 强制 schema 校验（仅 stdio） | §3：必须在 `arguments` 显式传 `token` |
| `401 Unauthorized`(登录) | JWT 过期 或 `ADMIN_PASSWORD` 不一致 | 重调 `login`；检查 §0.5.3 一致性约束 |
| `401 Unauthorized`(SB) | `SILVERBULLET_PASSWORD` 不一致 | 同步服务器 `.env.sb-only` 与本地 `psw-main/.env` |
| `403 Forbidden` | 权限不足（需 Owner） | 切换有权限的账号 |
| `SILVERBULLET ping failed` | SB 服务不可达 | 检查 `SILVERBULLET_URL` 是否外部可达 |
| `path is required` | path 参数缺失 | 确认 `psw/<业务类型>/<清单>` 格式 |
| `source_path is required for md_delete` | md_delete 缺 source_path | 补充 |
| `title is required for md_upsert` | md_upsert 缺 title | 补充 |
| `content is required for md_upsert` | md_upsert 缺 content | 补充 6 必含章节 |
| 进程残留 | opencode 异常退出 | `pgrep -f mcp_stdio_server` → `kill <PID>` |
| `initialize` 响应含 `====` 横幅 | `validate_secret_key` 失败时 print 污染 stdout | 修复 `.env` 后重启（stdio 模式严禁污染 stdout） |
| `tools/list` 返回 0 个工具 | URL 路径错 | URL 必须为 `/api/v1/context/mcp`（不带 `/psw`）；`.env` 与 `PSW_MCP_URL` 一致 |
| `tools/list` 返回 4 个但本地 spawn 失败 | stdio server 启动即崩 | `pkill -f mcp_stdio_server` 后手动跑 §3.9 验证命令，看 stderr |
| 双开时 `psw_*` 和 `psw-local_*` 都可调 | 这是正常的，工具名前缀区分 | 同一会话内只用一套（见 §7.4 使用建议） |
| `python3 --version` < 3.10 | 系统 Python 过旧 | §6.2 升级 |
| `which python` 指向 2.7 | macOS 系统遗留 | §6.2 macOS 注意事项 |
| `externally-managed-environment` | PEP 668 保护 | §6.5 用 venv |

### 8.2 方案 1/2 服务器侧

| 现象 | 可能原因 | 解决 |
| --- | --- | --- |
| `docker compose up` 报 `SECRET_KEY must be set` | `.env` 中 `SECRET_KEY` 仍是占位符 | 生成强随机值：`openssl rand -hex 32` |
| `psw` 容器 `unhealthy` | SB 健康检查失败 / Redis 不可达 | `docker compose logs psw` |
| `redis` 容器 `unhealthy` | `REDIS_PASSWORD` 不一致 | 检查 `.env` 与 compose |
| `tools/list` 返回空 | MCP 端点路由未生效 | 确认 URL 是 `/api/v1/context/mcp`（不带 `/psw` 前缀） |
| 登录返回 401 | `ADMIN_PASSWORD` 与 `.env` 不一致 | 改 `.env` → `docker compose restart psw` |
| 容器启动后立即退出 | `.env` 缺少必选变量 | `docker compose logs psw` 看 stderr |
| `Connection refused` (远程访问) | 防火墙 / 端口未开放 | `sudo ufw allow 8000/tcp` |

### 8.3 方案 3/4 本地侧

| 现象 | 可能原因 | 解决 |
| --- | --- | --- |
| `pgrep -f mcp_stdio_server` 无输出 | opencode 未自动 spawn | 重启 opencode；检查 `opencode.jsonc` |
| `python -m psw.mcp_stdio_server` 报 `SECRET_KEY is required` | `.env` 缺失/弱值 | 重新生成并填入 `SECRET_KEY` |
| `SILVERBULLET ping failed` | `SILVERBULLET_URL` 用了容器服务名 | 改用外部可达 URL（如 `https://sb.example.com`） |
| `401 Unauthorized` (SB) | `SILVERBULLET_PASSWORD` 不一致 | 同步服务器 `.env.sb-only` 与本地 `psw-main/.env` |
| `Address already in use` (方案 4 uvicorn) | 8000 端口被占 | `lsof -i :8000` 找进程，kill 后重试 |
| uvicorn 启动后立即退出 | `.env` 缺少 `SECRET_KEY` | 同上 |
| 改源码后无效果（方案 4） | uvicorn 未 `--reload` | 重启 uvicorn 或加 `--reload` |

### 8.4 方案 5 客户端侧

| 现象 | 可能原因 | 解决 |
| --- | --- | --- |
| `curl <PSW_MCP_URL>` 超时 | 服务器不可达 / 防火墙 / DNS 解析失败 | 联系运维；检查你的网络环境 |
| `404 Not Found` | URL 路径错（带了 `/psw` 前缀） | 确认 URL 完整路径是 `/api/v1/context/mcp`（不带 `/psw`） |
| `tools/list` 返回 0 个 | 服务未启 MCP 路由 | 确认 PSW 服务正常 + URL 是 `/api/v1/context/mcp`（不带 `/psw`） |
| 登录返回 401 | `ADMIN_ACCOUNT` / `ADMIN_PASSWORD` 错 | 重新向运维要密码；更新 `psw.env` |
| `ECONNREFUSED` 本地报错 | `opencode.jsonc` 的 `url` 错 | 检查 url 字段；参考 §5.4.1 |
| 想看 token 过期时间 | `cat ~/.config/opencode/mcp/psw/psw-cache.json` 看 `expires_at` | — |
| 强制重置 token | `rm ~/.config/opencode/mcp/psw/psw-cache.json` 后重新触发 PSW 模式 | — |
| 服务器升级后 tools 变了 | 服务端 MCP 工具更新 | 重启 opencode；`tools/list` 重新拉取 |
| 服务器维护 / 临时不可用 | 运维在重启容器 | 等 1-2 分钟；或改用方案 3 本地 fallback（需自己装） |

### 8.5 env 一致性专题（跨方案踩坑重灾区）

> 这一节专门讲**多个 env 之间的字段必须保持一致**的那些坑。
> 完整速查见 [§0.5](#05-env-文件速查所有方案通用),这里只列具体排错方法。

#### 8.5.1 方案 1/2: `ADMIN_PASSWORD` 不一致 → 登录 401

| 错误现象 | `login` 返回 `{"detail":"Invalid credentials"}` 或 `401 Unauthorized` |
| --- | --- |
| 根因 | `server-config/.env` 中的 `ADMIN_PASSWORD` 与 `~/.config/opencode/mcp/psw/psw.env` 中的 `ADMIN_PASSWORD` 不一致 |
| 排错 | ```bash\n# 1. 看服务器端密码(脱敏)\ngrep ^ADMIN_PASSWORD= server-config/.env\n\n# 2. 看客户端密码\ncat ~/.config/opencode/mcp/psw/psw.env | grep ^ADMIN_PASSWORD=\n\n# 3. 校对\ndiff <(grep ^ADMIN_PASSWORD= server-config/.env) \\\n     <(grep ^ADMIN_PASSWORD= ~/.config/opencode/mcp/psw/psw.env)``` |
| 修复 | 让运维重新发密码 → 更新 `psw.env` → `chmod 600` → 删 `psw-cache.json` → 重触发 PSW 模式 |

#### 8.5.2 方案 3/4: `SILVERBULLET_PASSWORD` 不一致 → SB 401

| 错误现象 | PSW 进程启动后日志报 `SILVERBULLET ping failed` 或 `401 Unauthorized` 调 SB |
| --- | --- |
| 根因 | 服务器 `server-config/.env.sb-only` 与本地 `psw-main/.env` 中的 `SILVERBULLET_PASSWORD` 不一致 |
| 排错 | ```bash\n# 服务器端\ngrep ^SILVERBULLET_PASSWORD= server-config/.env.sb-only\n\n# 本地端\ngrep ^SILVERBULLET_PASSWORD= psw-main/.env\n\n# 校对\ndiff <(grep ^SILVERBULLET_PASSWORD= server-config/.env.sb-only) \\\n     <(grep ^SILVERBULLET_PASSWORD= psw-main/.env)``` |
| 修复 | 重新生成 SB 密码 → 同步两端 `.env` → 重启本地 PSW 进程 |

#### 8.5.3 方案 4: `psw-main/.env` 和 `psw.env` 的 `ADMIN_PASSWORD` 不一致 → 本地登录 401

| 错误现象 | 本地 uvicorn 起来了,但 opencode 调 `psw_login` 返回 401 |
| --- | --- |
| 根因 | `psw-main/.env` 中 `ADMIN_PASSWORD` 与 `~/.config/opencode/mcp/psw/psw.env` 中 `ADMIN_PASSWORD` 不一致(都在本机,应该一样) |
| 排错 | ```bash\ndiff <(grep ^ADMIN_PASSWORD= psw-main/.env) \\\n     <(grep ^ADMIN_PASSWORD= ~/.config/opencode/mcp/psw/psw.env)``` |
| 修复 | 把两端改为同一个值;**无需重启 uvicorn**(改 psw-main/.env 后才需要) |

#### 8.5.4 方案 5: 运维改密码但客户端没更新

| 错误现象 | 之前能登录,突然 `401 Unauthorized` |
| --- | --- |
| 根因 | 运维侧 `ADMIN_PASSWORD` 已改(轮换密钥),但你 `psw.env` 没更新 |
| 排错 | 联系运维确认密码是否轮换过 |
| 修复 | 更新 `psw.env` 中 `ADMIN_PASSWORD` → `chmod 600` → 删 `psw-cache.json` → 重新触发 |

#### 8.5.5 改了 `psw.env` 但没生效?

| 错误现象 | 改了 `psw.env` 的 URL/密码,调工具仍用旧值 |
| --- | --- |
| 根因 | `psw-cache.json` 缓存了旧 token |
| 修复 | ```bash\nrm -f ~/.config/opencode/mcp/psw/psw-cache.json\n# 重新触发 PSW 模式 → SDK 自动重读 psw.env + 重调 login``` |

#### 8.5.6 改了 `server-config/.env` 但容器里还是旧值

| 错误现象 | `docker exec psw env | grep ADMIN_PASSWORD` 显示旧值 |
| --- | --- |
| 根因 | 容器启动时一次性加载 `.env`,运行期改文件不生效 |
| 修复 | ```bash\ncd server-config/\ndocker compose restart <service>  # 单服务重启\n# 或\ndocker compose down && docker compose up -d  # 全部重启(慎用)``` |

#### 8.5.7 改了 `psw-main/.env` 但 stdio server 仍用旧值

| 错误现象 | 改了 `psw-main/.env` 后,`pgrep -f mcp_stdio_server` 的进程仍是旧的 |
| --- | --- |
| 根因 | stdio server 启动时一次性加载 `.env`,运行期改不生效 |
| 修复 | ```bash\npkill -f mcp_stdio_server\n# opencode 会自动重启 stdio 进程(读最新 .env)``` |

---

## 9. 详细参考链接

按主题展开：

### 设计 / 接口文档
- [PSW 设计文档](./docx/PSW_DESIGN.md) — 架构 / 存储 / API / 安全 / 部署 / 测试
- [MCP 接口文档](./docx/MCP_API_DOCS.md) — 4 个工具的完整 schema + 调用示例

### 服务器部署（按方案）
- [server-config/README.md](./server-config/README.md) — 3 方案索引
- [server-config/README.full.md](./server-config/README.full.md) — 方案 1 完整版（PSW+SB+Redis）
- [server-config/README.lite.md](./server-config/README.lite.md) — 方案 2 轻量版（PSW+SB）
- [server-config/README.sb-only.md](./server-config/README.sb-only.md) — 方案 3&4 SB 单独部署
- [server-config/Dockerfile](./server-config/Dockerfile) — 镜像构建（3 个方案共用）
- [server-config/docker-compose.full.yml](./server-config/docker-compose.full.yml) — 方案 1 编排
- [server-config/docker-compose.lite.yml](./server-config/docker-compose.lite.yml) — 方案 2 编排
- [server-config/docker-compose.sb-only.yml](./server-config/docker-compose.sb-only.yml) — 方案 3&4 编排
- [server-config/.env.full.example](./server-config/.env.full.example) — 方案 1 环境变量
- [server-config/.env.lite.example](./server-config/.env.lite.example) — 方案 2 环境变量
- [server-config/.env.sb-only.example](./server-config/.env.sb-only.example) — 方案 3&4 环境变量

### 客户端接入（按方案）
- [§5 方案 5 客户端接入](./INSTALL.md#5-方案-5运维已部署客户端零服务器操作仅配-skill) — 运维已部署，仅配 skill（本文档）
- [skills-config/psw-mcp-remote-setup.md](./skills-config/psw-mcp-remote-setup.md) — 远程模式本地化（含方案 1/2/4/5 通用远程配置）
- [skills-config/psw-mcp-local-setup.md](./skills-config/psw-mcp-local-setup.md) — 本地 stdio 模式配置（方案 3）

### 本地开发
- [psw-main/.env.example](./psw-main/.env.example) — 本地环境变量
- [psw-main/pyproject.toml](./psw-main/pyproject.toml) — Python 依赖
- [psw-main/requirements.txt](./psw-main/requirements.txt) — pip 依赖列表

### opencode skill 配置
- [skills-config/psw-mcp-coding-guidelines.md](./skills-config/psw-mcp-coding-guidelines.md) — 编排规范（A/B/C + 强约束段）
- [skills-config/psw-mcp-remote-setup.md](./skills-config/psw-mcp-remote-setup.md) — 远程模式本地化
- [skills-config/psw-mcp-local-setup.md](./skills-config/psw-mcp-local-setup.md) — 本地模式本地化

### 全局 skill 源
- `~/.config/opencode/skills/psw-mcp/SKILL.md` — 总入口
- `~/.config/opencode/skills/psw-mcp/remote/SKILL.md` — 远程模式全局版
- `~/.config/opencode/skills/psw-mcp/local/SKILL.md` — 本地模式全局版

---

> 📌 **本文档版本**：`v4.2.0`（统一 env 配置提示：新增 §0.5 速查 + §8.5 一致性专题）
> **最后更新**：2026-06-17
> **反馈**：发现错误或缺失请直接修改本文档或对应专项文档。
