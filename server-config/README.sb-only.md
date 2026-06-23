# 方案 3 & 4 — Silverbullet 单独部署

> **适用**：方案 3（简单版） & 方案 4（研发版）专用
> **对应 INSTALL.md**：[`../INSTALL.md`](../INSTALL.md) §1.3 / §1.4
> **配置文件**：`docker-compose.sb-only.yml` + `.env.sb-only.example`

## 1. 启动组件

| 组件 | 端口 | 角色 |
| --- | --- | --- |
| `silverbullet` | 3000 | 文档库（**唯一**组件） |

**PSW 服务不在服务器**：
- 方案 3：PSW 在本地以 stdio 模式 spawn
- 方案 4：PSW 在本地以 HTTP 模式运行（uvicorn），opencode 通过远程 HTTP 调本地

**适用场景**：
- 个人开发 / 出差 / 离线场景
- 服务器资源有限、不想跑完整 PSW
- PSW 服务跑在本地电脑上，文档库跑在服务器上供多端共享
- 改源码调试时，本地启动 PSW 直连服务器 SB

## 2. 方案 3 vs 方案 4 区别

| 维度 | 方案 3（简单版） | 方案 4（研发版） |
| --- | --- | --- |
| PSW 服务位置 | 本地 stdio（无 HTTP） | 本地 HTTP（uvicorn） |
| opencode 接入方式 | `type: "local"` (stdio) | `type: "remote"` (HTTP) |
| opencode 工具前缀 | `psw-local_*` | `psw_*` |
| PSW 启动命令 | `python -m psw.mcp_stdio_server` | `uvicorn psw.main:app` |
| 需改源码 | 否 | 是（推荐） |
| Token 传递 | 显式 `arguments.token` | 自动 `Authorization: Bearer` |
| 适合 | 用户/小团队、想直接用 | 改 PSW 源码、想测 HTTP 全栈 |

## 3. 部署流程

```
┌─────────────────────────────────────────────────────────────┐
│ 1. 准备服务器                                                │
│    - 安装 Docker 20.10+ / Docker Compose v2                  │
│    - 1GB+ 内存（只需 SB）                                     │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 2. 准备 .env                                                │
│    cp .env.sb-only.example .env                              │
│    生成强密钥：openssl rand -hex 16 > SILVERBULLET_PASSWORD  │
│    建议填 SILVERBULLET_EXTERNAL_URL（公网域名/IP）             │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 3. 拉取镜像                                                  │
│    docker pull zefhemel/silverbullet:latest                 │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 4. 启动                                                      │
│    docker compose -f docker-compose.sb-only.yml up -d        │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 5. 验证                                                      │
│    curl http://<SB_HOST>:3000                                │
└─────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────┐
│ 6. 本地接入（方案 3 → INSTALL.md §1.3 / 方案 4 → §1.4）       │
└─────────────────────────────────────────────────────────────┘
```

## 4. 详细步骤

### 4.1 准备服务器

**系统要求**：
- Linux（推荐 Ubuntu 22.04+ / Debian 12+）
- Docker 20.10+ / Docker Compose v2
- **1GB+ 内存**（只跑 SB，约 150MB）
- 5GB+ 磁盘空间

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
└── server-config/
    ├── docker-compose.sb-only.yml
    ├── .env.sb-only.example
    ├── .env                # 部署时手动创建
    └── README.sb-only.md   # 本文件
```

```bash
sudo mkdir -p /opt/psw/server-config
sudo cp docker-compose.sb-only.yml .env.sb-only.example README.sb-only.md /opt/psw/server-config/
sudo chown -R $USER:$USER /opt/psw
```

### 4.2 准备 `.env`

```bash
cd /opt/psw/server-config/
cp .env.sb-only.example .env
```

**生成 SB 密码**：

```bash
SILVERBULLET_PASSWORD=$(openssl rand -hex 16)
sed -i "s|^SILVERBULLET_PASSWORD=.*|SILVERBULLET_PASSWORD=${SILVERBULLET_PASSWORD}|" .env
```

**填公网 URL**（推荐）：

```bash
# 改成你的实际域名或 IP
sed -i "s|^SILVERBULLET_EXTERNAL_URL=.*|SILVERBULLET_EXTERNAL_URL=https://sb.example.com|" .env
```

> ⚠️ **SILVERBULLET_EXTERNAL_URL 必须填**：方案 3 的 opencode 在本地 spawn stdio 进程，
> 进程内 PSW 通过 `SILVERBULLET_URL` 连接服务器 SB，URL 必须是外部可达的，
> 不能是 `http://silverbullet:3000`（容器内服务名，本机不可见）。

### 4.3 拉取并启动

