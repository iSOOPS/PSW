"""
=====================================================
MD 业务服务：检索步骤（共享核心）
=====================================================

所有 4 个 MD 工具（query/create/delete/update）共用 [检索步骤]：
    1. 解析路径（project / service / manifest）
    2. 路径缺失则按操作类型补全或报错
    3. 查 project → service → manifest → documents
    4. 若传了 source_path，进一步匹配缩小候选
    5. 返回 {project, service, manifest, candidates} 给调用方

业务上：
    - create：路径缺失 → 自动补全缺失的级别（沿用既有值或用默认值创建）
    - query / delete / update：路径任一级缺失 → 报错"查询不到"
    - query 走跨 manifest 范围（按 project+service 范围，由 source_path 缩选）
    - create/delete/update 走单 manifest 范围（manifest 唯一，source_path 仅用于进一步过滤）

[执行步骤] 由各 MDOperation 类自行实现。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from psw.models.silverbullet_models import (
    Project,
    Service,
    Manifest,
    Document,
    FileScope,
)
from psw.services.project_service import ProjectService
from psw.services.service_service import ServiceService
from psw.services.manifest_service import ManifestService
from psw.services.document_service import DocumentService
from psw.mcp.md.path_parser import (
    PathComponents,
    parse_md_path,
    is_valid_project_name,
)

logger = logging.getLogger(__name__)


# ==================== 结果数据类 ====================

@dataclass
class RetrievalResult:
    """[检索步骤] 完整产物，供各 MD 工具使用。"""
    path: PathComponents
    project: Optional[Project] = None
    service: Optional[Service] = None
    manifest: Optional[Manifest] = None
    candidates: List[Document] = field(default_factory=list)
    # 检索过程中创建的中间节点（仅 create 路径会用到）
    auto_created: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_path_complete(self) -> bool:
        return self.path.is_complete

    def has_target(self) -> bool:
        """是否拿到了确定的 1 个 manifest + 候选文档列表。"""
        return self.manifest is not None

    @property
    def has_scope(self) -> bool:
        """是否拿到了 project + service（query 跨 manifest 范围用）。"""
        return self.project is not None and self.service is not None


@dataclass
class ScopeResult:
    """[检索步骤] 范围解析结果（query 跨 manifest 用）。"""
    path: PathComponents
    project: Optional[Project] = None
    service: Optional[Service] = None
    manifests: List[Manifest] = field(default_factory=list)
    # 在范围内按 source_path 过滤后的候选文档
    candidates: List[Document] = field(default_factory=list)

    @property
    def is_path_complete(self) -> bool:
        return self.path.is_complete

    @property
    def has_scope(self) -> bool:
        return self.project is not None and self.service is not None


# ==================== 检索器 ====================

class MDRetriever:
    """
    MD [检索步骤] 共享执行器。

    用法：
        retriever = MDRetriever()
        result = await retriever.retrieve(path="psw/notes/api-ref", source_path=..., auto_create_on_missing=False)
        if not result.manifest:
            # 路径不存在 / 不完整 → 业务方决定如何处理
        # result.candidates 是 List[Document]，喂给 matcher 即可
    """

    def __init__(self):
        # 延迟构造（便于测试 monkeypatch Service 类）
        self._proj_service = None
        self._svc_service = None
        self._mf_service = None
        self._doc_service = None

    @property
    def proj_service(self) -> ProjectService:
        if self._proj_service is None:
            self._proj_service = ProjectService()
        return self._proj_service

    @property
    def svc_service(self) -> ServiceService:
        if self._svc_service is None:
            self._svc_service = ServiceService()
        return self._svc_service

    @property
    def mf_service(self) -> ManifestService:
        if self._mf_service is None:
            self._mf_service = ManifestService()
        return self._mf_service

    @property
    def doc_service(self) -> DocumentService:
        if self._doc_service is None:
            self._doc_service = DocumentService()
        return self._doc_service

    async def retrieve(
        self,
        path: Optional[str],
        source_path: Optional[str] = None,
        auto_create_on_missing: bool = False,
        *,
        project_name_cn: Optional[str] = None,
        project_description: Optional[str] = None,
        service_description: Optional[str] = None,
        manifest_description: Optional[str] = None,
    ) -> RetrievalResult:
        """
        执行 [检索步骤]。

        Args:
            path: 文档路径（项目/业务类型/清单名称）
            source_path: 来源路径（可选，进一步缩小候选）
            auto_create_on_missing: 路径缺失时是否自动补全
                - True:  create 操作使用，沿用已有值或用默认值创建缺失节点
                - False: query / delete / update 使用，路径缺失直接返回
            project_name_cn: 项目中文名（仅在补全新建 project 时使用）
            project_description: 项目描述（仅在补全新建 project 时使用）
            service_description: 服务描述（仅在补全新建 service 时使用）
            manifest_description: 清单描述（仅在补全新建 manifest 时使用）；
                manifest.file_path 由 retriever 内部按 path 同形自动生成

        Returns:
            RetrievalResult（可能 manifest=None / candidates=[]）
        """
        pc = parse_md_path(path)
        result = RetrievalResult(path=pc)

        # 路径不完整
        if not pc.is_complete:
            if not auto_create_on_missing:
                logger.info(f"[MDRetriever] path incomplete, abort: {pc.missing_levels()}")
                return result
            # 自动补全模式（create）：逐级查找/创建
            await self._ensure_project(
                result, name_cn=project_name_cn, description=project_description,
            )
            if not pc.service:
                # 用 project.name 作为默认 service 名（业务上不推荐，但允许）
                # 实际上应当要求调用方传完整路径；这里只补一级
                pc_service = f"{pc.project}-default"
                await self._ensure_service(
                    result, pc_service, description=service_description,
                )
                pc = pc  # type: ignore
            if not pc.manifest:
                pc_manifest = "default"
                await self._ensure_manifest(
                    result, pc_manifest, description=manifest_description,
                )
            # 重新标记 levels
            result.path = pc
        else:
            # 完整路径：逐级查
            await self._resolve_existing(result)
            # 任何一级查不到
            if not result.project or not result.service or not result.manifest:
                if not auto_create_on_missing:
                    return result
                # 补全缺失级别
                await self._ensure_project(
                    result, name_cn=project_name_cn, description=project_description,
                )
                if not result.service:
                    await self._ensure_service(
                        result, pc.service, description=service_description,
                    )
                if not result.manifest:
                    await self._ensure_manifest(
                        result, pc.manifest, description=manifest_description,
                    )
                result.path = pc

        # 取 manifest 下的所有文档
        if result.manifest:
            result.candidates = await self.doc_service.get_manifest_documents(
                result.manifest.id
            )

        # source_path 过滤
        if source_path and result.candidates:
            sp = source_path.strip()
            if sp:
                # 精确匹配优先，其次包含
                exact = [d for d in result.candidates if (d.source_path or "") == sp]
                if exact:
                    result.candidates = exact
                else:
                    partial = [d for d in result.candidates if sp in (d.source_path or "")]
                    if partial:
                        result.candidates = partial
                    # 否则保留全量（让 matcher 兜底）

        return result

    async def resolve_scope(
        self,
        path: Optional[str],
        source_path: Optional[str] = None,
    ) -> ScopeResult:
        """
        解析路径 → (project, service, manifests[]) 范围。
        用于 query 操作：跨 manifest 范围取候选。

        与 retrieve() 的区别：
            retrieve()     定位唯一 manifest，范围 = 该 manifest 下的 documents
            resolve_scope() 定位 project+service 范围，范围 = 该 service 下所有 manifest 的 documents
        """
        pc = parse_md_path(path)
        result = ScopeResult(path=pc)

        # 路径必须至少有 project + service 两级
        if not pc.project or not pc.service:
            return result

        # 解析 project
        proj_records = await self.proj_service.repo.filter_by(name=pc.project)
        if not proj_records:
            return result
        result.project = Project.from_dict(proj_records[0])

        # 解析 service
        svcs = await self.svc_service.get_project_services(result.project.id)
        for s in svcs:
            if s.name == pc.service:
                result.service = s
                break
        if not result.service:
            return result

        # 收集 service 下所有 manifest
        result.manifests = await self.mf_service.get_service_manifests(
            result.service.id
        )

        # 跨 manifest 范围取所有 documents
        all_docs: List[Document] = []
        for mf in result.manifests:
            docs = await self.doc_service.get_manifest_documents(mf.id)
            all_docs.extend(docs)

        # source_path 过滤
        if source_path and all_docs:
            sp = source_path.strip()
            if sp:
                # 精确匹配优先，其次包含
                exact = [d for d in all_docs if (d.source_path or "") == sp]
                if exact:
                    all_docs = exact
                else:
                    partial = [d for d in all_docs if sp in (d.source_path or "")]
                    if partial:
                        all_docs = partial
                    # 否则保留全量（让 matcher 兜底）

        result.candidates = all_docs
        return result

    # ---------- 内部：解析已有节点 ----------

    async def _resolve_existing(self, result: RetrievalResult) -> None:
        pc = result.path
        # project
        if pc.project:
            # project 是按 name 查询（唯一）
            proj_records = await self.proj_service.repo.filter_by(name=pc.project)
            if proj_records:
                result.project = Project.from_dict(proj_records[0])
        # service
        if result.project and pc.service:
            svcs = await self.svc_service.get_project_services(result.project.id)
            for s in svcs:
                if s.name == pc.service:
                    result.service = s
                    break
        # manifest
        if result.service and pc.manifest:
            mfs = await self.mf_service.get_service_manifests(result.service.id)
            for m in mfs:
                if m.name == pc.manifest:
                    result.manifest = m
                    break

    # ---------- 内部：补全缺失节点 ----------

    async def _ensure_project(
        self,
        result: RetrievalResult,
        *,
        name_cn: Optional[str] = None,
        description: Optional[str] = None,
    ) -> None:
        """保证 result.project 不为空。"""
        pc = result.path
        if not pc.project:
            raise ValueError("path.project is required")
        if not is_valid_project_name(pc.project):
            raise ValueError(
                f"invalid project name '{pc.project}': "
                "must be lowercase letters/digits/underscores, starting with a letter"
            )
        existing = await self.proj_service.repo.filter_by(name=pc.project)
        if existing:
            result.project = Project.from_dict(existing[0])
            return
        # 创建：owner_id=1（系统默认）后续可由 admin 调整
        proj = await self.proj_service.create_project(
            name=pc.project,
            owner_id=1,
            description=description,
            name_cn=name_cn,
            is_public=False,
        )
        result.project = proj
        result.auto_created["project"] = proj.id

    async def _ensure_service(
        self,
        result: RetrievalResult,
        service_name: str,
        *,
        description: Optional[str] = None,
    ) -> None:
        """保证 result.service 不为空（service_type 默认 markdown=0）。"""
        if not result.project:
            raise ValueError("result.project must exist before _ensure_service")
        svcs = await self.svc_service.get_project_services(result.project.id)
        for s in svcs:
            if s.name == service_name:
                result.service = s
                return
        svc = await self.svc_service.create_service(
            name=service_name,
            project_id=result.project.id,
            description=description,
            service_type=0,  # markdown
        )
        result.service = svc
        # 同步回 path
        result.path = PathComponents(
            raw=result.path.raw,
            project=result.path.project,
            service=service_name,
            manifest=result.path.manifest,
            levels=result.path.levels + (1 if not result.path.service else 0),
        )
        result.auto_created["service"] = svc.id

    async def _ensure_manifest(
        self,
        result: RetrievalResult,
        manifest_name: str,
        *,
        description: Optional[str] = None,
    ) -> None:
        """保证 result.manifest 不为空。description 可由调用方传入；
        file_path 由 retriever 内部按 path 同形自动生成（与 path 逻辑一致）。"""
        if not result.service:
            raise ValueError("result.service must exist before _ensure_manifest")
        mfs = await self.mf_service.get_service_manifests(result.service.id)
        for m in mfs:
            if m.name == manifest_name:
                result.manifest = m
                return
        # file_path 与 path 同形, 供 manifest 持久化时回填
        auto_file_path = (
            f"/{result.path.project}/{result.path.service}/{manifest_name}.md"
        )
        mf = await self.mf_service.create_manifest(
            name=manifest_name,
            service_id=result.service.id,
            description=description,
            file_path=auto_file_path,
            content=None,
            file_type=FileScope.PROJECT,
        )
        result.manifest = mf
        result.path = PathComponents(
            raw=result.path.raw,
            project=result.path.project,
            service=result.path.service,
            manifest=manifest_name,
            levels=result.path.levels + (1 if not result.path.manifest else 0),
        )
        result.auto_created["manifest"] = mf.id
