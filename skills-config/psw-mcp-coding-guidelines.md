---
name: psw-mcp-coding-guidelines
description: >
  PSW 会话级编排规范（基于 ~/.config/opencode/skills/psw-mcp/SKILL.md 的本地化版）。
  在 PSW 仓库下进入"psw模式"后，会话全程遵循 A/B/C 三类触发的强制执行流程：
  修改代码前先 md_query、任务结束前必 md_upsert、删除需用户明确指示。
  本指南是全局 skill 在 PSW 项目下的落地方案，含具体的路径/标签/工具前缀规范。
  触发关键词：psw模式、启用psw、PSW mode、A类触发、B类触发、C类触发、
  md_query、md_upsert、md_delete、model-desc、Coding-Guidelines、sisyphus 上下文。
  鉴权方式：apiKey（从 psw.env 读取 PSW_API_KEY）。
---

# PSW MCP 编码与会话编排规范（PSW 项目本地化）

> **来源**：本指南基于 `~/.config/opencode/skills/psw-mcp/SKILL.md`，把"通用规范"映射到 PSW 仓库的具体落地点。
> **适用范围**：当前工作目录是 PSW 仓库根（含 `psw-main/`）时，进入 PSW 模式即触发本指南。
> **前置**：先确定使用远程 HTTP 模式还是本地 stdio 模式（见 `README.md` 决策树），并阅读对应 setup 指南。

## 1. 会话开关触发

### 触发词（任一即可）

| 中文 | 英文 |
|---|---|
| psw模式 | PSW mode |
| 启用psw | enable PSW |
| 开启psw | activate PSW |
| 进入psw | enter PSW |

**一旦触发，整个会话期间所有修改/分析类操作都必须遵循 PSW 编排规范**（不只是当前任务）。

### 触发后 BLOCKING 前置流程

```
[触发]
  ↓
Step 1 验证客户端 env 中有 PSW_API_KEY
  - grep -E "^PSW_API_KEY=.{16,}" ~/.config/opencode/mcp/psw/psw.env 必须有非空值
  - （所有方案统一此路径，无 stdio/远程分支）
  ↓
Step 2 验证 MCP 工具可用
  - tools/list 返回 3 个工具（md_query / md_upsert / md_delete）
  ↓
[任一失败 → 拒绝进入 PSW 模式，向用户报告]
```

### sisyphus Agent 联动

若当前会话使用 `agents-sisyphus`，把下面的"🔒 强约束段"整段追加到 sisyphus 系统提示，所有派生子任务都继承。

## 2. 3 个工具（v3 精简后）

| 工具 | apiKey | 用途 | opencode 前缀 |
|---|---|---|---|
| `md_query` | ✅ | 查询 md（路径+标题+标签匹配） | `psw_*` 或 `psw-local_*` |
| `md_upsert` | ✅ | 新增/更新 md（auto-create / 合并 / 重建） | 同上 |
| `md_delete` | ✅ | 删除 md（**用户明确指示才可触发**） | 同上 |

> ⚠️ **旧 22 个 CRUD 工具已下线**（`list_projects`、`create_document`、`search_xxx`、`silverbullet_*`、`call_llm` 等）。
> 这些功能请改用 REST API `http://<HOST>/api/v1/...` 或 管理后台。

### 工具前缀双开并存

| 模式 | 前缀 | 启用段 |
|---|---|---|
| 远程 HTTP | `psw_md_query` / ... | `mcp.psw.enabled = true` |
| 本地 stdio | `psw-local_md_query` / ... | `mcp.psw-local.enabled = true` |

## 3. A/B/C 三类触发（PSW 仓库下的落地方案）

### A 类：查询 md（修改前必读）

**触发条件**（任一）：
- 修改任何项目（PSW 仓库 / iot-service 仓库 / 其他仓库）下任何代码
- 修改任何项目的任何模块
- 分析业务逻辑、模块功能、调用流程

**必传入参**（path / source_path 由"修改文件"动态推导，详见 §4）：

| 入参 | 必填 | 取值规则 |
|---|---|---|
| `path` | ✅ | `{一级目录}/{业务类型}/{层级路径标识}` 三级路径（详见 §4.1） |
| `title` | 强烈建议 | 修改目标文件的模块名（中文或英文） |
| `tags` | ✅ | 核心功能 + 技术点 |
| `source_path` | ✅ | **修改文件的完整相对路径**（详见 §4.3） |
| `api_key` | ✅ | 远程模式：服务端 Header 自动注入<br>stdio 模式：必须在 `arguments.api_key` 显式传 |

