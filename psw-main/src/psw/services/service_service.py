"""
Service Service using SilverBullet Repository

基于 SilverBullet JSON 文件存储的服务服务，
替代原有的 SQLAlchemy-based ServiceService。
"""

from typing import Optional, List
from psw.repositories.repositories import ServiceRepository
from psw.models.silverbullet_models import Service


class ServiceService:
    """
    SilverBullet-based service entity service.

    提供服务实体（Service）的异步操作方法。
    注意：这里的服务是指项目下的具体服务（如知识库、记忆服务等），
    而非微服务架构中的服务。
    """

    def __init__(self):
        """初始化服务"""
        self.repo = ServiceRepository()

    async def get_service_by_id(self, service_id: int) -> Optional[Service]:
        """
        根据服务ID获取服务

        Args:
            service_id: 服务ID

        Returns:
            Service 对象，未找到则返回 None
        """
        record = await self.repo.get_by_id(service_id)
        return Service.from_dict(record) if record else None

    async def get_project_services(self, project_id: int) -> List[Service]:
        """
        获取项目下的所有服务

        Args:
            project_id: 项目ID

        Returns:
            Service 对象列表
        """
        records = await self.repo.get_by_project(project_id)
        return records

    async def create_service(
        self,
        name: str,
        project_id: int,
        description: Optional[str] = None,
        service_type: int = 0
    ) -> Service:
        """
        创建新服务

        Args:
            name: 服务名称
            project_id: 所属项目ID
            description: 服务描述
            service_type: 服务类型（0=markdown知识库, 1=memory记忆）

        Returns:
            创建的 Service 对象
        """
        service_data = {
            "name": name,
            "description": description,
            "service_type": service_type,
            "project_id": project_id,
        }
        record = await self.repo.add(service_data)
        return Service.from_dict(record)

    async def update_service(self, service_id: int, **kwargs) -> Optional[Service]:
        """
        更新服务信息

        Args:
            service_id: 服务ID
            **kwargs: 要更新的字段

        Returns:
            更新后的 Service 对象，未找到则返回 None
        """
        record = await self.repo.update(service_id, **kwargs)
        return Service.from_dict(record) if record else None

    async def delete_service(self, service_id: int) -> bool:
        """
        删除服务

        Args:
            service_id: 服务ID

        Returns:
            是否删除成功
        """
        return await self.repo.delete(service_id)
