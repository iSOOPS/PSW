# PSW（Power Strip Wheels）

> **PSW** = **P**ower **S**trip **W**heels（插线板轮子）
> 一个面向 AI Agent 的"上下文供给平台"——基于 FastAPI + MCP 协议 + Silverbullet 知识库，提供 MD 文档的查询/写入/删除能力，作为 Agent 在多项目、多租户场景下的统一上下文层。
>
> **当前版本**：`v3.0.1`（MCP 工具集从 28 个精简为 4 个，详见 `docx/MCP_API_DOCS.md` 与 `docx/PSW_DESIGN.md`；v3.0.1 为清理 + 漏洞修复 + 文档同步版本）

## 项目结构

```
PSW/
├── README.md                # 本文件：项目总入口
├── INSTALL.md               # 安装、配置、opencode 接入使用手册
├── QUICKSTART.md            # 3 张快速开始卡片（远程 / 本地 / 服务器）
│
├── docx/                    # 项目说明文档（仅此一处保留）
│   ├── MCP_API_DOCS.md      # MCP 接口文档（v3.0，4 个工具的完整 schema）
│   └── PSW_DESIGN.md        # PSW 项目设计文档（架构 / 存储 / API / 安全 / 部署）
│
├── server-config/           # 服务器部署配置（按 4 方案拆分）
│   ├── README.md            # 3 方案索引
│   ├── README.full.md       # 方案 1 详细：PSW + Silverbullet + Redis
│   ├── README.lite.md       # 方案 2 详细：PSW + Silverbullet
│   ├── README.sb-only.md    # 方案 3 & 4 详细：仅 Silverbullet
│   ├── Dockerfile           # 镜像构建（3 方案共用）
│   ├── docker-compose.full.yml   # 方案 1 编排
│   ├── docker-compose.lite.yml   # 方案 2 编排
│   ├── docker-compose.sb-only.yml # 方案 3 & 4 编排
│   ├── .env.full.example    # 方案 1 环境变量
│   ├── .env.lite.example    # 方案 2 环境变量
│   ├── .env.sb-only.example # 方案 3 & 4 环境变量
│   ├── docker-compose.yml   # 弃用索引（指向 3 个拆分文件）
│   └── .env.example         # 弃用索引（指向 3 个拆分文件）
│
├── skills-config/           # skill 本地化指南（PSW 仓库下）
│   ├── psw-mcp-coding-guidelines.md  # PSW 模式 A/B/C 编排规范
│   ├── psw-mcp-local-setup.md        # 本地 stdio 模式配置
│   └── psw-mcp-remote-setup.md       # 远程 HTTP 模式配置
│
├── psw-main/                # PSW 项目核心源码
│   ├── src/psw/             # 应用代码（auth / cache / mcp / routers / services ...）
│   ├── tests/               # pytest 测试
│   ├── static/              # admin.html 管理后台
│   ├── pyproject.toml       # Python 项目元数据 + 依赖
│   ├── requirements.txt     # pip 依赖列表
│   ├── uv.lock              # uv 锁文件
│   ├── pytest.ini           # pytest 配置
│   ├── run_tests.py         # 测试运行脚本
│   └── .env.example         # 本地开发环境变量模板
│
├── .git/                    # git 元数据
├── .gitignore               # git 忽略规则
└── .omo/                    # oh-my-opencode 编排代理工作区（plans / run-continuation / teams）
```

## 阅读路径

按你的角色选入口：

