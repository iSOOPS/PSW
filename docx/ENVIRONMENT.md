# PSW 运行环境完善方案

> **目标**：让任何贡献者在 5 分钟内跑起 PSW，杜绝"环境问题"成为协作障碍。
> **背景**：v3.0.1 之前的代码库无 venv，无 setup 脚本；系统 `python` 仍指向 Python 2.7，README 也没说必须 `python3`。
> **适用版本**：PSW v3.0.1+

---

## 1. 当前问题

| 问题 | 影响 | 复现 |
|---|---|---|
| **无 venv** | `python -m venv .venv` 没人写过 | `ls psw-main/.venv` → 不存在 |
| **系统 `python` → Python 2.7** | `python -c "import psw"` SyntaxError（utf-8 默认） | `python --version` → Python 2.7.18 |
| **`python3` = 3.14.4** | 与 pyproject.toml `requires-python=">=3.10"` 一致，但缺文档说明 | `python3 --version` |
| **未装依赖** | `import fastapi` ModuleNotFoundError | 全新 clone 后 |
| **没有 pre-commit / lint 钩子** | 风格/类型检查无人值守 | `git commit` 不触发 |

---

## 2. 完善方案（分 4 层）

### 2.1 Layer 1：手动 setup 流程（5 分钟跑起来）

> v3.0.1 评估后决定**不内置 `setup.sh` 等执行脚本**（避免在仓库里维护 shell 胶水代码），由贡献者按以下标准流程手动执行：

```bash
cd psw-main

# 1. 建虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 2. 装依赖（开发依赖）
pip install -e ".[dev]"

# 3. 复制 .env
cp .env.example .env
# 编辑 .env 填 PSW_ADMIN_API_KEY / SILVERBULLET_URL / LLM_API_KEY

# 4. 跑冒烟测试
pytest tests/test_utils tests/test_auth -q
```

**或用 uv**（更快）：
```bash
cd psw-main
uv sync                                       # 等价于 pip install -e ".[dev]"
cp .env.example .env
# 编辑 .env
.venv/bin/pytest tests/test_utils tests/test_auth -q
```

### 2.2 Layer 2：明确 Python 版本（避免 macOS Python 2.7 陷阱）

**修改文件**：`INSTALL.md` / `README.md`

在所有示例中强制使用 `python3` 而非 `python`：
- ❌ `python -m venv .venv`
- ✅ `python3 -m venv .venv`

在 README 顶部加：
```markdown
> **⚠️ macOS 用户注意**：系统默认 `python` 指向 Python 2.7，本项目要求 Python 3.10+。
> 请使用 `python3` 命令，并确保 `python3 --version >= 3.10`。
```

### 2.3 Layer 3：CI 钩子 + pre-commit

**新增文件**：`psw-main/.pre-commit-config.yaml`

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.1.6
    hooks:
      - id: ruff
        args: [--fix, --exit-non-zero-on-fix]
      - id: ruff-format
  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.7.0
    hooks:
      - id: mypy
        additional_dependencies: [pydantic>=2.5, pydantic-settings>=2.1]
        files: ^src/psw/
```

**激活方式**：
```bash
pip install pre-commit
pre-commit install
```

### 2.4 Layer 4：健康检查端点（运维侧）

`/health` 已在 `main.py:122-124` 实现，但**只检查进程存活**，不检查 Silverbullet 依赖。

**改进方案**（v3.0.2+）：
```python
@app.get("/health/deep")
async def deep_health_check():
    from psw.services.silverbullet_service import SilverbulletService
    sb_ok = await SilverbulletService.get_instance().ping()
    cache = await get_cache_manager()
    return {
        "status": "healthy" if sb_ok else "degraded",
        "silverbullet": sb_ok,
        "cache_backend": cache.backend_type,
    }
```

**K8s 探针**：
```yaml
livenessProbe:
  httpGet: { path: /health, port: 8000 }
readinessProbe:
  httpGet: { path: /health/deep, port: 8000 }
  initialDelaySeconds: 10
```

---

## 3. 推荐的开发工作流

```bash
# 1. 首次克隆
git clone <repo> && cd PSW/psw-main
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# 编辑 .env

# 2. 启动 dev server
.venv/bin/python -m uvicorn psw.main:app --reload --port 8000

# 3. 跑测试
.venv/bin/pytest                                    # 全部
.venv/bin/pytest tests/test_mcp_v3 -v               # 单独一个模块
.venv/bin/pytest -k 'silverbullet'                  # 按关键字

# 4. Lint / Format
.venv/bin/ruff check src/ tests/                    # 检查
.venv/bin/ruff format src/ tests/                   # 自动 format
.venv/bin/mypy src/psw/                             # 类型检查

# 5. 启动 stdio MCP（无需 uvicorn）
.venv/bin/python -m psw.mcp_stdio_server
```

---

## 4. 常见问题排查

| 症状 | 原因 | 解决 |
|---|---|---|
| `SyntaxError: Non-ASCII character '\xe5'` | `python` 指向 Python 2.7 | 用 `python3` |
| `ModuleNotFoundError: No module named 'fastapi'` | 没装依赖或没激活 venv | `source .venv/bin/activate` 后重试 |
| `ValueError: PSW_ADMIN_API_KEY environment variable is required!` | 没设 PSW_ADMIN_API_KEY | 编辑 `.env` 填入 ≥16 字符强密钥 |
| `apiKey is required` | env 缺 PSW_API_KEY | 编辑 `.env` 填入 PSW_API_KEY（与服务端一致） |
| `Invalid or inactive apiKey` | apiKey 无效或用户未激活 | 检查 PSW_API_KEY 是否正确 |
| `❌ SilverBullet 连接失败` | SB 服务没起 / URL 错 | `curl $SILVERBULLET_URL/.ping` 验证 |
| stdio 模式 JSON-RPC 乱码 | `print` 写到 stdout | v3.0.1 已修（`print(..., file=sys.stderr)`） |
| `mcp` SDK 报 `InvalidParams` | 工具调用缺 `api_key` 参数 | v3.1 起 3 个工具均强制 `api_key` 必填 |

---

## 5. 环境矩阵

| 维度 | 最低 | 推荐 | 实测 |
|---|---|---|---|
| Python | 3.10 | 3.11 / 3.12 | 3.14.4（homebrew） |
| Silverbullet | v2.x | v2.x | 外部容器 |
| Redis | 5.0+（可选） | 7.x | — |
| Docker | 20.10+ | 24+ | 部署侧 |
| OS | macOS 12 / Ubuntu 22.04 | macOS 14 / Ubuntu 24.04 | macOS 14 |

---

## 6. v3.0.1 已落地的环境改进

- [x] `config.py::validate_admin_api_key` 改 `file=sys.stderr`（stdio 模式不崩）
- [x] `mcp_stdio_server.py` 退出码 0（SIGTERM graceful exit）
- [x] `/health` 端点可用
- [x] 测试可 `pytest -k` 按关键字过滤

## 7. v3.0.1 待落地（建议下一版本）

- [ ] `.pre-commit-config.yaml` + `pre-commit install`
- [ ] `INSTALL.md` 显式 `python3` 说明（**v3.0.1 已完成**）
- [ ] CI workflow（GitHub Actions）：pytest + ruff + mypy
- [ ] `/health/deep` 检查 SB + cache 后端状态
- [ ] Docker 多阶段构建减少镜像体积
