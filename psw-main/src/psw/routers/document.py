"""
=====================================================
文档管理 REST 路由
=====================================================

v2 改造：
- POST /manifests/{manifest_id}/documents
    增加可选参数 use_llm=False（保持向后兼容）。
    当 use_llm=True 时，会调 LLM 对 (file_name + content) 提炼结构化字段
    （title / tags / file_path / summary），并把结果以 LLMUsageLog 持久化。
- POST /documents/simulate-llm
    新增"模拟"接口：仅触发 LLM 能力，返回结构化表单数据，**不落库**。
    前端"添加文档"弹窗上传 .md 后自动调用此接口，回填表单字段，
    用户点击"创建"时按普通路径 POST，不会再触发 LLM。

权限沿用 v1：调用 get_manifest_for_owner / get_manifest_for_member 判定。
"""

from typing import List, Optional
from fastapi import APIRouter, Depends

from psw.models.silverbullet_models import User
from psw.schemas.document import (
    DocumentCreate,
    DocumentUpdate,
    DocumentResponse,
)
from psw.schemas.llm import (
    DocumentOrganizeRequest,
    DocumentOrganizeResponse,
)
from psw.services.document_service import DocumentService
from psw.services.manifest_service import ManifestService
from psw.routers.manifest import get_manifest_for_member, get_manifest_for_owner
from psw.auth.dependencies import get_current_user
from psw.core import NotFoundError, AuthorizationError
from psw.mcp.llm import LLMClient
from psw.mcp.keywords import default_keyword_controller

router = APIRouter()


# ==================== 内部：复用原有权限断言 ====================

async def _assert_doc_readable(doc, current_user: User) -> None:
    if doc.scope in ("shared", "system"):
        return
    if doc.manifest_id is None:
        if not current_user.is_superuser and doc.owner_id != current_user.id:
            raise AuthorizationError("No read access to this document")
        return
    await get_manifest_for_member(doc.manifest_id, current_user.id)


async def _assert_doc_writable(doc, current_user: User) -> None:
    if current_user.is_superuser:
        return
    if doc.scope == "system":
        raise AuthorizationError("Only admin can modify system documents")
    if doc.scope in ("project", "shared"):
        if doc.owner_id != current_user.id:
            raise AuthorizationError(
                "Only the document owner (or admin) can modify this document"
            )
        return
    if doc.manifest_id is not None:
        await get_manifest_for_owner(doc.manifest_id, current_user.id)
        return
    raise AuthorizationError("No write access to this document")


# ==================== 内部：拼装 prompt + 调 LLM 提炼表单 ====================

async def _organize_document_with_llm(
    *,
    manifest_id: int,
    file_name: str,
    content: str,
    user_id: Optional[int],
) -> DocumentOrganizeResponse:
    """
    调 LLM 把 (file_name + content) 提炼为结构化表单字段。
    1. 查 manifest → 找 service_id
    2. 拉取 service 级 + global 级关键词
    3. 拼装 system + user prompt
    4. 调用 LLMClient.chat_json（自动写 usage 日志）
    5. 解析 JSON → DocumentOrganizeResponse
    """
    # 1. service_id
    manifest_service = ManifestService()
    manifest = await manifest_service.get_manifest_by_id(manifest_id)
    if not manifest:
        raise NotFoundError("Manifest", str(manifest_id))
    service_id = manifest.service_id

    # 2. 关键词 prompt block
    keyword_block = await default_keyword_controller.build_prompt_block(
        service_id=service_id
    )

    # 内容截断（避免超长 prompt 击穿 token 上限）
    content_preview = content[:8000] if content else ""
    if content and len(content) > 8000:
        content_preview += "\n\n...(以下内容已截断)"

    system_prompt = (
        "你是一个文档整理助手。\n"
        "用户上传了一个 Markdown 文件，你需要提炼出结构化字段用于文档管理。\n"
        "- title: 文档标题（≤64 字，不带 # 号）\n"
        "- tags: 3-6 个英文小写标签（数组形式）\n"
        "- file_path: 建议的存储路径（形如 /notes/<slug>.md）\n"
        "- summary: 1-3 句话的内容摘要（≤300 字）\n"
        "- suggested_keywords: 文档中出现、但看起来不在关键词管理中的新词\n\n"
        "请严格按 JSON 格式输出，键名固定为：title, tags, file_path, summary, suggested_keywords。\n"
        "tags 字段输出字符串数组（不是逗号串）。\n"
        + (f"\n{keyword_block}\n" if keyword_block else "")
    )

    user_prompt = (
        f"文件名: {file_name}\n\n"
        f"正文内容:\n```\n{content_preview}\n```"
    )

    client = LLMClient.from_settings()
    if not client.is_configured:
        return DocumentOrganizeResponse(
            title=None,
            tags=[],
            file_path=None,
            summary="LLM 未配置（缺少 LLM_API_KEY）",
            suggested_keywords=[],
            raw_model_output="",
            usage=None,
        )

    # 4. 调 LLM（chat_json 自动写 usage 日志）
    from psw.mcp.llm_controller import chat_json
    import time

    start = time.perf_counter()
    parsed = await chat_json(
        client,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        operation="document_simulate",
        user_id=user_id,
        scope="manifest",
        scope_id=manifest_id,
    )
    duration_ms = int((time.perf_counter() - start) * 1000)

    # 5. 解析
    if "_error" in parsed:
        return DocumentOrganizeResponse(
            summary=f"LLM 调用失败: {parsed['_error'][:200]}",
            raw_model_output=str(parsed.get("raw", "")),
            usage={"duration_ms": duration_ms},
        )

    raw_text = parsed.pop("raw", None) if isinstance(parsed, dict) else None
    if not isinstance(parsed, dict):
        parsed = {}

    return DocumentOrganizeResponse(
        title=(parsed.get("title") or None),
        tags=list(parsed.get("tags") or []) if isinstance(parsed.get("tags"), list) else [],
        file_path=(parsed.get("file_path") or None),
        summary=(parsed.get("summary") or None),
        suggested_keywords=list(parsed.get("suggested_keywords") or []) if isinstance(parsed.get("suggested_keywords"), list) else [],
        raw_model_output=raw_text if isinstance(raw_text, str) else None,
        usage={"duration_ms": duration_ms},
    )


