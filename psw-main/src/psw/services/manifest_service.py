"""
Manifest Service using SilverBullet Repository

基于 SilverBullet JSON 文件存储的清单服务，
替代原有的 SQLAlchemy-based ManifestService。
"""

from typing import Optional, List
from psw.repositories.repositories import ManifestRepository
from psw.models.silverbullet_models import Manifest, FileScope


class ManifestService:
    """
    SilverBullet-based manifest service.

    清单是服务的子资源，用于组织和管理第三方接口配置。
    清单支持三种 file_type：
    - project: 项目清单（成员可读写，缺省）
    - shared:  共享清单（所有登录用户只读，admin 读写）
    - system:  系统清单（admin 读写，其他用户只读）
    """

    def __init__(self):
        """初始化服务"""
        self.repo = ManifestRepository()

    async def get_manifest_by_id(self, manifest_id: int) -> Optional[Manifest]:
        """
        根据清单ID获取清单

        Args:
            manifest_id: 清单ID

        Returns:
            Manifest 对象，未找到则返回 None
        """
        record = await self.repo.get_by_id(manifest_id)
        return Manifest.from_dict(record) if record else None

    async def get_service_manifests(
        self,
        service_id: int,
        file_type: Optional[str] = None,
    ) -> List[Manifest]:
        """
        获取服务下的所有清单

        Args:
            service_id: 服务ID
            file_type:  按 file_type 过滤（project / shared / system），
                        None 时返回全部

        Returns:
            Manifest 对象列表
        """
        if file_type is None:
            records = await self.repo.get_by_service(service_id)
        else:
            records = await self.repo.get_by_service_and_type(service_id, file_type)
        return records

    async def create_manifest(
        self,
        name: str,
        service_id: int,
        description: Optional[str] = None,
        file_path: Optional[str] = None,
        content: Optional[str] = None,
        file_type: str = FileScope.PROJECT,
    ) -> Manifest:
        """
        创建新清单

        Args:
            name: 清单名称
            service_id: 所属服务ID
            description: 清单描述
            file_path: 文件路径
            content: 清单内容
            file_type: 清单类型（project / shared / system），
                       缺省为 'project'

        Returns:
            创建的 Manifest 对象
        """
        if file_type not in FileScope.all():
            raise ValueError(
                f"Invalid file_type '{file_type}'. "
                f"Allowed: {FileScope.all()}"
            )

        manifest_data = {
            "name": name,
            "description": description,
            "service_id": service_id,
            "file_path": file_path,
            "content": content,
            "file_type": file_type,
        }
        record = await self.repo.add(manifest_data)
        return Manifest.from_dict(record)

    async def update_manifest(
        self,
        manifest_id: int,
        **kwargs
    ) -> Optional[Manifest]:
        """
        更新清单信息

        Args:
            manifest_id: 清单ID
            **kwargs: 要更新的字段

        Returns:
            更新后的 Manifest 对象，未找到则返回 None
        """
        if "file_type" in kwargs and kwargs["file_type"] not in FileScope.all():
            raise ValueError(
                f"Invalid file_type '{kwargs['file_type']}'. "
                f"Allowed: {FileScope.all()}"
            )
        record = await self.repo.update(manifest_id, **kwargs)
        return Manifest.from_dict(record) if record else None

    async def delete_manifest(self, manifest_id: int) -> bool:
        """
        删除清单

        Args:
            manifest_id: 清单ID

        Returns:
            是否删除成功
        """
        return await self.repo.delete(manifest_id)
