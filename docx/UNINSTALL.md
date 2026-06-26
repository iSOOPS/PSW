# PSW 卸载、清理与还原手册

> **本文档定位**：把本机恢复到**刚从 git clone 下来的纯粹源码状态**的深度清理手册，与 [`INSTALL.md`](./INSTALL.md) **逐项对应**。
>
> **范围**：仅本机清理（停进程 + 清 opencode 配置 + 清本地临时文件），不做服务器侧、镜像侧清理。
>
> **3 种方案 × 5 种指引 对应清理**：
> - **方案 1（服务器部署）**：服务器侧不动，本机只清 opencode 客户端（§1）
> - **方案 2（本地部署）**：本机停 PSW 进程 + 清 .venv/.env + 清 opencode 客户端（§1 + §2）
> - **方案 3（本地化）**：清 opencode 配置 + skill 目录（§1）
>
> **AI 友好提示**：本文档可直接交给 AI Agent 执行。每个章节都有"AI 执行清单"，按顺序跑命令即可，无需决策。
>
> **如果只看一段**：直接执行 §1 本地清理 → §2 验证。

---

## ⚠️ 卸载前必读

### 0.1 不可逆警告

| 操作 | 可逆性 |
| --- | --- |
| 停止运行进程 | ✅ 可逆（重启即可） |
| 删除 opencode 配置 | ✅ 可逆（重装 skill + 改 jsonc） |
| 删除本地 `.env` / `.venv` | 🟡 部分可逆（`.env` 内容丢失，需重新填写；`.venv` 可 `uv sync` 重建） |
| 删除服务器 `server-config/.env` | 🟡 部分可逆（运维需重生成密钥） |

> 💡 `.env` 含你手填的 `PSW_ADMIN_API_KEY` / `SILVERBULLET_PASSWORD` 等私密配置，删除前**请先备份**（如复制到密码管理器）。

### 0.2 不会删除的内容（源码边界）

以下文件是 **PSW 仓库源码的一部分**，卸载过程**绝不触碰**：

| 文件/目录 | 原因 |
| --- | --- |
| `psw-main/src/` / `psw-main/tests/` / `psw-main/static/` | 源码 |
| `psw-main/pyproject.toml` / `requirements.txt` / `pytest.ini` / `run_tests.py` | 源码 |
| `psw-main/uv.lock` | uv 锁文件（进 git） |
| `psw-main/.env.example` | 模板 |
| `server-config/*` （含 3 个 `docker-compose.*.yml` + 3 个 `.env.*.example` + `Dockerfile`） | 源码 + 模板 |
| `skills-config/*.md` / `skills-config/install_skills.sh` | 源码 |
| `docx/*.md` / `README.md` / `INSTALL.md` / `UNINSTALL.md` | 文档 |
| `.git/` / `.gitignore` | git 元数据 |
| `.omo/` / `.opencode/` / `.sisyphus/` | oh-my-opencode 工作区（非 PSW 安装产生） |

### 0.3 不会清理的服务器侧

> 📌 **本文档不清理服务器侧**。
> 服务器侧清理（停 docker compose / 删数据卷 / 删镜像）由运维另行处理，本机卸载不影响服务器。
> 服务器清理命令参考 INSTALL.md §3 服务器部署的「运维快捷命令」段。

---

## ⚡ 5 分钟极简版

> **macOS/Linux 命令**，Windows 用户请用 PowerShell 等效命令（见下方对照表）。

```bash
# 1. 停止所有 PSW 本地进程（§2.2 本地部署）
pkill -f "psw.mcp_stdio_server" 2>/dev/null
pkill -f "uvicorn psw.main:app" 2>/dev/null
rm -f /tmp/psw.pid /tmp/psw.log

# 2. 清理 opencode 中的 PSW 配置（§1 本地化）
rm -rf ~/.config/opencode/mcp/psw/
rm -rf ~/.config/opencode/skills/psw-mcp/
# ⚠️ opencode.jsonc 需手动编辑：移除 mcp.psw 和 mcp.psw-local 段（详见 §1.3）

# 3. 清理 psw-main 下产生的临时文件（§2.3 本地部署）
cd psw-main/
rm -f .env
rm -rf .venv/
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null

# 4. 重启 opencode（让配置生效）

# 5. 验证（见 §4）
git status   # 应显示 "nothing to commit, working tree clean" 或只有 untracked 的源码文件
```