**业务类型常用值**：
- `model-desc` — 模块描述（**最常用**）
- `Coding-Guidelines` — 编码规范
- `api-reference` — API 参考
- `data-models` — 数据模型

**关键逻辑**：
> 若 `md_query` 返回 `found: true`，**必须**阅读返回的 `document.content` 并**写入当前会话上下文**，作为后续修改的知识基础。
> 若 `found: false` → 告知用户，**不强行进入修改流程**。

### B 类：新增/更新 md（任务结束前必写）

**触发条件**：完成用户意图操作后，**所有任务结束前**强制执行。

**必传入参**：

| 入参 | 必填 | 说明 |
|---|---|---|
| `path` | ✅ | 同 A 类，由修改文件推导（详见 §4） |
| `title` | ✅ | 模块名（与 A 类一致） |
| `content` | ✅ | **必须包含 6 个章节**（见下方） |
| `tags` | ✅ | 在 A 类 tags 基础上追加 `model-desc` 标签 |
| `source_path` | ✅ | 修改文件的完整相对路径（详见 §4.3） |
| `api_key` | ✅ | 同 A 类 |
| `project_name_cn` | ⬜ 可选 | auto-create 新建 project 时的中文名（详见 §4.6） |
| `project_description` | ⬜ 可选 | auto-create 新建 project 时的描述（详见 §4.6） |
| `service_description` | ⬜ 可选 | auto-create 新建 service 时的描述（详见 §4.6） |
| `manifest_description` | ⬜ 可选 | auto-create 新建 manifest 时的描述（详见 §4.6） |

**content 6 个必含章节**（md 文档结构规范）：

```markdown
# <模块名>-model-desc

## 模块名称
<中文模块名>

## 模块路径
<修改文件的完整相对路径>

## 模块描述
<一段话说明模块职责>

## 文件目录索引
- `xxx.py` — 简述
- `yyy.py` — 简述

## 引用关系
- 被谁调用：`module_a`、`module_b`
- 调用谁：`module_c`、`module_d`

## 实现逻辑
<核心算法/流程/设计模式说明>
```

**关键逻辑**：
> 该触发为**最终任务结束前**操作。
> 若当前使用 oh-my-openagent，**应通过 `agent-atlas` 后台执行**，避免阻塞主流程。
>
> **调用次数按 source_path 去重**：详见 §4.5。

### C 类：删除 md（用户明确指示才可触发）

**严格触发条件**（任一）：

| 中文 | 英文 |
|---|---|
| 删除该模块的模块描述 | delete model-desc for this module |
| 删除模块记录 | delete module record |
| 删除 psw 记录 | delete psw record |

> ⚠️ **模糊表述不触发**（如"清理一下"、"删掉旧的"、"重做"）。

**必传入参**：

| 入参 | 必填 | 说明 |
|---|---|---|
| `path` | ✅ | 同 A 类，由修改文件推导 |
| `source_path` | ✅ | 修改文件的完整相对路径（manifest 内唯一定位 md） |
| `api_key` | ✅ | 同上 |

## 4. 命名解释（由"修改文件"动态推导）

> **本章节是 PSW skill 的核心**：根据"被修改的文件"自动推导 md_upsert 所需的所有入参（path / title / tags / source_path / content）。
>
> AI 触发 PSW 模式后，**不应**把本章节当作"列举出来的范例"去看，**而应**按以下流程机械执行：
>
> ```
> modified_files (来自 git diff / edit 工具 / 用户描述)
>        ↓ §4.1 推导 path（一级目录 + 业务类型 + 层级路径标识）
>        ↓ §4.2 推导 title
>        ↓ §4.3 推导 source_path
>        ↓ §4.4 推导 tags
>        ↓ §4.5 按 source_path 去重后调用 md_upsert
> ```
>
> 任何一次调用都必须满足本章路径规则；任何字段的推导都不应硬编码（不能用全局 if-else 写死"看到 psw-main 就填 psw/..."）。

### 4.1 path 三级路径规则

```
逻辑项目名 / 业务类型 / 层级路径标识
   ↓         ↓          ↓
   psw    model-desc   services
 iot-front model-desc view-mall-product-category
 iot       model-desc system-service-dept
```

