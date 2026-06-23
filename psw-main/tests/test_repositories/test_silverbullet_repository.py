"""Repository 基类与具体仓库测试（不依赖 Silverbullet HTTP 服务）。

使用 monkeypatch 将 _load_all/_save_all 替换为内存中的 dict，
以快速验证业务逻辑、ID 原子性、文件锁、批量操作等。
"""

import asyncio
import json
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock

import pytest

from psw.repositories.silverbullet_repository import SilverbulletRepository
from psw.repositories.repositories import (
    DocumentContentRepository,
    UserRepository,
)


class FakeSilverbullet:
    """替换 SilverbulletService 的 read_file/write_file，模拟一个内存文件系统。"""

    def __init__(self) -> None:
        self.files: Dict[str, str] = {}

    async def read_file(self, path: str) -> str | None:
        return self.files.get(path)

    async def write_file(self, path: str, content: str) -> bool:
        self.files[path] = content
        return True

    async def list_files(self) -> List[str]:
        return list(self.files.keys())

    async def delete_file(self, path: str) -> bool:
        self.files.pop(path, None)
        return True

    async def file_exists(self, path: str) -> bool:
        return path in self.files

    async def ping(self) -> bool:
        return True


@pytest.fixture
def fake_sb(monkeypatch: pytest.MonkeyPatch):
    fake = FakeSilverbullet()

    def factory() -> FakeSilverbullet:
        return fake

    from psw.services import silverbullet_service as sb_mod

    monkeypatch.setattr(sb_mod, "SilverbulletService", factory)
    return fake


@pytest.fixture(autouse=True)
def _reset_repo_singletons():
    """每个测试前清空 Repository 进程级单例，避免测试间状态污染。"""
    from psw.repositories.silverbullet_repository import reset_repository_singletons
    reset_repository_singletons()
    yield
    reset_repository_singletons()


@pytest.fixture
def user_repo(fake_sb: FakeSilverbullet) -> UserRepository:
    return UserRepository()


@pytest.mark.asyncio
async def test_add_assigns_unique_ids(user_repo: UserRepository):
    ids = []
    for i in range(5):
        r = await user_repo.add({"account": f"u{i}", "password": "x"})
        ids.append(r["id"])
    assert ids == [1, 2, 3, 4, 5]


@pytest.mark.asyncio
async def test_add_concurrent_ids_are_unique(user_repo: UserRepository):
    results = await asyncio.gather(
        *[user_repo.add({"account": f"u{i}", "password": "x"}) for i in range(20)]
    )
    ids = sorted(r["id"] for r in results)
    assert ids == list(range(1, 21))


@pytest.mark.asyncio
async def test_add_sets_timestamps(user_repo: UserRepository):
    r = await user_repo.add({"account": "alice", "password": "x"})
    assert "created_at" in r
    assert "updated_at" in r


@pytest.mark.asyncio
async def test_get_by_id_miss_then_hit(user_repo: UserRepository):
    assert await user_repo.get_by_id(99) is None
    await user_repo.add({"account": "bob", "password": "x"})
    found = await user_repo.get_by_id(1)
    assert found is not None
    assert found["account"] == "bob"


@pytest.mark.asyncio
async def test_update_modifies_fields(user_repo: UserRepository):
    await user_repo.add({"account": "alice", "password": "x"})
    updated = await user_repo.update(1, username="Alice")
    assert updated is not None
    assert updated["username"] == "Alice"
    assert updated["account"] == "alice"


@pytest.mark.asyncio
async def test_update_missing_returns_none(user_repo: UserRepository):
    assert await user_repo.update(999, username="x") is None


@pytest.mark.asyncio
async def test_delete_removes_record(user_repo: UserRepository):
    await user_repo.add({"account": "alice", "password": "x"})
    assert await user_repo.delete(1) is True
    assert await user_repo.get_by_id(1) is None


@pytest.mark.asyncio
async def test_filter_by_returns_matches(user_repo: UserRepository):
    await user_repo.add({"account": "alice", "password": "x", "is_active": True})
    await user_repo.add({"account": "bob", "password": "y", "is_active": False})
    actives = await user_repo.filter_by(is_active=True)
    assert len(actives) == 1 and actives[0]["account"] == "alice"


@pytest.mark.asyncio
async def test_search_ilike(user_repo: UserRepository):
    await user_repo.add({"account": "Alice", "password": "x"})
    await user_repo.add({"account": "bob", "password": "y"})
    matches = await user_repo.ilike("account", "ali")
    assert len(matches) == 1 and matches[0]["account"] == "Alice"


