# PSW 卸载、清理与还原手册

> **本文档定位**：把本机恢复到**刚从 git clone 下来的纯粹源码状态**的深度清理手册，与 [`INSTALL.md`](./INSTALL.md) **逐项对应**。
>
> **范围**：仅本机清理（停进程 + 清 opencode 配置 + 清本地临时文件），不做服务器侧、镜像侧清理。
>
> **AI 友好提示**：本文档可直接交给 AI Agent 执行。每个章节都有"AI 执行清单"，按顺序跑命令即可，无需决策。
>
> **如果只看一段**：直接执行 §2 本机清理 → §3 验证。

---

## ⚠️ 卸载前必读

### 0.0.1 不可逆警告

| 操作 | 可逆性 |
| --- | --- |
| 停止运行进程 | ✅ 可逆（重启即可） |
| 删除 opencode 配置 | ✅ 可逆（重装 skill + 改 jsonc） |
| 删除本地 `.env` / `.venv` | 🟡 部分可逆（`.env` 内容丢失，需重新填写；`.venv` 可 `uv sync` 重建） |

> 💡 `.env` 含你手填的 `SECRET_KEY` / `ADMIN_PASSWORD` 等私密配置，删除前**请先备份**（如复制到密码管理器）。

### 0.0.2 不会删除的内容（源码边界）

以下文件是 **PSW 仓库源码的一部分**，卸载过程**绝不触碰**：

| 文件/目录 | 原因 |
| --- | --- |
| `psw-main/src/` / `psw-main/tests/` / `psw-main/static/` | 源码 |
| `psw-main/pyproject.toml` / `requirements.txt` / `pytest.ini` / `run_tests.py` | 源码 |
| `psw-main/uv.lock` | uv 锁文件（进 git） |
| `psw-main/.env.example` | 模板 |
| `server-config/*` （含 `.env.*.example` 模板） | 源码 + 模板 |
| `skills-config/*.md` / `skills-config/install_skills.sh` | 源码 |
| `docx/*.md` / `README.md` / `INSTALL.md` / `UNINSTALL.md` | 文档 |
| `.git/` / `.gitignore` | git 元数据 |
| `.omo/` / `.opencode/` / `.sisyphus/` | oh-my-opencode 工作区（非 PSW 安装产生） |

---

## ⚡ 5 分钟极简版

```bash
# 1. 停止所有 PSW 本地进程（stdio + uvicorn）
pkill -f "psw.mcp_stdio_server" 2>/dev/null
pkill -f "uvicorn psw.main:app" 2>/dev/null
rm -f /tmp/psw.pid /tmp/psw.log

# 2. 清理 opencode 中的 PSW 配置
rm -rf ~/.config/opencode/mcp/psw/
rm -rf ~/.config/opencode/skills/psw-mcp/
# ⚠️ opencode.jsonc 需手动编辑：移除 mcp.psw 和 mcp.psw-local 段（见 §2.3）

# 3. 清理 psw-main 下产生的临时文件
cd psw-main/
rm -f .env
rm -rf .venv/
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null
find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null

# 4. 重启 opencode（让配置生效）

# 5. 验证（见 §3）
git status   # 应显示 "nothing to commit, working tree clean" 或只有 untracked 的源码文件
```

详细产物清单、手动编辑 jsonc、故障排查 → 继续往下读。

---

## 目录