#### 4.1.1 一级目录（逻辑项目名）

由修改文件**所在仓库根目录**决定：

| 仓库根目录                          | 一级目录名    | 说明                             |
| ----------------------------------- | ------------- | -------------------------------- |
| `psw-main/`                          | `psw`         | 去掉 `-main` 后缀                  |
| `iot-service/iOT-Main-Backend/...`  | `iot`         | 后端子项目，根目录名去前缀           |
| `iot-service/iOT-Main-front/...`     | `iot-front`   | 前端子项目，主名+后端子项目后缀         |

> 若仓库根目录含连字符或子项目后缀（如 `-main` / `-backend` / `-front` / `-service`），按业务语义缩写到最短且能区分项目的字符串。

#### 4.1.2 二级目录（业务类型）

固定为以下枚举值之一：

| 值                  | 用途                            |
| ------------------- | ------------------------------- |
| `model-desc`         | **模块描述**（最常用，90% 场景） |
| `Coding-Guidelines`  | 编码规范                         |
| `api-reference`      | API 参考                         |
| `data-models`        | 数据模型                         |

> B 类触发时必须使用 `model-desc`。

#### 4.1.3 三级目录（层级路径标识）

由修改文件的**目录结构**推导，去掉公司通用包前缀、去掉语言默认包前缀（如 `cn/iocoder/yudao/module/...`），保留从项目特定层开始的路径，用连字符 `-` 连接。

**示例对照表**：

| 文件路径                                                                                              | 三级目录标识                       |
| ----------------------------------------------------------------------------------------------------- | ---------------------------------- |
| `psw-main/src/psw/services/document_service.py`                                                     | `services`                          |
| `iot-service/iOT-Main-front/src/views/mall/product/category/index.vue`                               | `view-mall-product-category`        |
| `iot-service/iOT-Main-Backend/yudao-module-system/yudao-module-system-server/src/main/java/cn/iocoder/yudao/module/system/service/dept/DeptService.java` | `system-service-dept`              |
| `iot-service/iOT-Main-front/src/api/mall/product.ts`                                                  | `api-mall-product`                  |

**推导规则**：

1. **Python**：从 `src/` 之后的第一个有业务含义的目录开始（如 `psw/src/psw/services/` → 取 `services`）。
2. **Java**：从 `cn/.../module/<业务模块>/<层>/<子层>/` 取 `<业务模块>-<层>-<子层>`（如 `module/system/service/dept/` → `system-service-dept`）。
3. **Vue / TS**：从 `src/` 之后的目录链全保留，用连字符连接（如 `src/views/mall/product/category/` → `view-mall-product-category`）。
4. **边界 case — 顶层入口单文件**（无业务子目录，如 `psw-main/src/psw/mcp_stdio_server.py`）：三级目录用**文件名去后缀**（`mcp_stdio_server`），与同模块下其它文件不冲突即可。

**PSW 仓库 path 推导完整对照表**（5 个核心文件实测）：

| source_path                                              | 一级 (§4.1.1) | 二级 (§4.1.2)   | 三级 (§4.1.3)             | 完整 path                              |
| -------------------------------------------------------- | ------------- | --------------- | ------------------------- | -------------------------------------- |
| `psw-main/src/psw/mcp/server.py`                          | `psw`           | `model-desc`      | `mcp`                       | `psw/model-desc/mcp`                    |
| `psw-main/src/psw/mcp/md/operations.py`                   | `psw`           | `model-desc`      | `mcp-md`                    | `psw/model-desc/mcp-md`                 |
| `psw-main/src/psw/services/document_service.py`           | `psw`           | `model-desc`      | `services`                  | `psw/model-desc/services`               |
| `psw-main/src/psw/services/manifest_service.py`           | `psw`           | `model-desc`      | `services`                  | `psw/model-desc/services`               |
| `psw-main/src/psw/mcp_stdio_server.py`                    | `psw`           | `model-desc`      | `mcp_stdio_server`（边界 4） | `psw/model-desc/mcp_stdio_server`       |

> **注意**：第 3、4 行的 path 完全相同（`psw/model-desc/services`）——这是**预期行为**，因为 manifest 内 `source_path` 唯一标识一份 md，path 只决定"知识分类位置"，不影响同一清单下多份 md 并存（见 §4.5）。

### 4.2 title

修改目标文件的**文件夹名/目录名/模块名**（中文或英文皆可，但要稳定）。

