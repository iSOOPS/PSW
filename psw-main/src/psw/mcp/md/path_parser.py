"""
=====================================================
MD 路径解析器（独立模块）
=====================================================

负责解析"项目/业务类型/清单名称"三级路径，供 MD 工具多处复用。

设计原则：
- 完全解耦：纯字符串处理，不依赖 DB / Repository
- 路径格式：`项目名称/业务类型/清单名称`，如 `psw/notes/api-reference`
- 容错：自动 strip、首尾斜杠、多余空白
- 命名规范：项目名称必须英文（业务约束，service.create_project 也有此约束）

提供：
- PathComponents: 解析结果 dataclass
- parse_md_path(path) -> PathComponents: 主入口
- normalize_xxx(x): 各级别单独的规范化
- is_valid_project_name(name): 校验项目名（仅英文数字下划线）
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple

# ==================== 数据类 ====================

@dataclass(frozen=True)
class PathComponents:
    """解析后的三级路径组件。"""
    raw: str                # 原始输入
    project: Optional[str]  # 项目名称（英文/数字/下划线）
    service: Optional[str]  # 业务类型（Service.name）
    manifest: Optional[str] # 清单名称（Manifest.name）
    levels: int             # 实际解析出的层数 0~3

    @property
    def is_complete(self) -> bool:
        """三级全部存在。"""
        return self.levels == 3 and bool(self.project) and bool(self.service) and bool(self.manifest)

    def missing_levels(self) -> list[str]:
        """返回缺失的级别名（按 project/service/manifest 顺序）。"""
        out = []
        if not self.project:
            out.append("project")
        if not self.service:
            out.append("service")
        if not self.manifest:
            out.append("manifest")
        return out


# ==================== 规范化 ====================

def _strip(value: str) -> str:
    return (value or "").strip()


def normalize_project_name(name: str) -> str:
    """项目名称归一化：strip → 小写。"""
    return _strip(name).lower()


def normalize_service_name(name: str) -> str:
    """业务类型归一化：strip。"""
    return _strip(name)


def normalize_manifest_name(name: str) -> str:
    """清单名称归一化：strip。"""
    return _strip(name)


# ==================== 校验 ====================

_PROJECT_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def is_valid_project_name(name: str) -> bool:
    """
    项目名称合法性：
    - 必须以小写字母开头
    - 只能含小写字母、数字、下划线
    - 长度 1-64
    - 不可为空
    """
    if not name:
        return False
    if len(name) > 64:
        return False
    return bool(_PROJECT_RE.match(name))


# ==================== 主入口 ====================

def parse_md_path(path: Optional[str]) -> PathComponents:
    """
    解析 MD 路径。

    支持格式：
        "psw/notes/api-reference"        → project=psw, service=notes, manifest=api-reference
        "/psw/notes/api-reference"       → 同上（首尾斜杠忽略）
        "psw/notes/"                     → project=psw, service=notes, manifest=None, levels=2
        "psw"                            → project=psw, levels=1
        "" or None                       → 全 None, levels=0
        "  psw / notes / api-ref  "      → strip 后正常解析

    异常 / 边界：
        - 输入为空 → levels=0
        - 单级 → levels=1（仅 project）
        - 两级 → levels=2（project + service）
        - 三级 → levels=3（完整）
        - 超过三级 → 截取前三段（避免恶意超长路径）
    """
    if not path:
        return PathComponents(raw="", project=None, service=None, manifest=None, levels=0)

    raw = path
    # 去掉首尾斜杠
    cleaned = path.strip().strip("/")
    if not cleaned:
        return PathComponents(raw=raw, project=None, service=None, manifest=None, levels=0)

    # 按斜杠分段
    parts = [p.strip() for p in cleaned.split("/") if p.strip()]
    if not parts:
        return PathComponents(raw=raw, project=None, service=None, manifest=None, levels=0)

    project = normalize_project_name(parts[0]) if len(parts) >= 1 else None
    service = normalize_service_name(parts[1]) if len(parts) >= 2 else None
    manifest = normalize_manifest_name(parts[2]) if len(parts) >= 3 else None
    levels = sum(1 for x in (project, service, manifest) if x)

    return PathComponents(
        raw=raw,
        project=project or None,
        service=service or None,
        manifest=manifest or None,
        levels=levels,
    )


# ==================== 反向：拼回路径 ====================

def join_path(project: str, service: str, manifest: str) -> str:
    """把三级组件拼回 `project/service/manifest` 路径。"""
    return f"{_strip(project)}/{_strip(service)}/{_strip(manifest)}"
