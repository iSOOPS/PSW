"""
=====================================================
.env 文件原子读写工具
=====================================================

admin 修改 LLM 配置时调用：把新值写回 .env，保留其它字段和注释。
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Dict, Optional


_ENV_LINE_RE = re.compile(r"^\s*([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$")


def _resolve_env_path() -> Path:
    """
    寻找 .env 路径：优先当前工作目录，其次项目根目录。
    """
    candidates = [
        Path.cwd() / ".env",
        Path(__file__).resolve().parents[3] / ".env",  # src/psw/utils/env_writer.py → project_root
    ]
    for p in candidates:
        if p.exists() and p.is_file():
            return p
    # 没有就退回 cwd/.env，让写入逻辑负责创建
    return Path.cwd() / ".env"


def read_env_file(path: Optional[Path] = None) -> Dict[str, str]:
    """读取 .env 文件，key=value 字典（忽略注释与空行）。"""
    p = path or _resolve_env_path()
    if not p.exists():
        return {}
    result: Dict[str, str] = {}
    for raw in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _ENV_LINE_RE.match(line)
        if m:
            key, val = m.group(1), m.group(2)
            # 去掉引号
            if (val.startswith('"') and val.endswith('"')) or (
                val.startswith("'") and val.endswith("'")
            ):
                val = val[1:-1]
            result[key] = val
    return result


def update_env_fields(
    updates: Dict[str, Optional[str]],
    path: Optional[Path] = None,
) -> Dict[str, str]:
    """
    原子更新 .env 中指定字段（保留注释、顺序与未涉及字段）。

    Args:
        updates: key → 新值。传 None 表示删除该行（不常用，慎用）。
        path: 自定义路径，None 时自动解析。

    Returns:
        更新后从 .env 读回的 key=value 字典。

    说明：
    - 文件不存在时直接写入（以 key=value 形式）
    - key 已存在 → 替换该行
    - key 不存在 → 追加到末尾（自带注释分组）
    """
    p = path or _resolve_env_path()
    existing: Dict[str, str] = read_env_file(p)
    existing.update({k: v for k, v in updates.items() if v is not None})

    if p.exists():
        original_lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    else:
        original_lines = []

    seen = set()
    new_lines: list[str] = []
    for line in original_lines:
        m = _ENV_LINE_RE.match(line.strip())
        if m:
            key = m.group(1)
            if key in updates:
                if key in seen:
                    # 同一 key 出现多次 → 只保留第一处更新，其它原样
                    new_lines.append(line)
                    continue
                seen.add(key)
                new_val = updates[key]
                if new_val is None:
                    # 删除该行（不追加）
                    continue
                # 保留注释前缀（如果有 # 在前面）
                stripped = line.lstrip()
                indent = line[: len(line) - len(stripped)]
                comment = ""
                hash_idx = stripped.find(" #")
                if hash_idx != -1:
                    comment = "  " + stripped[hash_idx + 1:].rstrip()
                new_lines.append(f"{indent}{key}={new_val}{comment}".rstrip())
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)

    # 追加未出现的 key
    new_section_added = False
    for key, val in updates.items():
        if key in seen or val is None:
            continue
        if key in existing and key not in {m.group(1) for m in (_ENV_LINE_RE.match(l.strip()) for l in original_lines) if m}:
            # 不在原文件 → 追加
            if not new_section_added:
                new_lines.append("")
                new_lines.append("# ===== LLM 配置 (admin 修改后自动写入) =====")
                new_section_added = True
            new_lines.append(f"{key}={val}")

    # 写回（原子：先写临时文件再 rename）
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return read_env_file(p)