- [1. 安装副作用总览（本机产物清单）](#1-安装副作用总览本机产物清单)
- [2. 本机深度清理（唯一清理流程）](#2-本机深度清理唯一清理流程)
- [3. 验证：已回到纯粹源码状态](#3-验证已回到纯粹源码状态)
- [4. 故障排查](#4-故障排查)
- [5. 方案 × 步骤速查](#5-方案--步骤速查)

---

## 1. 安装副作用总览（本机产物清单）

> **本节是产物清单**——INSTALL.md 里每个步骤产生了什么、卸载时该清什么。AI Agent 可据此交叉核对。

### 1.1 opencode 配置（所有方案都有）

| 产物 | 来源（INSTALL.md 章节） | 位置 | 清理命令 |
| --- | --- | --- | --- |
| `mcp.psw` 段 | §1.3.1 / §2.4.1 / §4.7 / §5.4.1 | `~/.config/opencode/opencode.jsonc` | 手动编辑：移除该段（§2.3） |
| `mcp.psw-local` 段 | §3.6 | `~/.config/opencode/opencode.jsonc` | 手动编辑：移除该段（§2.3） |
| `psw.env` 凭据 | §1.3.2 / §2.4.2 / §4.7 / §5.4.3 | `~/.config/opencode/mcp/psw/psw.env` | `rm -rf ~/.config/opencode/mcp/psw/` |
| `psw-cache.json` token | SDK 首次 login 自动写入 | `~/.config/opencode/mcp/psw/psw-cache.json` | 同上（整个目录一起删） |
| 3 个 SKILL.md | §0.6（`install_skills.sh`） | `~/.config/opencode/skills/psw-mcp/` | `rm -rf ~/.config/opencode/skills/psw-mcp/` |

### 1.2 本地进程（方案 3/4 才有）

| 进程 | 来源（INSTALL.md 章节） | 检测命令 | 停止命令 |
| --- | --- | --- | --- |
| `psw.mcp_stdio_server` | §3（opencode 自动 spawn） | `pgrep -f mcp_stdio_server` | `pkill -f "psw.mcp_stdio_server"` |
| `uvicorn psw.main:app` | §4.6（手动启动） | `pgrep -f "uvicorn psw.main:app"` | `pkill -f "uvicorn psw.main:app"` |
| `/tmp/psw.pid` + `/tmp/psw.log` | §4.6 方式 B（后台启动） | `ls /tmp/psw.*` | `rm -f /tmp/psw.pid /tmp/psw.log` |

### 1.3 本地源码侧的临时文件（方案 3/4 才有）

| 产物 | 来源（INSTALL.md 章节） | 位置 | 是否进 git |
| --- | --- | --- | --- |
| `.env`（从 example 复制） | §3.5 / §4.5 | `psw-main/.env` | ❌ `.gitignore` 排除 |
| `.venv/`（uv sync 产生） | §3.4 / §4.4 | `psw-main/.venv/` | ❌ `.gitignore` 排除 |
| `__pycache__/`（Python 字节码） | 运行时自动产生 | `psw-main/**/__pycache__/` | ❌ `.gitignore` 排除 |
| `.pytest_cache/`（测试缓存） | `pytest` 运行时产生 | `psw-main/.pytest_cache/` | ❌ `.gitignore` 排除 |

---

## 2. 本机深度清理（唯一清理流程）

> **无论是哪个方案，本节全部执行**。深度清理 = 停进程 + 清 opencode 配置 + 清本地临时文件。

### 2.1 停止所有 PSW 本地进程

```bash
# 1. 停止 stdio MCP server（方案 3）
pkill -f "psw.mcp_stdio_server" 2>/dev/null && echo "✅ 已停 stdio 进程" || echo "ℹ️  无 stdio 进程"

# 2. 停止 uvicorn HTTP 服务（方案 4）
pkill -f "uvicorn psw.main:app" 2>/dev/null && echo "✅ 已停 uvicorn 进程" || echo "ℹ️  无 uvicorn 进程"

# 3. 清理 PID/LOG 文件（方案 4 方式 B 后台启动产生）
rm -f /tmp/psw.pid /tmp/psw.log

# 4. 验证无残留进程
pgrep -f "psw.mcp_stdio_server|uvicorn psw.main:app" && echo "⚠️  仍有残留进程" || echo "✅ 无残留进程"
```

> 💡 **如果 `pkill` 后进程又复活**：是 opencode 自动重启了 stdio 子进程。先执行 §2.2-2.3 删 opencode 配置 → 重启 opencode → 再 `pkill`。

### 2.2 清理 opencode 凭据目录与 skill 目录

```bash
# 1. 删除 opencode 中的 PSW 凭据 + token 缓存（含 psw.env + psw-cache.json）
rm -rf ~/.config/opencode/mcp/psw/
echo "✅ 已删 ~/.config/opencode/mcp/psw/"

# 2. 删除 opencode 中的 PSW skill（3 个 SKILL.md）
rm -rf ~/.config/opencode/skills/psw-mcp/
echo "✅ 已删 ~/.config/opencode/skills/psw-mcp/"
```

### 2.3 清理 `opencode.jsonc` 中的 PSW MCP 段（手动）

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

### 2.4 清理 `psw-main/` 下的临时文件

```bash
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

### 2.5 重启 opencode

```bash
# opencode TUI/CLI 完全退出再重新打开
# 让 MCP 配置重新加载（已删除的 psw/psw-local 段不再生效）
```

### 2.6 本机清理完成标志

- [ ] `pgrep -f "psw.mcp_stdio_server|uvicorn psw.main:app"` 无输出
- [ ] `ls ~/.config/opencode/mcp/psw/ 2>/dev/null` 报 "No such file or directory"
- [ ] `ls ~/.config/opencode/skills/psw-mcp/ 2>/dev/null` 报 "No such file or directory"
- [ ] `grep -E '"psw(-local)?"\s*:' ~/.config/opencode/opencode.jsonc` 无输出
- [ ] `ls psw-main/.env 2>/dev/null` 报 "No such file or directory"
- [ ] `ls psw-main/.venv/ 2>/dev/null` 报 "No such file or directory"
- [ ] `find psw-main -name __pycache__ -type d` 无输出
- [ ] 重启 opencode 后，对话框输入"psw模式"**无任何触发**（Agent 不认识该关键词）

---

## 3. 验证：已回到纯粹源码状态

> **执行完 §2 后，用本节验证清理彻底**。
> 目标：`git status` 显示 `nothing to commit, working tree clean`（或仅有未跟踪的源码文件如 `UNINSTALL.md` 本身）。

### 3.1 本机进程检查

```bash
# 期望：两条命令都无输出
pgrep -f "psw.mcp_stdio_server"
pgrep -f "uvicorn psw.main:app"
echo "---"
echo "✅ 无 PSW 进程" || echo "❌ 仍有进程在跑"
```

### 3.2 opencode 配置检查

```bash
# 期望：两个目录都报 "No such file or directory"
ls ~/.config/opencode/mcp/psw/ 2>&1
ls ~/.config/opencode/skills/psw-mcp/ 2>&1
echo "---"

# 期望：grep 无输出（opencode.jsonc 中无 psw/psw-local 段）
grep -E '"psw(-local)?"\s*:' ~/.config/opencode/opencode.jsonc
echo "---"
echo "✅ opencode 已无 PSW 配置"
```

### 3.3 仓库内临时文件检查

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

### 3.4 git status 终极验证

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

### 3.5 AI 阅读检查清单（一页纸版本）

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

## 4. 故障排查

### 4.1 进程停不掉

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| `pkill` 后 `pgrep` 仍看到进程 | opencode 自动重启了 stdio 子进程 | 先执行 §2.2-2.3 删 opencode 配置 → 重启 opencode → 再 `pkill` |
| `Permission denied` | 进程属其他用户 | `sudo pkill -f "psw.mcp_stdio_server"` |
| 进程 PID 找不到但端口仍占用 | 僵尸 socket | `lsof -i :8000` 找占用 → `kill -9 <PID>` |

### 4.2 opencode.jsonc 删多了

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| opencode 启动报 JSON 解析错误 | 删 psw 段时破坏了 JSON 结构 | 检查逗号、括号配对；或从 git 历史/同事处恢复完整版 |
| 其他 MCP 配置丢了 | 误删了非 psw 段 | 从 git 恢复 `opencode.jsonc`（如果有版本控制） |

### 4.3 `git status` 出现意外文件

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| 出现 `.DS_Store` | macOS 自动生成（非 PSW 安装产生） | `find . -name .DS_Store -delete`（可选） |
| 出现 `.omo/` / `.opencode/` | oh-my-opencode 工作区（非 PSW 安装产生） | 不用管，`.gitignore` 已排除 |
| 出现 `*.log` | PSW 运行时日志 | `find . -name "*.log" -delete` |
| 出现 `psw-main/.env` | `.gitignore` 未生效或被绕过 | 检查 `.gitignore` 第 27 行 `.env` 是否存在 |

### 4.4 重装后无法触发"psw模式"

| 现象 | 原因 | 解决 |
| --- | --- | --- |
| 对话框输入"psw模式"无反应 | skill 没装回 | 重新执行 `bash skills-config/install_skills.sh` |
| 重启 opencode 后仍无 psw 工具 | opencode.jsonc 没配回 mcp.psw 段 | 回到 INSTALL.md 对应方案重新配置 |

---

## 5. 方案 × 步骤速查

> 5 个方案的本机清理步骤对照（全部方案都执行 §2 完整流程，但产物的实际来源不同）。

| §2 步骤 | 方案 1 | 方案 2 | 方案 3 | 方案 4 | 方案 5 |
| --- | --- | --- | --- | --- | --- |
| §2.1 停本地进程 | — | — | ✅ stdio | ✅ stdio+uvicorn | — |
| §2.2 删 opencode 凭据/skill | ✅ | ✅ | ✅ | ✅ | ✅ |
| §2.3 改 opencode.jsonc | ✅ 去 psw段 | ✅ 去 psw段 | ✅ 去 psw-local段 | ✅ 去 psw段 | ✅ 去 psw段 |
| §2.4 删 psw-main/.env + .venv | — | — | ✅ | ✅ | — |
| §3 验证 | ✅ 必做 | ✅ 必做 | ✅ 必做 | ✅ 必做 | ✅ 必做 |

> 📌 **无论装过哪个方案，都执行完整的 §2**。表格中"—"表示该方案不产生该类产物（执行 §2 对应小节时命令会输出 "ℹ️ 无 xxx"，无害）。

---

> 📌 **本文档版本**：`v1.1.0`（精简版：仅本机深度清理）
> **对应 INSTALL.md 版本**：`v4.2.0`
> **最后更新**：2026-06-22
> **反馈**：发现错误或缺失请直接修改本文档或对应专项文档。
