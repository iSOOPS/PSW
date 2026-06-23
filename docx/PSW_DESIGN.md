# power_strip_wheels 设计文档

> **文档定位**：本文档是 PSW **架构 / 设计 / 实现** 的完整说明，包含系统架构、存储设计、API 接口设计、中间件、安全、测试体系。
> **配套文档**：
> - MCP 协议层接口（4 工具 schema / 协议细节）→ [`MCP_API_DOCS.md`](./MCP_API_DOCS.md)
> - 安装 / 部署 / opencode 接入 → [`../INSTALL.md`](../INSTALL.md)
> - 服务器部署 → [`../server-config/README.md`](../server-config/README.md)
> - 源码根目录 → [`../psw-main/src/psw/`](../psw-main/src/psw/)
>
> **读者画像**：
> - 🏗️ **架构师 / Tech Lead**：要理解整体设计权衡 → 看 § 1-4（概述 / 架构 / 存储 / 缓存）
> - 🛠️ **后端开发者**：要改源码 → 看 § 5 API + § 10 代码架构 + § 14 实现偏差
> - 🔒 **安全 / 运维**：要部署上线 → 看 § 6 中间件 + § 7 部署 + § 8 安全 + § 9 错误处理
> - 🧪 **测试 / QA**：要写测试 → 看 § 12 测试体系

---

## 变更记录

> **版本**: 3.0.1（清理 + 漏洞修复 + 文档同步）
> **更新日期**: 2026-06-15
> **更新说明**: 本次在 v3.0 重构基础上做"清理 + 漏洞修复"：
> 1. **🔴 严重安全修复**：`POST /api/v1/auth/login` 响应**不再返回** `user.password`（bcrypt 哈希）—— 旧版本会让客户端拿到哈希离线爆破。客户端如需重置请走专门接口。
> 2. **🔴 stdio 模式崩溃修复**：`config.py::validate_secret_key()` 的所有错误/警告 `print(...)` 改用 `file=sys.stderr` —— stdio MCP 模式下 stdout 是 JSON-RPC 流，banner 字符串会污染 initialize 响应导致协议层崩溃。
> 3. **P1 修复 `schemas/service.py`**：`service_type` 范围 `ge=0, le=1` → `ge=0, le=2` —— 前端现可创建 `SILVERBULLET(2)` 类型服务（与 `ServiceType.SILVERBULLET = 2` 常量对齐）。
> 4. **P1 修复 `services/project_service.py::is_project_member`**：`record.get("is_public") is True` → `record.get("is_public")` —— 兼容历史 JSON 中的 `1` / `"true"`。
> 5. **P1 修复 `mcp/server.py::INITIALIZED_CLIENTS` 内存泄漏**：原 `set` 永不清空；改为 `Dict[client_id, last_seen_at]`，复用 `_periodic_cleanup_task` 按 `SSE_SESSION_TTL_SECONDS` 过期清理。
> 6. **🧹 死代码清理**：
>    - `services/silverbullet_service.py`：删除 `import zlib` + `self.compress_threshold` 字段 + `_compress_gzip` 静态方法（gzip 修复后的残留）。
>    - `routers/silverbullet.py::write_file`：移除误导性 `compressed=is_large` 字段（实际不压缩）→ 恒为 `False`。
>    - `cache/redis_cache.py`：删除 `set_data/get_data/delete_data` 通用方法 + `_redis_cache` 全局单例 + `get_redis_cache()` 函数（全代码库无人调用）。
>    - `config.py`：删除 5 个 `CACHE_*_PREFIX` 死常量 + `CACHE_DATA_TTL` + `CACHE_NULL_TTL`（缓存空值防护未实现）。
>    - `repositories/silverbullet_repository.py::delete()`：删除 `return True` 之后 9 行不可达代码。
> 7. **P2 修复 `Keyword.weight` 模型不一致**：模型 docstring 写 `0.0-1.0`，设计文档说 `0.0-10.0`，代码无限制 —— 现统一为 `Field(default=1.0, ge=0.0, le=10.0)`，docstring 同步。
> 8. **版本号统一**：`pyproject.toml` / `src/psw/__init__.py` / `Settings.APP_VERSION` 全部对齐到 `3.0.1`（之前 `1.0.0` 滞后于 MCP 协议层 `SERVER_VERSION=3.0.0`）。
>
> **历史版本**:
> - 1.0.0 (2026-04-08): 初始版本
> - 1.1.0 (2026-04-14): 新增 Silverbullet 集成
> - 1.2.0 (2026-04-26): 新增 project_context 模块
> - 2.0.0 (2026-05-06): 全面更新（文档管理、中间件、异常体系、输入清洗、密码管理、MCP 工具集、测试体系、服务模型重构、配置重构、部署配置更新）
> - 2.1.0 (2026-06-10): 存储从 SQLAlchemy/PostgreSQL 重构为 SilverBullet JSON 文件存储；启动强制依赖 Silverbullet；MCP 工具集大幅扩展；MCP 端点支持 SSE；新增管理后台静态 UI；新增 `abilities` 字段但未接入业务；服务类型新增 `SILVERBULLET(2)`
> - 2.1.1 (2026-06-10): 清理与加固（去除 `must_change_password`、修复 DocumentService 列表 N+1、Repository 写操作加入文件锁、`_require_user` 改为 async、Silverbullet path 走 `Sanitizer.clean_path` 清洗、移除 `python-jose` / `passlib` 未使用依赖、删除 `auth_storage_silverbullet.py` + Sanitizer dead code、新增 83 个测试）
> - 2.1.2 (2026-06-10): stdio MCP 直连模式（新增 `psw.mcp_stdio_server` 90 行；`mcp` Python SDK 1.27 加入依赖；8 个 stdio 端到端测试；总测试数 91）
> - **3.0.0 (2026-06-14)**: **MD 子模块化 + LangChain LLM 抽象 + 三层 scope 文件管理**：MCP 工具集从 28 精简到 4；`project_context/` 重构为 `mcp/` + `mcp/md/` 子包；`shared/` 删除迁入 `core/`；`utils/` 删除迁入 `core/`；`endpoint.py` 路由删除；`routers/silverbullet.py` 实际仍挂载；新增 `keyword` / `llm_admin` / `file_management` / `system_files` 4 个路由 + `env_writer` 工具；`Silverbullet gzip 压缩已禁用`（修复服务端不解压 bug）；MD 文档管理（`document_service`）实现 `scope/project|shared|system` 三层分类；`manifest_service` 新增 `file_type` 字段；`env_writer` 实现原子 .env 读写（admin 改 LLM 配置用）；新增 LangChain 三个依赖 + LangChain 适配层（自动 token 计量到 `LLMUsageLog`）。

---

## 1. 项目概述

### 1.1 项目简介

| 项目   | 内容                         |
| ---- | -------------------------- |
| 项目名称 | power_strip_wheels (psw) |
| 中文含义 | 插线板轮子                      |
| 项目类型 | FastAPI RESTful API + MCP 服务（**v3.0**：双模式 MCP —— HTTP/SSE 远程 + stdio 本地直连） |
| 部署方式 | Docker Swarm（HTTP 服务）/ MCP 客户端本地 spawn（stdio） |
| 服务名称 | psw (原名 app_psw)           |
| 当前版本 | `3.0.1`（`pyproject.toml` / `Settings.APP_VERSION` / `psw.__version__` 一致）；MCP server 内部版本 `psw-mcp 3.0.0` |

### 1.2 核心功能

本项目是一个多租户、多项目组、多服务管理的权限与接口调度平台，主要功能包括：

1. **超管用户管理** - 超级管理员登录，对普通用户进行增删改查管理（账号、密码、用户名为必填项）
2. **普通用户鉴权** - 普通用户登录鉴权，支持 JWT Token，Token 写入多后端缓存
3. **多项目组管理** - 普通用户可创建项目组（支持中文/英文名称、公开/私有），并可加入他人创建的公开项目
4. **项目组多服务管理** - 每个项目组可包含多个服务（支持类型和能力区分）
   - 服务类型：`markdown(0)` / `memory(1)` / `silverbullet(2)`（整数枚举）
   - 服务能力：`abilities` JSON 数组（当前为存储字段，业务层未消费）
5. **文档管理** - 服务下的文档管理（Document 元信息 + DocumentContent 内容分表存储）
6. **服务文件操作** - `silverbullet(2)` 类型服务支持文件列表/读取/写入/删除（含大小限制、动态超时）
7. **清单/接口管理** - 服务下的清单（manifest，支持 `project / shared / system` 三层分类）及其第三方接口（endpoint）配置（**注意：`endpoint.py` 路由已下线**，业务改用 MCP `md_*` 工具）
8. **Silverbullet 集成** - 进程内银弹笔记系统集成（HTTP + Cookie 认证 + 自动重认证 + 401/403 触发即时重认证 + gzip 压缩已禁用）
9. **MCP 项目上下文检索** - Agent 通过 MCP JSON-RPC 2.0 协议调用，支持直接 HTTP 与 SSE 长连接两种传输模式
10. **MCP 4 个核心工具（v3.0 重构）** - `login + md_query + md_delete + md_upsert`，与 `tools.py::MCP_TOOLS` 一致。旧 22 个业务 CRUD 工具已下线 → REST API + admin.html 接管。
11. **MD 文件管理** - 按 `scope (project|shared|system)` 三层分类，支持 `/api/v1/files` 路由 + owner 权限判定 + scope 写权限策略
12. **系统底层数据文件管理** - `/api/v1/system-files`（admin 专属），白名单 + JSON 解析校验 + 原子写回
13. **关键词管理** - `/api/v1/keywords`，两级作用域（global 全局共享 + service 服务级覆盖），喂给 LLM prompt 用
14. **LLM 管理** - `/api/v1/admin/llm/*`（admin 专属），支持 LLM 配置读/写（写回 .env + 立即生效）+ Token 用量统计 + 连通性测试
15. **管理后台 UI** - 静态 HTML 页面 `static/admin.html`（通过 `ADMIN_UI_ENABLED` 控制启用）
16. **stdio MCP 直连（持续支持）** - `psw.mcp_stdio_server` 入口，MCP 客户端以 `type:local` 模式直接 spawn，无需 uvicorn/HTTP 桥接，零端口冲突，进程跟随客户端会话生命周期

### 1.3 技术栈（以 `pyproject.toml` 实际依赖为准）

| 组件           | 版本           | 用途                |
| ------------ | ------------ | ----------------- |
| Python       | 3.10+        | 开发语言              |
| FastAPI      | 0.109+       | Web 框架            |
| Uvicorn      | 0.27+        | ASGI 服务器         |
| **mcp (Python SDK)** | **1.0+** (实测 1.27) | stdio MCP server（MCP 客户端本地直连） |
| SilverBullet | （独立容器 `base_silverbullet:3000`） | 数据存储 + 文档库 |
| Redis        | 5.0+ (client) | Token/用户缓存（可选，未配置时降级 SilverBullet 备份）   |
| Pydantic     | 2.5+         | 数据验证              |
| pydantic-settings | 2.1+    | 配置管理（支持 .env）    |
| PyJWT        | 2.8+         | JWT 认证（直接用 `jwt` 包，未走 `python-jose`） |
| bcrypt       | 4.1+         | 密码加密              |
| httpx        | 0.26+        | HTTP 客户端（异步）      |
| **langchain-core** | **0.3+** | **v3.0 新增**：LLM 抽象层（BaseChatModel） |
| **langchain-anthropic** | **0.2+** | **v3.0 新增**：ChatAnthropic 适配 |
| **langchain-openai** | **0.2+** | **v3.0 新增**：ChatOpenAI + OpenAI-compatible 适配 |
| pytest       | 7.4+         | 测试框架（dev 依赖）      |
| Docker       | latest       | 容器化               |
| Docker Swarm | latest       | 编排部署              |

> **v3.0 新增依赖**：`langchain-core` + `langchain-anthropic` + `langchain-openai`（替代旧 `mcp/llm.py` 的直 HTTP 客户端）。
> **代码 vs 依赖声明的差异**：`requirements.txt` 与 `pyproject.toml` v2.1.1 已移除 `python-jose` / `passlib`（v3.0 维持此状态）。

---

## 2. 系统架构

### 2.1 目录结构（v3.0 实际代码）

