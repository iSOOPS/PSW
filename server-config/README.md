# PSW 服务器配置指南

> **本目录定位**：服务器侧部署 PSW 的全部 Docker 配置文件和环境变量模板。
> **客户端侧配置**（opencode 接入）见 [`../docx/INSTALL.md`](../docx/INSTALL.md) §3。

---

## 文件清单

| 文件 | 用途 |
|---|---|
| `Dockerfile` | PSW 镜像多阶段构建（build context = `psw-main/`） |
| `docker-compose.full.yml` | 方案 1：PSW + Silverbullet + Redis（高 QPS / 分布式） |
| `docker-compose.lite.yml` | 方案 2：PSW + Silverbullet（个人/小团队） |
| `docker-compose.sb-only.yml` | 方案 3 & 4：仅 Silverbullet（PSW 在本地运行） |
| `.env.full.example` | 方案 1 的 env 模板 |
| `.env.lite.example` | 方案 2 的 env 模板 |
| `.env.sb-only.example` | 方案 3 & 4 的 env 模板 |

---

## 快速开始

### 1. 选择部署变体

| 变体 | 组件 | 内存 | 适用场景 |
|---|---|---|---|
| **完整版**（方案 1） | PSW + SB + Redis | 3GB+ | 高 QPS / 分布式 / 多实例 |
| **轻量版**（方案 2） | PSW + SB | 2GB+ | 个人/小团队 / 低资源 |
| **SB 单独**（方案 3 & 4） | SB | 1GB+ | PSW 在本地运行 |

### 2. 构建并推送 PSW 镜像

```bash
# build context 必须是 psw-main/（不是 server-config/）
cd ../psw-main/
docker build -t harbor.nnkcy.com/library/psw:latest -f ../server-config/Dockerfile .
docker push harbor.nnkcy.com/library/psw:latest
```

### 3. 复制 env 模板并填写

```bash
cd ../server-config/

# 按选择的变体复制对应模板
cp .env.full.example .env    # 或 .env.lite.example / .env.sb-only.example
$EDITOR .env
```

**必填字段**（所有变体）：
- `PSW_ADMIN_API_KEY` — `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`
- `SILVERBULLET_PASSWORD` — `openssl rand -hex 16`

**方案 1 额外必填**：
- `REDIS_URL` — `redis://:$(openssl rand -hex 16)@redis:6379/0`
- `REDIS_PASSWORD` — 与 REDIS_URL 中的密码一致

### 4. 启动

```bash
# 按变体选择 compose 文件
docker compose -f docker-compose.full.yml up -d      # 方案 1
docker compose -f docker-compose.lite.yml up -d       # 方案 2
docker compose -f docker-compose.sb-only.yml up -d    # 方案 3 & 4
```

### 5. 验证

```bash
docker compose -f docker-compose.full.yml ps          # 所有容器 healthy
curl http://localhost:${PSW_HOST_PORT:-8000}/health   # HTTP 200
```

---

## 端口映射

| 变量 | 默认 | 容器内 | 说明 |
|---|---|---|---|
| `PSW_HOST_PORT` | 8000 | 8000 | PSW HTTP 服务 |
| `SB_HOST_PORT` | 3000 | 3000 | Silverbullet Web UI |
| `REDIS_HOST_PORT` | 6379 | 6379 | Redis（仅方案 1） |

---

## env 字段速查

> 详细字段说明见各 `.env.*.example` 文件内的中文注释。

| 字段 | 方案 1 | 方案 2 | 方案 3 & 4 | 说明 |
|---|---|---|---|---|
| `PSW_ADMIN_API_KEY` | ✅ 必填 | ✅ 必填 | — | 管理员 apiKey（≥16 字符） |
| `SILVERBULLET_URL` | ✅ | ✅ | — | SB 内网地址（compose 网络用服务名） |
| `SILVERBULLET_USER` | admin | admin | admin | SB 用户名 |
| `SILVERBULLET_PASSWORD` | ✅ | ✅ | ✅ | SB 密码 |
| `SILVERBULLET_EXTERNAL_URL` | 可选 | 可选 | ✅ 必填 | 外部可达 URL |
| `SILVERBULLET_DEFAULT_PATH` | psw/notes | psw/notes | — | 默认文档路径 |
| `REDIS_URL` | ✅ 必填 | **禁填** | — | Redis 连接串 |
| `REDIS_PASSWORD` | ✅ | — | — | Redis 密码 |
| `ROOT_PATH` | 可选 | 可选 | — | 反向代理子路径 |
| `DEBUG` | false | false | — | 调试模式 |
| `ADMIN_UI_ENABLED` | true | true | — | 管理后台开关 |
| `LLM_PROVIDER` | anthropic | anthropic | — | LLM 提供方 |
| `LLM_MODEL` | ✅ | ✅ | — | LLM 模型名 |
| `LLM_API_KEY` | ✅ | ✅ | — | LLM API 密钥 |
| `LLM_BASE_URL` | ✅ | ✅ | — | LLM 端点 URL |

> **LLM 配置快速指南**见 [`../docx/INSTALL.md`](../docx/INSTALL.md) 附录 C。

---

## 管理后台

启动后访问：

```
http://<PSW_HOST>:${PSW_HOST_PORT:-8000}/管理后台
```

使用 `.env` 中的 `PSW_ADMIN_API_KEY` 登录。功能包括：项目管理、文件管理、LLM 管理、用户管理等。

---

## 相关文档

- [安装手册（完整流程）](../docx/INSTALL.md) — 部署方案决策树 + opencode 客户端接入
- [设计文档](../docx/PSW_DESIGN.md) — 架构 / 存储 / API / 安全
- [MCP 接口文档](../docx/MCP_API_DOCS.md) — 3 个工具的完整 schema
- [环境配置说明](../docx/ENVIRONMENT.md) — 开发环境搭建
- [卸载手册](../docx/UNINSTALL.md) — 清理流程
