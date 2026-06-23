"""
User Service using SilverBullet Repository

基于 SilverBullet JSON 文件存储的用户服务，
替代原有的 SQLAlchemy-based UserService。
"""

import re
import logging
from typing import Optional, List
import bcrypt
from psw.repositories.repositories import UserRepository
from psw.models.silverbullet_models import User

logger = logging.getLogger(__name__)

WEAK_PASSWORDS = {
    "password", "12345678", "123456789", "1234567890",
    "qwerty123", "abc12345", "password1", "iloveyou",
    "admin123", "admin888", "11111111", "00000000",
    "qwertyui", "asdfghjk", "12341234", "12121212",
}


def validate_password_strength(password: str) -> None:
    """
    校验密码强度，不满足则抛 ValueError。

    规则：
    - 至少 8 个字符
    - 不能是常见弱密码
    - 必须包含至少两种：大写字母、小写字母、数字、特殊字符
    """
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters")

    if password.lower() in WEAK_PASSWORDS:
        raise ValueError("Password is too common, please choose a stronger one")

    categories = [
        bool(re.search(r'[a-z]', password)),
        bool(re.search(r'[A-Z]', password)),
        bool(re.search(r'\d', password)),
        bool(re.search(r'[^a-zA-Z0-9]', password)),
    ]
    if sum(categories) < 2:
        raise ValueError(
            "Password must contain at least two of: uppercase letters, "
            "lowercase letters, digits, special characters"
        )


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
    def hash_password(password: str) -> str:
        """哈希密码"""
        return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    @staticmethod
    def verify_password(password: str, hashed: str) -> bool:
        """验证密码"""
        return bcrypt.checkpw(password.encode(), hashed.encode())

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
        password: str,
        username: Optional[str] = None,
        is_superuser: bool = False
    ) -> User:
        """
        创建新用户

        Args:
            account: 用户账号
            password: 明文密码（会自动哈希）
            username: 显示名称
            is_superuser: 是否为超级管理员

        Returns:
            创建的 User 对象

        Raises:
            ValueError: 密码不满足强度要求
        """
        validate_password_strength(password)

        hashed_password = self.hash_password(password)
        user_data = {
            "account": account,
            "password": hashed_password,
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
        # 如果更新密码，需要哈希
        if "password" in kwargs:
            kwargs["password"] = self.hash_password(kwargs["password"])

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

    async def authenticate(self, account: str, password: str) -> Optional[User]:
        """
        验证用户登录

        Args:
            account: 用户账号
            password: 明文密码

        Returns:
            验证成功返回 User 对象，失败返回 None
        """
        user = await self.get_user_by_account(account)
        if not user:
            return None
        if not self.verify_password(password, user.password):
            return None
        if not user.is_active:
            return None
        return user
