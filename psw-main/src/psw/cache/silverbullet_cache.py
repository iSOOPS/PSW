"""
SilverBullet 缓存后端

当 Redis 不可用时，使用 SilverBullet 文件系统作为 token/user 缓存存储。
存储位置：/.psw-cache/
"""

import json
import logging
from typing import Optional, Any
from datetime import datetime
from psw.services.silverbullet_service import SilverbulletService

logger = logging.getLogger(__name__)

# SilverBullet 缓存文件路径
CACHE_DIR = "/.psw-cache"
TOKENS_FILE = f"{CACHE_DIR}/tokens.json"
USERS_FILE = f"{CACHE_DIR}/users.json"


class SilverBulletCache:
    """
    基于 SilverBullet 文件系统的缓存实现
    
    用作 Redis 不可用时的后备存储方案。
    数据以 JSON 文件形式存储在 SilverBullet 中。
    """
    
    def __init__(self):
        self._sb_service: Optional[SilverbulletService] = None
        self._available: bool = False
        self._tokens_cache: dict = {}  # 内存缓存，减少文件读取
        self._users_cache: dict = {}
    
    @property
    def is_available(self) -> bool:
        return self._available
    
    async def connect(self) -> bool:
        """测试 SilverBullet 连接并初始化缓存目录"""
        try:
            self._sb_service = SilverbulletService.get_instance()
            # 测试连接
            is_connected = await self._sb_service.ping()
            if not is_connected:
                logger.warning("SilverBullet cache: connection failed")
                self._available = False
                return False
            
            # 确保缓存目录存在（通过写入一个测试文件）
            await self._ensure_cache_dir()
            
            # 加载现有缓存到内存
            await self._load_cache()
            
            self._available = True
            logger.info("SilverBullet cache: connected successfully")
            return True
        except Exception as e:
            logger.warning(f"SilverBullet cache: initialization failed: {e}")
            self._available = False
            return False
    
    async def _ensure_cache_dir(self):
        """确保缓存目录存在（写入一个 .gitkeep 文件）"""
        try:
            await self._sb_service.write_file(f"{CACHE_DIR}/.gitkeep", "")
        except Exception:
            pass  # 忽略错误，目录可能已存在
    
    async def _load_cache(self):
        """从 SilverBullet 加载缓存到内存"""
        try:
            tokens_content = await self._sb_service.read_file(TOKENS_FILE)
            if tokens_content:
                self._tokens_cache = json.loads(tokens_content)
        except (json.JSONDecodeError, Exception) as e:
            logger.debug(f"Failed to load tokens cache: {e}")
            self._tokens_cache = {}
        
        try:
            users_content = await self._sb_service.read_file(USERS_FILE)
            if users_content:
                self._users_cache = json.loads(users_content)
        except (json.JSONDecodeError, Exception) as e:
            logger.debug(f"Failed to load users cache: {e}")
            self._users_cache = {}
    
    async def _save_tokens(self):
        """保存 tokens 缓存到 SilverBullet"""
        try:
            content = json.dumps(self._tokens_cache, ensure_ascii=False)
            await self._sb_service.write_file(TOKENS_FILE, content)
        except Exception as e:
            logger.warning(f"Failed to save tokens cache: {e}")
    
    async def _save_users(self):
        """保存 users 缓存到 SilverBullet"""
        try:
            content = json.dumps(self._users_cache, ensure_ascii=False)
            await self._sb_service.write_file(USERS_FILE, content)
        except Exception as e:
            logger.warning(f"Failed to save users cache: {e}")
    
    # ──────────────────────────────────────────
    # Token 操作
    # ──────────────────────────────────────────
    
    async def set_token(self, user_id: int, token: str):
        """存储用户 token"""
        if not self._available:
            return
        self._tokens_cache[str(user_id)] = token
        await self._save_tokens()
    
    async def get_token(self, user_id: int) -> Optional[str]:
        """获取用户 token"""
        if not self._available:
            return None
        return self._tokens_cache.get(str(user_id))
    
    async def delete_token(self, user_id: int) -> int:
        """删除用户 token"""
        if not self._available:
            return 0
        key = str(user_id)
        if key in self._tokens_cache:
            del self._tokens_cache[key]
            await self._save_tokens()
            return 1
        return 0
    
    # ──────────────────────────────────────────
    # User 操作
    # ──────────────────────────────────────────
    
    async def set_user(self, user_id: int, user_data: dict):
        """存储用户信息"""
        if not self._available:
            return
        self._users_cache[str(user_id)] = user_data
        await self._save_users()
    
    async def get_user(self, user_id: int) -> Optional[dict]:
        """获取用户信息"""
        if not self._available:
            return None
        return self._users_cache.get(str(user_id))
    
    async def delete_user(self, user_id: int) -> int:
        """删除用户信息"""
        if not self._available:
            return 0
        key = str(user_id)
        if key in self._users_cache:
            del self._users_cache[key]
            await self._save_users()
            return 1
        return 0
    
    # ──────────────────────────────────────────
    # 通用操作（兼容 RedisCache 接口）
    # ──────────────────────────────────────────
    
    async def get(self, key: str) -> Optional[Any]:
        """通用获取"""
        if not self._available:
            return None
        return self._tokens_cache.get(key) or self._users_cache.get(key)
    
    async def set(self, key: str, value: Any, ttl: int = None) -> bool:
        """通用设置（忽略 ttl，SilverBullet 不支持自动过期）"""
        if not self._available:
            return False
        self._tokens_cache[key] = value
        await self._save_tokens()
        return True
    
    async def delete(self, key: str) -> int:
        """通用删除"""
        if not self._available:
            return 0
        if key in self._tokens_cache:
            del self._tokens_cache[key]
            await self._save_tokens()
            return 1
        return 0
    
    async def exists(self, key: str) -> bool:
        """检查 key 是否存在"""
        if not self._available:
            return False
        return key in self._tokens_cache or key in self._users_cache


_sb_cache: Optional[SilverBulletCache] = None


async def get_silverbullet_cache() -> SilverBulletCache:
    """获取 SilverBullet 缓存单例"""
    global _sb_cache
    if _sb_cache is None:
        _sb_cache = SilverBulletCache()
        await _sb_cache.connect()
    return _sb_cache