| 你是谁               | 入口文件                                            | 接下来读                                                                                                |
| ----------------- | ----------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| **新用户（想跑起来）**   | [`QUICKSTART.md`](./QUICKSTART.md) → [`INSTALL.md`](./INSTALL.md) § 0 决策树 | 按选定方案号跳到 `INSTALL.md` §1 / §2 / §3 / §4，对应 `server-config/README.{full,lite,sb-only}.md` |
| **AI Agent 开发者** | [`INSTALL.md`](./INSTALL.md) § 6                 | `skills-config/psw-mcp-remote-setup.md` 或 `psw-mcp-local-setup.md` → `skills-config/psw-mcp-coding-guidelines.md` |
| **后端开发者（想改源码）** | [`docx/PSW_DESIGN.md`](./docx/PSW_DESIGN.md)       | `psw-main/src/psw/` 源码                                                                                 |
| **前端 / API 集成方** | [`docx/MCP_API_DOCS.md`](./docx/MCP_API_DOCS.md)   | `docx/PSW_DESIGN.md` § 5 API 接口设计                                                                       |
| **运维 / 部署方**      | `server-config/README.md`（3 方案索引）              | 选方案：1 完整 → `server-config/README.full.md` / 2 轻量 → `README.lite.md` / 3&4 → `README.sb-only.md` |

## 核心能力（一句话版）

- **4 个 MCP 工具**：`login` / `md_query` / `md_delete` / `md_upsert`
- **两种接入模式**：远程 HTTP（`POST /api/v1/context/mcp`）+ 本地 stdio（`python -m psw.mcp_stdio_server`）
- **4 种部署 + 接入方案**：
  - **方案 1**：服务器 PSW + Silverbullet + Redis 完整版（高 QPS / 分布式）
  - **方案 2**：服务器 PSW + Silverbullet 轻量版（个人/小团队）
  - **方案 3**：服务器 Silverbullet + 本地 stdio PSW（出差/离线）
  - **方案 4**：服务器 Silverbullet + 本地 HTTP PSW（改源码调试）
  - 详见 [`INSTALL.md`](./INSTALL.md) § 0 决策树
- **三种 MD 文档 scope**：`project` / `shared` / `system`
- **存储后端**：Silverbullet（必选）+ Redis（可选，自动降级到 SB 文件缓存）
- **鉴权**：JWT（HS256） + Owner / Member 角色
- **管理后台**：`static/admin.html`（由 `ADMIN_UI_ENABLED` 控制）

## 关键技术栈

- Python 3.10+ / FastAPI 0.109+ / Uvicorn
- **mcp (Python SDK) 1.0+**：stdio MCP server
- **LangChain**（v3.0 新增）：`langchain-core` / `langchain-anthropic` / `langchain-openai`，统一 LLM 抽象 + Token 计量
- Silverbullet（外部容器，存储 + 文档库）
- Redis（可选缓存）
- pydantic v2 / PyJWT / bcrypt / httpx

## 仓库约定

- **源码**：`psw-main/src/psw/...` 下的相对路径引用必须带 `psw-main/` 前缀
- **凭据 / token 缓存**：永远不进仓库，路径固定在 `~/.config/opencode/mcp/psw/`
- **环境变量模板**：本地开发用 `psw-main/.env.example`；服务器部署用 `server-config/.env.example`
- **docker 镜像**：`harbor.nnkcy.com/library/psw:latest`（见 `server-config/Dockerfile`）
- **agent 工作区**：`<project>/.omo/` 仅由 oh-my-opencode 插件维护，**不要**手动改

## 相关链接

- PSW 设计文档：[`docx/PSW_DESIGN.md`](./docx/PSW_DESIGN.md)
- MCP 接口文档：[`docx/MCP_API_DOCS.md`](./docx/MCP_API_DOCS.md)
- 快速开始卡片：[`QUICKSTART.md`](./QUICKSTART.md)
- 安装手册：[`INSTALL.md`](./INSTALL.md)
- 服务器部署指南：`server-config/README.md`
- Skill 本地化指南目录：[`skills-config/`](./skills-config/)
- 全局 skill 源：`~/.config/opencode/skills/psw-mcp/`

---

> 📌 **本 README 是项目总入口**，具体细节请按上方"阅读路径"进入对应专项文档。
> 文档之间互相引用但**不重复内容**——一处更新，其他文档通过链接跳转。