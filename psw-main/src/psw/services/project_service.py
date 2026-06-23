"""
Project Service using SilverBullet Repository

基于 SilverBullet JSON 文件存储的项目服务，
替代原有的 SQLAlchemy-based ProjectService。
"""

import logging
from typing import Optional, List
from psw.repositories.repositories import ProjectRepository, UserProjectRepository
from psw.models.silverbullet_models import Project, UserProject

logger = logging.getLogger(__name__)


class ProjectService:
    """
    SilverBullet-based project service.

    提供项目管理（项目本身和成员关系）的异步操作方法。
    """

    def __init__(self):
        """初始化服务"""
        self.repo = ProjectRepository()
        self.user_project_repo = UserProjectRepository()

    async def get_project_by_id(self, project_id: int) -> Optional[Project]:
        """
        根据项目ID获取项目

        Args:
            project_id: 项目ID

        Returns:
            Project 对象，未找到则返回 None
        """
        record = await self.repo.get_by_id(project_id)
        return Project.from_dict(record) if record else None

    async def get_user_projects(self, user_id: int) -> List[Project]:
        """
        获取用户可访问的项目列表（自己的项目 + 公共项目）

        优化：只读一次 projects.json，一次 user_projects.json，
        然后在内存中合并，避免 N+1 查询。

        Args:
            user_id: 用户ID

        Returns:
            Project 对象列表
        """
        # 1. 查询用户参与的项目ID（只读 user_projects.json）
        user_project_records = await self.user_project_repo.filter_by(user_id=user_id)
        member_project_ids = {r.get("project_id") for r in user_project_records if r.get("project_id")}

        # 2. 批量加载所有项目（只读 projects.json 一次）
        all_records = await self.repo.get_all()

        # 3. 内存中过滤：用户参与的项目 + 公共项目，合并去重
        projects = []
        seen_ids = set()
        for record in all_records:
            pid = record.get("id")
            if pid is None or pid in seen_ids:
                continue
            # v3.0.1 修复：使用 truthy 判定（兼容历史 JSON 中的 1 / "true"），
            # 与 is_project_member 函数保持一致，避免 is_public=1 的旧数据被误判
            if pid in member_project_ids or record.get("is_public"):
                seen_ids.add(pid)
                projects.append(Project.from_dict(record))

        return projects

    async def create_project(
        self,
        name: str,
        owner_id: int,
        description: Optional[str] = None,
        name_cn: Optional[str] = None,
        is_public: bool = False
    ) -> Project:
        """
        创建新项目

        Args:
            name: 项目英文名（唯一）
            owner_id: 所有者用户ID
            description: 项目描述
            name_cn: 项目中文名
            is_public: 是否公开

        Returns:
            创建的 Project 对象

        Raises:
            ValueError: 项目名已存在
        """
        existing = await self.repo.filter_by(name=name)
        if existing:
            raise ValueError(f"Project name '{name}' already exists")

        project_data = {
            "name": name,
            "name_cn": name_cn,
            "description": description,
            "owner_id": owner_id,
            "is_public": is_public,
        }
        record = await self.repo.add(project_data)
        project = Project.from_dict(record)

        # 自动添加所有者为项目成员
        await self.user_project_repo.add({
            "user_id": owner_id,
            "project_id": project.id,
            "role": "owner",
        })

        return project

    async def update_project(self, project_id: int, **kwargs) -> Optional[Project]:
        """
        更新项目信息

        Args:
            project_id: 项目ID
            **kwargs: 要更新的字段名=值

        Returns:
            更新后的 Project 对象，未找到则返回 None

        Raises:
            ValueError: 新 name 与其他项目冲突
        """
        if "name" in kwargs:
            existing = await self.repo.filter_by(name=kwargs["name"])
            if existing and existing[0].get("id") != project_id:
                raise ValueError(f"Project name '{kwargs['name']}' already exists")

        record = await self.repo.update(project_id, **kwargs)
        return Project.from_dict(record) if record else None

    async def delete_project(self, project_id: int) -> bool:
        """
        删除项目，并级联清理所有成员关系。
        批量操作：成员关系只读写一次 user_projects.json。

        Args:
            project_id: 项目ID

        Returns:
            是否删除成功
        """
        deleted_count = await self.user_project_repo.delete_by_filter(project_id=project_id)

        deleted = await self.repo.delete(project_id)
        if deleted:
            logger.info(f"Cascaded delete: project_id={project_id}, removed {deleted_count} member relations")
        return deleted

    async def add_member(
        self,
        project_id: int,
        user_id: int,
        role: str = "member"
    ) -> Optional[UserProject]:
        """
        添加项目成员

        Args:
            project_id: 项目ID
            user_id: 用户ID
            role: 角色（仅 "member"）

        Returns:
            创建的 UserProject 对象

        Raises:
            ValueError: 项目不存在 或 用户已是成员
        """
        project = await self.get_project_by_id(project_id)
        if not project:
            raise ValueError(f"Project {project_id} not found")

        existing = await self.user_project_repo.filter_by(user_id=user_id, project_id=project_id)
        if existing:
            raise ValueError(f"User {user_id} is already a member of project {project_id}")

        record = await self.user_project_repo.add({
            "user_id": user_id,
            "project_id": project_id,
            "role": role,
        })
        return UserProject.from_dict(record)

    async def remove_member(self, project_id: int, user_id: int) -> bool:
        """
        移除项目成员

        Args:
            project_id: 项目ID
            user_id: 用户ID

        Returns:
            是否移除成功

        Raises:
            ValueError: 尝试移除项目所有者
        """
        # 查找成员关系
        records = await self.user_project_repo.filter_by(
            user_id=user_id,
            project_id=project_id
        )
        if not records:
            return False

        # 检查是否为所有者（不可移除）
        if records[0].get("role") == "owner":
            raise ValueError("Cannot remove the project owner")

        user_project_id = records[0].get("id")
        if user_project_id:
            return await self.user_project_repo.delete(user_project_id)
        return False

    async def get_project_members(self, project_id: int) -> List[UserProject]:
        """
        获取项目所有成员

        Args:
            project_id: 项目ID

        Returns:
            UserProject 对象列表
        """
        records = await self.user_project_repo.filter_by(project_id=project_id)
        return [UserProject.from_dict(r) for r in records]

    async def is_project_member(self, project_id: int, user_id: int) -> bool:
        """
        检查用户是否为项目成员（含公共项目自动授权）

        优化：先查成员关系（轻量），未命中再查项目是否公开。

        Args:
            project_id: 项目ID
            user_id: 用户ID

        Returns:
            是否为成员
        """
        # 1. 先查成员关系（只读 user_projects.json）
        records = await self.user_project_repo.filter_by(
            user_id=user_id,
            project_id=project_id
        )
        if records:
            return True

        # 2. 成员关系未命中，再查项目是否公开（读 projects.json）
        record = await self.repo.get_by_id(project_id)
        if record and record.get("is_public"):
            return True

        return False

    async def is_project_owner(self, project_id: int, user_id: int) -> bool:
        """
        检查用户是否为项目所有者

        优化：直接查 user_projects 中的 owner 记录，
        不需要额外查询 projects.json。

        Args:
            project_id: 项目ID
            user_id: 用户ID

        Returns:
            是否为所有者
        """
        records = await self.user_project_repo.filter_by(
            user_id=user_id,
            project_id=project_id,
            role="owner"
        )
        return len(records) > 0