### 4.3 source_path（必传修改文件的完整相对路径）

**`source_path` 必须是修改文件的完整相对路径**，从**仓库根**开始，不带前导斜杠：

| 文件（绝对路径）                                                                                        | source_path                                                                                              |
| ------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `/Users/samuel/Documents/GitForAi/PSW/psw-main/src/psw/services/document_service.py`                  | `psw-main/src/psw/services/document_service.py`                                                          |
| `/Users/samuel/Documents/GitForAi/iot-service/iOT-Main-front/src/views/mall/product/category/index.vue` | `iot-service/iOT-Main-front/src/views/mall/product/category/index.vue`                                    |
| `/Users/samuel/Documents/GitForAi/iot-service/iOT-Main-Backend/yudao-module-system/yudao-module-system-server/src/main/java/cn/iocoder/yudao/module/system/service/dept/DeptService.java` | `iot-service/iOT-Main-Backend/yudao-module-system/yudao-module-system-server/src/main/java/cn/iocoder/yudao/module/system/service/dept/DeptService.java` |

> ⚠️ **常见错误**：
> - ❌ 只传文件名：`document_service.py`（缺完整路径，无法定位 manifest）
> - ❌ 去掉了仓库根：`src/psw/services/document_service.py`（无法定位项目）
> - ❌ 用了绝对路径：`/Users/samuel/.../document_service.py`（无法跨机器/跨开发者复用）

### 4.4 tags

阅读目标文件夹下所有文件后汇总的**核心功能 + 技术点标签**。
**B 类触发时必须追加 `model-desc` 标签**用于筛选。

### 4.5 多文件批量场景（按 source_path 去重）

若一次会话/一次任务修改了**多个文件**，必须：

1. **按 source_path 去重**（不是机械地 N 个文件 = N 次调用）：
   - **source_path 相同的多个文件 → 视为同一次 md_upsert**（manifest 内 source_path 唯一标识一份 md）
   - **source_path 不同的文件 → 分别调用一次 md_upsert**
2. 每次调用**必须满足 §4 路径规则**（path / source_path / tags / content 都正确推导）
3. 每次 md 的内容只描述**该 source_path 对应模块**的职责（不混入其他文件）

**算法伪代码**：

```
modified_files = [...]  # 本次修改的文件列表（绝对路径）
distinct_source_paths = {derive_source_path(f) for f in modified_files}
for sp in distinct_source_paths:
    md_upsert(
        path = derive_path(sp),           # §4.1
        source_path = sp,                 # §4.3
        title = derive_title(sp),         # §4.2
        tags = derive_tags(sp) + ["model-desc"],
        content = derive_content(sp),     # 6 章节
    )
```

**反例**：
- 把 3 个文件的代码逻辑塞进同一个 md → 查询时只能模糊匹配到其中 1 个文件、更新时 source_path 不匹配、6 章节内容互相串台
- 同一文件被多次修改 → 不应重复 upsert（source_path 一致，幂等）

**正面例子**：

```
输入（一次任务改了 4 个文件）:
  /Users/samuel/.../psw-main/src/psw/services/document_service.py
  /Users/samuel/.../psw-main/src/psw/services/manifest_service.py
  /Users/samuel/.../psw-main/src/psw/mcp/server.py
  /Users/samuel/.../psw-main/src/psw/mcp/server.py   # 同文件二次修改

去重后 source_paths（3 个）:
  psw-main/src/psw/services/document_service.py
  psw-main/src/psw/services/manifest_service.py
  psw-main/src/psw/mcp/server.py

调用 md_upsert 共 3 次（不是 4 次）
```

### 4.6 auto-create 节点元数据（4 个可选入参）

当 md_upsert 触发 **auto-create 路径**（project / service / manifest 不存在）时，调用方可通过 4 个可选入参为新节点补充元数据：

| 入参 | 作用节点 | 取值建议 |
|---|---|---|
| `project_name_cn` | 新建 `project.name_cn` | 项目中文名（如"PSW 知识库"），从仓库 README / 用户口述推断 |
| `project_description` | 新建 `project.description` | 一句话项目说明 |
| `service_description` | 新建 `service.description` | 业务类型（path 二级目录）的职责说明 |
| `manifest_description` | 新建 `manifest.description` | 清单（path 三级目录）的职责说明 |

