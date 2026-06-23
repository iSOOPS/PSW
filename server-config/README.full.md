# 方案 1 完整版 — PSW + Silverbullet + Redis

> **适用**：高 QPS / 分布式 / 完整生产环境
> **对应 INSTALL.md**：[`../INSTALL.md`](../INSTALL.md) §1.1
> **配置文件**：`docker-compose.full.yml` + `.env.full.example`

## 1. 启动组件

| 组件 | 端口 | 角色 |
| --- | --- | --- |
| `psw` | 8000 | PSW 主服务（HTTP API + MCP） |
| `silverbullet` | 3000 | 文档库（MD 存储） |
| `redis` | 6379 | 分布式缓存 + Session |

## 2. 部署流程

```
┌─────────────────────────────────────────────────────────────┐
│ 1. 准备服务器（首次）                                          │
│    - 安装 Docker 20.10+ / Docker Compose v2                  │
│    - 创建 psw 用户、目录                                       │
│    - 复制本目录到服务器                                          │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. 准备 .env                                                │
│    cp .env.full.example .env                                  │
│    生成强密钥：openssl rand -hex 32 > SECRET_KEY 等          │
│    必须填：SECRET_KEY / ADMIN_PASSWORD / SILVERBULLET_PASSWORD / REDIS_PASSWORD
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. 构建镜像（开发机或 CI）                                     │
│    cd ../psw-main  # build context 必须是 psw-main/         │
│    docker build -t harbor.nnkcy.com/library/psw:latest \    │
│        -f ../server-config/Dockerfile .                     │
│    docker push harbor.nnkcy.com/library/psw:latest          │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 4. 拉取镜像到服务器                                            │
│    docker pull harbor.nnkcy.com/library/psw:latest          │
│    docker pull zefhemel/silverbullet:latest                 │
│    docker pull redis:7-alpine                               │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 5. 启动服务                                                  │
│    cd server-config/                                         │
│    docker compose -f docker-compose.full.yml up -d           │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 6. 验证                                                     │
│    docker compose -f docker-compose.full.yml ps              │
│    curl http://localhost:8000/health                       │
│    访问 http://<PSW_HOST>:8000/admin.html               │
└─────────────────────────────────────────────────────────────┘
```

## 3. 详细步骤

### 3.1 准备服务器

**系统要求**：
- Linux（推荐 Ubuntu 22.04+ / Debian 12+）
- Docker 20.10+ / Docker Compose v2
- **3GB+ 内存**（PSW ~200MB + Silverbullet ~150MB + Redis ~200MB）
- 10GB+ 磁盘空间

**安装 Docker**（Ubuntu/Debian）：

```bash
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER
# 重新登录生效
```

**目录结构**：

```bash
/opt/psw/
├── server-config/        # 本目录
│   ├── docker-compose.full.yml
│   ├── Dockerfile
│   ├── .env.full.example
│   ├── .env              # 部署时手动创建
│   └── README.full.md    # 本文件
└── psw-main/             # 镜像构建 context
```

```bash
sudo mkdir -p /opt/psw/server-config
sudo cp docker-compose.full.yml Dockerfile .env.full.example README.full.md /opt/psw/server-config/
sudo chown -R $USER:$USER /opt/psw
```

### 3.2 准备 `.env`

```bash
cd /opt/psw/server-config/
cp .env.full.example .env
```

**生成强随机密钥**：

```bash
SECRET_KEY=$(openssl rand -hex 32)
sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${SECRET_KEY}|" .env

ADMIN_PASSWORD=$(openssl rand -hex 16)
sed -i "s|^ADMIN_PASSWORD=.*|ADMIN_PASSWORD=${ADMIN_PASSWORD}|" .env

SILVERBULLET_PASSWORD=$(openssl rand -hex 16)
sed -i "s|^SILVERBULLET_PASSWORD=.*|SILVERBULLET_PASSWORD=${SILVERBULLET_PASSWORD}|" .env

REDIS_PASSWORD=$(openssl rand -hex 16)
sed -i "s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=${REDIS_PASSWORD}|" .env

# REDIS_URL 需要带密码（与 REDIS_PASSWORD 一致）
REDIS_URL="redis://:${REDIS_PASSWORD}@redis:6379/0"
sed -i "s|^REDIS_URL=.*|REDIS_URL=${REDIS_URL}|" .env
```

**手动调整其他变量**：

```bash
vim .env
```

关键项：
- `PSW_HOST_PORT` / `SB_HOST_PORT` / `REDIS_HOST_PORT`：宿主机对外端口
- `ROOT_PATH`：仅反向代理（nginx 子路径转发）场景填写；直连留空。注意 ROOT_PATH 不影响路由匹配，客户端 URL 永远用实际路径（`/api/v1/...`、`/health`）
- `ADMIN_UI_ENABLED`：是否启用管理后台（默认 true）
- `LLM_*`：MCP 工具调用的 LLM 配置（语义改写/抽取）

### 3.3 构建并推送镜像

> 重要：`docker build` 的 build context **必须**是 `psw-main/` 目录。

