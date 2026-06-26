"""
User Service using SilverBullet Repository

基于 SilverBullet JSON 文件存储的用户服务，
替代原有的 SQLAlchemy-based UserService。
"""

import secrets
import logging
from typing import Optional, List
from psw.repositories.repositories import UserRepository
from psw.models.silverbullet_models import User

logger = logging.getLogger(__name__)


class UserService:
    """
    SilverBullet-based user service.

    提供用户管理的异步操作方法，使用 UserRepository 进行数据访问。
    相比原有 SQLAlchemy 版本：
    - 无需传入 Session
    - 所有方法均为 async
    - 使用 Pydantic 模型而非 SQLAlchemy 模型
    - 内置缓存，无需 Redis
    """

    def __init__(self):
        """初始化服务，使用 UserRepository"""
        self.repo = UserRepository()

    @staticmethod
    def generate_api_key() -> str:
        """生成强随机 API Key（43 字符）"""
        return secrets.token_urlsafe(32)

    async def get_user_by_id(self, user_id: int) -> Optional[User]:
        """
        根据用户ID获取用户

        Args:
            user_id: 用户ID

        Returns:
            User 对象，未找到则返回 None
        """
        record = await self.repo.get_by_id(user_id)
        return User.from_dict(record) if record else None

    async def get_user_by_account(self, account: str) -> Optional[User]:
        """
        根据账号获取用户

        Args:
            account: 用户账号

        Returns:
            User 对象，未找到则返回 None
        """
        return await self.repo.get_by_account(account)

    async def get_users(self, skip: int = 0, limit: int = 100) -> List[User]:
        """
        获取用户列表（排除超级管理员）

        Args:
            skip: 跳过记录数
            limit: 返回最大数量

        Returns:
            User 对象列表
        """
        records = await self.repo.filter_by(is_superuser=False)
        # 简单分页
        return [User.from_dict(r) for r in records[skip:skip + limit]]

    async def create_user(
        self,
        account: str,
        api_key: Optional[str] = None,
        username: Optional[str] = None,
        is_superuser: bool = False
    ) -> User:
        """
        创建新用户

        Args:
            account: 用户账号
            api_key: API Key（不传则自动生成）
            username: 显示名称
            is_superuser: 是否为超级管理员

        Returns:
            创建的 User 对象
        """
        if api_key is None:
            api_key = self.generate_api_key()

        user_data = {
            "account": account,
            "api_key": api_key,
            "username": username,
            "is_superuser": is_superuser,
            "is_active": True,
        }
        record = await self.repo.add(user_data)
        return User.from_dict(record)

    async def update_user(self, user_id: int, **kwargs) -> Optional[User]:
        """
        更新用户信息

        Args:
            user_id: 用户ID
            **kwargs: 要更新的字段

        Returns:
            更新后的 User 对象，未找到则返回 None
        """
        record = await self.repo.update(user_id, **kwargs)
        return User.from_dict(record) if record else None

    async def delete_user(self, user_id: int) -> bool:
        """
        删除用户

        Args:
            user_id: 用户ID

        Returns:
            是否删除成功
        """
        return await self.repo.delete(user_id)

    async def authenticate_by_api_key(self, api_key: str) -> Optional[User]:
        """
        通过 API Key 验证用户

        Args:
            api_key: API Key

        Returns:
            验证成功返回 User 对象，失败返回 None
        """
        if not api_key:
            return None
        user = await self.repo.get_by_api_key(api_key)
        if not user:
            return None
        if not user.is_active:
            return None
        return user

    async def regenerate_api_key(self, user_id: int) -> Optional[str]:
        """
        为用户重新生成 API Key

        Args:
            user_id: 用户ID

        Returns:
            新的 API Key，未找到用户则返回 None
        """
        new_api_key = self.generate_api_key()
        user = await self.update_user(user_id, api_key=new_api_key)
        if user is None:
            return None
        return new_api_key