**`manifest.file_path` 不需要传**——服务端按 path 同形自动生成：`/{project}/{service}/{manifest}.md`。

**约束**：

- **仅在 auto-create 新建节点时生效**——如果节点已存在（md_query 已能命中），这 4 个参数会被忽略。
- **可选**——不传则对应字段保持 `None`（不破坏已有数据，向后兼容）。
- **可推断就传、不可推断就别瞎编**——4 个字段都是给人看的元数据，胡乱填写反而误导后续查询。

**示例**：

```python
md_upsert(
    path="iot/model-desc/system-service-dept",
    source_path="iot-service/.../DeptService.java",
    title="部门服务层",
    content="...",
    project_name_cn="IoT 物联网平台",
    project_description="IoT 物联网主项目",
    service_description="业务模块描述",
    manifest_description="系统服务 - 部门管理",
)
```

## 5. 🔒 强约束段（追加到 sisyphus 上下文）

```
[PSW_MODE=ACTIVE]

本会话已启用 PSW 编排模式，作用于所有项目（PSW 仓库、iot-service 仓库等）下的修改/分析类操作。
所有派生子任务都继承此约束。

1. 修改任何项目下任何代码/功能/分析业务/分析模块/分析流程 →
   必须先调用 md_query 读取该文件对应的 md 文档（path 由 §4.1 推导）并将内容写入当前任务上下文。
2. 完成任务后、所有任务结束前 →
   必须对每个被修改的文件单独调用 md_upsert（详见 §4.5 多文件批量场景），
   写入或更新 model-desc 文档（6 个必含章节）。
3. 删除 md 内容 →
   仅在用户明确指示（"删除该模块的模块描述"等）时方可调用 md_delete，
   模糊表述一律不触发。
4. 调用 MD 工具前必须确保：
   `~/.config/opencode/mcp/psw/psw.env` 中 `PSW_API_KEY` 非空（所有方案统一此路径）
   + 工具名是 md_query/md_upsert/md_delete 之一。
5. path 必须是 {一级目录}/{业务类型}/{层级路径标识} 三级路径，
   业务类型常用值：model-desc、Coding-Guidelines、api-reference、data-models。
   一级目录和三级目录的推导规则详见 §4.1。
6. md_upsert 的 content 必须包含 6 个章节：
   模块名称 / 模块路径 / 模块描述 / 文件目录索引 / 引用关系 / 实现逻辑。
7. md_upsert 操作：若当前使用 oh-my-openagent，
   应交给 agent-atlas 后台执行，避免阻塞主流程。
8. source_path 必须是修改文件的完整相对路径（详见 §4.3）：
   - 仓库根目录作为前缀（如 psw-main/、iot-service/iOT-Main-front/、iot-service/iOT-Main-Backend/）
   - 不能是文件名、不能是 src/ 开头、不能是绝对路径。
9. 修改 N 个文件 → **按 source_path 去重** 后调用：source_path 相同视为一次、source_path 不同各调一次。任何一次调用都必须满足 §4 路径规则（详见 §4.5）。
10. auto-create 新建 project/service/manifest 时，可选传 `project_name_cn` / `project_description` / `service_description` / `manifest_description` 补充元数据（详见 §4.6）；`manifest.file_path` 由服务端按 path 同形自动生成，**不要 Agent 推断传参**。
```

## 6. PSW 模式标准工作流

```
会话开始
  ↓
[用户输入含 "psw模式"/"启用psw"] → 触发会话开关
  ↓
[BLOCKING] 前置验证（3 步，任一失败则终止）
  ↓
[成功] 进入 PSW 模式 → 追加强约束段到 sisyphus 上下文
  ↓
用户意图触发 → 是否属于 A 类？
  ├─ 是 → 对每个修改文件推导 path（§4.1）+ source_path（§4.3）→ md_query → 写回上下文
  └─ 否 → 跳过
  ↓
执行核心任务（修改代码 / 分析逻辑）
  ↓
[任务结束前 BLOCKING] 是否属于 B 类？
  ├─ 是 → 对每个修改文件单独调 md_upsert 写/更新 model-desc（详见 §4.5）
  └─ 否 → 跳过
  ↓
[可选] 用户明确指示删除 → md_delete
  ↓
会话结束
```

## 7. PSW 仓库下的故障排查

