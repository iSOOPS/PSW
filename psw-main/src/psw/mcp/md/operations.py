"""
=====================================================
MD 业务服务：4 个核心操作
=====================================================

- MDQuery  : 查询 md 内容
- MDCreate : 新增 md 内容
- MDDelete : 删除 md 内容
- MDUpdate : 更新 md 内容

每个操作内部都先调 MDRetriever.retrieve() 走 [检索步骤]，
再走各自的 [执行步骤]。所有操作共享同一套：
  - 路径解析（path_parser）
  - 相似度匹配（md_matcher）
  - LLM 内容整理（llm_controller）
  - 业务持久化（document_service / manifest_service）
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from psw.mcp.md.retriever import MDRetriever, RetrievalResult
from psw.mcp.md.path_parser import PathComponents
from psw.mcp.md.matcher import (
    MatchCandidate,
    match_in_manifest,
    MatchResult,
    DEFAULT_THRESHOLD,
)
from psw.services.document_service import DocumentService
from psw.services.manifest_service import ManifestService
from psw.models.silverbullet_models import FileScope

logger = logging.getLogger(__name__)


# ==================== 公共结果封装 ====================

class MDOperationError(Exception):
    """业务操作可预期的失败（如路径不存在、相似度不足）。"""
    def __init__(self, code: str, message: str, **extra):
        super().__init__(message)
        self.code = code
        self.extra = extra

    def to_dict(self) -> Dict[str, Any]:
        return {"code": self.code, "message": self.message, **self.extra}


def _doc_to_dict(doc, content: Optional[str] = None) -> Dict[str, Any]:
    return {
        "id": doc.id,
        "manifest_id": doc.manifest_id,
        "title": doc.title,
        "tags": doc.tags or [],
        "file_path": doc.file_path,
        "source_path": doc.source_path,
        "content": content,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None,
    }


def _candidates_from_result(result: RetrievalResult):
    """把 RetrievalResult.candidates (List[Document]) 转成 MatchCandidate。"""
    return [
        MatchCandidate(id=d.id, title=d.title, tags=d.tags or [])
        for d in result.candidates
    ]


# ==================== 1. 查询 md 内容 ====================
class MDQuery:
    """
    查询 md 内容（v2 — 跨 manifest 范围 + 算法不达标降级 LLM）。

    流程：
        [检索步骤]  path → ScopeResult（project, service, manifests, candidates）
                    - source_path 若存在 → 先在 (project, service) 范围按 source_path 缩小候选
                    - 不存在 → 整个 service 范围都是候选
        [执行步骤]  candidates：
        a) 候选数 == 1 → 直接返回
        b) 候选数 > 1：算法匹配（title 60% + tag 40%，阈值 0.90）
            - 命中 → 返回
            - 不命中 → LLM 降级
        c) 候选数 == 0 → 返回"查询不到"
    """

    def __init__(self, retriever: Optional[MDRetriever] = None):
        # 延迟构造 doc_service（便于测试 monkeypatch DocumentService 类）
        self._retriever = retriever
        self._doc_service = None

    @property
    def retriever(self):
        if self._retriever is None:
            self._retriever = MDRetriever()
        return self._retriever

    @property
    def doc_service(self):
        if self._doc_service is None:
            self._doc_service = DocumentService()
        return self._doc_service

    async def execute(
        self,
        path: str,
        title: Optional[str] = None,
        tags: Optional[List[str]] = None,
        source_path: Optional[str] = None,
        threshold: float = DEFAULT_THRESHOLD,
    ) -> Dict[str, Any]:
        # [检索步骤] — 跨 manifest 范围
        scope = await self.retriever.resolve_scope(
            path=path,
            source_path=source_path,
        )

        if not scope.has_scope:
            return {
                "found": False,
                "reason": "path not found",
                "missing_levels": scope.path.missing_levels(),
            }

        candidates = _candidates_from_result(scope)

        # [执行步骤] — 三分支
        if len(candidates) == 0:
            return {
                "found": False,
                "reason": "no candidate found in scope",
                "project_id": scope.project.id,
                "project_name": scope.project.name,
                "service_id": scope.service.id,
                "service_name": scope.service.name,
                "manifests_searched": [m.id for m in scope.manifests],
            }

        if len(candidates) == 1:
            # 唯一候选：跳过 matcher，直接返回
            return await self._format_match(
                candidates[0],
                source="direct",
                score=1.0,
            )

        # 多个候选：算法匹配
        match = match_in_manifest(
            query_title=title,
            query_tags=tags,
            candidates=candidates,
            threshold=threshold,
        )
        if match is not None:
            return await self._format_match(
                match.candidate_id and self._find_doc(candidates, match.candidate_id),
                source="algorithm",
                score=match.score,
                title_score=match.title_score,
                tag_score=match.tag_score,
            )

        # 算法不命中 → LLM 降级
        llm_result = await self._llm_fallback(
            title=title,
            tags=tags,
            candidates=candidates,
            threshold=threshold,
        )
        if llm_result is not None:
            return llm_result

        # 都不命中
        return {
            "found": False,
            "reason": "no candidate matched (algorithm + llm fallback)",
            "candidates_count": len(candidates),
            "threshold": threshold,
        }

    # ---------- 内部辅助 ----------

    @staticmethod
    def _find_doc(candidates, doc_id: int):
        for d in candidates:
            if d.id == doc_id:
                return d
        return None

    async def _format_match(
        self,
        doc_or_none,
        source: str,
        score: float,
        title_score: Optional[float] = None,
        tag_score: Optional[float] = None,
    ) -> Dict[str, Any]:
        """把 MatchCandidate / Document 转成对外响应格式。"""
        if doc_or_none is None:
            return {
                "found": False,
                "reason": "matched doc vanished",
            }
        # 提取 doc_id：支持 MatchCandidate / Document / dict
        if isinstance(doc_or_none, dict):
            doc_id = doc_or_none.get("id")
        else:
            doc_id = getattr(doc_or_none, "id", None)
        doc = await self.doc_service.get_document_with_content(doc_id)
        if not doc:
            return {
                "found": False,
                "reason": "matched doc vanished after match",
                "matched_id": getattr(doc_or_none, "id", None),
            }
        return {
            "found": True,
            "source": source,
            "score": score,
            "title_score": title_score,
            "tag_score": tag_score,
            "document": {
                "id": doc.get("id"),
                "manifest_id": doc.get("manifest_id"),
                "title": doc.get("title"),
                "tags": doc.get("tags") or [],
                "file_path": doc.get("file_path"),
                "source_path": doc.get("source_path"),
                "content": doc.get("content"),
                "created_at": doc.get("created_at"),
                "updated_at": doc.get("updated_at"),
            },
        }

    async def _llm_fallback(
        self,
        *,
        title: Optional[str],
        tags: Optional[List[str]],
        candidates: List,
        threshold: float,
    ) -> Optional[Dict[str, Any]]:
        """
        算法不达标时降级到 LLM。
        喂 LLM：query (title, tags) + candidates 列表 → 期望 JSON 回应
        返回 None 表示 LLM 也未命中（业务方报"查询不到"）。
        """
        # 局部 import：避免 mcp.md → mcp.llm_controller 强耦合
        from psw.mcp.llm_controller import LLMClient

        client = LLMClient.from_settings()
        if not client.is_configured:
            return None

        candidates_payload = [
            {
                "id": c.id,
                "title": c.title,
                "tags": c.tags or [],
            }
            for c in candidates
        ]
        sys_prompt = (
            "你是一个文档匹配助手。用户给出一个查询（title + tags），"
            "以及若干候选文档。请挑出最匹配查询的那一个候选。"
            "判断标准：title 完全相同或高度同义 + tags 交集充分。\n"
            "严格按 JSON 输出，键固定为：\n"
            "- matched_id: 整数（候选 id），无匹配时填 null\n"
            "- confidence: 0-1 的浮点\n"
            "- reason: 简短匹配理由\n"
            "不要包含任何额外解释。"
        )
        user_prompt = (
            f"查询 title: {title or '(未提供)'}\n"
            f"查询 tags: {tags or '(未提供)'}\n"
            f"候选列表: {candidates_payload}\n"
            f"阈值: {threshold}（confidence 达到此值才算匹配）"
        )

        import json
        import time

        start = time.perf_counter()
        from psw.mcp.llm_controller import chat_json
        parsed = await chat_json(
            client,
            system_prompt=sys_prompt,
            user_prompt=user_prompt,
            operation="md_query_llm_fallback",
            scope="md_query",
        )
        duration_ms = int((time.perf_counter() - start) * 1000)

        if "_error" in parsed:
            return None
        if not isinstance(parsed, dict):
            return None

        matched_id = parsed.get("matched_id")
        confidence = parsed.get("confidence")
        if matched_id is None or not isinstance(matched_id, int):
            return None
        if isinstance(confidence, (int, float)) and confidence < threshold:
            return None

        return await self._format_match(
            self._find_doc(candidates, matched_id),
            source="llm_fallback",
            score=float(confidence) if isinstance(confidence, (int, float)) else 0.0,
        )


# ==================== 2. 新增 md 内容 ====================
# ==================== 公共：LLM 整理/重写 ====================

async def llm_organize_markdown(
    content: str,
    title: str = "",
    tags: Optional[List[str]] = None,
    *,
    operation: str = "md_organize",
    extra_instruction: str = "",
) -> Dict[str, Any]:
    """
    调 LLM 整理 markdown 内容（独立函数，多处复用）。

    Args:
        content: 原始 md 内容
        title: 原始标题（可空）
        tags: 原始标签（可空）
        operation: usage log 标记
        extra_instruction: 追加的 system 指令（用于"重写"等场景）

    Returns:
        {"title": str, "tags": [str], "content": str}
        失败时返回空 dict，调用方使用 fallback（原始 title/tags/content）。
    """
    # 局部 import：避免 mcp.md → mcp.llm 强耦合
    from psw.mcp.llm_controller import LLMClient, chat_json

    client = LLMClient.from_settings()
    if not client.is_configured:
        return {}

    sys_prompt_extra = f"\n{extra_instruction}" if extra_instruction else ""
    sys_prompt = (
        "你是一个 Markdown 文档整理助手。\n"
        "请基于用户输入的 (title, tags, content)，输出整理后的 JSON：\n"
        "{\n"
        '  "title": "整理后的标题（≤64字）",\n'
        '  "tags": ["3-6个英文小写标签"],\n'
        '  "content": "整理后的 Markdown 全文，保持代码块/列表/标题层级"\n'
        "}\n"
        "严格按 JSON 输出，不要包含额外解释。"
        + sys_prompt_extra
    )
    user_prompt = (
        f"原始标题: {title or '(未提供)'}\n"
        f"原始标签: {', '.join(tags) if tags else '(无)'}\n"
        f"原始内容:\n```\n{content[:8000]}\n```"
    )
    parsed = await chat_json(
        client,
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        operation=operation,
        user_id=None,
        scope="md_organize",
    )
    if "_error" in parsed:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {
        "title": parsed.get("title") or title,
        "tags": parsed.get("tags") or tags or [],
        "content": parsed.get("content") or content,
    }


async def llm_rewrite_markdown(
    *,
    existing_content: str,
    new_content: str,
    existing_title: str = "",
    new_title: str = "",
) -> Dict[str, Any]:
    """
    调 LLM 改写 md：参考旧 md 的风格/结构，融入新内容，输出一份合并式新文档。

    Returns:
        {"title": str, "content": str, "tags": [str] or None}
        失败时返回空 dict，调用方走"删除+新建"路径。
    """
    from psw.mcp.llm_controller import LLMClient, chat_json

    client = LLMClient.from_settings()
    if not client.is_configured:
        return {}

    sys_prompt = (
        "你是一个 Markdown 文档合并助手。用户给出现有文档和一份新内容，"
        "请把新内容融合进现有文档，保留现有文档的结构、章节、风格，"
        "新内容中重要的信息要纳入。\n"
        "严格按 JSON 输出：\n"
        "{\n"
        '  "title": "新标题（≤64字）",\n'
        '  "tags": ["3-6个英文小写标签"],\n'
        '  "content": "合并后的完整 Markdown 全文"\n'
        "}\n"
        "不要包含任何额外解释。"
    )
    user_prompt = (
        f"现有标题: {existing_title or '(未提供)'}\n"
        f"新标题: {new_title or '(未提供)'}\n"
        f"\n--- 现有文档 ---\n{existing_content[:6000]}\n"
        f"\n--- 新内容 ---\n{new_content[:6000]}\n"
    )
    parsed = await chat_json(
        client,
        system_prompt=sys_prompt,
        user_prompt=user_prompt,
        operation="md_upsert_rewrite",
        user_id=None,
        scope="md_upsert",
    )
    if "_error" in parsed:
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {
        "title": parsed.get("title") or new_title or existing_title,
        "tags": parsed.get("tags") or [],
        "content": parsed.get("content") or new_content,
    }


# ==================== 3. 删除 md 内容 ====================

class MDDelete:
    """
    删除 md 内容（v2 — 入参简化）。

    流程：
        [检索步骤]  path 定位唯一 manifest，source_path 在该 manifest 内查 md
                    - 0 个 → 报 "查询不到"
                    - 1 个 → 走删除
        [执行步骤]  删除匹配的 md

    不需要 title/tags：source_path 已在 manifest 内唯一匹配。
    也不走 LLM 降级：删除是确定性操作。
    """

    def __init__(self, retriever: Optional[MDRetriever] = None):
        self.retriever = retriever or MDRetriever()
        self._doc_service = None

    @property
    def doc_service(self):
        if self._doc_service is None:
            self._doc_service = DocumentService()
        return self._doc_service

    async def execute(
        self,
        path: str,
        source_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        result = await self.retriever.retrieve(
            path=path,
            source_path=source_path,
            auto_create_on_missing=False,
        )

        if not result.has_target():
            return {
                "deleted": False,
                "reason": "path not found",
                "missing_levels": result.path.missing_levels(),
            }

        candidates = _candidates_from_result(result)
        if not candidates:
            return {
                "deleted": False,
                "reason": "no candidate found (query returned 0)",
                "manifest_id": result.manifest.id,
                "manifest_name": result.manifest.name,
            }

        # 通常 source_path 精确匹配后只有 1 个；如有多个也只删第一个（保守）
        target = candidates[0]
        if len(candidates) > 1:
            logger.warning(
                f"[MDDelete] source_path={source_path!r} 匹配到 {len(candidates)} 个文档，"
                f"只删第一个 (id={target.id}, title={target.title!r})"
            )

        ok = await self.doc_service.delete_document(target.id)
        return {
            "deleted": ok,
            "deleted_id": target.id,
            "deleted_title": target.title,
            "manifest_id": result.manifest.id,
        }


# ==================== 4. 更新 md 内容 ====================


# ==================== 2. 新增或更新 md 内容（合并 create + update）===================



class MDUpsert:

    """

    新增或更新 md 内容（v2 合并 create + update）。

    状态机：

        [检索步骤]  path 定位唯一 manifest，source_path 在该 manifest 内查 md

                    - 0 个 → 走 [执行步骤-创建]

                    - 1 个 → 走 [执行步骤-匹配]

                    - >1 → 取 source_path 精确/模糊匹配后 1 个，或 0 个（按业务约定：先按精确再按模糊，再多则视为未匹配）

        [执行步骤-创建]  path 缺失时按 B 规则 auto-create（项目英文默认不公开 / 业务类型 markdown / 清单默认空）

                       然后 LLM 抽取 title/tags/content，写入新 md

        [执行步骤-匹配]  算法匹配（title 60% + tag 40%，阈值 0.90）

                       - 满足相似度 → 调 LLM 改写（参考旧文档 + 融入新内容，语义合并式覆盖原 md）

                       - 不满足相似度 → 删除原 md + LLM 抽取新内容 + 写入新 md（保 id 重新分配）

    """

    def __init__(self, retriever: Optional[MDRetriever] = None):

        # 延迟构造（便于测试 monkeypatch）

        self._retriever = retriever

        self._doc_service = None

    @property

    def retriever(self):

        if self._retriever is None:

            self._retriever = MDRetriever()

        return self._retriever

    @property

    def doc_service(self):

        if self._doc_service is None:

            self._doc_service = DocumentService()

        return self._doc_service

    async def execute(

        self,

        path: str,

        title: str,

        content: str,

        tags: Optional[List[str]] = None,

        source_path: Optional[str] = None,

        threshold: float = DEFAULT_THRESHOLD,

        owner_id: int = 1,

        scope: str = FileScope.PROJECT,

    ) -> Dict[str, Any]:

        # [检索步骤]

        result = await self.retriever.retrieve(

            path=path,

            source_path=source_path,

            auto_create_on_missing=False,

        )

        # path 不存在 / 不完整 → 直接报"查询不到"

        if not result.has_target():

            return {

                "upserted": False,

                "reason": "path not found",

                "missing_levels": result.path.missing_levels(),

            }

        candidates = _candidates_from_result(result)

        # [执行步骤-创建]：0 个候选 → 走 auto-create + 创建

        if not candidates:

            # 重新调一次 retrieve，这次开 auto_create

            auto_result = await self.retriever.retrieve(

                path=path,

                source_path=source_path,

                auto_create_on_missing=True,

            )

            if not auto_result.has_target():

                return {

                    "upserted": False,

                    "reason": "failed to ensure complete path (auto-create failed)",

                    "auto_created": auto_result.auto_created,

                }

            return await self._create_new(

                path=path,

                result=auto_result,

                title=title,

                content=content,

                tags=tags or [],

                source_path=source_path,

                owner_id=owner_id,

                scope=scope,

            )

        # [执行步骤-匹配]：1 个候选 → 算法匹配 → 走覆盖/重建

        if len(candidates) == 1:

            target = candidates[0]

            return await self._match_or_replace(

                target=target,

                manifest_id=result.manifest.id,

                path=path,

                title=title,

                content=content,

                tags=tags or [],

                source_path=source_path,

                threshold=threshold,

                owner_id=owner_id,

                scope=scope,

            )

        # > 1 个候选（source_path 模糊匹配仍多个）：警告 + 取第一个

        target = candidates[0]

        logger.warning(

            f"[MDUpsert] source_path={source_path!r} 匹配到 {len(candidates)} 个文档，"

            f"取第一个 (id={target.id}, title={target.title!r})"

        )

        return await self._match_or_replace(

            target=target,

            manifest_id=result.manifest.id,

            path=path,

            title=title,

            content=content,

            tags=tags or [],

            source_path=source_path,

            threshold=threshold,

            owner_id=owner_id,

            scope=scope,

        )

    # ---------- 内部：新建 ----------

    async def _create_new(

        self,

        *,

        path: str,

        result: RetrievalResult,

        title: str,

        content: str,

        tags: List[str],

        source_path: Optional[str],

        owner_id: int,

        scope: str,

    ) -> Dict[str, Any]:

        """走 LLM 抽取 → create_document。LLM 未配时使用原 title/tags/content。"""

        organized = await llm_organize_markdown(

            content=content, title=title, tags=tags,

            operation="md_upsert_create",

        )

        if organized:

            title = organized.get("title") or title

            tags = organized.get("tags") or tags

            content = organized.get("content") or content

        else:

            logger.info("[MDUpsert] LLM 未配或失败，使用原 title/tags/content")

        created = await self.doc_service.create_document(

            manifest_id=result.manifest.id,

            title=title,

            tags=tags,

            content=content,

            owner_id=owner_id,

            scope=scope,

            source_path=source_path,

            file_path=f"/{result.path.project}/{result.path.service}/{result.path.manifest}.md",

        )

        return {

            "upserted": True,

            "action": "created",

            "auto_created": result.auto_created,

            "document": created,

        }

    # ---------- 内部：匹配 / 覆盖 / 重建 ----------

    async def _match_or_replace(

        self,

        *,

        target: MatchCandidate,

        manifest_id: int,

        path: str,

        title: str,

        content: str,

        tags: List[str],

        source_path: Optional[str],

        threshold: float,

        owner_id: int,

        scope: str,

    ) -> Dict[str, Any]:

        """算法匹配 → 覆盖 or 删除+重建。"""

        # 算法匹配

        match = match_in_manifest(

            query_title=title,

            query_tags=tags,

            candidates=[target],

            threshold=threshold,

        )

        # 不满足相似度 → 删除 + 重建

        if match is None:

            return await self._delete_and_recreate(

                target_id=target.id,

                target_title=target.title,

                path=path,

                title=title,

                content=content,

                tags=tags,

                source_path=source_path,

                manifest_id=manifest_id,

                owner_id=owner_id,

                scope=scope,

            )

        # 满足相似度 → 调 LLM 改写 → 覆盖原 md

        existing = await self.doc_service.get_document_with_content(target.id)

        if not existing:

            # 原 md 突然消失 → 退回重建路径

            return await self._delete_and_recreate(

                target_id=target.id,

                target_title=target.title,

                path=path,

                title=title,

                content=content,

                tags=tags,

                source_path=source_path,

                manifest_id=manifest_id,

                owner_id=owner_id,

                scope=scope,

                reason="matched doc vanished after match",

            )

        rewritten = await llm_rewrite_markdown(

            existing_content=existing.get("content") or "",

            new_content=content,

            existing_title=existing.get("title") or target.title or "",

            new_title=title,

        )

        if not rewritten:

            # LLM 未配或失败 → 退回删除+重建

            logger.info(

                f"[MDUpsert] LLM rewrite 失败，回退到 delete+recreate (id={target.id})"

            )

            return await self._delete_and_recreate(

                target_id=target.id,

                target_title=target.title,

                path=path,

                title=title,

                content=content,

                tags=tags,

                source_path=source_path,

                manifest_id=manifest_id,

                owner_id=owner_id,

                scope=scope,

                reason="llm rewrite failed",

            )

        # 语义合并式覆盖：update_document（保持 id / created_at 不变）

        new_title = rewritten.get("title") or title

        new_tags = rewritten.get("tags") or tags

        new_content = rewritten.get("content") or content

        updated = await self.doc_service.update_document(

            target.id,

            title=new_title,

            tags=new_tags,

            content=new_content,

        )

        return {

            "upserted": True,

            "action": "merged",

            "old_id": target.id,

            "old_title": target.title,

            "score": match.score,

            "document": updated,

        }

    async def _delete_and_recreate(

        self,

        *,

        target_id: int,

        target_title: Optional[str],

        path: str,

        title: str,

        content: str,

        tags: List[str],

        source_path: Optional[str],

        manifest_id: int,

        owner_id: int,

        scope: str,

        reason: str = "no candidate reached similarity threshold",

    ) -> Dict[str, Any]:

        """不匹配：删除原 md + LLM 抽取新内容 + 写入新 md（新 id）。"""

        # LLM 抽取

        organized = await llm_organize_markdown(

            content=content, title=title, tags=tags,

            operation="md_upsert_recreate",

        )

        if organized:

            new_title = organized.get("title") or title

            new_tags = organized.get("tags") or tags

            new_content = organized.get("content") or content

        else:

            new_title = title

            new_tags = tags

            new_content = content

        # 删除旧 md

        await self.doc_service.delete_document(target_id)

        # 创建新 md

        # 路径由 path 字符串推断 file_path

        path_parts = path.split("/")

        file_path = f"/{('/'.join(path_parts)).lstrip('/')}.md" if path_parts else None

        created = await self.doc_service.create_document(

            manifest_id=manifest_id,

            title=new_title,

            tags=new_tags,

            content=new_content,

            owner_id=owner_id,

            scope=scope,

            source_path=source_path,

            file_path=file_path,

        )

        return {

            "upserted": True,

            "action": "recreated",

            "old_id": target_id,

            "old_title": target_title,

            "reason": reason,

            "document": created,

        }

