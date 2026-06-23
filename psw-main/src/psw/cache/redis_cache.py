import json
import logging
from typing import Optional, Any
import redis.asyncio as redis
from psw.config import settings

logger = logging.getLogger(__name__)


class RedisCache:
    def __init__(self):
        self.redis: Optional[redis.Redis] = None
        self._available: bool = False

    @property
    def is_available(self) -> bool:
        return self._available and self.redis is not None

    async def connect(self) -> bool:
        if not settings.REDIS_URL:
            logger.info("REDIS_URL not configured, Redis cache disabled")
            self._available = False
            return False
        try:
            if self.redis is None:
                self.redis = redis.from_url(
                    settings.REDIS_URL,
                    encoding="utf-8",
                    decode_responses=True
                )
            await self.redis.ping()
            self._available = True
            settings.REDIS_ENABLED = True
            logger.info("Redis connected successfully")
            return True
        except Exception as e:
            logger.warning(f"Redis connection failed: {e}. Running without cache")
            self._available = False
            settings.REDIS_ENABLED = False
            return False

    async def close(self):
        if self.redis:
            try:
                await self.redis.close()
            except Exception:
                pass
            self.redis = None
            self._available = False
            settings.REDIS_ENABLED = False

    async def get(self, key: str) -> Optional[Any]:
        if not self.is_available:
            return None
        try:
            value = await self.redis.get(key)
            if value is None:
                return None
            return json.loads(value)
        except json.JSONDecodeError:
            return value
        except Exception as e:
            logger.warning(f"Redis get error: {e}")
            return None

    async def set(self, key: str, value: Any, ttl: int = None) -> bool:
        if not self.is_available:
            return False
        try:
            serialized = json.dumps(value) if not isinstance(value, str) else value
            if ttl:
                return await self.redis.setex(key, ttl, serialized)
            return await self.redis.set(key, serialized)
        except Exception as e:
            logger.warning(f"Redis set error: {e}")
            return False

    async def delete(self, key: str) -> int:
        if not self.is_available:
            return 0
        try:
            return await self.redis.delete(key)
        except Exception as e:
            logger.warning(f"Redis delete error: {e}")
            return 0

    async def exists(self, key: str) -> bool:
        if not self.is_available:
            return False
        try:
            return await self.redis.exists(key) > 0
        except Exception as e:
            logger.warning(f"Redis exists error: {e}")
            return False

    async def set_token(self, user_id: int, token: str):
        key = f"{settings.CACHE_TOKEN_PREFIX}{user_id}"
        await self.set(key, token, settings.CACHE_TOKEN_TTL)

    async def get_token(self, user_id: int) -> Optional[str]:
        key = f"{settings.CACHE_TOKEN_PREFIX}{user_id}"
        return await self.get(key)

    async def delete_token(self, user_id: int) -> int:
        key = f"{settings.CACHE_TOKEN_PREFIX}{user_id}"
        return await self.delete(key)

    async def set_user(self, user_id: int, user_data: dict):
        key = f"{settings.CACHE_USER_PREFIX}{user_id}"
        await self.set(key, user_data, settings.CACHE_USER_TTL)

    async def get_user(self, user_id: int) -> Optional[dict]:
        key = f"{settings.CACHE_USER_PREFIX}{user_id}"
        return await self.get(key)

    async def delete_user(self, user_id: int) -> int:
        key = f"{settings.CACHE_USER_PREFIX}{user_id}"
        return await self.delete(key)


class CacheManager:
    """统一缓存管理器，自动选择 Redis 或 SilverBullet 后端"""
    
    def __init__(self):
        self._redis: Optional[RedisCache] = None
        self._sb = None
        self._backend: str = "none"
    
    @property
    def is_available(self) -> bool:
        return self._backend != "none"
    
    @property
    def backend_type(self) -> str:
        return self._backend
    
    async def initialize(self):
        from psw.cache.silverbullet_cache import SilverBulletCache
        
        self._redis = RedisCache()
        if await self._redis.connect():
            self._backend = "redis"
            logger.info("CacheManager: using Redis backend")
            return
        
        logger.info("CacheManager: Redis unavailable, trying SilverBullet")
        self._sb = SilverBulletCache()
        if await self._sb.connect():
            self._backend = "silverbullet"
            logger.info("CacheManager: using SilverBullet backend")
            return
        
        logger.warning("CacheManager: no cache backend available")
        self._backend = "none"
    
    def _get_backend(self):
        if self._backend == "redis":
            return self._redis
        elif self._backend == "silverbullet":
            return self._sb
        return None
    
    async def set_token(self, user_id: int, token: str):
        backend = self._get_backend()
        if backend:
            await backend.set_token(user_id, token)
    
    async def get_token(self, user_id: int) -> Optional[str]:
        backend = self._get_backend()
        if backend:
            return await backend.get_token(user_id)
        return None
    
    async def delete_token(self, user_id: int) -> int:
        backend = self._get_backend()
        if backend:
            return await backend.delete_token(user_id)
        return 0
    
    async def set_user(self, user_id: int, user_data: dict):
        backend = self._get_backend()
        if backend:
            await backend.set_user(user_id, user_data)
    
    async def get_user(self, user_id: int) -> Optional[dict]:
        backend = self._get_backend()
        if backend:
            return await backend.get_user(user_id)
        return None
    
    async def delete_user(self, user_id: int) -> int:
        backend = self._get_backend()
        if backend:
            return await backend.delete_user(user_id)
        return 0


_cache_manager: Optional[CacheManager] = None


async def get_cache_manager() -> CacheManager:
    global _cache_manager
    if _cache_manager is None:
        _cache_manager = CacheManager()
        await _cache_manager.initialize()
    return _cache_manager
