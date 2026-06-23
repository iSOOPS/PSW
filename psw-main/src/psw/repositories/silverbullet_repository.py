"""
SilverBullet Repository Base Class

基于 SilverBullet 文件存储的通用 Repository 基类，
将数据以 JSON 格式存储在 SilverBullet 文件系统中。
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from typing import TYPE_CHECKING, Any, Dict, Generic, List, Optional, Type, TypeVar

if TYPE_CHECKING:
    from psw.services.silverbullet_service import SilverbulletService

logger = logging.getLogger(__name__)

T = TypeVar("T", bound="SilverbulletRepository")


_REPO_INSTANCES: Dict[tuple, "SilverbulletRepository"] = {}


def _get_or_create_instance(
    cls: type,
    entity_type: str,
    file_path: str,
    cache_ttl: int,
) -> "SilverbulletRepository":
    """以 (cls, file_path) 为 key 共享实例，确保同进程内缓存与锁复用。"""
    key = (cls, file_path)
    existing = _REPO_INSTANCES.get(key)
    if existing is not None:
        return existing
    instance = cls.__new__(cls)
    instance._init_singleton(entity_type, file_path, cache_ttl)
    _REPO_INSTANCES[key] = instance
    return instance


def reset_repository_singletons() -> None:
    """清空所有 Repository 单例（用于测试或热重载场景）。"""
    _REPO_INSTANCES.clear()


class SilverbulletRepository(Generic[T]):
    """
    基于 SilverBullet JSON 文件存储的通用 Repository 基类。

    每个实体类型对应一个 JSON 文件（如 /psw-data/users.json）。

    关键设计：相同 (类, file_path) 共享进程级单例，确保：
    - 内存缓存跨 service / router 复用
    - asyncio.Lock 跨调用复用
    - 同一文件同一时间仅 1 次网络读取
    """

    # 缓存 TTL，默认 5 分钟
    DEFAULT_CACHE_TTL: int = 300

    def __init__(
        self,
        entity_type: str,
        file_path: str,
        cache_ttl: int = DEFAULT_CACHE_TTL,
    ):
        instance = _get_or_create_instance(
            type(self), entity_type, file_path, cache_ttl
        )
        # 把单例的属性直接写入调用者的 __dict__，保证所有 UserRepository()
        # 调用共享同一份 _cache / _file_lock 等可变状态。
        self.__dict__.update(instance.__dict__)
        # 每次构造都重新解析 SilverbulletService 单例（兼容测试用
        # monkeypatch.setattr 替换整个类后，已存在实例仍能跟随最新 factory）
        from psw.services.silverbullet_service import get_instance as _sb_get_instance
        self._sb = _sb_get_instance()

    def _init_singleton(
        self,
        entity_type: str,
        file_path: str,
        cache_ttl: int,
    ) -> None:
        self.entity_type = entity_type
        self.file_path = file_path
        self._cache: Dict[int, Dict[str, Any]] = {}
        self._cache_timestamp: float = 0
        self._cache_ttl = cache_ttl
        from psw.services.silverbullet_service import get_instance as _sb_get_instance
        self._sb = _sb_get_instance()
        self._file_lock = asyncio.Lock()

    # 缓存管理

    def _is_cache_valid(self) -> bool:
        """检查缓存是否有效（未过期）"""
        if not self._cache:
            return False
        return (time.time() - self._cache_timestamp) < self._cache_ttl

    def _invalidate_cache(self) -> None:
        """使缓存失效（原地清空 dict，保证多实例共享同一份 dict 引用）"""
        self._cache.clear()
        self._cache_timestamp = 0

    # 文件操作（带锁）

    async def _save_all(self, records: List[Dict[str, Any]]) -> None:
        """
        将所有记录保存到 SilverBullet JSON 文件。

        锁由调用方负责（add/update/delete/add_many/delete_by_filter）。
        本方法不加锁，以避免 asyncio.Lock 非可重入导致的死锁。

        Args:
            records: 要保存的记录列表
        """
        content = json.dumps(records, ensure_ascii=False, indent=2)
        success = await self._sb.write_file(self.file_path, content)
        if not success:
            logger.error(f"[{self.entity_type}] Failed to write file: {self.file_path}")
            raise IOError(f"Failed to write {self.file_path}")
        logger.debug(f"[{self.entity_type}] Saved {len(records)} records to {self.file_path}")

    # 内部查询（更新缓存）

    async def _refresh_cache(self) -> List[Dict[str, Any]]:
        """
        刷新缓存并返回所有记录。

        Returns:
            所有记录列表
        """
        records = await self._load_all()
        self._cache = {r.get("id"): r for r in records if r.get("id") is not None}
        self._cache_timestamp = time.time()
        return records

    async def _load_all(self) -> List[Dict[str, Any]]:
        """
        从 SilverBullet JSON 文件加载所有记录（优先使用缓存）。

        Returns:
            记录列表，失败时返回空列表
        """
        if self._is_cache_valid():
            return list(self._cache.values())
        content = await self._sb.read_file(self.file_path)
        if content is None:
            logger.debug(f"[{self.entity_type}] File not found, returning empty list: {self.file_path}")
            self._cache = {}
            self._cache_timestamp = time.time()
            return []
        try:
            data = json.loads(content)
            records = data if isinstance(data, list) else []
        except json.JSONDecodeError as e:
            logger.error(f"[{self.entity_type}] Failed to parse JSON from {self.file_path}: {e}")
            return []
        self._cache = {r.get("id"): r for r in records if r.get("id") is not None}
        self._cache_timestamp = time.time()
        return records

    async def _ensure_cache(self) -> Dict[int, Dict[str, Any]]:
        """
        确保缓存有效，必要时刷新。

        Returns:
            id -> 记录字典
        """
        if not self._is_cache_valid():
            await self._refresh_cache()
        return self._cache

    # 公共 CRUD

    async def get_by_id(self, id: int) -> Optional[Dict[str, Any]]:
        """
        根据 ID 获取单条记录。

        Args:
            id: 记录 ID

        Returns:
            记录字典，不存在则返回 None
        """
        cache = await self._ensure_cache()
        record = cache.get(id)
        if record is None:
            # 缓存未命中，尝试重新加载（可能是新插入的）
            records = await self._refresh_cache()
            for r in records:
                if r.get("id") == id:
                    return r
        return record

    async def get_all(self) -> List[Dict[str, Any]]:
        """
        获取所有记录。

        Returns:
            所有记录列表
        """
        records = await self._load_all()
        # 重建缓存
        self._cache = {r.get("id"): r for r in records if r.get("id") is not None}
        self._cache_timestamp = time.time()
        return records

    async def filter_by(self, **kwargs) -> List[Dict[str, Any]]:
        """
        根据字段值过滤记录（精确匹配）。

        Args:
            **kwargs: 字段名=值的键值对

        Returns:
            匹配的记录列表
        """
        records = await self._load_all()
        result = []
        for record in records:
            match = all(record.get(k) == v for k, v in kwargs.items())
            if match:
                result.append(record)
        return result

    async def add(self, record: Dict[str, Any]) -> Dict[str, Any]:
        """
        添加新记录，自动生成 ID。

        ID 生成与写入均在文件级锁内完成，确保并发场景下不会产生 ID 冲突。

        Args:
            record: 要添加的记录字典（不含 id 或 id=None）

        Returns:
            添加后的记录（含自动生成的 id）
        """
        async with self._file_lock:
            records = await self._load_all()

            max_id = 0
            for r in records:
                rid = r.get("id")
                if rid is not None and isinstance(rid, int) and rid > max_id:
                    max_id = rid
            record["id"] = max_id + 1

            now = datetime.utcnow().isoformat()
            if "created_at" not in record:
                record["created_at"] = now
            if "updated_at" not in record:
                record["updated_at"] = now

            records.append(record)
            await self._save_all(records)

        self._invalidate_cache()
        logger.info(f"[{self.entity_type}] Added record with id={record['id']}")
        return record

    async def update(self, id: int, **kwargs) -> Optional[Dict[str, Any]]:
        """
        根据 ID 更新记录。

        Args:
            id: 要更新的记录 ID
            **kwargs: 要更新的字段名=值

        Returns:
            更新后的记录，不存在则返回 None
        """
        async with self._file_lock:
            records = await self._load_all()
            updated = False
            updated_record = None

            for i, record in enumerate(records):
                if record.get("id") == id:
                    record.update(kwargs)
                    record["updated_at"] = datetime.utcnow().isoformat()
                    records[i] = record
                    updated = True
                    updated_record = record
                    break

            if not updated:
                logger.warning(f"[{self.entity_type}] Record not found for update: id={id}")
                return None

            await self._save_all(records)

        self._invalidate_cache()
        logger.info(f"[{self.entity_type}] Updated record: id={id}, fields={list(kwargs.keys())}")
        return updated_record

    async def delete(self, id: int) -> bool:
        """
        根据 ID 删除记录。

        Args:
            id: 要删除的记录 ID

        Returns:
            是否删除成功（记录不存在也返回 True，表示已"删除"）
        """
        async with self._file_lock:
            records = await self._load_all()
            original_len = len(records)
            records = [r for r in records if r.get("id") != id]

            if len(records) != original_len:
                await self._save_all(records)
            else:
                logger.warning(f"[{self.entity_type}] Record not found for deletion: id={id}")

        if len(records) != original_len:
            self._invalidate_cache()
            logger.info(f"[{self.entity_type}] Deleted record: id={id}")

        return True

    # 复杂查询

    async def filter_in(self, field: str, values: List[Any]) -> List[Dict[str, Any]]:
        """
        过滤字段值在列表中的记录（SQL: field IN (...)）。

        Args:
            field: 字段名
            values: 允许的值列表

        Returns:
            匹配的记录列表
        """
        if not values:
            return []
        records = await self._load_all()
        return [r for r in records if r.get(field) in values]

    async def filter_or(self, **kwargs) -> List[Dict[str, Any]]:
        """
        OR 条件过滤记录（任意字段匹配即返回）。

        Args:
            **kwargs: 字段名=值的键值对

        Returns:
            匹配的记录列表
        """
        if not kwargs:
            return []
        records = await self._load_all()
        result = []
        for record in records:
            if any(record.get(k) == v for k, v in kwargs.items()):
                result.append(record)
        return result

    async def search(
        self,
        keyword: str,
        fields: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """
        在指定字段中搜索关键词（ILIKE 风格，不区分大小写包含匹配）。

        Args:
            keyword: 搜索关键词
            fields: 要搜索的字段列表，None 时搜索所有文本字段

        Returns:
            匹配的记录列表
        """
        if not keyword:
            return []
        records = await self._load_all()
        keyword_lower = keyword.lower()
        result = []

        for record in records:
            if fields is None:
                # 搜索所有值
                match = any(
                    isinstance(v, str) and keyword_lower in v.lower()
                    for v in record.values()
                )
            else:
                match = any(
                    isinstance(record.get(f), str) and keyword_lower in record.get(f, "").lower()
                    for f in fields
                )
            if match:
                result.append(record)
        return result

    async def ilike(self, field: str, pattern: str) -> List[Dict[str, Any]]:
        """
        在指定字段中进行不区分大小写的包含匹配（ILIKE %pattern%）。

        Args:
            field: 字段名
            pattern: 匹配模式（子串）

        Returns:
            匹配的记录列表
        """
        if not pattern:
            return []
        records = await self._load_all()
        pattern_lower = pattern.lower()
        return [
            r for r in records
            if isinstance(r.get(field), str) and pattern_lower in r.get(field, "").lower()
        ]

    async def delete_by_filter(self, **kwargs) -> int:
        """
        根据字段条件批量删除记录，读取/修改/写入在文件级锁内完成。

        Args:
            **kwargs: 字段名=值的键值对（精确匹配）

        Returns:
            删除的记录数
        """
        async with self._file_lock:
            records = await self._load_all()
            original_len = len(records)
            remaining = [r for r in records if not all(r.get(k) == v for k, v in kwargs.items())]
            deleted_count = original_len - len(remaining)

            if deleted_count > 0:
                await self._save_all(remaining)

        if deleted_count > 0:
            self._invalidate_cache()
            logger.info(f"[{self.entity_type}] Batch deleted {deleted_count} records by {kwargs}")

        return deleted_count

    # 批量操作

    async def add_many(self, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        批量添加记录。

        ID 生成与写入在文件级锁内完成。

        Args:
            records: 要添加的记录列表

        Returns:
            添加后的记录列表（含自动生成的 ID）
        """
        if not records:
            return []

        async with self._file_lock:
            existing = await self._load_all()

            max_id = 0
            for r in existing:
                rid = r.get("id")
                if rid is not None and isinstance(rid, int) and rid > max_id:
                    max_id = rid

            now = datetime.utcnow().isoformat()
            new_ids = []
            for record in records:
                max_id += 1
                record["id"] = max_id
                new_ids.append(max_id)
                if "created_at" not in record:
                    record["created_at"] = now
                if "updated_at" not in record:
                    record["updated_at"] = now
                existing.append(record)

            await self._save_all(existing)

        self._invalidate_cache()
        logger.info(f"[{self.entity_type}] Added {len(records)} records in batch")
        return [r for r in existing if r.get("id") in set(new_ids)]

    async def upsert(self, id: Optional[int], record: Dict[str, Any]) -> Dict[str, Any]:
        """
        插入或更新记录（根据 id 是否存在决定）。

        Args:
            id: 记录 ID，None 时插入新记录
            record: 记录数据

        Returns:
            插入/更新后的记录
        """
        if id is not None:
            existing = await self.get_by_id(id)
            if existing is not None:
                return await self.update(id, **record) or record
        return await self.add(record)

    # 工具方法

    async def count(self) -> int:
        """
        返回记录总数。

        Returns:
            记录数量
        """
        records = await self._load_all()
        return len(records)

    async def exists(self, id: int) -> bool:
        """
        检查记录是否存在。

        Args:
            id: 记录 ID

        Returns:
            是否存在
        """
        cache = await self._ensure_cache()
        return id in cache

    async def clear(self) -> None:
        """
        清空所有记录（危险操作，请谨慎使用）。
        """
        await self._save_all([])
        self._invalidate_cache()
        logger.warning(f"[{self.entity_type}] Cleared all records")