```bash
cd /opt/psw/psw-main/  # 或你的代码目录
docker build \
  -t harbor.nnkcy.com/library/psw:latest \
  -f ../server-config/Dockerfile .

docker push harbor.nnkcy.com/library/psw:latest
```

### 3.4 拉取镜像

```bash
docker pull harbor.nnkcy.com/library/psw:latest
docker pull zefhemel/silverbullet:latest
docker pull redis:7-alpine
```

### 3.5 启动服务

```bash
cd /opt/psw/server-config/
docker compose -f docker-compose.full.yml up -d

# 查看状态
docker compose -f docker-compose.full.yml ps
```

**预期输出**：

```
NAME                STATUS              PORTS
psw                 Up (healthy)        0.0.0.0:8000->8000/tcp
psw_silverbullet    Up (healthy)        0.0.0.0:3000->3000/tcp
psw_redis           Up (healthy)        0.0.0.0:6379->6379/tcp
```

### 3.6 验证

```bash
# 健康检查
curl http://localhost:8000/health

# 列出 MCP 工具
curl -X POST http://localhost:8000/api/v1/context/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# 登录拿 token
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"account\":\"admin\",\"password\":\"$(grep ^ADMIN_PASSWORD= .env | cut -d= -f2)\"}"

# 访问管理后台
echo "http://$(hostname -I | awk '{print $1}'):8000/admin.html"

# 验证 Redis
docker exec -it psw_redis redis-cli -a "$(grep ^REDIS_PASSWORD= .env | cut -d= -f2)" ping
# 期望输出：PONG
```

## 4. 运维快捷命令

```bash
# 跟踪日志
docker compose -f docker-compose.full.yml logs -f psw
docker compose -f docker-compose.full.yml logs -f silverbullet
docker compose -f docker-compose.full.yml logs -f redis

# 重启 / 停机
docker compose -f docker-compose.full.yml restart psw
docker compose -f docker-compose.full.yml down          # 停止（数据卷保留）
docker compose -f docker-compose.full.yml down -v       # ⚠️ 停止+删数据卷

# 升级镜像
docker compose -f docker-compose.full.yml pull psw
docker compose -f docker-compose.full.yml up -d psw
```

## 5. 升级 / 数据备份

### 5.1 升级镜像

```bash
cd /opt/psw/server-config/
docker compose -f docker-compose.full.yml pull psw
docker compose -f docker-compose.full.yml up -d psw
docker compose -f docker-compose.full.yml logs -f psw
```

### 5.2 数据备份

```bash
# Silverbullet 数据卷
docker run --rm \
  -v psw_silverbullet-data:/data:ro \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/silverbullet-$(date +%Y%m%d).tar.gz /data

# Redis 数据卷（可选）
docker run --rm \
  -v psw_redis-data:/data:ro \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/redis-$(date +%Y%m%d).tar.gz /data

# PSW 配置（.env）
cp .env backups/env-$(date +%Y%m%d).bak
```

## 6. 故障排查

| 现象 | 可能原因 | 解决 |
| --- | --- | --- |
| `docker compose up` 报 `SECRET_KEY must be set` | `.env` 中 `SECRET_KEY` 仍是占位符 | 生成强随机值：`openssl rand -hex 32` |
| `psw` 容器 `unhealthy` | SB / Redis 健康检查失败 | `docker compose logs psw` |
| `redis` 容器 `unhealthy` | `REDIS_PASSWORD` 与 compose 不一致 | 检查 `.env` 中 `REDIS_PASSWORD` |
| 登录返回 401 | `ADMIN_PASSWORD` 与 `.env` 不一致 | 改 `.env` → `docker compose restart psw` |
| `tools/list` 返回空 | URL 路径错（带了 `/psw` 前缀） | URL 必须是 `/api/v1/context/mcp`（不带 `/psw`）；直连时 ROOT_PATH 留空 |
| `Connection refused` (远程访问) | 防火墙 / 端口未开放 | `sudo ufw allow 8000/tcp` |

## 7. 安全建议

1. **`.env` 权限**：`chmod 600 .env`
2. **不要把 `.env` 提交到 git**：本目录的 `.gitignore` 应包含 `.env`
3. **定期轮换密钥**：建议每 90 天轮换 `SECRET_KEY`（会使用户 token 全部失效）
4. **启用 HTTPS**：用 Nginx/Caddy 反向代理，加 Let's Encrypt 证书
5. **管理后台加认证网关**：不要把 admin.html 直接暴露公网
6. **镜像漏洞扫描**：`docker scout cves harbor.nnkcy.com/library/psw:latest`

## 8. 详细参考

- 部署流程浓缩版：[`../INSTALL.md`](../INSTALL.md) §1.1
- PSW 设计文档：[`../docx/PSW_DESIGN.md`](../docx/PSW_DESIGN.md) §7 部署设计
- 项目总入口：[`../README.md`](../README.md)
- 环境变量对照：[`../psw-main/.env.example`](../psw-main/.env.example)（本地开发版）
