# 方案 2 轻量版 — PSW + Silverbullet（不启用 Redis）

> **适用**：个人/小团队 / 低资源场景 / 不想配 Redis
> **对应 INSTALL.md**：[`../INSTALL.md`](../INSTALL.md) §1.2
> **配置文件**：`docker-compose.lite.yml` + `.env.lite.example`

## 1. 启动组件

| 组件 | 端口 | 角色 |
| --- | --- | --- |
| `psw` | 8000 | PSW 主服务（HTTP API + MCP） |
| `silverbullet` | 3000 | 文档库（MD 存储） |

**不启动 Redis**：
- PSW 自动降级到 Silverbullet 文件缓存
- `REDIS_URL` 必须保持**留空**
- 单实例足够，节省 ~200MB 内存

## 2. 何时选轻量版

| 场景 | 推荐方案 |
| --- | --- |
| Token/用户查询 QPS < 100 | ✅ 方案 2 |
| 单机部署、不需要分布式 Session | ✅ 方案 2 |
| 服务器内存 < 3GB | ✅ 方案 2 |
| 个人/小团队使用 | ✅ 方案 2 |
| 高 QPS（> 100/s） | ❌ 改用方案 1 |
| 分布式部署（多实例 PSW） | ❌ 改用方案 1 |

## 3. 部署流程

```
┌─────────────────────────────────────────────────────────────┐
│ 1. 准备服务器（首次）                                          │
│    - 安装 Docker 20.10+ / Docker Compose v2                  │
│    - 创建 psw 用户、目录                                       │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. 准备 .env                                                │
│    cp .env.lite.example .env                                  │
│    生成强密钥：openssl rand -hex 32 > SECRET_KEY 等          │
│    必填：SECRET_KEY / ADMIN_PASSWORD / SILVERBULLET_PASSWORD  │
│    ⚠️ 不要填 REDIS_URL                                       │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. 构建并推送 PSW 镜像                                        │
│    cd ../psw-main                                            │
│    docker build -t harbor.nnkcy.com/library/psw:latest \    │
│        -f ../server-config/Dockerfile .                     │
│    docker push harbor.nnkcy.com/library/psw:latest          │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 4. 拉取镜像                                                  │
│    docker pull harbor.nnkcy.com/library/psw:latest          │
│    docker pull zefhemel/silverbullet:latest                 │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 5. 启动                                                      │
│    docker compose -f docker-compose.lite.yml up -d           │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 6. 验证                                                      │
│    curl http://localhost:8000/psw/health                        │
└─────────────────────────────────────────────────────────────┘
```

## 4. 详细步骤

### 4.1 准备服务器

**系统要求**：
- Linux（推荐 Ubuntu 22.04+ / Debian 12+）
- Docker 20.10+ / Docker Compose v2
- **2GB+ 内存**（PSW ~200MB + Silverbullet ~150MB）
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
├── server-config/
│   ├── docker-compose.lite.yml
│   ├── Dockerfile
│   ├── .env.lite.example
│   ├── .env              # 部署时手动创建
│   └── README.lite.md    # 本文件
└── psw-main/
```

```bash
sudo mkdir -p /opt/psw/server-config
sudo cp docker-compose.lite.yml Dockerfile .env.lite.example README.lite.md /opt/psw/server-config/
sudo chown -R $USER:$USER /opt/psw
```

### 4.2 准备 `.env`

```bash
cd /opt/psw/server-config/
cp .env.lite.example .env
```

**生成强随机密钥**：

```bash
SECRET_KEY=$(openssl rand -hex 32)
sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${SECRET_KEY}|" .env

ADMIN_PASSWORD=$(openssl rand -hex 16)
sed -i "s|^ADMIN_PASSWORD=.*|ADMIN_PASSWORD=${ADMIN_PASSWORD}|" .env

SILVERBULLET_PASSWORD=$(openssl rand -hex 16)
sed -i "s|^SILVERBULLET_PASSWORD=.*|SILVERBULLET_PASSWORD=${SILVERBULLET_PASSWORD}|" .env
```

**手动调整其他变量**：

```bash
vim .env
```

> ⚠️ **务必确认** `.env` 中没有 `REDIS_URL=` 行（或保持注释状态）。
> 轻量版 PSW 进程检测到 `REDIS_URL` 非空会尝试连接，连接失败导致降级但不致命，但留着空值更干净。

### 4.3 构建并推送镜像

```bash
cd /opt/psw/psw-main/
docker build \
  -t harbor.nnkcy.com/library/psw:latest \
  -f ../server-config/Dockerfile .