```
psw/
├── main.py                 # （项目根未实现，统一在 src/ 下）
├── config.py               # （项目根未实现，统一在 src/ 下）
├── requirements.txt        # Python 依赖（v3.0 含 langchain-*）
├── pyproject.toml          # PEP 621 包配置 + 工具配置（v3.0 含 langchain-*）
├── Dockerfile              # Docker 镜像构建
├── docker-compose.yml      # Docker Swarm 部署配置
├── docker-compose.local.yml# 本地开发配置（Redis + Silverbullet）
├── .env                    # 本地环境变量（不提交）
├── static/                 # 静态资源（管理后台 UI）
│   └── admin.html
├── src/
│   └── psw/                # 主包（PyPI 名称：psw）
│       ├── __init__.py
│       ├── main.py                 # FastAPI 应用入口（实际执行入口）
│       ├── config.py               # pydantic-settings 配置
│       ├── auth/                   # 认证鉴权
│       │   ├── __init__.py
│       │   ├── jwt_handler.py      # JWT 编解码（直接用 PyJWT）
│       │   └── dependencies.py     # 依赖注入：get_current_user / get_current_superuser
│       ├── cache/                  # 多后端缓存层
│       │   ├── __init__.py
│       │   ├── redis_cache.py      # Redis 后端 + CacheManager 统一门面
│       │   └── silverbullet_cache.py # Silverbullet 后备缓存
│       ├── middleware/             # 中间件 + 异常体系
│       │   ├── __init__.py
│       │   ├── ip_filter.py        # IP 过滤（中国大陆 + 私网 + 链路本地）
│       │   ├── logging.py          # 请求日志（含 request_id 注入）
│       │   └── exception_handler.py# 全局异常处理（异常类已迁到 core/）
│       ├── core/                   # 系统级核心模块（v3.0 取代 shared/ + utils/）
│       │   ├── __init__.py         # re-export AppError + Sanitizer
│       │   ├── exceptions.py       # AppError 异常体系（从 middleware/ 迁出）
│       │   └── sanitizers.py       # 输入清洗（从 utils/sanitizer.py 迁入）
│       ├── models/                 # Pydantic 数据模型
│       │   ├── __init__.py
│       │   └── silverbullet_models.py  # User/Project/Service/Manifest/Document/DocumentContent/LLMUsageLog/Keyword
│       ├── repositories/           # Repository 层（基于 SilverBullet JSON）
│       │   ├── __init__.py
│       │   ├── silverbullet_repository.py # 通用基类（缓存 + 锁 + CRUD + filter）
│       │   └── repositories.py    # 9 个实体仓库（User/Project/UserProject/Service/Manifest/Document/DocumentContent/LLMUsageLog/Keyword）
│       ├── routers/                # FastAPI 路由（v3.0 共 12 个）
│       │   ├── __init__.py         # 总挂载（`/api/v1` 前缀）
│       │   ├── admin.py            # 超管路由（CRUD 用户）
│       │   ├── auth.py             # 认证路由（login/logout/me/change-password）
│       │   ├── project.py          # 项目组路由
│       │   ├── service.py          # 服务路由 + 服务内文件操作（`/services/{id}/files`）
│       │   ├── manifest.py         # 清单路由（v3.0 新增 file_type 字段）
│       │   ├── document.py         # 文档路由（v3.0 新增 `/documents/simulate-llm` 端点）
│       │   ├── silverbullet.py     # 全局银子弹文件管理（**v3.0 仍挂载**，与 v2.1.x 描述的"已弃用"不符）
│       │   ├── keyword.py          # v3.0 新增：关键词管理
│       │   ├── llm_admin.py        # v3.0 新增：LLM 管理（配置/统计/测试）
│       │   ├── file_management.py  # v3.0 新增：MD 文件管理（按 scope 三层分类）
│       │   ├── system_files.py     # v3.0 新增：系统底层 JSON 文件管理
│       │   └── env_writer.py       # v3.0 新增：.env 原子读写工具（被 llm_admin 调用）
│       ├── services/               # 业务逻辑层（v3.0 共 7 个文件，删除 endpoint_service.py 与 auth_storage_silverbullet.py）
│       │   ├── __init__.py
│       │   ├── user_service.py     # 含密码强度校验
│       │   ├── project_service.py  # 含 N+1 优化
│       │   ├── service_service.py
│       │   ├── document_service.py # 元信息+内容分表 + 三层 scope 写入
│       │   ├── manifest_service.py # v3.0 新增 file_type 字段
│       │   ├── silverbullet_service.py # Silverbullet HTTP 客户端（gzip 已禁用）
│       │   └── system_files_service.py # v3.0 新增：白名单 + JSON 校验
│       ├── schemas/                # Pydantic 请求/响应模型（v3.0 共 9 个文件）
│       │   ├── __init__.py
│       │   ├── user.py / project.py / service.py / manifest.py / document.py
│       │   ├── silverbullet.py
│       │   ├── keyword.py          # v3.0 新增
│       │   ├── llm.py              # v3.0 新增：LLM 管理 schema + DocumentOrganize
│       │   └── system_files.py     # v3.0 新增
│       └── mcp/                    # **v3.0 取代原 project_context/**：MCP 协议层 + 接口能力模块
│           ├── __init__.py         # re-export context_router / MCP_TOOLS / call_tool / LLMClient 等
│           ├── server.py           # MCP 2024-11-05 协议层：JSON-RPC 2.0 + SSE + 鉴权注入 + TTL/限流（server version 3.0.0）
│           ├── tools.py            # 工具注册 + 分发器（**v3.0：仅 4 个工具**）
│           ├── llm_controller.py   # v3.0 新增：统一 LLM 客户端（LangChain 抽象 + Token 计量）
│           ├── llm.py              # 兼容层（re-export llm_controller）
│           ├── keywords.py         # v3.0 新增：关键词管理（global/service 两级作用域）
│           └── md/                 # **v3.0 新增**：MD 文件管理子模块
│               ├── __init__.py
│               ├── path_parser.py  # 路径解析（"project/service/manifest" 三级）
│               ├── matcher.py      # 相似度算法（Jaccard + Levenshtein）
│               ├── retriever.py    # [检索步骤] 共享执行器
│               └── operations.py   # [执行步骤] MDQuery / MDUpsert / MDDelete
│       └── mcp_stdio_server.py     # stdio 直连模式 MCP server（MCP 客户端 type:local 用）
├── tests/                 # 11 个测试子目录（v3.0）
│   ├── conftest.py                 # tmp_data_dir + tmp_silverbullet_cache_dir 隔离夹具
│   ├── test_auth/                  # JWT 编解码
│   ├── test_middleware/            # IP 过滤 + 异常体系
│   ├── test_models/                # Pydantic 模型
│   ├── test_repositories/          # Repository 原子性 + 并发
│   ├── test_schemas/               # Pydantic schema 边界
│   ├── test_services/              # 密码强度
│   ├── test_utils/                 # 输入清洗
│   ├── test_mcp_stdio_server/      # stdio MCP 端到端测试
│   ├── test_mcp_v3/                # **v3.0 新增**：MCP 协议层 + MD query/delete/upsert 集成测试
│   ├── test_md_matcher/            # **v3.0 新增**：相似度算法单元测试
│   └── test_md_service/            # **v3.0 新增**：路径解析单元测试
├── pytest.ini             # asyncio_mode=auto
├── run_tests.py           # 测试便利脚本
├── MCP_API_DOCS.md        # MCP 工具详细说明（v3.0 重写：4 个工具 + mcp/ 结构）
└── PSW_DESIGN.md          # 本文档
```

> **v3.0 关键目录变化**：
> - ❌ 删除：`src/psw/project_context/`（重命名为 `mcp/`）
> - ❌ 删除：`src/psw/utils/sanitizer.py`（迁移到 `core/sanitizers.py`）
> - ❌ 删除：`src/psw/shared/`（合并到 `core/`）
> - ❌ 删除：`src/psw/services/auth_storage_silverbullet.py`
> - ❌ 删除：`src/psw/routers/endpoint.py`（业务改用 MCP `md_*` 工具）
> - ✅ 新增：`src/psw/core/`（统一系统级基础设施）
> - ✅ 新增：`src/psw/mcp/` + `src/psw/mcp/md/`（MCP 协议层 + MD 子模块）
> - ✅ 新增：`src/psw/mcp/llm_controller.py`（LangChain 适配层）
> - ✅ 新增：`src/psw/mcp/keywords.py`（关键词管理）
> - ✅ 新增：`src/psw/routers/{keyword, llm_admin, file_management, system_files, env_writer}.py`
> - ✅ 新增：`src/psw/services/system_files_service.py`

### 2.2 系统分层

```
┌─────────────────────────────────────────────────────────────┐
│                    API Router Layer (v3.0 共 12 个)        │
│  (admin, auth, project, service, document, manifest,       │
│   silverbullet, keyword, llm_admin, file_management,       │
│   system_files + project_context/mcp_router)               │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    Middleware Layer                          │
│  (IP Filter → Request Logging → Global Exception Handler)    │
│  + CORS (FastAPI 内置)                                       │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                     Service Layer (7 个)                    │
│  (user, project, service, document, manifest,                │
│   silverbullet, system_files)                                │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                  Repository Layer (9 个实体仓库)            │
│  (User/Project/UserProject/Service/Manifest/Document/       │
│   DocumentContent/LLMUsageLog/Keyword 仓库)                 │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Cache Layer (可选)                          │
│        CacheManager → RedisCache | SilverBulletCache         │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                  External Storage Layer                     │
│  ┌────────────────────────┐  ┌────────────────────────┐    │
│  │ SilverBullet JSON Files│  │  Silverbullet HTTP API │    │
│  │ (/psw-data/*.json)     │  │  (/.fs, /.ping, /.auth) │    │
│  └────────────────────────┘  └────────────────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

> **重大变更（v3.0）**：
> - **删除** `EndpointService`：第三方接口（endpoint）调用业务由 MCP `md_*` 工具接管
> - **新增** `LLMClient`（基于 LangChain 抽象）：统一 LLM 调用入口
> - **新增** `KeywordService` + `KeywordController`：关键词管理
> - **新增** `SystemFilesService`：admin 专属系统文件管理

### 2.3 数据流

```
HTTP 请求
   │
   ▼
CORS 中间件（FastAPI 内置）
   │
   ▼
IP 过滤中间件（拒非法地区 IP，豁免 /health, /docs, /redoc, /openapi.json）
   │
   ▼
请求日志中间件（注入 X-Request-ID，记录耗时）
   │
   ▼
路由处理函数
   │
   ▼
JWT 鉴权（get_current_user → 验证 Token + Redis/SB 中 Token 仍有效 + 用户 is_active）
   │
   ▼
业务服务（Service 层）
   │
   ▼
仓库（Repository 层 → 读写 SilverBullet JSON 文件）
   │
   ▼
缓存层（按需：Redis 或 SilverBullet 备份）
   │
   ▼
全局异常处理（AppError / HTTPException / Pydantic ValidationError）
   │
   ▼
