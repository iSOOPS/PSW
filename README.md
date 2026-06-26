# PSW（Power Strip Wheels）

> **PSW** = **P**ower **S**trip **W**heels（插线板轮子）
> 一个面向 AI Agent 的"上下文供给平台"——基于 FastAPI + MCP 协议 + Silverbullet 知识库，提供 MD 文档的查询/写入/删除能力，作为 Agent 在多项目、多租户场景下的统一上下文层。
>
> **当前版本**：`v3.1.0`

## 阅读路径

### 项目阅读
- [设计文档](./docx/PSW_DESIGN.md) — 架构、存储、API、安全设计
- [MCP 接口文档](./docx/MCP_API_DOCS.md) — 3 个 MCP 工具的完整 schema
- [环境配置说明](./docx/ENVIRONMENT.md) — 开发环境搭建

### 安装
- [安装手册](./docx/INSTALL.md) — 部署方案决策树、env 配置、opencode 接入

### 卸载
- [卸载手册](./docx/UNINSTALL.md) — 清理流程、副作用清单、验证步骤

### 仓库地址
- GitHub: https://github.com/iSOOPS/PSW.git

## 核心能力（一句话版）

- **3 个 MCP 工具**：`md_query` / `md_delete` / `md_upsert`（apiKey 鉴权，无需 login）
- **两种接入模式**：远程 HTTP（`POST /api/v1/context/mcp`）+ 本地 stdio（`python -m psw.mcp_stdio_server`）
- **4 种部署 + 接入方案**：
  - **方案 1**：服务器 PSW + Silverbullet + Redis 完整版（高 QPS / 分布式）
  - **方案 2**：服务器 PSW + Silverbullet 轻量版（个人/小团队）
  - **方案 3**：服务器 Silverbullet + 本地 stdio PSW（出差/离线）
  - **方案 4**：服务器 Silverbullet + 本地 HTTP PSW（改源码调试）
  - 详见 [安装手册](./docx/INSTALL.md) 决策树
- **三种 MD 文档 scope**：`project` / `shared` / `system`
- **存储后端**：Silverbullet（必选）+ Redis（可选，自动降级到 SB 文件缓存）
- **鉴权**：apiKey header（`apiKey: <key>`）+ Owner / Member 角色
- **管理后台**：`static/管理后台`（由 `ADMIN_UI_ENABLED` 控制）

## 关键技术栈

- Python 3.10+ / FastAPI 0.109+ / Uvicorn
- **mcp (Python SDK) 1.0+**：stdio MCP server
- **LangChain**：`langchain-core` / `langchain-anthropic` / `langchain-openai`，统一 LLM 抽象 + Token 计量
- Silverbullet（外部容器，存储 + 文档库）
- Redis（可选缓存）
- pydantic v2 / httpx

## 仓库约定

- **源码**：`psw-main/src/psw/...` 下的相对路径引用必须带 `psw-main/` 前缀
- **凭据 / apiKey 缓存**：永远不进仓库，路径固定在 `~/.config/opencode/mcp/psw/`
- **环境变量模板**：统一使用 `psw-main/.env.example` 作为模板，详见 [安装手册](./docx/INSTALL.md) 的 env 决策树
- **docker 镜像**：`harbor.nnkcy.com/library/psw:latest`（见 `server-config/Dockerfile`）
- **agent 工作区**：`<project>/.omo/` 仅由 oh-my-opencode 插件维护，**不要**手动改

## 相关链接

- PSW 设计文档：[docx/PSW_DESIGN.md](./docx/PSW_DESIGN.md)
- MCP 接口文档：[docx/MCP_API_DOCS.md](./docx/MCP_API_DOCS.md)
- 环境配置说明：[docx/ENVIRONMENT.md](./docx/ENVIRONMENT.md)
- 安装手册：[docx/INSTALL.md](./docx/INSTALL.md)
- 卸载手册：[docx/UNINSTALL.md](./docx/UNINSTALL.md)
- 服务器部署指南：`server-config/README.md`
- Skill 本地化指南目录：[skills-config/](./skills-config/)

---

> 📌 **本 README 是项目总入口**，具体细节请按上方"阅读路径"进入对应专项文档。
