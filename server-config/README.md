# PSW 服务器部署指南

> **本文档**：PSW 项目的 3 种服务器侧部署配置（按 INSTALL.md 决策树选方案）。
> **前置阅读**：[`../INSTALL.md`](../INSTALL.md) §0 模式选择决策树
> **项目根入口**：[`../README.md`](../README.md)

## 目录结构

| 文件 | 角色 |
| --- | --- |
| `Dockerfile` | **通用**：PSW 服务镜像构建（所有方案共用） |
| `docker-compose.full.yml` | 方案 1 编排：PSW + Silverbullet + Redis |
| `docker-compose.lite.yml` | 方案 2 编排：PSW + Silverbullet（无 Redis） |
| `docker-compose.sb-only.yml` | 方案 3 & 4 编排：**仅** Silverbullet |
| `docker-compose.yml` | **弃用**：保留仅为兼容旧引用，请用上面 3 个之一 |
| `.env.full.example` | 方案 1 环境变量模板 |
| `.env.lite.example` | 方案 2 环境变量模板 |
| `.env.sb-only.example` | 方案 3 & 4 环境变量模板 |
| `.env.example` | **弃用**：保留仅为兼容旧引用 |
| `README.md` | 本索引文件 |
| `README.full.md` | 方案 1 完整版详细步骤 |
| `README.lite.md` | 方案 2 轻量版详细步骤 |
| `README.sb-only.md` | 方案 3 & 4 SB 单独部署详细步骤 |

> ⚠️ **本目录不包含任何敏感文件**：所有 `.env` 已默认排除，部署时由运维在服务器上手动创建。

---

## 1. 模式选择决策树（再次确认）

```
你的角色
├── 运维 / 部署方
│   ├── 完整生产环境（高 QPS / 分布式）→ 方案 1（full）
│   └── 个人/小团队（低资源）         → 方案 2（lite）
│
├── AI Agent 用户（让 opencode 接 PSW）
│   ├── 服务器跑完整 PSW
│   │   ├── 方案 1：opencode 远程 HTTP
│   │   └── 方案 2：opencode 远程 HTTP
│   └── 服务器只跑 SB，PSW 在本地
│       ├── 方案 3：opencode 本地 stdio
│       └── 方案 4：opencode 远程 HTTP（请求本地 PSW）
│
└── 后端开发者（改 psw-main/ 源码）
    ├── 改完推镜像部署到服务器       → 方案 1 / 方案 2
    └── 本地启动 PSW 调试           → 方案 3 / 方案 4
```

**快速选择**：
- **想一步到位、能上生产** → 方案 1
- **个人/小团队、想省事** → 方案 2
- **只在本地玩 / 出差离线** → 方案 3
- **改源码、本地跑 PSW** → 方案 4

---

## 2. 方案文档

- **方案 1 完整版**：[`./README.full.md`](./README.full.md)
- **方案 2 轻量版**：[`./README.lite.md`](./README.lite.md)
- **方案 3 & 4（SB 单独部署）**：[`./README.sb-only.md`](./README.sb-only.md)

---

## 3. 通用：构建 PSW 镜像（所有方案共享）

> 重要：`docker build` 的 build context **必须**是 `psw-main/` 目录
> （因为 `Dockerfile` 里的 `COPY src/ src/` 假设相对于该目录）。

```bash
cd /opt/psw/psw-main/  # 或你的代码目录
docker build \
  -t harbor.nnkcy.com/library/psw:latest \
  -f ../server-config/Dockerfile .

docker push harbor.nnkcy.com/library/psw:latest
```

> **CI/CD 集成**：建议把构建+推送放到 CI（GitLab CI / GitHub Actions），服务器只负责 `docker pull`。

**方案 3 & 4 提示**：本地源码运行无需此步骤（PSW 进程在本地 spawn）。

---

## 4. 详细参考

- 4 方案决策树（入口）：[`../INSTALL.md`](../INSTALL.md) §0
- PSW 设计文档：[`../docx/PSW_DESIGN.md`](../docx/PSW_DESIGN.md) §7 部署设计
- 项目总入口：[`../README.md`](../README.md)
- 环境变量对照：[`../psw-main/.env.example`](../psw-main/.env.example)（本地开发版）