@pytest.mark.asyncio
async def test_filter_by_account(user_repo: UserRepository):
    await user_repo.add({"account": "alice", "password": "x"})
    user = await user_repo.get_by_account("alice")
    assert user is not None
    assert user.account == "alice"


@pytest.mark.asyncio
async def test_concurrent_adds_dont_lose_records(user_repo: UserRepository):
    results = await asyncio.gather(
        *[user_repo.add({"account": f"u{i}", "password": "x"}) for i in range(50)]
    )
    all_records = await user_repo.get_all()
    assert len(all_records) == 50
    assert len(results) == 50


@pytest.mark.asyncio
async def test_concurrent_updates_no_lost_write(user_repo: UserRepository):
    await user_repo.add({"account": "alice", "password": "x"})

    async def rename(name: str):
        await user_repo.update(1, username=name)

    await asyncio.gather(*[rename(f"name_{i}") for i in range(30)])
    final = await user_repo.get_by_id(1)
    assert final is not None
    assert final["username"].startswith("name_")


class TestDocumentContentRepoGetByIds:
    @pytest.mark.asyncio
    async def test_returns_id_to_content_map(
        self, tmp_data_dir: str, fake_sb: FakeSilverbullet
    ):
        repo = DocumentContentRepository()
        for i in range(3):
            await repo.add({"content": f"text-{i}"})

        result = await repo.get_by_ids([1, 2, 3])
        assert result == {1: "text-0", 2: "text-1", 3: "text-2"}

    @pytest.mark.asyncio
    async def test_empty_input_returns_empty(
        self, tmp_data_dir: str, fake_sb: FakeSilverbullet
    ):
        repo = DocumentContentRepository()
        assert await repo.get_by_ids([]) == {}

    @pytest.mark.asyncio
    async def test_missing_ids_are_absent(
        self, tmp_data_dir: str, fake_sb: FakeSilverbullet
    ):
        repo = DocumentContentRepository()
        await repo.add({"content": "only"})
        result = await repo.get_by_ids([1, 999])
        assert result == {1: "only"}


class TestRepositorySingleton:
    """锁定 Repository 进程级单例：相同类 + 相同 file_path 共享同一份可变状态（_cache/_file_lock/_sb）。

    关键目的：避免每 service/router 调用 UserRepository() 都新建一个实例
    导致每次都从 Silverbullet 重新 read_file 同一份 JSON（见 issue 日志）。
    """

    def test_same_class_same_path_shares_state(self, fake_sb: FakeSilverbullet):
        a = UserRepository()
        b = UserRepository()
        assert a._cache is b._cache, "Same class+path must share _cache dict"
        assert a._file_lock is b._file_lock, "Same class+path must share _file_lock"
        assert a._sb is b._sb, "Same class+path must share SilverbulletService client"

    def test_different_classes_have_separate_state(self, fake_sb: FakeSilverbullet):
        a = UserRepository()
        b = DocumentContentRepository()
        assert a._cache is not b._cache
        assert a._file_lock is not b._file_lock
        assert a._sb is b._sb, "同一进程内 SilverbulletService 仍是单例共享"

    @pytest.mark.asyncio
    async def test_invalidate_cache_does_not_break_sharing(self, fake_sb: FakeSilverbullet):
        """_invalidate_cache 应原地清空 dict 而非重新赋值，确保多实例仍共享同一引用。"""
        a = UserRepository()
        b = UserRepository()
        a._cache[1] = {"id": 1, "name": "x"}
        assert b._cache.get(1) == {"id": 1, "name": "x"}, (
            "Before invalidate, shared dict must reflect writes from either instance"
        )
        a._invalidate_cache()
        assert b._cache == {}, (
            "After invalidate, shared dict must be empty on BOTH instances "
            "(invalidated in place, not rebound)"
        )

    @pytest.mark.asyncio
    async def test_reset_singletons_clears_state(self, fake_sb: FakeSilverbullet):
        from psw.repositories.silverbullet_repository import (
            reset_repository_singletons,
        )

        a = UserRepository()
        a._cache[1] = {"id": 1}
        assert a._cache

        reset_repository_singletons()
        b = UserRepository()
        assert b._cache is not a._cache, (
            "After reset, new singleton must have a fresh empty _cache dict"
        )
        assert b._cache == {}