```bash
docker pull zefhemel/silverbullet:latest

cd /opt/psw/server-config/
docker compose -f docker-compose.sb-only.yml up -d

# 查看状态
docker compose -f docker-compose.sb-only.yml ps
```

**预期输出**：

```
NAME                STATUS              PORTS
psw_silverbullet    Up (healthy)        0.0.0.0:3000->3000/tcp
```

### 4.4 验证

```bash
# 健康检查
curl http://localhost:3000

# 外部可达性测试（用你配置的 SILVERBULLET_EXTERNAL_URL）
curl http://<SB_EXTERNAL>
```

## 5. 运维快捷命令

```bash
# 跟踪日志
docker compose -f docker-compose.sb-only.yml logs -f silverbullet

# 重启 / 停机
docker compose -f docker-compose.sb-only.yml restart silverbullet
docker compose -f docker-compose.sb-only.yml down          # 停止（数据卷保留）
docker compose -f docker-compose.sb-only.yml down -v       # ⚠️ 停止+删数据卷
```

## 6. 数据备份

```bash
# Silverbullet 数据卷
docker run --rm \
  -v psw_silverbullet-data:/data:ro \
  -v $(pwd)/backups:/backup \
  alpine tar czf /backup/silverbullet-$(date +%Y%m%d).tar.gz /data

# SB 密码配置
cp .env backups/env-$(date +%Y%m%d).bak
```

## 7. 本地 PSW 配置（方案 3 / 方案 4 共用部分）

**`psw-main/.env`** 模板：

```bash
cd /path/to/PSW/psw-main/
cp .env.example .env
vim .env
```

```env
# 必填：JWT 签名密钥
SECRET_KEY=<openssl rand -hex 32>

# 必填：外部可达的 SB URL
SILVERBULLET_URL=https://sb.example.com
SILVERBULLET_EXTERNAL_URL=https://sb.example.com
SILVERBULLET_USER=admin
SILVERBULLET_PASSWORD=<与服务器 .env.sb-only 中的 SILVERBULLET_PASSWORD 一致>

# 必填：本地管理员账号
ADMIN_ACCOUNT=admin
ADMIN_PASSWORD=<你的密码>

# 留空：Redis（方案 3/4 不使用）
# REDIS_URL=

# 留空：本地 stdio/HTTP 模式无需 ROOT_PATH
# ROOT_PATH=

DEBUG=true  # 本地开发

# LLM 配置
LLM_PROVIDER=anthropic
LLM_MODEL=your-model-name
LLM_API_KEY=your-llm-api-key
LLM_BASE_URL=https://your-llm-endpoint
```

**后续步骤**：
- **方案 3**：见 [`../INSTALL.md`](../INSTALL.md) §1.3 第 3 步及之后 → opencode 本地 stdio 配置
- **方案 4**：见 [`../INSTALL.md`](../INSTALL.md) §1.4 第 3 步及之后 → opencode 远程 HTTP 配置 + 启动本地 uvicorn

## 8. 故障排查

| 现象 | 可能原因 | 解决 |
| --- | --- | --- |
| `curl http://localhost:3000` 失败 | 容器未启动 | `docker compose -f docker-compose.sb-only.yml ps` |
| 本地 stdio spawn 报 `SILVERBULLET ping failed` | `SILVERBULLET_URL` 用了容器内服务名 | 改用外部可达 URL |
| 本地 stdio spawn 报 `401 Unauthorized` | `SILVERBULLET_PASSWORD` 不一致 | 检查服务器 `.env` 与本地 `psw-main/.env` |
| 本地 HTTP 启动报 `SECRET_KEY is required` | `psw-main/.env` 缺失 `SECRET_KEY` | 重新生成并填入 |

## 9. 安全建议

1. **`.env` 权限**：`chmod 600 .env`
2. **不要把 `.env` 提交到 git**
3. **SB 必须强密码**：`openssl rand -hex 16` 生成
4. **生产环境必须 HTTPS**：用 Nginx/Caddy 反向代理
5. **SB 后台加认证网关**：不要把 SB 3000 端口直接暴露公网

## 10. 详细参考

- 方案 3 接入步骤：[`../INSTALL.md`](../INSTALL.md) §1.3
- 方案 4 接入步骤：[`../INSTALL.md`](../INSTALL.md) §1.4
- 本地开发环境：[`../INSTALL.md`](../INSTALL.md) §2
- 方案 1 完整版：[`./README.full.md`](./README.full.md)
- 方案 2 轻量版：[`./README.lite.md`](./README.lite.md)
- PSW 设计文档：[`../docx/PSW_DESIGN.md`](../docx/PSW_DESIGN.md) §7 部署设计