# ==================== 路由 ====================

@router.get("/manifests/{manifest_id}/documents", response_model=List[DocumentResponse])
async def list_manifest_documents(
    manifest_id: int,
    current_user: User = Depends(get_current_user)
):
    await get_manifest_for_member(manifest_id, current_user.id)

    document_service = DocumentService()
    result = await document_service.list_manifest_documents_with_content(manifest_id)
    return [DocumentResponse(**doc) for doc in result]


@router.post("/manifests/{manifest_id}/documents", response_model=DocumentResponse, status_code=201)
async def create_document(
    manifest_id: int,
    doc_data: DocumentCreate,
    current_user: User = Depends(get_current_user),
):
    """
    创建文档（不调 LLM）。
    业务上：
    - 前端"添加文档"弹窗上传 .md 后，先调 /documents/simulate-llm 拿 LLM 提炼结果
    - 用户点击"创建"时，把 LLM 提炼出的 title/tags/file_path + 用户原文 content
      一起 POST 到本端点，本端点只做落库
    - 这样设计的好处：用户可以修改 LLM 建议后再创建，且不会重复消耗 token
    """
    await get_manifest_for_owner(manifest_id, current_user.id)

    document_service = DocumentService()
    result = await document_service.create_document(
        manifest_id=manifest_id,
        source_path=doc_data.source_path,
        storage_path=doc_data.storage_path,
        file_path=doc_data.file_path,
        title=doc_data.title,
        tags=doc_data.tags,
        content=doc_data.content,
        owner_id=current_user.id,
        scope=doc_data.scope or "project",
    )

    return DocumentResponse(**result)


# ---------- 新增：模拟 LLM 整理接口（不落库） ----------

@router.post("/documents/simulate-llm", response_model=DocumentOrganizeResponse)
async def simulate_llm_organize(
    data: DocumentOrganizeRequest,
    current_user: User = Depends(get_current_user),
):
    """
    仅触发 LLM 能力，不落库。
    前端"添加文档"弹窗上传 .md 后调用此接口，把返回的 title/tags/file_path/summary
    回填到表单；用户点击"创建"时直接走 POST /manifests/{id}/documents，
    **不再次触发** LLM。

    鉴权：调用者必须对 manifest_id 有 owner 权限。
    """
    await get_manifest_for_owner(data.manifest_id, current_user.id)

    return await _organize_document_with_llm(
        manifest_id=data.manifest_id,
        file_name=data.file_name,
        content=data.content,
        user_id=data.user_id or current_user.id,
    )


# ---------- 原有 CRUD 保持不变 ----------

@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    current_user: User = Depends(get_current_user)
):
    document_service = DocumentService()
    doc = await document_service.get_document_by_id(document_id)
    if not doc:
        raise NotFoundError("Document", str(document_id))

    await _assert_doc_readable(doc, current_user)

    result = await document_service.get_document_with_content(document_id)
    return DocumentResponse(**result)


@router.put("/documents/{document_id}", response_model=DocumentResponse)
async def update_document(
    document_id: int,
    doc_data: DocumentUpdate,
    current_user: User = Depends(get_current_user)
):
    document_service = DocumentService()
    doc = await document_service.get_document_by_id(document_id)
    if not doc:
        raise NotFoundError("Document", str(document_id))

    await _assert_doc_writable(doc, current_user)

    update_data = doc_data.model_dump(exclude_unset=True)
    result = await document_service.update_document(document_id, **update_data)
    return DocumentResponse(**result)


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: int,
    current_user: User = Depends(get_current_user)
):
    document_service = DocumentService()
    doc = await document_service.get_document_by_id(document_id)
    if not doc:
        raise NotFoundError("Document", str(document_id))

    await _assert_doc_writable(doc, current_user)

    success = await document_service.delete_document(document_id)
    if not success:
        raise NotFoundError("Document", str(document_id))

    return {"message": "Document deleted successfully"}