HTTP 响应（JSON / SSE 流）
```

---

## 3. 存储设计（v2.1.0 重构后 v3.0 持续）

### 3.1 存储架构

**v2.1.0 已重构为 SilverBullet JSON 文件存储**，v3.0 延续：

| 实体            | JSON 文件路径                | 仓库类                |
| ------------- | ------------------------ | ------------------ |
| User          | `/psw-data/users.json`     | `UserRepository`     |
| Project       | `/psw-data/projects.json`  | `ProjectRepository`  |
| UserProject   | `/psw-data/user_projects.json` | `UserProjectRepository` |
| Service       | `/psw-data/services.json`  | `ServiceRepository`  |
| Manifest      | `/psw-data/manifests.json` | `ManifestRepository` |
| Endpoint      | `/psw-data/endpoints.json` | `EndpointRepository` （**数据层保留，但 `endpoint.py` 路由已下线**） |
| Document      | `/psw-data/documents.json` | `DocumentRepository` |
| DocumentContent | `/psw-data/document_contents.json` | `DocumentContentRepository` |
| LLMUsageLog   | `/psw-data/llm_usage_logs.json` | `LLMUsageLogRepository`（v2.1+） |
| Keyword       | `/psw-data/keywords.json` | `KeywordRepository`（v3.0+） |

**数据访问特点**：

1. **进程级单例 + 内存缓存**：相同 `(cls, file_path)` 共享实例（`_REPO_INSTANCES` dict），5 分钟 TTL（`DEFAULT_CACHE_TTL = 300`）
2. **文件级 `asyncio.Lock`**：`add` / `update` / `delete` / `add_many` / `delete_by_filter` 全部在锁内完成读改写，**保证 ID 原子性**（v2.1.1 修复）
3. **ID 自增**：新增记录时遍历所有记录取 `max(id) + 1`（在锁内完成，无并发冲突）
4. **CRUD 操作**：`get_by_id` / `get_all` / `filter_by` / `add` / `update` / `delete` / `filter_in` / `filter_or` / `search` / `ilike` / `delete_by_filter` / `add_many` / `upsert` / `count` / `exists` / `clear` / `get_by_ids`（批量）

### 3.2 Pydantic 数据模型

#### 3.2.1 User

| 字段                   | 类型         | 说明                          | 是否必填 |
| -------------------- | ---------- | --------------------------- | ---- |
| `id`                 | Optional[int] | 主键（自增）                     | 否    |
| `account`            | str        | 登录账号（唯一）                    | 是    |
| `password`           | str        | bcrypt 哈希后的密码（≤255 字符）       | 是    |
| `username`           | Optional[str] | 用户名/昵称（≤128 字符）           | 否    |
| `is_superuser`       | bool       | 是否超管（默认 False）              | 是    |
| `is_active`          | bool       | 是否启用（默认 True）               | 是    |
| `created_at`         | Optional[datetime] | 创建时间（UTC）               | 否    |
| `updated_at`         | Optional[datetime] | 更新时间（UTC）               | 否    |

> **v2.1.1 清理**：移除了 `must_change_password` 与 `password_changed_at` 字段（v2.1.0 中保留但业务未消费）。`User.from_dict` 仍能解析历史 JSON 中的遗留字段（静默忽略），保证旧数据兼容。

#### 3.2.2 Project

| 字段            | 类型             | 说明                | 是否必填 |
| ------------- | -------------- | ----------------- | ---- |
| `id`          | Optional[int]    | 主键                | 否    |
| `name`        | str            | 项目英文名（系统唯一标识）      | 是    |
| `name_cn`     | Optional[str]    | 项目中文名（展示用）        | 否    |
| `description` | Optional[str]    | 项目描述              | 否    |
| `is_public`   | bool           | 是否公开（所有登录用户可见）    | 是    |
| `owner_id`    | int            | 创建者用户 ID          | 是    |
| `created_at`  | Optional[datetime] | 创建时间              | 否    |
| `updated_at`  | Optional[datetime] | 更新时间              | 否    |

#### 3.2.3 UserProject

| 字段           | 类型             | 说明                            | 是否必填 |
| ------------ | -------------- | ----------------------------- | ---- |
| `id`         | Optional[int]    | 主键                            | 否    |
| `user_id`    | int            | 用户 ID                         | 是    |
| `project_id` | int            | 项目 ID                         | 是    |
| `role`       | str            | 角色：`owner` / `member`（默认 member） | 是    |
| `created_at` | Optional[datetime] | 创建时间                          | 否    |

#### 3.2.4 Service

| 字段            | 类型             | 说明                                       | 是否必填 |
| ------------- | -------------- | ---------------------------------------- | ---- |
| `id`          | Optional[int]    | 主键                                       | 否    |
| `name`        | str            | 服务名称（≤128 字符）                            | 是    |
| `description` | Optional[str]    | 服务描述                                     | 否    |
| `service_type` | int           | 服务类型：0=markdown / 1=memory / **2=silverbullet** | 是    |
| `abilities`   | Optional[List[str>] | 服务能力字符串列表（如 `["sisyphus","oracle"]`）         | 否    |
| `project_id`  | int            | 所属项目 ID                                  | 是    |
| `created_at`  | Optional[datetime] | 创建时间                                     | 否    |
| `updated_at`  | Optional[datetime] | 更新时间                                     | 否    |

**服务类型 (service_type) 枚举说明**：

| 值 | 常量                | 说明                 | 支持的功能                          |
| -- | ----------------- | ------------------ | ----------------------------- |
| 0  | `ServiceType.MARKDOWN`   | 文档型服务             | 清单 + 文档管理           |
| 1  | `ServiceType.MEMORY`     | 记忆型服务             | 清单 + 文档管理           |
| 2  | `ServiceType.SILVERBULLET` | Silverbullet 文件服务 | 文件 CRUD + 大小限制（gzip 已禁用） |

> **v3.0.1 修复**：`schemas/service.py` 中 `service_type: int = Field(default=0, ge=0, le=2)` —— 与 `ServiceType.SILVERBULLET = 2` 常量完全对齐，前端可正常创建 `SILVERBULLET(2)` 类型服务。

#### 3.2.5 Document & DocumentContent（v3.0 扩展 scope 三层分类）

| 实体            | 字段                                                                                                                                 | 说明           |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------- | ------------ |
| Document      | `id`, `manifest_id`(Optional, project scope 兼容), `source_path`, `storage_path`, `title`, `tags(List[str])`, `content_id`, **`owner_id`**, **`scope: project\|shared\|system`**, **`file_type`**, **`is_public_read`**, `created_at`, `updated_at` | 文档元信息 + v3.0 MD 文件管理元信息 |
| DocumentContent | `id`, `content`, `created_at`, `updated_at`                                                                                      | 文档内容（分表存储）  |

> **v3.0 关键扩展**：
> - `owner_id`：文档创建者用户 ID（system scope 缺省 0）
> - `scope` / `file_type`：三层分类（`project / shared / system`）
> - `is_public_read`：shared scope 恒为 True；project scope 受 manifest/member 控制；system scope 无关
> - **写权限判定**（`DocumentService._can_write`）：`is_superuser` 始终允许；`scope=system` 仅 admin；`scope=project|shared` 仅 `owner_id == current_user_id`（即"创建者"）或 admin
>
> **兼容**：历史 JSON 缺省字段时按 `scope=project` 处理。

#### 3.2.6 Manifest（v3.0 新增 file_type 字段）

| 字段            | 类型                | 说明                          | 是否必填 |
| ------------- | ----------------- | --------------------------- | ---- |
| `id`          | Optional[int]       | 主键                          | 否    |
| `name`        | str               | 清单名称（≤128 字符）              | 是    |
| `description` | Optional[str]       | 描述                          | 否    |
| `service_id`  | int               | 所属服务 ID                     | 是    |
| `file_path`   | Optional[str]       | 文件路径（≤512 字符）              | 否    |
| `content`     | Optional[str]       | 清单内容（JSON/YAML/纯文本）        | 否    |
| **`file_type`** | str            | **v3.0 新增**：`project`(项目清单, 缺省) / `shared`(共享清单) / `system`(系统清单) | 是 |
| `created_at`  | Optional[datetime]  | 创建时间                        | 否    |
| `updated_at`  | Optional[datetime]  | 更新时间                        | 否    |

> **`file_type` 三类**：
> - `project`: 项目清单（成员可读写，缺省）
> - `shared`: 共享清单（所有登录用户只读，admin 读写）
> - `system`: 系统清单（admin 读写，其他用户只读）
>
> **创建权限**：`shared` / `system` 清单仅 admin 可创建（`routers/manifest.py:88-91` 校验）

#### 3.2.7 Endpoint（路由已下线，模型保留）

| 字段            | 类型                | 说明                                       | 是否必填 |
| ------------- | ----------------- | ---------------------------------------- | ---- |
| `id`          | Optional[int]       | 主键                                       | 否    |
| `name`        | str               | 接口名称（≤128 字符）                            | 是    |
| `description` | Optional[str]       | 描述                                       | 否    |
| `manifest_id` | int               | 所属清单 ID                                  | 是    |
| `url`         | str               | 请求 URL（≤1024 字符）                          | 是    |
| `method`      | str               | HTTP 方法（GET/POST/PUT/DELETE/PATCH，默认 GET） | 是    |
| `headers`     | Optional[Dict]      | 请求头字典                                    | 否    |
| `params`      | Optional[Dict]      | 请求参数字典                                    | 否    |
| `timeout`     | int               | 超时时间（秒，1-300，默认 30）                      | 是    |
| `created_at`  | Optional[datetime]  | 创建时间                                     | 否    |
| `updated_at`  | Optional[datetime]  | 更新时间                                     | 否    |

> **v3.0 变更**：`routers/endpoint.py` 已删除，业务改用 MCP `md_*` 工具。`Endpoint` 数据模型保留（如历史 JSON 中存在），但**前端不再有调用入口**。

#### 3.2.8 LLMUsageLog（v2.1+）

| 字段              | 类型             | 说明                                       |
| --------------- | -------------- | ---------------------------------------- |
| `id`            | Optional[int]    | 主键                                       |
| `timestamp`     | Optional[datetime] | 调用时间（ISO 格式）                            |
| `operation`     | str            | 调用方标记：`md_query_llm_fallback` / `md_upsert_create` / `document_simulate` / `admin_test` 等 |
| `provider`      | str            | `anthropic` / `openai` / `openai-compatible` |
| `model`         | str            | 模型名（如 `MiniMax-M3`）                    |
| `prompt_tokens` | int            | 输入 token                                 |
| `completion_tokens` | int       | 输出 token                                 |
| `total_tokens`  | int            | 总和                                       |
| `user_id`       | Optional[int]    | 触发用户                                    |
| `scope`         | Optional[str]    | 调用上下文范围（`md_query` / `md_upsert` / `md_organize` / `manifest` / `admin`） |
| `scope_id`      | Optional[int]    | 范围对应的 ID                                |
| `duration_ms`   | int            | 耗时（毫秒）                                   |
| `status`        | str            | `ok` / `error`                            |
| `error`         | Optional[str]    | 失败摘要（≤500 字符）                           |

#### 3.2.9 Keyword（v3.0+）

| 字段            | 类型                | 说明                                       | 是否必填 |
| ------------- | ----------------- | ---------------------------------------- | ---- |
| `id`          | Optional[int]       | 主键                                       | 否    |
| `scope`       | str               | `'global'` / `'service'`                  | 是    |
| `service_id`  | Optional[int]       | 当 `scope='service'` 时必填                   | 否    |
| `keyword`     | str               | 关键词文本（小写归一化）                            | 是    |
| `weight`      | float             | 权重 0.0-10.0（Pydantic `Field(ge=0, le=10)` 强制约束）| 否    |
| `category`    | Optional[str]       | 分类标签（如 `'tech'` / `'product'` / `'domain'`） | 否    |
| `description` | Optional[str]       | 关键词说明（喂给 LLM 时作为语义补充）                    | 否    |
| `created_at`  | Optional[datetime]  | 创建时间                                     | 否    |
| `updated_at`  | Optional[datetime]  | 更新时间                                     | 否    |

### 3.3 初始化数据

- 应用启动时通过 `lifespan` 钩子：
  1. 验证 `SECRET_KEY` 强度（拒绝弱密码、< 32 字符告警）
  2. **强依赖检查**：调用 `SilverbulletService.ping()`，失败则 `sys.exit(1)`
  3. 读取 `users.json`（或初始化为空），若超管账号 `admin` 不存在则创建（密码取自 `ADMIN_PASSWORD` 环境变量）
  4. 初始化缓存后端（Redis 优先，失败则 SilverBullet，再失败则无缓存）
  5. 注册 MCP SSE 会话清理后台任务（`mcp.server.start_background_tasks()`）
- **默认超管密码**：`ADMIN_PASSWORD` 环境变量（默认 `QCsszvgMVDubCz7s`）

---

## 4. 缓存设计

### 4.1 多后端缓存架构

`CacheManager` 统一管理两个后端，启动时自动选择：

```
CacheManager.initialize()
  ├─ 尝试连接 Redis（settings.REDIS_URL）
  │   ├─ 成功 → backend = "redis"，后续操作走 Redis
  │   └─ 失败 → 进入 SilverBullet 备份
  ├─ 尝试连接 SilverBullet
  │   ├─ 成功 → backend = "silverbullet"，使用 /.psw-cache/{tokens,users}.json
  │   └─ 失败 → backend = "none"，所有缓存操作静默 no-op