| 现象 | 可能原因 | 解决 |
|---|---|---|
| `Connection refused` / `ECONNREFUSED` | 远程 PSW 服务器不可达 | 切到本地模式（见 `psw-mcp-local-setup.md`） |
| `ModuleNotFoundError: No module named 'mcp'` | SDK 未装 | `psw-main/.venv/bin/pip install "mcp>=1.0.0,<2.0.0"` |
| `apiKey is required` | env 缺 PSW_API_KEY | 检查 `~/.config/opencode/mcp/psw/psw.env` 中是否有非空 PSW_API_KEY |
| `Invalid or inactive apiKey` | apiKey 无效或用户停用 | 联系管理员重新分配 apiKey |
| `SILVERBULLET ping failed` | SB 服务不可达 | 检查 `SILVERBULLET_URL` 配置 |
| `path is required` | path 参数缺失 | 按 §4.1 推导 path（不能硬编码 `psw/model-desc/...`） |
| `source_path is required for md_delete` | md_delete 缺 source_path | 按 §4.3 补充完整相对路径 |
| `title is required for md_upsert` | md_upsert 缺 title | 补充修改文件的模块名 |
| `content is required for md_upsert` | md_upsert 缺 content | 补充 6 章节内容 |
| md_query 命中但内容是其他文件的描述 | 多文件合并到同一 md 了 | 拆成多个 md，每个文件单独 upsert（§4.5） |
| md_upsert 报"invalid project name" | 一级目录含 `-` 等非法字符 | 业务语义缩写（详见 §4.1.1） |

## 8. 路径与命名约束（适用于所有项目）

- **source_path 必须是修改文件的完整相对路径**（含仓库根目录前缀）：
  - ❌ `src/psw/services/user_service.py`（缺仓库根）
  - ❌ `document_service.py`（只有文件名）
  - ✅ `psw-main/src/psw/services/user_service.py`
  - ✅ `iot-service/iOT-Main-front/src/views/mall/product/category/index.vue`
- **path 三级路径必须由修改文件动态推导**（§4.1），不要硬编码：
  - ❌ 永远写 `psw/model-desc/<something>`
  - ✅ `iot-front/model-desc/view-mall-product-category`
  - ✅ `psw/model-desc/services`
- **B 类触发时**：N 个文件 = N 次 md_upsert（§4.5）
- **凭据与 apiKey 永远不进仓库**（不放 `skills-config/`、不放 `psw-main/`、不放 `server-config/`），统一在 `~/.config/opencode/mcp/psw/`

## 9. 步骤命名与异常中断机制

### 9.1 步骤命名输出

每个 MCP 操作步骤必须用【步骤名】格式输出到用户窗口：
- 【读取环境】读取 psw.env 中的 PSW_API_KEY
- 【校验 apiKey】验证 apiKey 有效性
- 【调用 md_query】查询模块描述文档
- 【执行代码修改】修改目标代码
- 【调用 md_upsert】写入/更新模块描述

### 9.2 env 内容保护

读取 psw.env 获取 PSW_API_KEY 时，**禁止**将 apiKey 值输出到用户窗口。
仅输出【读取环境】步骤名，不输出具体值。
除非用户明确命令"显示 apiKey"。

### 9.3 MCP 异常中断机制

MCP 工具调用异常时，输出结构化错误块并立即中断：

```
【MCP 异常中断】
- 错误类型：<InvalidParams / 业务错误 / 网络错误>
- 错误信息：<具体错误描述>
- 已执行步骤：<步骤列表>
- 中断原因：<为什么不能继续>
- 建议操作：<用户应该做什么>
```

中断后**禁止**自动重试超过 2 次。超过 2 次必须向用户报告并等待指令。

## 10. 详细参考

- **原始 skill**：`~/.config/opencode/skills/psw-mcp/SKILL.md`
- **远程模式本地化**：`psw-mcp-remote-setup.md`
- **本地模式本地化**：`psw-mcp-local-setup.md`
- **MCP API 完整文档**：`docx/MCP_API_DOCS.md`
- **设计文档**：`docx/PSW_DESIGN.md`
- **源码**：
  - HTTP 模式：`psw-main/src/psw/mcp/server.py`
  - stdio 模式：`psw-main/src/psw/mcp_stdio_server.py`
  - 共享业务：`psw-main/src/psw/mcp/tools.py`（3 工具 schema + call_tool 分发器）
  - MD 操作：`psw-main/src/psw/mcp/md/operations.py`（MDQuery / MDUpsert / MDDelete）