详细产物清单、手动编辑 jsonc、故障排查 → 继续往下读。

---

## 目录

- [§1. 本地化清理：opencode 配置 + skill（指引 1：所有方案通用）](#1-本地化清理opencode-配置--skill指引-1所有方案通用)
- [§2. 本地部署清理：进程 + psw-main 临时文件（指引 2：方案 2 用）](#2-本地部署清理进程--psw-main-临时文件指引-2方案-2-用)
- [§3. 服务器部署清理：服务器侧（指引 3：方案 1 用）](#3-服务器部署清理服务器侧指引-3方案-1-用)
- [§4. 验证：已回到纯粹源码状态（指引 4）](#4-验证已回到纯粹源码状态指引-4)
- [§5. 故障排查（指引 5）](#5-故障排查指引-5)

---

## 1. 本地化清理：opencode 配置 + skill（指引 1，所有方案通用）

> **本章定位**：清空 opencode 中所有 PSW 相关的本地化配置。
> **适用范围**：所有方案（服务器部署 / 本地部署 / 仅本地化）都涉及 opencode 客户端配置 → 必清。

### 1.1 安装副作用总览（opencode 侧产物清单）

| 产物 | 来源（INSTALL.md 章节） | 位置 | 清理命令 |
| --- | --- | --- | --- |
| `mcp.psw` 段 | §3.2 分支 A1（远程 HTTP 模式） | `~/.config/opencode/opencode.jsonc` | 手动编辑：移除该段（§1.3） |
| `mcp.psw-local` 段 | §3.2 分支 A2（本地 stdio 模式） | `~/.config/opencode/opencode.jsonc` | 手动编辑：移除该段（§1.3） |
| `psw.env` 凭据 | §3.1（**所有方案统一**） | `~/.config/opencode/mcp/psw/psw.env` | `rm -rf ~/.config/opencode/mcp/psw/` |
| 3 个 SKILL.md | §3.3（`install_skills.sh`） | `~/.config/opencode/skills/psw-mcp/` | `rm -rf ~/.config/opencode/skills/psw-mcp/` |

### 1.2 清理 opencode 凭据目录与 skill 目录

> 📌 **apiKey 清理说明**：PSW v3.1 起，`~/.config/opencode/mcp/psw/psw.env` 中存储 `PSW_API_KEY`（客户端授权 key）。删除整个目录即可一并清除 apiKey。

```bash
# === macOS/Linux ===
# 1. 删除 opencode 中的 PSW 凭据（含 psw.env，内含 PSW_API_KEY）
rm -rf ~/.config/opencode/mcp/psw/
echo "✅ 已删 ~/.config/opencode/mcp/psw/（含 psw.env 和 PSW_API_KEY）"

# 2. 删除 opencode 中的 PSW skill（3 个 SKILL.md）
rm -rf ~/.config/opencode/skills/psw-mcp/
echo "✅ 已删 ~/.config/opencode/skills/psw-mcp/"
```

```powershell
# === Windows (PowerShell) ===
# 1. 删除 opencode 中的 PSW 凭据
Remove-Item -Path "$env:USERPROFILE\.config\opencode\mcp\psw" -Recurse -Force
Write-Host "✅ 已删 $env:USERPROFILE\.config\opencode\mcp\psw"

# 2. 删除 opencode 中的 PSW skill
Remove-Item -Path "$env:USERPROFILE\.config\opencode\skills\psw-mcp" -Recurse -Force
Write-Host "✅ 已删 $env:USERPROFILE\.config\opencode\skills\psw-mcp"
```

### 1.3 清理 `opencode.jsonc` 中的 PSW MCP 段（手动）

> ⚠️ **不能直接删 `opencode.jsonc`**：这个文件可能包含其他 MCP 配置（非 PSW）。
> 只移除 `mcp.psw` 和 `mcp.psw-local` 两个段。

**编辑 `~/.config/opencode/opencode.jsonc`**，删除以下两段（如果存在）：

```jsonc
// 删除整段：
"psw": {
  "type": "remote",
  "url": "...",
  "enabled": true,
  "oauth": false
}

// 删除整段：
"psw-local": {
  "type": "local",
  "command": [...],
  "cwd": "...",
  "environment": {...},
  "enabled": true
}
```

**清理后的 `opencode.jsonc` 应类似**（保留其他非 PSW 的 mcp 段）：

```jsonc
{
  "mcp": {
    // ... 其他非 PSW 的 MCP 配置保留
  }
  // ... 其他配置保留
}
```

**AI 执行清单**：

```bash
# AI 可用以下命令验证清理结果（jsonc 可能带注释，用 grep 粗略检查）：
grep -E '"psw(-local)?"\s*:' ~/.config/opencode/opencode.jsonc
# 期望：无输出（表示已无 psw 段）
```

> 💡 **如果 opencode.jsonc 里除了 psw 没别的 mcp**：可以把整个 `"mcp": {...}` 段留空 `"mcp": {}`，但**不要删文件**。

### 1.4 重启 opencode

```bash
# opencode TUI/CLI 完全退出再重新打开
# 让 MCP 配置重新加载（已删除的 psw/psw-local 段不再生效）
```

### 1.5 本地化清理完成标志

- [ ] `ls ~/.config/opencode/mcp/psw/` 报 "No such file or directory"
- [ ] `ls ~/.config/opencode/skills/psw-mcp/` 报 "No such file or directory"
- [ ] `grep -E '"psw(-local)?"\s*:' ~/.config/opencode/opencode.jsonc` 无输出
- [ ] 重启 opencode 后，对话框输入"psw模式"**无任何触发**（Agent 不认识该关键词）

---

## 2. 本地部署清理：进程 + psw-main 临时文件（指引 2，方案 2 用）

> **本章定位**：停本机 PSW 进程 + 清 psw-main 下安装产生的临时文件。
> **适用范围**：INSTALL.md §2.1 本地·简单版（stdio）+ §2.2 本地·研发版（HTTP）。
> **不适用**：INSTALL.md §1 服务器部署（PSW 跑在服务器上，本机无 PSW 进程）。

### 2.1 安装副作用总览（本地进程 + 临时文件）

| 产物 | 来源（INSTALL.md 章节） | 位置 | 是否进 git |
| --- | --- | --- | --- |
| `psw.mcp_stdio_server` 进程 | §2.1 步骤 2（opencode 自动 spawn） | 系统进程 | — |
| `uvicorn psw.main:app` 进程 | §2.1 步骤 2 方式 2b（手动启动） | 系统进程 | — |
| `/tmp/psw.pid` + `/tmp/psw.log` | §2.1 步骤 2 方式 2b 后台启动 | 系统临时目录 | — |
| `.env`（从 example 复制） | §2.1 步骤 1 | `psw-main/.env` | ❌ `.gitignore` 排除 |
| `.venv/`（uv sync 产生） | §2.1 步骤 1 | `psw-main/.venv/` | ❌ `.gitignore` 排除 |
| `__pycache__/` | Python 字节码自动产生 | `psw-main/**/__pycache__/` | ❌ `.gitignore` 排除 |
| `.pytest_cache/` / `.mypy_cache/` / `.ruff_cache/` | 测试/lint 运行时产生 | `psw-main/` 下 | ❌ `.gitignore` 排除 |

### 2.2 停止所有 PSW 本地进程

```bash
# === macOS/Linux ===
# 1. 停止 stdio MCP server（INSTALL.md §2.1 步骤 2 方式 2a）
pkill -f "psw.mcp_stdio_server" 2>/dev/null && echo "✅ 已停 stdio 进程" || echo "ℹ️  无 stdio 进程"

# 2. 停止 uvicorn HTTP 服务（INSTALL.md §2.1 步骤 2 方式 2b）
pkill -f "uvicorn psw.main:app" 2>/dev/null && echo "✅ 已停 uvicorn 进程" || echo "ℹ️  无 uvicorn 进程"

# 3. 清理 PID/LOG 文件（INSTALL.md §2.1 步骤 2 方式 2b 后台启动产生）
rm -f /tmp/psw.pid /tmp/psw.log

# 4. 验证无残留进程
pgrep -f "psw.mcp_stdio_server|uvicorn psw.main:app" && echo "⚠️  仍有残留进程" || echo "✅ 无残留进程"
```

```powershell
# === Windows (PowerShell) ===
# 1. 停止 stdio MCP server（INSTALL.md §2.1 步骤 2 方式 2a）
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*mcp_stdio_server*" } | Stop-Process -Force
# 或
taskkill /F /FI "WINDOWTITLE eq psw_stdio*" 2>$null

# 2. 停止 uvicorn HTTP 服务（INSTALL.md §2.1 步骤 2 方式 2b）
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*uvicorn*psw*" } | Stop-Process -Force

# 3. 清理临时文件
Remove-Item -Path "$env:TEMP\psw.pid", "$env:TEMP\psw.log" -ErrorAction SilentlyContinue

# 4. 验证无残留进程
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*psw*" }
```

> 💡 **如果 `pkill` 后进程又复活**：是 opencode 自动重启了 stdio 子进程。先执行 §1.2-1.3 删 opencode 配置 → 重启 opencode → 再 `pkill`。

### 2.3 清理 `psw-main/` 下的临时文件

```bash
# === macOS/Linux ===
cd psw-main/

# 1. 删除本地 .env（从 .env.example 复制的，含你的私密配置）
rm -f .env
echo "✅ 已删 psw-main/.env"

# 2. 删除虚拟环境（uv sync 或 venv 产生）
rm -rf .venv/
echo "✅ 已删 psw-main/.venv/"

# 3. 删除 Python 字节码缓存（所有层级）
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
echo "✅ 已清理 __pycache__"

# 4. 删除测试/lint 缓存（若有）
find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null
find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null
find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null
echo "✅ 已清理测试/lint 缓存"
```

### 2.4 本地部署清理完成标志

- [ ] `pgrep -f "psw.mcp_stdio_server|uvicorn psw.main:app"` 无输出
- [ ] `ls psw-main/.env` 报 "No such file or directory"
- [ ] `ls psw-main/.venv/` 报 "No such file or directory"
- [ ] `find psw-main -name __pycache__ -type d` 无输出

---

## 3. 服务器部署清理：服务器侧（指引 3，方案 1 用）

> **本章定位**：清理服务器侧的 PSW docker 容器 / 数据卷。
> **适用范围**：INSTALL.md §1 方案 1.1 服务器·完整版 + §1.2 方案 1.2 服务器·轻量版 + §1.1 选变体 SB 单独。
> **不适用**：本机无 PSW 进程，但 opencode 客户端配置仍需按 §1 清。

### 3.1 服务器侧清理（运维操作）

> 📌 **本文档不直接给出服务器清理命令**——服务器侧由运维执行，本机卸载手册只说明哪些产物需要清。
>
> 清理目标：

| 部署变体 | docker compose | 容器 | 数据卷 |
| --- | --- | --- | --- |
| 完整版（§1.2 完整指引 步骤 2） | `docker-compose.full.yml` | `psw` / `psw_silverbullet` / `psw_redis` | `silverbullet-data` / `redis-data` |
| 轻量版（§1.2 完整指引 步骤 2） | `docker-compose.lite.yml` | `psw` / `psw_silverbullet` | `silverbullet-data` |
| SB 单独（§1.2 完整指引 步骤 2） | `docker-compose.sb-only.yml` | `psw_silverbullet` | `silverbullet-data` |

### 3.2 推荐清理顺序（运维在服务器上跑）

```bash
# 1. 进入服务器 server-config 目录
cd /opt/psw/server-config/

# 2. 停止容器（保留数据卷）
docker compose -f docker-compose.full.yml down

# 3. 验证已停
docker compose -f docker-compose.full.yml ps   # 无输出 = 全停

# 4. [可选] 删除数据卷（⚠️ 文档数据丢失，慎用）
docker compose -f docker-compose.full.yml down -v

# 5. [可选] 删除 PSW 镜像
docker rmi harbor.nnkcy.com/library/psw:latest
docker rmi zefhemel/silverbullet:latest
docker rmi redis:7-alpine
```

### 3.3 服务器清理完成标志

- [ ] 服务器 `docker compose -f docker-compose.{full|lite|sb-only}.yml ps` 无输出
- [ ] 服务器 `docker volume ls | grep psw_` 无输出（如已删数据卷）
- [ ] 客户端 `curl http://<PSW_HOST>:8000/health` 返回 `Connection refused`（确认已停）

> 💡 **服务器清理完，本机仍残留 opencode 客户端配置** → 必须执行 §1 清空客户端。

---

## 4. 验证：已回到纯粹源码状态（指引 4）

> **执行完 §1 + §2 后，用本节验证清理彻底**。
> 目标：`git status` 显示 `nothing to commit, working tree clean`（或仅有未跟踪的源码文件）。

### 4.1 本机进程检查

```bash
# === macOS/Linux ===
# 期望：两条命令都无输出
pgrep -f "psw.mcp_stdio_server"
pgrep -f "uvicorn psw.main:app"
echo "---"
echo "✅ 无 PSW 进程" || echo "❌ 仍有进程在跑"
```

```powershell
# === Windows (PowerShell) ===
Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like "*psw*" }
if (-not $?) { Write-Host "✅ 无 PSW 进程" } else { Write-Host "❌ 仍有进程在跑" }
```

### 4.2 opencode 配置检查

```bash
# === macOS/Linux ===
# 期望：两个目录都报 "No such file or directory"
ls ~/.config/opencode/mcp/psw/ 2>&1
ls ~/.config/opencode/skills/psw-mcp/ 2>&1
echo "---"

# 期望：grep 无输出（opencode.jsonc 中无 psw/psw-local 段）
grep -E '"psw(-local)?"\s*:' ~/.config/opencode/opencode.jsonc
echo "---"
echo "✅ opencode 已无 PSW 配置"
```

```powershell
# === Windows (PowerShell) ===
Test-Path "$env:USERPROFILE\.config\opencode\mcp\psw"
Test-Path "$env:USERPROFILE\.config\opencode\skills\psw-mcp"
Select-String -Path "$env:USERPROFILE\.config\opencode\opencode.jsonc" -Pattern '"psw(-local)?"\s*:' -Quiet
if (-not $?) { Write-Host "✅ opencode 已无 PSW 配置" }
```

### 4.3 仓库内临时文件检查

```bash
cd /path/to/PSW/

# 期望：所有命令都无输出
ls psw-main/.env 2>/dev/null
ls -d psw-main/.venv 2>/dev/null
find psw-main -name __pycache__ -type d 2>/dev/null
find psw-main -name ".pytest_cache" -type d 2>/dev/null
find psw-main -name ".mypy_cache" -type d 2>/dev/null
find psw-main -name ".ruff_cache" -type d 2>/dev/null
echo "---"
echo "✅ 仓库内无安装产生的临时文件"
```

### 4.4 git status 终极验证

```bash
cd /path/to/PSW/
git status
```

**期望输出**（两种情况之一）：

```
On branch main
nothing to commit, working tree clean
```

**或**（仅有新增的源码文件，如本次新增的 `UNINSTALL.md`）：

```
On branch main
Untracked files:
  (use "git add <file>..." to include in what will be committed)
        UNINSTALL.md

nothing added to commit but untracked files present (use "git add" to track)
```

> ✅ **只要 `git status` 没有列 `psw-main/.env` / `psw-main/.venv/` 等临时文件，就说明清理彻底**。
> （这些文件已被 `.gitignore` 排除，理论上即使存在也不会出现在 `git status`，但删除后 `ls` 应报错。）

### 4.5 AI 阅读检查清单（一页纸版本）

```
[ ] pgrep -f "psw.mcp_stdio_server|uvicorn psw.main:app" 无输出
[ ] ls ~/.config/opencode/mcp/psw/ 不存在
[ ] ls ~/.config/opencode/skills/psw-mcp/ 不存在
[ ] grep -E '"psw(-local)?"\s*:' ~/.config/opencode/opencode.jsonc 无输出
[ ] ls psw-main/.env 不存在
[ ] ls psw-main/.venv/ 不存在
[ ] find psw-main -name __pycache__ -type d 无输出
[ ] git status 无 .env / .venv 等临时文件
```

---

## 5. 故障排查（指引 5）

### 5.1 进程停不掉

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `pkill` 后 `pgrep` 仍看到进程 | opencode 自动重启了 stdio 子进程 | 先执行 §1.2-1.3 删 opencode 配置 → 重启 opencode → 再 `pkill` |
| `Permission denied` | 进程属其他用户 | `sudo pkill -f "psw.mcp_stdio_server"` (macOS/Linux) 或 以管理员运行 PowerShell |
| 进程 PID 找不到但端口仍占用 | 僵尸 socket | `lsof -i :8000` (macOS/Linux) 或 `netstat -ano | findstr :8000` (Windows) 找占用 → `kill -9 <PID>` |

### 5.2 opencode.jsonc 删多了

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| opencode 启动报 JSON 解析错误 | 删 psw 段时破坏了 JSON 结构 | 检查逗号、括号配对；或从 git 历史/同事处恢复完整版 |
| 其他 MCP 配置丢了 | 误删了非 psw 段 | 从 git 恢复 `opencode.jsonc`（如果有版本控制） |

### 5.3 `git status` 出现意外文件

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| 出现 `.DS_Store` | macOS 自动生成（非 PSW 安装产生） | `find . -name .DS_Store -delete`（可选） |
| 出现 `.omo/` / `.opencode/` | oh-my-opencode 工作区（非 PSW 安装产生） | 不用管，`.gitignore` 已排除 |
| 出现 `*.log` | PSW 运行时日志 | `find . -name "*.log" -delete` |
| 出现 `psw-main/.env` | `.gitignore` 未生效或被绕过 | 检查 `.gitignore` 第 27 行 `.env` 是否存在 |

### 5.4 重装后无法触发"psw模式"

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| 对话框输入"psw模式"无反应 | skill 没装回 | 重新执行 `bash skills-config/install_skills.sh` |
| 重启 opencode 后仍无 psw 工具 | opencode.jsonc 没配回 mcp.psw 段 | 回到 INSTALL.md §3 本地化重新配置 |

---

## 6. 方案 × 步骤速查

> 3 种方案的本机清理步骤对照（**§1 本地化所有方案必做**，**§2 本地部署仅方案 2 做**，**§3 服务器清理仅方案 1 做**）。

| 章节 | 方案 1（服务器部署） | 方案 2（本地部署） | 方案 3（本地化） |
| --- | --- | --- | --- |
| §1 本地化清理 | ✅ 必做（清 opencode 客户端） | ✅ 必做 | ✅ 必做 |
| §2 本地部署清理 | — | ✅ 必做（停进程 + 清 .venv/.env） | — |
| §3 服务器清理 | ✅ 由运维执行（停 docker / 删数据卷） | ✅（§2.1/2.2 服务器侧 SB 同此） | — |
| §4 验证 | ✅ 必做 | ✅ 必做 | ✅ 必做 |

> 📌 **无论装过哪个方案，都执行完整的 §1**。表格中"—"表示该方案不涉及该章节（无害跳过）。

---

> 📌 **本文档版本**：`v2.0.0`（适配 INSTALL.md v5.0.0 的 3 种方案 × 5 种指引）
> **对应 INSTALL.md 版本**：`v5.0.0`
> **最后更新**：2026-06-23
> **反馈**：发现错误或缺失请直接修改本文档或对应专项文档。