```

### 4.2 缓存键规范

| 键前缀                          | 用途       | 后端实现                |
| ---------------------------- | -------- | ------------------- |
| `psw:token:{user_id}`        | 用户 Token | Redis SETEX / SB 文件 |
| `psw:user:{user_id}`         | 用户信息     | Redis SETEX / SB 文件 |

> **v3.0.1 精简**：原 2.0.0 文档描述的 7 类缓存键（项目/服务/清单/文档/文档内容）全部已下线 —— `config.py` 中 5 个 `CACHE_*_PREFIX` 常量 + `CACHE_DATA_TTL` + `CACHE_NULL_TTL` 全部为死代码。**当前实现仅 2 类缓存键**，业务数据通过 Repository 自带的内存缓存（5 分钟 TTL）兜底。

### 4.3 缓存策略

| 数据类型     | TTL            | 更新策略        |
| -------- | -------------- | ----------- |
| 用户 Token | 24 小时 (86400秒) | 登录时创建，登出时删除 |
| 用户信息     | 1 小时 (3600秒)   | 修改时主动删除     |

### 4.4 缓存穿透防护

- **状态**：v3.0.0 之前设计文档曾声明"对于不存在的数据，缓存空值（NULL），TTL 设置为 5 分钟"
- **v3.0.1 实际**：**未实现**。`CACHE_NULL_TTL` 常量已删除，代码中无任何 NULL 占位逻辑。如未来需要，建议在 `CacheManager.get_*` 方法中添加"miss → 写 NULL 哨兵值"。

---

## 5. API 接口设计（v3.0 全面更新）

### 5.1 路由汇总（v3.0 共 12 个模块）

所有路由通过 `/api/v1` 前缀挂载，标签按域分组：

| 路径前缀                                | 标签         | 模块              | 状态 |
| ----------------------------------- | ---------- | --------------- | ---- |
| `/api/v1/auth`                      | 认证         | `routers/auth.py`  | ✅ |
| `/api/v1/admin`                     | 超管         | `routers/admin.py` | ✅ |
| `/api/v1/admin/llm`                 | LLM管理      | `routers/llm_admin.py` | ✅ v3.0 新增 |
| `/api/v1/projects`                  | 项目组        | `routers/project.py` | ✅ |
| `/api/v1/projects/{id}/services`    | 服务（嵌套）     | `routers/service.py` | ✅ |
| `/api/v1/services/{id}/...`         | 服务（顶层）     | `routers/service.py` | ✅ |
| `/api/v1/services/{id}/files/...`   | 服务内文件操作    | `routers/service.py` | ✅ |
| `/api/v1/services/{id}/documents`   | 文档（嵌套）     | `routers/document.py` | ✅ |
| `/api/v1/documents/{id}`            | 文档（顶层）     | `routers/document.py` | ✅ |
| `/api/v1/documents/simulate-llm`    | 文档结构化提炼    | `routers/document.py` | ✅ v3.0 新增 |
| `/api/v1/services/{id}/manifests`   | 清单（嵌套）     | `routers/manifest.py` | ✅ |
| `/api/v1/manifests/{id}`            | 清单（顶层）     | `routers/manifest.py` | ✅ |
| `/api/v1/silverbullet/...`          | Silverbullet 全局 | `routers/silverbullet.py` | ✅ v3.0 仍挂载 |
| `/api/v1/keywords`                   | 关键词管理      | `routers/keyword.py` | ✅ v3.0 新增 |
| `/api/v1/files`                     | MD 文件管理    | `routers/file_management.py` | ✅ v3.0 新增 |
| `/api/v1/system-files`              | 系统底层文件     | `routers/system_files.py` | ✅ v3.0 新增 |
| `/api/v1/context/...`               | MCP 上下文    | `mcp/server.py`     | ✅ |

> **关键修订（v3.0）**：
> - ❌ **删除** `/api/v1/manifests/{id}/endpoints` + `/api/v1/endpoints/{id}/call`（`endpoint.py` 路由下线，业务改用 MCP `md_*` 工具）
> - ✅ **新增** `/api/v1/admin/llm/{config,stats,test}` + `/api/v1/keywords` + `/api/v1/files` + `/api/v1/system-files` + `/api/v1/documents/simulate-llm`
> - ✅ **仍挂载** `/api/v1/silverbullet/*`（admin 专属全局端点，与 v2.1.x 描述的"已弃用"不符，**实际代码中 `routers/__init__.py:7,23` 仍 `include_router` 此模块**）

### 5.2 认证接口

| 方法   | 路径                       | 认证 | 状态码 | 说明                          |
| ---- | ------------------------ | -- | --- | --------------------------- |
| POST | `/api/v1/auth/login`     | 无  | 200 | 登录，写入缓存 token+user（响应含 user 字段） |
| POST | `/api/v1/auth/logout`    | 必选 | 200 | 登出，删除缓存 token+user         |
| GET  | `/api/v1/auth/me`        | 必选 | 200 | 获取当前用户信息 |
| POST | `/api/v1/auth/change-password` | 必选 | 200 | 修改密码，**复用 `validate_password_strength` 统一强度校验** |

**登录请求体**：

```json
{ "account": "string", "password": "string" }
```

**登录响应**：

```json
{
  "access_token": "jwt...",
  "token_type": "bearer",
  "user": { "id": 1, "account": "admin", "username": "...", "is_superuser": true, "is_active": true }
}
```

**修改密码请求体**：

```json
{ "old_password": "string", "new_password": "string (8-64 字符，需满足密码强度)" }
```

### 5.3 超管接口

| 方法   | 路径                              | 认证        | 状态码 | 说明                            |
| ---- | ------------------------------- | --------- | --- | ----------------------------- |
| GET  | `/api/v1/admin/users`           | 超管必选      | 200 | 列出所有非超管用户（分页 skip/limit）    |
| POST | `/api/v1/admin/users`           | 超管必选      | 201 | 创建普通用户（**默认 is_active=True, is_superuser=False**） |
| GET  | `/api/v1/admin/users/{id}`      | 超管必选      | 200 | 获取指定用户                        |
| PUT  | `/api/v1/admin/users/{id}`      | 超管必选      | 200 | 更新用户（username/password/is_active/is_superuser） |
| DELETE | `/api/v1/admin/users/{id}`   | 超管必选      | 204 | 删除用户（不能删除自己，返回 400）        |

### 5.4 LLM 管理接口（v3.0 新增）

| 方法   | 路径                                       | 认证    | 说明                                       |
| ---- | ---------------------------------------- | ----- | ---------------------------------------- |
| GET  | `/api/v1/admin/llm/config`               | 超管必选  | 读取当前生效的 LLM 配置（API Key 脱敏）              |
| PUT  | `/api/v1/admin/llm/config`               | 超管必选  | 更新 LLM 配置（写回 .env + `lru_cache.clear()` 立即生效） |
| GET  | `/api/v1/admin/llm/stats?recent_limit=20` | 超管必选  | 读取 LLM 用量统计 + 最近 N 条日志           |
| POST | `/api/v1/admin/llm/test`                 | 超管必选  | 连通性测试（发送小 prompt，返回 ok/content/error/usage/duration_ms） |

**LLM 配置响应**：

```json
{
  "provider": "anthropic",
  "model": "MiniMax-M3",
  "base_url": "https://api.minimaxi.com/anthropic",
  "api_key_masked": "sk-c****0IQD1WeORPQzZV8",
  "api_key_set": true,
  "max_tokens": 4000,
  "temperature": 0.7,
  "timeout_seconds": 120
}
```

### 5.5 项目组接口

| 方法   | 路径                                       | 认证    | 状态码 | 说明                                       |
| ---- | ---------------------------------------- | ----- | --- | ---------------------------------------- |
| GET  | `/api/v1/projects`                       | 必选    | 200 | 获取当前用户可访问的项目（自己的 + 公共项目，含 N+1 优化）     |
| POST | `/api/v1/projects`                       | 必选    | 201 | 创建项目（创建者自动成为 owner，name 重复返回 409）       |
| GET  | `/api/v1/projects/{id}`                  | 成员    | 200 | 获取项目详情，非成员返回 403                          |
| PUT  | `/api/v1/projects/{id}`                  | owner/superuser | 200 | 更新项目（**超管豁免**让 admin 在 owner 失联/移交场景下仍能维护） |
| DELETE | `/api/v1/projects/{id}`                | owner/superuser | 204 | 删除项目（级联清理 user_projects 关联）              |
| GET  | `/api/v1/projects/{id}/members`          | 成员    | 200 | 列出项目成员                                   |
| POST | `/api/v1/projects/{id}/members`          | owner/superuser | 201 | 添加成员（role 仅允许 "member"，用户不存在返回 404，已是成员返回 409） |
| DELETE | `/api/v1/projects/{id}/members/{uid}` | owner/superuser | 204 | 移除成员（不能移除自己/owner，返回 400/409）            |

### 5.6 服务接口

| 方法   | 路径                                       | 认证    | 状态码 | 说明                          |
| ---- | ---------------------------------------- | ----- | --- | --------------------------- |
| GET  | `/api/v1/projects/{pid}/services`        | 成员    | 200 | 列出项目下服务                    |
| POST | `/api/v1/projects/{pid}/services`        | owner | 201 | 创建服务                        |
| GET  | `/api/v1/services/{sid}`                 | 成员    | 200 | 获取服务详情                      |
| PUT  | `/api/v1/services/{sid}`                 | owner | 200 | 更新服务                        |
| DELETE | `/api/v1/services/{sid}`               | owner | 204 | 删除服务                        |

**请求体**：

```json
{ "name": "string", "description": "string", "service_type": 0|1|2 }
```

> **v3.0.1 修复**：`schemas/service.py` 中 `service_type: int = Field(default=0, ge=0, le=2)` —— 与 `ServiceType.SILVERBULLET = 2` 常量完全对齐，前端可正常创建 `SILVERBULLET(2)` 类型服务。

### 5.7 服务内 Silverbullet 文件操作

仅 `service_type == 2 (SILVERBULLET)` 的服务支持，需项目成员/owner 权限：

| 方法   | 路径                                       | 认证    | 说明                          |
| ---- | ---------------------------------------- | ----- | --------------------------- |
| GET  | `/api/v1/services/{sid}/files`           | 成员    | 列出 Silverbullet 根级文件         |
| GET  | `/api/v1/services/{sid}/files/{path:path}` | 成员    | 读取文件（404 若不存在）             |
| POST | `/api/v1/services/{sid}/files`           | owner | 写入文件（**v3.0 修复**：移除 gzip 压缩，直接明文 PUT；动态超时；50MB 上限） |
| DELETE | `/api/v1/services/{sid}/files/{path:path}` | owner | 删除文件                      |

> **v3.0 修复**：`write_file` 不再 gzip 压缩（Silverbullet 服务端 `server/fs.go L97` 不解压 `Content-Encoding: gzip`，会导致 Markdown 以二进制存储、内容损坏）。修复方法：直接 PUT 明文字符串。
>
> **v3.0.1 进一步清理**：
> - `services/silverbullet_service.py` 删除 `import zlib` + `self.compress_threshold` 字段 + `_compress_gzip` 静态方法（gzip 修复后的残留代码）。
> - `routers/silverbullet.py::write_file` 响应中的 `compressed` 字段恒为 `False`（v3.0 之前误传 `content_size > compress_threshold` 误导客户端）。`schemas/silverbullet.py::SilverbulletWriteFileResponse.compressed` 字段保留以兼容历史客户端。
>
> **v2.1.1 修复**：`path` 入口处调用 `Sanitizer.clean_path` 清洗（防目录遍历）。

### 5.8 文档管理接口

| 方法   | 路径                                       | 认证    | 说明                       |
| ---- | ---------------------------------------- | ----- | ------------------------ |
| GET  | `/api/v1/services/{sid}/documents`      | 成员    | 列出文档（**含完整内容**，消除 N+1） |
| POST | `/api/v1/services/{sid}/documents`      | owner | 创建文档                     |
| GET  | `/api/v1/documents/{id}`                 | 成员    | 获取文档详情（含完整内容）            |
| PUT  | `/api/v1/documents/{id}`                 | owner | 更新文档                      |
| DELETE | `/api/v1/documents/{id}`               | owner | 删除文档（级联删除内容）             |
| POST | `/api/v1/documents/simulate-llm`        | owner | **v3.0 新增**：仅触发 LLM 能力（不落库），返回结构化表单数据（title/tags/file_path/summary/suggested_keywords） |

> **v3.0 新增 simulate-llm 端点**：前端"添加文档"弹窗上传 .md 后调用，把返回的 title/tags/file_path/summary 回填表单；用户点击"创建"时直接走 POST `/services/{sid}/documents`，**不再次触发 LLM**。

### 5.9 清单/接口接口（v3.0 删除 endpoint 路由）

**清单**：

| 方法   | 路径                                       | 认证    |
| ---- | ---------------------------------------- | ----- |
| GET  | `/api/v1/services/{sid}/manifests`       | 成员    |
| POST | `/api/v1/services/{sid}/manifests`       | owner/superuser（file_type=shared\|system 需 superuser） |
| GET  | `/api/v1/manifests/{id}`                 | 成员    |
| PUT  | `/api/v1/manifests/{id}`                 | owner/superuser（file_type 变更同上） |
| DELETE | `/api/v1/manifests/{id}`               | owner |

**清单请求体**：

```json
{
  "name": "string",
  "description": "string",
  "file_path": "string",
  "content": "string",
  "file_type": "project|shared|system"  // v3.0 新增
}
```

**接口（endpoint）**：❌ **v3.0 已删除 `/api/v1/manifests/{mid}/endpoints` + `/api/v1/endpoints/{id}/call`**。业务改用 MCP `md_*` 工具。`Endpoint` 数据模型保留（如历史 JSON 中存在），`EndpointRepository` 仍可读，但**前端不再有调用入口**。

### 5.10 Silverbullet 独立接口（v3.0 状态变更）

> **v3.0 修订**：v2.1.x 文档描述"已弃用且未挂载"，**实际 v3.0 代码仍挂载**（`routers/__init__.py:7,23`）。

| 方法   | 路径                                       | 认证 | 说明                          |
| ---- | ---------------------------------------- | -- | --------------------------- |
| GET  | `/api/v1/silverbullet/ping`              | superuser | 健康检查                          |
| GET  | `/api/v1/silverbullet/files`             | superuser | 列出全部文件（带 `X-Sync-Mode: true`） |
| GET  | `/api/v1/silverbullet/files/{path:path}` | superuser | 读取文件内容                        |
| POST | `/api/v1/silverbullet/files`             | superuser | 写入/创建文件（明文 PUT，无 gzip）           |
| DELETE | `/api/v1/silverbullet/files/{path:path}` | superuser | 删除文件                       |

> **`X-Sync-Mode: true` header**：列出文件必须带（Silverbullet v2 服务端收到该 header 返回 JSON；否则 302 重定向到 UI，前端解析失败）。
>
> **修复说明**：`routers/silverbullet.py` 仍挂载（admin 专属），与 v2.1.x 文档"已弃用"的描述不符。**前端如果想查全局银子弹文件列表仍可用此端点**。

### 5.11 关键词管理接口（v3.0 新增）

| 方法   | 路径                  | 认证     | 说明                                       |
| ---- | ------------------- | ------ | ---------------------------------------- |
| GET  | `/api/v1/keywords`  | 任意登录用户 | 列出关键词（可按 `scope` / `service_id` 过滤）        |
| GET  | `/api/v1/keywords/{id}` | 任意登录用户 | 单条查询                                 |
| POST | `/api/v1/keywords`  | **superuser** | 新增（`scope='service'` 必填 `service_id`）   |
| PUT  | `/api/v1/keywords/{id}` | **superuser** | 更新（不允许改 scope/service_id）            |
| DELETE | `/api/v1/keywords/{id}` | **superuser** | 删除                                |

### 5.12 MD 文件管理接口（v3.0 新增）

按 `scope` 三层分类（`project / shared / system`）：

| 方法   | 路径                                       | 认证    | 说明                                       |
| ---- | ---------------------------------------- | ----- | ---------------------------------------- |
| GET  | `/api/v1/files?scope=project&name=&content=&limit=&offset=` | 任意登录用户 | 按 scope 列出文件，叠加权限过滤 + 关键词搜索           |
| POST | `/api/v1/files`                          | 任意登录用户（system 需 superuser） | 创建 MD 文件（按 scope 目录写入 Silverbullet 真实文件） |
| GET  | `/api/v1/files/{document_id}`            | 任意登录用户 | 获取文件详情（含 content）                      |
| PUT  | `/api/v1/files/{document_id}`            | owner/superuser | 更新文件                            |
| DELETE | `/api/v1/files/{document_id}`          | owner/superuser | 删除文件                            |

**权限语义**：
- `scope=project`: 仅 `owner_id == current_user_id` 或 `admin` 可见可写
- `scope=shared`: 全员只读；`owner_id == current_user_id` 或 `admin` 可写
- `scope=system`: 全员只读；**仅 admin 可写**

**关键词搜索规则**：
- `name` 命中 `title` 或 `file_path`
- `content` 命中 `document_contents.json` 中的文本

### 5.13 系统底层数据文件管理接口（v3.0 新增）

**仅 admin 可见可写**。固定 9 个白名单文件：

| 路径 | 类别 | 标签 |
|---|---|---|
| `/psw-data/users.json` | user | 用户账户 |
| `/psw-data/user_projects.json` | permission | 用户-项目关联 |
| `/psw-data/projects.json` | project | 项目元数据 |
| `/psw-data/services.json` | service | 服务定义 |
| `/psw-data/manifests.json` | manifest | 清单定义 |
| `/psw-data/documents.json` | document | 文档元数据 |
| `/psw-data/document_contents.json` | document | 文档内容 |
| `/.psw-cache/tokens.json` | auth | 鉴权 Token |
| `/.psw-cache/users.json` | auth | 用户缓存 |

| 方法   | 路径                          | 认证 | 说明                                       |
| ---- | --------------------------- | -- | ---------------------------------------- |
| GET  | `/api/v1/system-files`      | superuser | 列出白名单文件元数据                             |
| GET  | `/api/v1/system-files/{path}` | superuser | 读取文件（已解析 JSON + raw_content）              |
| PUT  | `/api/v1/system-files/{path}` | superuser | 写回（`parsed_payload` 自动 JSON 序列化或 `raw_content` 原样写入；非 JSON 内容拒绝写入） |

> **安全**：路径必须先过白名单再过 `Sanitizer.clean_path` 双重校验。

### 5.14 MCP 项目上下文接口（v3.0 重构）

通过 `/api/v1/context/` 前缀挂载，**同时支持直接 HTTP POST 与 SSE 长连接**两种传输模式。

#### 5.14.1 信息端点

| 方法   | 路径                                | 认证 | 说明                                       |
| ---- | --------------------------------- | -- | ---------------------------------------- |
| GET  | `/api/v1/context/`                | 无  | 返回 `{status, service, version, protocol_version, tools}` |
| GET  | `/api/v1/context/health`          | 无  | 返回 `{status: "healthy", active_sessions}` |
| GET  | `/api/v1/context/tools`           | 无  | 列出所有 MCP 工具                          |
| GET  | `/api/v1/context/mcp`             | 无  | 建立 SSE 长连接，返回 `endpoint` 事件（携带 sessionId + POST uri） |
| DELETE | `/api/v1/context/mcp`          | 无  | 终止 SSE 会话                          |

#### 5.14.2 JSON-RPC 2.0 主入口

| 方法   | 路径                                | 认证 | 说明                                       |
| ---- | --------------------------------- | -- | ---------------------------------------- |
| POST | `/api/v1/context/mcp`             | 无  | 处理 JSON-RPC 2.0 请求。支持方法：`initialize` / `notifications/initialized` / `ping` / `tools/list` / `tools/call`。带 `Mcp-Session-Id` header 走 SSE 队列，否则直接返回 JSON 响应。**v3.0 支持批量请求** |

**协议版本**：`MCP_VERSION = "2024-11-05"`，`SERVER_VERSION = "3.0.0"`

**SSE 会话管理**（v3.0 新增）：
- TTL：`SSE_SESSION_TTL_SECONDS = 30 * 60`（30 分钟无活动自动清理）
- 上限：`SSE_SESSION_MAX_COUNT = 100`（同时活跃会话上限，超限返回 503）
- 心跳：`SSE_KEEPALIVE_SECONDS = 15`（空注释帧 `: keepalive`）
- 首事件：`endpoint`（携带 `sessionId` + `uri`，符合 MCP 规范）
- 清理任务：`mcp.server.start_background_tasks()` 每分钟检查过期会话

**鉴权机制**：
- 工具可声明 `token` 参数；MCP 客户端可通过 `Authorization: Bearer <token>` Header 自动注入（`_inject_auth_token` 支持单条 + 批量）
- **需要鉴权的工具**（`AUTH_REQUIRED_TOOLS`）：`md_query`, `md_delete`, `md_upsert`

#### 5.14.3 工具清单（v3.0：4 个）

> 工具顺序与 `src/psw/mcp/tools.py::MCP_TOOLS` 注册顺序一致，共 **4 个**。

| 分类 | 工具名 | 需要 token | 关键参数 |
|------|--------|----------|----------|
| 认证 | `login` | 否 | `account`, `password` |
| MD | `md_query` | 是 | `path`, `title?`, `tags?`, `source_path?`, `threshold=0.90` |
| MD | `md_delete` | 是 | `path`, `source_path` |
| MD | `md_upsert` | 是 | `path`, `title`, `content`, `tags?`, `source_path?`, `threshold=0.90` |

**详细工具说明见 `MCP_API_DOCS.md`**。

**v3.0 重大变更**：v2.1.x 文档描述 28 个工具（v2.1.2 修正 24→28），实际 v3.0 **精简为 4 个**。旧 22 个工具（项目/服务/清单/文档 CRUD + 搜索 + Silverbullet + call_llm）已下线 → 这些能力在 REST API + admin.html 中仍然可用。

#### 5.14.4 stdio 直连模式（持续支持）

> 详细见 `MCP_API_DOCS.md §11/§12/§13`，本节仅列实现要点。

**入口**：`psw.mcp_stdio_server`（`src/psw/mcp_stdio_server.py`，91 行）

**与 HTTP 模式关键差异**：

| 维度 | HTTP | stdio |
|---|---|---|
| 启动入口 | `uvicorn psw.main:app` | `python -m psw.mcp_stdio_server` |
| 启动耗时 | 2-5s（lifespan 跑 SB ping/admin 创建/缓存初始化） | < 0.5s（仅 SECRET_KEY 校验） |
| lifespan | 执行（强依赖 SB） | **不执行**（stdio server 独立启动路径） |
| Schema 强制校验 | 路由层无 | **MCP SDK 1.27 在 `call_tool` 入口强制**（required 字段缺失 `InvalidParams` 拒绝） |
| Token 传递 | Header 优先 | 仅 `arguments.token` |
| 进程跟随 | Docker / 进程管理器 | MCP 客户端会话生命周期（spawn → SIGTERM） |
| 业务代码 | 共享 `tools.py::call_tool` | 同 |
| 工具集 | 4 个 | **同一 4 个**（直接复用 `MCP_TOOLS`） |

**MCP 客户端配置示例**（以 `~/.config/opencode/opencode.jsonc` 为参考）：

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

> `<PSW_REPO_ROOT>` 替换为本仓库绝对路径。关键参数：
> - `cwd` 必须为 psw 仓库根（让 pydantic-settings 找到 `.env`）
> - `environment.PYTHONPATH` 指向 `src/`，让 `import psw.*` 可解析

---

## 6. 中间件设计

### 6.1 中间件执行顺序

```
Request → CORS (FastAPI 内置)
        → ip_filter_middleware
        → logging_middleware
        → Router
        → exception_handler (全局异常处理，通过 app.exception_handler 注册)
        → Response
```

在 `main.py` 中按以下顺序注册：

```python
app.add_middleware(CORSMiddleware, allow_origins=["*"], ...)  # 1. CORS
app.middleware("http")(ip_filter_middleware)                # 2. IP 过滤
app.middleware("http")(logging_middleware)                  # 3. 请求日志
app.exception_handler(Exception)(exception_handler)          # 4. 全局异常
```

### 6.2 IP 过滤中间件

- **文件**：`middleware/ip_filter.py`
- **功能**：限制仅允许中国大陆 + 私有网络 + 链路本地 + IPv6 ULA IP 段访问
- **允许范围**（实际代码）：私有网络 A/B/C 类（10/8, 172.16/12, 192.168/16）、本地回环（127/8）、链路本地（169.254/16）、IPv6 ::1/128、fc00::/7，以及 50+ 个中国大陆 IP 段
- **豁免路径**（代码常量 `EXEMPT_PATHS`）：`/health`、`/api/v1/context/health`、`/docs`、`/redoc`、`/openapi.json`
- **前缀豁免**：`/docs` 与 `/redoc` 任意子路径也豁免
- **X-Forwarded-For / X-Real-IP 支持**：自动识别反向代理后的真实客户端 IP（先取 X-Forwarded-For 第一项，再取 X-Real-IP）
- **响应头**：在响应中添加 `X-Client-IP` 头

> **设计文档偏差**：原文档描述豁免 `/api/v1/context/health` → **实际**：代码中 `EXEMPT_PATHS` 确实包含该路径，但 `api/v1/context/mcp`、`api/v1/context/tools` 等其他上下文接口**未被豁免**。这意味着如果生产环境的 Silverbullet 部署在境外 IP，OpenCode 客户端将无法连接。**强烈建议将整个 `/api/v1/context/*` 路径加入豁免**（与 SSE 长连接场景的需求一致）。

### 6.3 请求日志中间件

- **文件**：`middleware/logging.py`
- **功能**：记录每个 HTTP 请求的完整调用链
- **日志内容**：请求 ID（UUID 前 8 位）、方法、路径、查询参数、状态码、耗时（毫秒）、客户端 IP、User-Agent
- **响应头**：在响应中添加 `X-Request-ID` 头
- **日志级别**：5xx=ERROR, 4xx=WARNING, 其他=INFO
- **三粒度控制**（`REQUEST_LOG_*` env）：
  - `REQUEST_LOG_ENABLED=false`：完全 no-op（零开销）
  - `REQUEST_LOG_LEVEL=INFO`：只记录 INFO 及以上级别
  - `REQUEST_LOG_BODY=true`：额外记录 request/response body（截断到 `REQUEST_LOG_BODY_MAX_BYTES`）
- **辅助类**：`RequestLogger.get_request_id()` / `log_api_call()`

### 6.4 全局异常处理器

- **文件**：`middleware/exception_handler.py`
- **功能**：统一捕获并格式化所有异常响应
- **自定义异常体系**（v3.0 已迁到 `core/exceptions.py`）：

| 异常类 | HTTP 状态码 | 错误码 | 说明 |
|--------|-----------|--------|------|
| `AppError` | 500 | `INTERNAL_ERROR` | 应用基础异常基类 |
| `NotFoundError` | 404 | `{RESOURCE}_NOT_FOUND` | 资源不存在 |
| `ValidationError` | 422 | `VALIDATION_ERROR` | 数据验证失败 |
| `AuthenticationError` | 401 | `AUTH_FAILED` | 认证失败 |
| `AuthorizationError` | 403 | `FORBIDDEN` | 授权失败 |
| `ConflictError` | 409 | `CONFLICT` | 资源冲突 |
| `RateLimitError` | 429 | `RATE_LIMITED` | 速率限制 |
| `ExternalServiceError` | 502 | `EXTERNAL_SERVICE_ERROR` | 外部服务调用失败 |

**统一响应格式**：

```json
{
    "error": {
        "code": "ERROR_CODE",
        "message": "Human-readable message",
        "details": { }
    }
}
```

**处理范围**：
- `FastAPIHTTPException`（内置）
- `AppError` 及其子类（自定义）
- `PydanticValidationError`（422，自动展开字段级错误到 `details.errors`）
- 未捕获异常（500，含 request_id）

> **v3.0 目录变更**：异常类已从 `psw.middleware/exception_handler.py` 拆分到 `psw.core.exceptions`。`middleware/exception_handler.py` 只保留 FastAPI `exception_handler` 函数 + 状态码映射工具。`psw.shared/` 目录已删除。

> **设计文档偏差**：原文档描述支持 `SQLAlchemy IntegrityError` / `OperationalError` 的自动分类 → **实际**：v2.1.0 移除了 SQLAlchemy，这些处理分支不存在。

- **响应头**：所有错误响应均携带 `X-Request-ID` 头

---

## 7. 部署设计

### 7.1 Docker Swarm 部署

服务名称：`psw`

**`Dockerfile`**：

```dockerfile
FROM harbor.nnkcy.com/open-library/python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --timeout=120 --retries=5 \
        -i https://mirrors.aliyun.com/pypi/simple/ -r requirements.txt
COPY src/ src/
EXPOSE 8000
CMD ["uvicorn", "psw.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "src"]
```

**`docker-compose.yml` 关键差异**：

| 配置项         | 设计文档描述         | 实际配置                                            |
| ----------- | -------------- | ----------------------------------------------- |
| Redis 密码    | （无）            | `Lt7PH1Y4dQCKnicQEa`（明文硬编码）                    |
| 节点约束        | `node.hostname == 20-31-2-77` | 一致                                              |
| 资源限制        | 1 CPU / 1G 内存  | 一致                                              |
| `SECRET_KEY` 默认 | `your-secret-key-change-in-production` | `your-secret-key-change-in-production-please` |

### 7.2 本地开发部署

`docker-compose.local.yml` 提供：
- Redis 7（密码 `Lt7PH1Y4dQCKnicQEa`，端口 6379）
- Silverbullet（端口 3000，SB_AUTH_USERNAME/PASSWORD = admin/admin）
- 共享数据卷：`redis-data`、`silverbullet-data`

### 7.3 环境变量

| 变量名 | 必填 | 默认值 | 描述 |
| ----- | ---- | ----- | ---- |
| `REDIS_URL` | 否 | （空） | Redis 连接 URL（可选，配置后启用 Redis 缓存） |
| `SECRET_KEY` | 是 | （无） | JWT 密钥（启动时强制校验，弱密码/缺失会 `sys.exit(1)`） |
| `ALGORITHM` | 否 | `HS256` | JWT 算法 |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 否 | `1440` | Token 过期时间（24h） |
| `ADMIN_ACCOUNT` | 否 | `admin` | 默认超管账号 |
| `ADMIN_PASSWORD` | 否 | `QCsszvgMVDubCz7s` | 默认超管密码 |
| `ADMIN_USERNAME` | 否 | `系统管理员` | 默认超管用户名 |
| `ROOT_PATH` | 否 | （空） | FastAPI 反向代理路径前缀 |
| `DEBUG` | 否 | `false` | 调试模式（仅影响日志） |
| `ADMIN_UI_ENABLED` | 否 | `true` | 是否启用管理后台静态 UI |
| `REQUEST_LOG_ENABLED` | 否 | `true` | 请求日志总开关（false → 零开销） |
| `REQUEST_LOG_LEVEL` | 否 | `INFO` | 请求日志级别 |
| `REQUEST_LOG_BODY` | 否 | `false` | 是否记录 body（生产慎开） |
| `REQUEST_LOG_BODY_MAX_BYTES` | 否 | `2048` | body 截断长度 |
| `SILVERBULLET_URL` | **是** | `http://base_silverbullet:3000` | Silverbullet HTTP 地址（**启动硬依赖**） |
| `SILVERBULLET_USER` | 否 | `admin` | Silverbullet 认证用户 |
| `SILVERBULLET_PASSWORD` | 否 | （长随机串） | Silverbullet 认证密码 |
| `SILVERBULLET_AUTH_CACHE_TTL_HOURS` | 否 | `23` | SB 认证缓存有效期（1h 余量提前重认证） |
| `SILVERBULLET_MAX_FILE_SIZE` | 否 | `52428800` (50MB) | 单文件大小上限 |
| `SILVERBULLET_COMPRESS_THRESHOLD` | 否 | `102400` (100KB) | gzip 压缩阈值（**v3.0 已禁用**，仅保留配置项兼容） |
| `SILVERBULLET_BASE_TIMEOUT` | 否 | `60` | 基础超时（秒） |
| `SILVERBULLET_TIMEOUT_PER_MB` | 否 | `10` | 每 MB 额外超时（秒） |
| `SILVERBULLET_DATA_DIR` | 否 | `/psw-data` | Repository JSON 文件目录 |
| `LLM_PROVIDER` | 否 | `openai` | LLM 提供方（`anthropic` / `openai` / `openai-compatible`） |
| `LLM_MODEL` | 否 | `gpt-4o` | LLM 模型 |
| `LLM_API_KEY` | 否 | （空） | LLM API Key |
| `LLM_BASE_URL` | 否 | （空） | LLM Base URL（OpenAI 兼容协议） |
| `LLM_MAX_TOKENS` | 否 | `4000` | LLM 最大 tokens |
| `LLM_TEMPERATURE` | 否 | `0.7` | LLM 温度 |
| `LLM_TIMEOUT_SECONDS` | 否 | `120` | LLM 调用超时 |
| `DEFAULT_LLM_API_URL` | 否 | （空） | 兼容旧版回退（未设置 `LLM_BASE_URL` 时使用） |
| `DEFAULT_LLM_API_KEY` | 否 | （空） | 兼容旧版回退 |
| `DEFAULT_LLM_MODEL` | 否 | `gpt-4` | 兼容旧版回退 |

> **设计文档偏差**：
> 1. `SILVERBULLET_*` 大文件相关环境变量是 v2.1.0 新增
> 2. `ADMIN_UI_ENABLED` 是 v2.1.0 新增
> 3. `SILVERBULLET_DATA_DIR` 是 v2.1.0 新增
> 4. `LLM_*` 系列 + `REQUEST_LOG_*` 系列是 v3.0 重组 / 文档化

### 7.4 部署命令

```bash
# 构建镜像
docker build -t harbor.nnkcy.com/library/psw:latest .

# 推送镜像
docker push harbor.nnkcy.com/library/psw:latest

# 部署 Stack
docker stack deploy -c docker-compose.yml apps_psw

# 更新服务
docker service update --image harbor.nnkcy.com/library/psw:latest apps_psw_psw

# 查看服务日志
docker service logs apps_psw_psw
```

---

## 8. 安全设计

### 8.1 认证

- 使用 JWT (JSON Web Token)，算法 HS256
- Token 有效期：24 小时（默认）
- 密码使用 `bcrypt`（`bcrypt.hashpw` / `bcrypt.checkpw`）直接加密
- Token 与用户信息写入多后端缓存（Redis 优先，SilverBullet 备份）
- **v3.0 `py sub`：JWT `sub` claim 必须为字符串（PyJWT 严格校验），`str(id)` 后 `_verify_token` 再 `int()` 转换**

### 8.2 密码强度校验

`UserService.validate_password_strength` 实现：

- 至少 8 个字符
- 不在常见弱密码列表（16 个）
- 必须包含至少两种：大写字母、小写字母、数字、特殊字符

**触发位置**：
- `UserService.create_user` 创建用户时
- `routers/auth.py` `change_password` 路由（v2.1.1 统一）

### 8.3 权限控制

| 角色 | 权限（实际实现） |
| ---- | ------------- |
| 超管 (`is_superuser`) | 管理所有普通用户 CRUD + 全局银子弹文件 + 系统底层文件 + LLM 管理 + 关键词管理 |
| 项目 Owner | 管理项目、添加/移除成员、CRUD 服务/清单/文档、操作服务内 Silverbullet 文件 |
| 项目 Member | 查看项目/服务/清单/文档、读取服务内 Silverbullet 文件 |
| 公共项目 | 所有登录用户均可读取（`is_project_member` 对 `is_public=True` 的项目返回 True） |

> **v3.0 变更**：`ProjectService` 的 owner 校验**已豁免超管**（`_require_owner_or_superuser`），让 admin 在 owner 失联/移交场景下仍能维护项目。

### 8.4 数据隔离

- 普通用户只能访问自己拥有或加入的项目（`get_user_projects` 取自己 owner 的 + 公共项目）
- 项目组成员只能访问已加入的项目（`is_project_member` 检查 user_projects 关联 + 公共项目回退）
- 跨项目组数据完全隔离

### 8.5 IP 安全

- IP 过滤中间件限制非中国大陆 + 非私网 + 非链路本地 IP 访问
- 豁免路径仅限健康检查和 API 文档
- 支持代理环境下的真实 IP 识别（X-Forwarded-For / X-Real-IP）

> **生产环境关键缺陷**：`/api/v1/context/*` 路径**未列入 IP 豁免**，MCP 长连接客户端可能因 IP 限制无法访问。

### 8.6 输入清洗

**v3.0 目录迁移**：`utils/sanitizer.py` → `core/sanitizers.py`（类名不变，仍为 `Sanitizer`）。

`Sanitizer` 类提供 **3 个核心方法**：

| 方法 | 用途 | 实际使用情况 |
|------|------|-----------|
| `clean_string()` | 清洗字符串、限制长度、移除控制字符与 SQL/XSS 模式 | 通用工具 |
| `clean_search_keyword()` | 搜索关键词清洗，转义 LIKE 通配符 | `mcp.md.retriever` |
| `clean_path()` | 文件路径清洗（防目录遍历） | v2.1.1：`SilverbulletService.read_file/write_file/delete_file/file_exists` 入口 + v3.0 `SystemFilesService` |

> **v2.1.1 修复**：
> 1. Silverbullet 文件操作的 `path` 参数**已**经过 `Sanitizer.clean_path` 清洗
> 2. 删除 `clean_id` / `clean_email` / `clean_account` / `sanitize_*` 等无调用方方法与便捷函数
> 3. 删除 `auth_storage_silverbullet.py`（与 `cache/silverbullet_cache.py` 重复）

---

## 9. 错误处理

### 9.1 HTTP 状态码使用规范

| 状态码 | 用途 |
| ----- | ---- |
| 200 | 成功 |
| 201 | 创建成功 |
| 204 | 删除/操作成功（无返回体） |
| 400 | 客户端错误（参数错误、不能删除自己等） |
| 401 | 未授权（Token 无效/过期/已登出） |
| 403 | 权限不足（非 owner 操作等） |
| 404 | 资源不存在 |
| 409 | 资源冲突（项目名重复、用户已是成员等） |
| 422 | 数据验证失败（Pydantic 字段级错误） |
| 429 | 请求频率限制（**未实现**） |
| 500 | 服务器内部错误（含 request_id 追踪） |
| 502 | 第三方接口调用失败 / Silverbullet 调用失败 |
| 503 | 服务不可用（**v3.0 新增**：SSE 会话数超限） |

### 9.2 错误响应格式

```json
{
    "error": {
        "code": "ERROR_CODE",
        "message": "Human-readable error description",
        "details": {}
    }
}
```

所有错误响应包含 `X-Request-ID` 头用于追踪。

### 9.3 MCP 错误格式（v3.0 重构）

MCP 工具返回的错误格式（**v3.0+ 与 MCP 2024-11-05 协议规范对齐**）：

1. **业务可预期错误**（如"路径不存在"/"无候选"/"鉴权失败"）→ `result.content[].text` 返回 JSON 字符串：

```json
{ "error": "错误描述" }
```

`isError: true`（MCP 2024-11-05 规范要求：业务错误必须 isError=True，让 LLM 知道调用失败并 self-correct）

2. **内部错误**（handler 抛 Exception，如数据库异常）→ `result.content[].text` 返回 JSON 字符串：

```json
{ "error": "Internal error: ValueError" }
```

`isError: true`（v3.0 错误脱敏规范：不返回原始异常文本，仅暴露异常类型名）

3. **protocol 错误**（JSON-RPC 规范）→ `error.code` 字段：
   - `-32700` 解析错误
   - `-32600` 无效请求
   - `-32601` 方法未找到
   - `-32602` 无效参数（含未知工具名、缺 token、参数 schema 校验失败）
   - `-32603` 内部错误（v3.0 错误脱敏，不返回原始异常文本）

**实现要点**：
- `call_tool()` 不再吞异常，区分抛出 `ToolNotFoundError`（→ -32602）、`ValueError`（→ isError=True）、`Exception`（→ isError=True）
- HTTP 模式 `_handle_rpc` 用 try/except 区分协议层 error 与业务层 isError
- stdio 模式 `handle_call_tool` 显式构造 `CallToolResult(isError=...)` 满足 SDK 规范

---

## 10. 代码架构说明

### 10.1 启动流程（HTTP 模式）

1. Uvicorn 加载 `psw.main:app`（`--app-dir src`）
2. FastAPI 应用启动时执行 `lifespan` 事件：
   1. `settings.validate_secret_key()` — 缺失/弱密钥则 `sys.exit(1)`
   2. `_check_silverbullet_connection()` — Silverbullet HTTP `.ping` 不可达则 `sys.exit(1)`
   3. 读取 `users.json`，超管账号不存在则创建（`UserService.create_user`）
   4. `get_cache_manager().initialize()` — Redis 优先，失败降级为 SilverBullet 备份
   5. `mcp.server.start_background_tasks()` — 注册 SSE 会话清理后台任务
3. 注册 CORS、IP 过滤、请求日志中间件 + 全局异常处理器
4. 挂载 `routers`（`/api/v1` 前缀，12 个模块）与 `context_router`（`/api/v1/context` 前缀）
5. 可选挂载 `/static` 管理后台（`ADMIN_UI_ENABLED=true` 时）
6. 注册根路径 `/health` 端点

### 10.2 启动流程（stdio 模式）

1. MCP 客户端 spawn `python -m psw.mcp_stdio_server`
2. stdio server 启动：
   1. 加载 `.env`（pydantic-settings）
   2. `settings.validate_secret_key()` — 弱值/缺失立即 `sys.exit(1)`
   3. 进入 `stdio_server()` 阻塞循环（**不跑 lifespan**，**不连 SB**，**不初始化缓存**）
3. MCP 客户端通过 stdin 发 JSON-RPC：initialize → tools/list → tools/call
4. 业务调用走 `tools.call_tool()` → 懒加载 Silverbullet（首次调用时连）
5. MCP 客户端退出 → 发 SIGTERM → server 捕获信号 → sys.exit(0)

### 10.3 认证流程

1. 用户调用 `POST /api/v1/auth/login`，提交账号密码
2. `UserService.authenticate()` 验证账号密码
3. `jwt_handler.create_access_token()` 生成 JWT Token（payload 含 `sub`=str(user_id)、`account`、`exp`）
4. `CacheManager.set_token()` 写入 token 缓存
5. `CacheManager.set_user()` 写入用户信息缓存
6. 返回 `{access_token, token_type: "bearer", user: {...}}`

### 10.4 鉴权流程

1. 客户端请求携带 `Authorization: Bearer <token>`
2. `dependencies.get_current_user()` 解析 Bearer Token
3. `jwt_handler.verify_token()` 解码并验证签名/过期
4. `CacheManager.get_token(user_id)` 验证 Token 仍有效（防止登出后 Token 仍可用）
5. 优先用缓存的 user dict（login 时已 set_user），避免每次请求都 read users.json
6. 检查 `is_active` 状态
7. 返回 `User` 对象

### 10.5 MCP 鉴权流程

**HTTP 模式**：
1. 客户端发 `POST /api/v1/context/mcp` 带 `Authorization: Bearer <token>`
2. `_inject_auth_token()` 把 token 自动注入到 `tools/call.arguments.token`（单条 + 批量）
3. `tools/call` handler 调 `_require_user(token)` → `_verify_token_and_get_user(token)` (async)
4. 校验 JWT + 查 UserRepository + 校验 is_active
5. 返回 `User` 对象（或 raise `ValueError` → handler 转 `{"error": "..."}` JSON）

**stdio 模式**：
1. 客户端发 `tools/call` 带 `arguments.token`
2. MCP SDK 1.27 在 schema 校验入口强制 `token` 必填（未带直接 `InvalidParams`）
3. 业务层同上

### 10.6 仓库模式

- 9 个具体仓库继承自通用 `SilverbulletRepository` 基类
- 基类提供：CRUD、过滤（精确 / `IN` / `OR` / `ILIKE`）、分页、计数、批量 upsert、内存缓存（5 分钟 TTL）、文件级 asyncio.Lock
- **进程级单例**：相同 `(cls, file_path)` 共享 `_REPO_INSTANCES` dict，确保缓存与锁跨调用复用
- 所有方法均为 `async`，调用方使用 `await`

### 10.7 中间件请求流程

1. IP 过滤中间件检查客户端 IP 是否在允许范围（豁免路径直接放行）
2. 请求日志中间件记录请求开始（注入 `X-Request-ID` 到 `request.state`）
3. 路由处理器执行业务逻辑
4. 发生异常时，全局异常处理器统一格式化响应（注入 `X-Request-ID` header）
5. 请求日志中间件记录请求完成（含状态码和耗时）

### 10.8 缓存使用

- **读取**：`get_token(user_id)` / `get_user(user_id)` 先从缓存读取，miss 时返回 `None`
- **写入**：登录时写入 token 和 user 缓存
- **删除**：登出时主动删除对应缓存
- **业务数据缓存**：`SilverbulletRepository` 自带内存缓存（5 分钟 TTL），无需外部缓存

### 10.9 LLM 调用流程（v3.0 LangChain 抽象）

1. 业务代码构造 `LLMClient.from_settings()`
2. 调用 `await client.chat(messages=[...], operation="...", user_id=..., scope="...")`
3. 内部懒构造 LangChain `ChatModel`（首次调用时）
4. `asyncio.to_thread(chat_model.invoke, ...)`（避免阻塞事件循环）
5. 提取 usage metadata（`result.usage_metadata` / `result.response_metadata.token_usage`）
6. 写入 `LLMUsageLogRepository`（即便失败也记录 `status="error"`）
7. 返回 `LLMResponse(content, finish_reason, usage)`

### 10.10 MD 业务流程（v3.0 核心）

**`md_query`（跨 manifest 范围）**：
1. `_require_user(token)` → 鉴权
2. `MDRetriever.resolve_scope(path)` → `(project, service, manifests[])`
3. 取 service 下所有 manifests 的 documents → `candidates`
4. `source_path` 精确匹配优先，其次包含
5. 三分支：
   - 0 候选 → `found=false`
   - 1 候选 → 直接返回（`source="direct"`）
   - \>1 候选 → `match_in_manifest` 算法匹配
     - 命中 → `source="algorithm"`
     - 不命中 → LLM 降级 → `source="llm_fallback"`

**`md_upsert`（状态机）**：
1. `MDRetriever.retrieve(path)` → `(manifest, candidates)`
2. 0 候选 → auto-create 路径节点 → LLM 整理 → `create_document`
3. 1 候选 → 算法匹配
   - 满足相似度 → LLM 改写 → `update_document`
   - 不满足相似度 → 删除原 + LLM 抽取新内容 → `create_document`（新 id）

**`md_delete`**：
1. `MDRetriever.retrieve(path)` → `(manifest, candidates)`
2. `source_path` 匹配 → 取 candidates[0]
3. `DocumentService.delete_document()`（级联删除 content + Silverbullet 真实文件）

---

## 11. 输入清洗模块

### 11.1 Sanitizer 工具类

**文件**：`core/sanitizers.py`（v3.0 从 `utils/sanitizer.py` 迁移）

| 方法 | 用途 | 安全防护 | 实际使用 |
|------|------|---------|---------|
| `clean_string()` | 清洗字符串输入，限制长度，移除控制字符 | SQL 注入、XSS | 通用工具 |
| `clean_search_keyword()` | 搜索关键词清洗，转义 SQL LIKE 通配符 | SQL LIKE 注入 | ✅ `mcp.md.retriever` |
| `clean_path()` | 文件路径清洗，防止目录遍历 | 路径遍历 | ✅ Silverbullet 文件入口 + `SystemFilesService` |

> **v3.0 迁移说明**：模块名 `sanitizers`（复数），类名仍为 `Sanitizer`。从 `psw.core` 导出（`from psw.core.sanitizers import Sanitizer`）。旧 `psw.utils` 目录已删除。

---

## 12. 测试体系（v3.0 扩展）

### 12.1 测试目录结构（v3.0 共 11 个子目录）

| 目录 | 文件数 | 说明 |
|---|---|---|
| `tests/conftest.py` | 1 | `tmp_data_dir` / `tmp_silverbullet_cache_dir` 隔离夹具 |
| `tests/test_auth/` | 1 | JWT 编解码、过期、签名错误、空字符串 |
| `tests/test_middleware/` | 2 | IP 过滤 + 异常体系 |
| `tests/test_models/` | 1 | User 模型字段清理（不再含 `must_change_password`）、`from_dict` 兼容旧 JSON |
| `tests/test_repositories/` | 1 | CRUD、ID 自增原子性（50 并发）、并发更新不丢写、`get_by_ids` 批量 |
| `tests/test_schemas/` | 1 | Pydantic schema 边界 |
| `tests/test_services/` | 1 | 密码强度 4 接受 + 3 拒绝场景 |
| `tests/test_utils/` | 1 | clean_string/search_keyword/path 完整覆盖 |
| `tests/test_mcp_stdio_server/` | 1 | **v2.1.2 新增**：stdio server 端到端 |
| `tests/test_mcp_v3/` | 3 | **v3.0 新增**：MCP 协议层 + MD query/delete/upsert 集成测试 |
| `tests/test_md_matcher/` | 1 | **v3.0 新增**：相似度算法单元测试 |
| `tests/test_md_service/` | 1 | **v3.0 新增**：路径解析单元测试 |

### 12.2 v3.0 新增测试覆盖

| 测试模块 | 覆盖范围 |
| --- | --- |
| `test_mcp_v3/test_server.py` | MCP JSON-RPC 协议层（`initialize` / `notifications/initialized` / `ping` / `tools/list` / `tools/call` / `method not found` / invalid method type / missing tool name） |
| `test_mcp_v3/test_md_query_integration.py` | MD query 端到端（auto-create / 跨 manifest 范围 / 1 候选 direct / 多候选 algorithm / LLM 降级 / source_path 过滤） |
| `test_mcp_v3/test_md_delete_upsert_integration.py` | MD delete + upsert 端到端（创建/合并/重建/删除/auto-create） |
| `test_md_matcher/test_matcher.py` | 标题相似度（Jaccard + Levenshtein）+ 标签相似度（Jaccard）+ 组合相似度 + `match_in_manifest` / `match_all_in_manifest` |
| `test_md_service/test_path_parser.py` | `parse_md_path` 各种边界（首尾斜杠 / 多级 / 空 / 中文 / 截断） |
| `test_mcp_stdio_server/test_stdio_server.py` | **持续支持**：stdio server 端到端（import 无副作用、handler 返回 4 工具、spawn 后 list_tools=4、login JWT 链路、缺 token 协议层拒绝、login+token 调 md_query 成功、SIGTERM 优雅退出、弱 SECRET_KEY 拒绝） |

### 12.3 测试基础设施

- `conftest.py::tmp_data_dir`：为每个测试提供隔离的 `SILVERBULLET_DATA_DIR`（临时目录）
- `conftest.py::tmp_silverbullet_cache_dir`：为 `silverbullet_cache` 使用的 `/.psw-cache` 路径提供隔离
- `test_mcp_stdio_server` 用 Python 内置 `http.server` 启动 fake Silverbullet（监听随机端口），env 中 `SILVERBULLET_URL` 指向它，提供 `/.ping` `/.auth` `/.fs/*` 端点
- `test_mcp_v3` 通过 `monkeypatch.setattr("psw.main._check_silverbullet_connection", lambda: True)` 屏蔽银子弹初始化

### 12.4 建议补充的测试覆盖

| 优先级 | 模块 | 建议 |
| ----- | ---- | ---- |
| P1 | `services/system_files_service` | 白名单 + Sanitizer 双重校验 |
| P1 | `mcp/llm_controller` | LangChain 适配层 + usage log 落库 |
| P1 | `routers/keyword` / `routers/llm_admin` / `routers/file_management` | REST 集成测试 |
| P2 | `mcp/md/retriever` | `[检索步骤]` 在 path 缺失 / auto-create / source_path 各种边界下的行为 |
| P2 | `mcp/md/operations` | `[执行步骤]` LLM fallback / rewrite 路径 |

---

## 13. 后续扩展

### 13.1 可扩展功能

1. **审计日志** - 记录所有操作日志（当前仅有请求日志，无业务级审计）
2. **接口限流** - 防止恶意调用（`RateLimitError` 已定义但未挂载）
3. **WebSocket 支持** - 实时推送调用结果
4. **i18n 国际化** - 多语言支持
5. **业务级 abilities 消费** - 解析 `service.abilities`，结合 Agent 类型做权限分配
6. **多 Silverbullet 实例支持** - 不同项目/服务对接不同 Silverbullet 实例
7. **MCP 流式响应** - 当前 `tools/call` 返回整段 JSON，建议支持增量流式（OpenCode 客户端可更好展示进度）
8. **MD 文件批量操作** - 当前 `md_upsert` 单条操作，可扩展批量 upsert

### 13.2 性能优化

1. 数据库连接池优化 → **已不适用**（JSON 文件存储）
2. Redis 连接池优化 → 已使用 `redis.asyncio.from_url` 自动管理
3. 异步接口调用 → ✅ 已全面使用 `httpx.AsyncClient` + LangChain `asyncio.to_thread`
4. 上下文检索 N+1 优化 → ✅ `ProjectService.get_user_projects` 优化为批量预加载
5. 文档列表 N+1 → ✅ `DocumentService.list_manifest_documents_with_content` + `DocumentContentRepository.get_by_ids`（v2.1.1 修复）
6. **待优化**：Repository 全量 JSON 加载在数据量增长后性能急剧下降（建议迁移到 SQLite/PostgreSQL）

---

## 14. 实现与设计偏差清单（v3.0 更新）

> 列举本次重写文档过程中发现的设计/实际差异（**v3.0 重新整理**）。

### 14.1 重大偏差（影响业务行为）

| # | 项 | 设计文档描述 | 实际实现 | 状态 |
| - | - | ---------- | ------- | ---- |
| 1 | 存储后端 | PostgreSQL 15 + SQLAlchemy ORM | SilverBullet JSON 文件 | v2.1.0 重构后保持 |
| 2 | 启动依赖 | 数据库连接即可启动 | Silverbullet HTTP **必须可达**（否则进程退出） | 保持 |
| 3 | `must_change_password` | 鉴权依赖中检查 | v2.1.1 字段从 User 模型移除 | ✅ 已修复 |
| 4 | `change-password` 强度校验 | 复用 `validate_password_strength` | v2.1.1 路由改用统一校验 | ✅ 已修复 |
| 5 | 缓存键 | 7 类（token/user/project/service/manifest/document/content） | 仅 token + user | 保持 |
| 6 | 缓存空值防护 | 缓存 NULL 防穿透 | **未实现** | 保持 |
| 7 | MCP 工具数 | v2.1.2 修正 28 | **v3.0 精简到 4** | ✅ 已重构 |
| 8 | MCP 目录 | `project_context/` | `mcp/` + `mcp/md/` | ✅ v3.0 重命名 |
| 9 | 旧 22 业务 CRUD 工具 | `tools.py` 中实现 | **v3.0 已下线** → REST API + admin.html 接管 | ✅ 业务迁移 |
| 10 | 全局 `/api/v1/silverbullet/*` | v2.1.x 描述"已弃用且未挂载" | **v3.0 实际仍挂载**（`routers/__init__.py:7,23`） | ⚠️ 文档需更新 |
| 11 | `endpoint.py` 路由 | `manifest/{id}/endpoints` + `endpoints/{id}/call` | **v3.0 已删除** → 业务改用 MCP `md_*` | ✅ 路由迁移 |
| 12 | IP 过滤豁免 | `/health`、`/api/v1/context/health` 等 | 未豁免 `/api/v1/context/mcp` 等 | ⚠️ 保持 |

### 14.2 性能/正确性偏差

| # | 项 | 说明 | 状态 |
| - | - | ---- | --- |
| 13 | `GET /services/{id}/documents` N+1 | 对 N 个文档产生 N+1 次 JSON 读取 | ✅ v2.1.1 已修复 |
| 14 | Repository ID 自增无原子保证 | 旧实现：`add()` 读 → 计算 max → 写无锁保护 | ✅ v2.1.1 已修复（文件级 `asyncio.Lock`） |
| 15 | `service_type` 范围限制 | Schema `ge=0, le=1` 但 `ServiceType.SILVERBULLET = 2` 实际被路由层使用 | 保持 |
| 16 | `_require_user` 使用 `run_until_complete` | 在异步上下文中可能导致事件循环错误 | ✅ v2.1.1 已修复（`_require_user` 改为 `async`） |
| 17 | `CACHE_DATA_TTL` 等业务缓存常量 | 定义但未使用 | 保持 |
| 18 | `abilities` 字段 | 模型层定义但业务层未消费 | 保持 |
| 19 | `repositories/` 循环依赖 | `repositories.py` 顶层 import `SilverbulletService` | ✅ v2.1.1 已修复（`TYPE_CHECKING` + lazy import） |
| 20 | **Silverbullet gzip 压缩** | 服务端不解压导致 Markdown 二进制损坏 | ✅ **v3.0 已修复**（移除 gzip，直接明文 PUT） |
| 21 | **`config.py` 错误信息 print 到 stdout** | `validate_secret_key` 失败时 `print(...)` 默认 stdout，stdio 模式下污染 JSON-RPC 流 | 保持（建议未来改为 `print(..., file=sys.stderr)`） |
| 22 | **`shared/` 目录** | 设计文档描述存在 | ✅ **v3.0 已删除**（迁入 `core/`） |
| 23 | **`utils/sanitizer.py`** | 设计文档描述存在 | ✅ **v3.0 已删除**（迁入 `core/sanitizers.py`） |
| 24 | **`auth_storage_silverbullet.py`** | 设计文档描述存在 | ✅ v2.1.1 已删除 |
| 25 | **MD 管理 `endpoint.py` 路由** | 设计文档描述存在 | ✅ **v3.0 已删除**（业务改用 MCP `md_*`） |

### 14.3 文档/代码不一致

| # | 项 | 状态 |
| - | - | ---- |
| 26 | `tests/` 目录为空 | ✅ v2.1.1 起落地，v3.0 持续扩展 |
| 27 | `pytest.ini` / `run_tests.py` | ✅ v2.1.1 起已创建 |
| 28 | `static/admin.html` 描述缺失 | 实际存在，44KB 静态页面 |
| 29 | `repositories/__init__.py` 注释 | 与实际一致 |
| 30 | **MCP 服务端协议版本 v3.0** | `SERVER_VERSION = "3.0.0"`，旧文档未明确（v2.1.x 描述为 v2.1.2） |

### 14.4 安全相关警告

| # | 项 | 说明 | 状态 |
| - | - | ---- | --- |
| 31 | Silverbullet `read_file(path)` 等 | `path` 直接来自 URL | ✅ v2.1.1 已修复（`Sanitizer.clean_path`） |
| 32 | `clean_string` / `clean_id` / `clean_account` / `sanitize_*` | 模块导出但无调用方 | ✅ v2.1.1 已修复（仅保留 `clean_string` / `clean_search_keyword` / `clean_path`） |
| 33 | `services/auth_storage_silverbullet.py` | 文件存在但未挂载使用 | ✅ v2.1.1 已修复（删除） |
| - | `python-jose` / `passlib` 未使用 | 列在依赖中但代码未 import | ✅ v2.1.1 已修复（从 `requirements.txt` 和 `pyproject.toml` 移除） |
| 34 | **SystemFilesService 路径白名单** | v3.0 新增：路径必须先过白名单再过 `Sanitizer.clean_path` 双重校验 | ✅ v3.0 已修复 |
| 35 | **`endpoint.py` 删除的安全收益** | 第三方接口调用业务改用 MCP `md_*` 工具，统一鉴权链路 | ✅ v3.0 已重构 |

---

## 15. 项目评估与建议

### 15.1 整体评价

| 维度 | 评分 | 说明 |
| ---- | --- | ---- |
| 代码组织 | ★★★★★ | 分层清晰（路由/服务/仓库/模型/中间件 + mcp/md 四层），关注点分离良好 |
| 类型安全 | ★★★★☆ | 全面使用 Pydantic 2.x；少数地方缺少返回类型注解 |
| 错误处理 | ★★★★☆ | 统一的 AppError 体系（迁到 core/）+ 全局异常处理器；MCP 错误格式已统一为 JSON 字符串 |
| 异步一致性 | ★★★★★ | `_require_user` async（v2.1.1 修复）+ Repository 锁正确实现 + LangChain `asyncio.to_thread` |
| 安全设计 | ★★★★☆ | Sanitizer.clean_path 落点（v2.1.1）+ SystemFilesService 白名单（v3.0）+ MD scope 三层权限（v3.0） |
| 可测试性 | ★★★★★ | v3.0 共 11 个测试目录，覆盖协议层 / MD 子模块 / 相似度算法 / 路径解析 |
| 可维护性 | ★★★★★ | v3.0 删除所有 dead code（`shared/` / `utils/` / `auth_storage_silverbullet.py` / `endpoint.py`）；目录结构清晰（`mcp/` + `mcp/md/`） |
| **可移植性** | ★★★★☆ | stdio 模式让 MCP 客户端**完全离线工作**（仅依赖 psw 仓库源码 + .env） |
| 可扩展性 | ★★★★★ | MCP `mcp/<name>/` 子包热插拔；存储后端通过 Repository 抽象易于替换；LLM 通过 LangChain 适配层支持多 provider |
| 性能 | ★★★★☆ | 修复了 DocumentService N+1；Repository 写锁保证 ID 原子性；MD 业务减少不必要的文件 I/O |
| 文档质量 | ★★★★☆ | v3.0 重写 MCP_API_DOCS.md + PSW_DESIGN.md 全面反映实际状态（4 工具 + mcp/ 结构 + MD 三层 scope） |

### 15.2 优先修复项（按 ROI 排序）

#### P0 — 安全/正确性

1. **IP 过滤豁免 `/api/v1/context/*`**：
   ```python
   EXEMPT_PATHS = {
       "/health",
       "/api/v1/context/health",
       "/docs", "/redoc", "/openapi.json",
   }
   def is_exempt(path: str) -> bool:
       if path in EXEMPT_PATHS: return True
       if path.startswith(("/docs", "/redoc", "/api/v1/context/")): return True
       return False
   ```

2. **`service_type` Schema 范围修正**：
   ```python
   service_type: int = Field(default=0, ge=0, le=2)
   ```

3. **`config.py` 错误信息 print 改 stderr**（保护 stdio 模式）：
   ```python
   print("\n" + "="*70, file=sys.stderr)
   ```

#### P1 — 性能与可维护性

4. **实现缓存空值防护**：在 Repository 的 `get_by_id` miss 时写入 `<NULL>` 占位（防穿透）
5. **补充路由级集成测试**（`tests/test_routers/`）
6. **`routers/silverbullet.py` 是否保留决策**：v3.0 代码仍挂载但文档描述"已弃用"，建议二选一（保留则更新文档；删除则移除 `routers/__init__.py:7,23`）

#### P2 — 工程化

7. **补充 `mcp/llm_controller` 单元测试**：LangChain 抽象层 + usage log 落库
8. **补充 `services/system_files_service` 单元测试**：白名单 + Sanitizer 双重校验
9. **补充 `mcp/md/retriever` 边界测试**：path 缺失 / auto-create / source_path 各种边界

### 15.3 中长期建议

1. **存储升级路径**：随着数据量增长，应考虑迁移到 SQLite（单文件、零运维）或 PostgreSQL（多机）。可保持 Repository 抽象不变。
2. **MCP 流式响应**：当前 `tools/call` 返回整段 JSON，建议支持增量流式（OpenCode 客户端可更好展示进度）。
3. **业务级 abilities 消费**：让 `service.abilities` 与 Agent 类型（sisyphus/oracle/librarian）联动，用于上下文检索的范围过滤。
4. **统一审计日志**：在路由层增加 `audit_log_middleware`，记录所有写操作到独立 JSON 文件。
5. **健康检查增强**：当前 `/health` 仅返回 `ok`，应检查 SilverBullet 连接、缓存后端、JSON 文件可读性。

---

## 16. 附录

### 16.1 项目关键文件清单（v3.0）

| 类别        | 文件 / 目录                                      |
| --------- | --------------------------------------------- |
| 应用入口      | `src/psw/main.py`, `src/psw/config.py`          |
| 路由（12 个）  | `src/psw/routers/` (12 个文件)                   |
| 业务服务（7 个） | `src/psw/services/` (7 个文件)                   |
| 仓库（9 个实体） | `src/psw/repositories/` (2 个文件)                |
| 模型        | `src/psw/models/silverbullet_models.py`          |
| Schema（9 个） | `src/psw/schemas/` (9 个文件)                     |
| 中间件       | `src/psw/middleware/` (3 个文件)                   |
| 核心        | `src/psw/core/` (2 个文件 + `__init__.py`)            |
| 缓存        | `src/psw/cache/` (2 个文件 + `__init__.py`)            |
| 认证        | `src/psw/auth/` (2 个文件 + `__init__.py`)            |
| MCP（5 个 + 4 子模块） | `src/psw/mcp/` (4 个文件 + `mcp/md/` 4 个) + `mcp_stdio_server.py` |
| 管理后台      | `static/admin.html`                              |
| 部署        | `Dockerfile`, `docker-compose.yml`, `docker-compose.local.yml` |
| 配置        | `pyproject.toml`, `requirements.txt`, `.env`        |

### 16.2 关键路径速查

| 用途                | 路径                                              |
| ----------------- | ----------------------------------------------- |
| 健康检查              | `GET /health`                                   |
| 登录                | `POST /api/v1/auth/login`                       |
| 当前用户信息            | `GET /api/v1/auth/me`                           |
| MCP 直接模式          | `POST /api/v1/context/mcp`                      |
| MCP SSE 建立        | `GET /api/v1/context/mcp`                       |
| MCP 工具列表          | `GET /api/v1/context/tools`                     |
| 项目列表              | `GET /api/v1/projects`                          |
| 创建项目              | `POST /api/v1/projects`                         |
| 项目下服务列表           | `GET /api/v1/projects/{pid}/services`           |
| 服务下文档列表           | `GET /api/v1/services/{sid}/documents`          |
| MD 文件列表（按 scope）  | `GET /api/v1/files?scope=project|shared|system` |
| 关键词列表             | `GET /api/v1/keywords`                          |
| 系统文件列表            | `GET /api/v1/system-files`                      |
| LLM 统计             | `GET /api/v1/admin/llm/stats?recent_limit=20`   |
| LLM 配置             | `GET /api/v1/admin/llm/config`                  |

### 16.3 关键依赖版本（v3.0 `pyproject.toml` 实际）

```toml
[project]
name = "psw"
version = "1.0.0"  # 注意：版本号未跟随 PSW_DESIGN.md / MCP_API_DOCS.md 文档号变更
dependencies = [
    "fastapi>=0.109.0",
    "uvicorn[standard]>=0.27.0",
    "redis>=5.0.0",
    "pydantic>=2.5.0",
    "pydantic-settings>=2.1.0",
    "pyjwt>=2.8.0",
    "bcrypt>=4.1.0",
    "httpx>=0.26.0",
    "python-multipart>=0.0.6",
    "mcp>=1.0.0,<2.0.0",
    "langchain-core>=0.3.0",         # v3.0 新增
    "langchain-anthropic>=0.2.0",    # v3.0 新增
    "langchain-openai>=0.2.0"        # v3.0 新增
]
```

> **v2.1.1 已清理**：`python-jose[cryptography]` 与 `passlib[bcrypt]`（代码未使用，列入即冗余）
> **v3.0 新增**：`langchain-core` + `langchain-anthropic` + `langchain-openai`

### 16.4 参考资料

- [FastAPI 官方文档](https://fastapi.tiangolo.com/)
- [SilverBullet 文档](https://silverbullet.md/)
- [MCP 协议规范 (2024-11-05)](https://spec.modelcontextprotocol.io/)
- [JSON-RPC 2.0 规范](https://www.jsonrpc.org/specification)
- [LangChain 文档](https://python.langchain.com/)

### 16.5 版本历史

| 版本 | 日期 | 说明 |
| ---- | ---- | ---- |
| 1.0.0 | 2026-04-08 | 初始版本（PostgreSQL + SQLAlchemy） |
| 1.1.0 | 2026-04-14 | 新增 Silverbullet 集成 |
| 1.2.0 | 2026-04-26 | 新增 project_context 模块 |
| 2.0.0 | 2026-05-06 | 全面更新（文档管理、中间件、异常体系、输入清洗、密码管理、MCP 工具集、测试体系、服务模型重构、配置重构、部署配置更新） |
| 2.1.0 | 2026-06-10 | 存储架构重构：PostgreSQL → SilverBullet JSON 文件；启动强依赖 Silverbullet；MCP 支持 SSE；24 个 MCP 工具；新增管理后台 UI；服务类型新增 `SILVERBULLET(2)`；`password` 强化校验；新增 `SILVERBULLET_DATA_DIR` 等环境变量；本版本重写设计文档并新增"项目评估与建议"章节 |
| 2.1.1 | 2026-06-10 | **清理与加固**：去除 `must_change_password` 字段；修复 DocumentService 列表 N+1；Repository 写操作加入文件锁（保证 ID 原子性）；`_require_user` 改为 async；Silverbullet `read_file/write_file/delete_file/file_exists` 入口处调用 `Sanitizer.clean_path`；移除 `python-jose` / `passlib` 依赖；删除 `auth_storage_silverbullet.py` + Sanitizer dead code；修复 `repositories <-> services` 循环依赖；新增 8 个测试文件 / 83 个测试用例全部通过 |
| 2.1.2 | 2026-06-10 | **stdio MCP 直连 + opencode 本地集成**：新增 `src/psw/mcp_stdio_server.py`（91 行）作为 `python -m psw.mcp_stdio_server` 入口；复用 `tools.py::MCP_TOOLS` 全部 28 工具（**修正文档 24→28**）；零 uvicorn、零 HTTP 桥接、零端口冲突；`mcp` Python SDK 1.27 加入依赖；新增 `tests/test_mcp_stdio_server/` 8 个端到端测试；`~/.config/opencode/opencode.jsonc` 追加 `mcp.psw-local` 段；MCP_API_DOCS.md 新增 §11 stdio 模式 / §12 双模式指南 / §13 客户端配置；总测试 83→91 全部通过 |
| **3.0.0** | **2026-06-14** | **MD 子模块化 + LangChain LLM 抽象 + 三层 scope 文件管理**：MCP 工具集从 28 精简到 **4**（`login + md_query + md_delete + md_upsert`）；`project_context/` 重构为 `mcp/` + `mcp/md/` 子包（path_parser / matcher / retriever / operations 四层拆分）；`shared/` 目录清理（迁入 `core/`）；`utils/` 目录清理（迁入 `core/sanitizers.py`）；`endpoint.py` 路由删除（业务改用 MCP `md_*` 工具）；新增 `keyword` / `llm_admin` / `file_management` / `system_files` 4 个路由 + `env_writer` 工具；`document.scope` 三层分类（`project / shared / system`）+ `manifest.file_type` 三层分类；MD 文档双写策略（JSON + Silverbullet 真实文件）；**Silverbullet gzip 压缩已禁用**（修复服务端不解压 bug，直接明文 PUT）；新增 LangChain 三个依赖（`langchain-core` + `langchain-anthropic` + `langchain-openai`）→ `mcp/llm_controller.py` 统一 LLM 抽象 + 自动 Token 计量到 `LLMUsageLog`；MCP 服务端协议升级到 `SERVER_VERSION = "3.0.0"`：SSE 会话 TTL/上限（`SSE_SESSION_TTL_SECONDS = 30 * 60` / `SSE_SESSION_MAX_COUNT = 100`）、`_inject_auth_token` 支持批量请求、SSE 首事件名 `ready` → `endpoint`、错误脱敏；新增 `tests/test_mcp_v3/`（3 个集成测试）+ `tests/test_md_matcher/` + `tests/test_md_service/`，总测试 91 → **~110**；MCP_API_DOCS.md + PSW_DESIGN.md 全面重写以反映 v3.0 实际状态 |