docker push harbor.nnkcy.com/library/psw:latest
```

### 4.4 拉取镜像

```bash
docker pull harbor.nnkcy.com/library/psw:latest
docker pull zefhemel/silverbullet:latest
```

### 4.5 启动服务

```bash
cd /opt/psw/server-config/
docker compose -f docker-compose.lite.yml up -d

# 查看状态
docker compose -f docker-compose.lite.yml ps
```

**预期输出**：

```
NAME                STATUS              PORTS
psw                 Up (healthy)        0.0.0.0:8000->8000/tcp
psw_silverbullet    Up (healthy)        0.0.0.0:3000->3000/tcp
```

### 4.6 验证

```bash
# 健康检查
curl http://localhost:8000/psw/health

# 列出 MCP 工具
curl -X POST http://localhost:8000/psw/api/v1/context/mcp \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'

# 登录拿 token
curl -X POST http://localhost:8000/psw/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d "{\"account\":\"admin\",\"password\":\"$(grep ^ADMIN_PASSWORD= .env | cut -d= -f2)\"}"

# 访问管理后台
echo "http://$(hostname -I | awk '{print $1}'):8000/psw/admin.html"
```

## 5. 运维快捷命令

```bash
# 跟踪日志
docker compose -f docker-compose.lite.yml logs -f psw
docker compose -f docker-compose.lite.yml logs -f silverbullet

# 重启 / 停机
docker compose -f docker-compose.lite.yml restart psw
docker compose -f docker-compose.lite.yml down          # 停止（数据卷保留）
docker compose -f docker-compose.lite.yml down -v       # ⚠️ 停止+删数据卷

# 升级镜像
docker compose -f docker-compose.lite.yml pull psw
docker compose -f docker-compose.lite.yml up -d psw
```

## 6. 升级 / 数据备份

### 6.1 升级镜像

```bash
cd /opt/psw/server-config/
docker compose -f docker-compose.lite.yml pull psw
docker compose -f docker-compose.lite.yml up -d psw
docker compose -f docker-compose.lite.yml logs -f psw
```

### 6.2 数据备份

```bash
# Silverbullet 数据卷
docker run --rm \
  -v psw_silverbullet-data:/data:ro \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/silverbullet-$(date +%Y%m%d).tar.gz /data

# PSW 配置（.env）
cp .env backups/env-$(date +%Y%m%d).bak
```

## 7. 升级到方案 1（需要 Redis 时）

如果后期需要启用 Redis，可以从方案 2 平滑升级到方案 1：

```bash
cd /opt/psw/server-config/

# 1. 停止轻量版
docker compose -f docker-compose.lite.yml down

# 2. 准备方案 1 的 .env
cp .env.full.example .env
# 把 .env.lite 中的 SECRET_KEY / ADMIN_PASSWORD / SILVERBULLET_PASSWORD 复制过来
# 新增 REDIS_PASSWORD + REDIS_URL

# 3. 启动完整版
docker compose -f docker-compose.full.yml up -d
```

## 8. 故障排查

| 现象 | 可能原因 | 解决 |
| --- | --- | --- |
| `docker compose up` 报 `SECRET_KEY must be set` | `.env` 中 `SECRET_KEY` 仍是占位符 | 生成强随机值：`openssl rand -hex 32` |
| `psw` 容器 `unhealthy` | SB 健康检查失败 | `docker compose logs psw` |
| `tools/list` 返回空 | MCP 端点路由未生效 | 确认 `ROOT_PATH=/psw`，URL 必须是 `/psw/api/v1/context/mcp` |
| 登录返回 401 | `ADMIN_PASSWORD` 与 `.env` 不一致 | 改 `.env` → `docker compose restart psw` |
| 性能下降 / 缓存命中率低 | 单实例 SB 文件缓存达到上限 | 升级到方案 1 启用 Redis |

## 9. 安全建议

1. **`.env` 权限**：`chmod 600 .env`
2. **不要把 `.env` 提交到 git**：本目录的 `.gitignore` 应包含 `.env`
3. **定期轮换密钥**：建议每 90 天轮换 `SECRET_KEY`
4. **启用 HTTPS**：用 Nginx/Caddy 反向代理，加 Let's Encrypt 证书
5. **管理后台加认证网关**：不要把 admin.html 直接暴露公网
6. **镜像漏洞扫描**：`docker scout cves harbor.nnkcy.com/library/psw:latest`

## 10. 详细参考

- 部署流程浓缩版：[`../INSTALL.md`](../INSTALL.md) §1.2
- 方案 1 完整版：[`./README.full.md`](./README.full.md)
- PSW 设计文档：[`../docx/PSW_DESIGN.md`](../docx/PSW_DESIGN.md) §7 部署设计
- 项目总入口：[`../README.md`](../README.md)
- 环境变量对照：[`../psw-main/.env.example`](../psw-main/.env.example)（本地开发版）
