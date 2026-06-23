"""全局测试配置与夹具。

为不依赖 Silverbullet HTTP 服务的 Repository/Sanitizer/Auth 单元测试提供
临时数据目录与干净的运行环境。
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


@pytest.fixture
def tmp_data_dir(monkeypatch: pytest.MonkeyPatch) -> str:
    """为每个测试提供隔离的 Silverbullet 数据目录。"""
    d = Path(tempfile.mkdtemp(prefix="psw-test-"))
    monkeypatch.setenv("SILVERBULLET_DATA_DIR", str(d))
    yield str(d)
    shutil.rmtree(d, ignore_errors=True)


@pytest.fixture
def tmp_silverbullet_cache_dir(monkeypatch: pytest.MonkeyPatch) -> str:
    """为 silverbullet_cache 使用的 /.psw-cache 路径提供隔离。"""
    d = Path(tempfile.mkdtemp(prefix="psw-cache-"))
    import psw.cache.silverbullet_cache as sb_cache

    monkeypatch.setattr(sb_cache, "CACHE_DIR", str(d))
    monkeypatch.setattr(sb_cache, "TOKENS_FILE", f"{d}/tokens.json")
    monkeypatch.setattr(sb_cache, "USERS_FILE", f"{d}/users.json")
    yield str(d)
    shutil.rmtree(d, ignore_errors=True)
