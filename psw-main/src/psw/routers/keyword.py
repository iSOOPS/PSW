"""
=====================================================
关键词管理 REST 路由
=====================================================

- GET    /keywords                       列出关键词（可按 scope/service_id 过滤）
- GET    /keywords/{id}                  查单条
- POST   /keywords                       新增
- PUT    /keywords/{id}                  更新
- DELETE /keywords/{id}                  删除

权限：
- 任意登录用户可读
- 写操作（增/改/删）需要 superuser（关键词是 LLM 行为的"指挥棒"，需谨慎管理）
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, Query

from psw.models.silverbullet_models import User
from psw.schemas.keyword import (
    KeywordCreate,
    KeywordUpdate,
    KeywordResponse,
    KeywordListResponse,
)
from psw.mcp.keywords import KeywordService
from psw.auth.dependencies import get_current_user, get_current_superuser
from psw.core import NotFoundError, ValidationError

router = APIRouter()


def _to_response(k) -> KeywordResponse:
    return KeywordResponse(
        id=k.id,
        scope=k.scope,
        service_id=k.service_id,
        keyword=k.keyword,
        weight=k.weight,
        category=k.category,
        description=k.description,
        created_at=k.created_at,
        updated_at=k.updated_at,
    )


@router.get("", response_model=KeywordListResponse)
async def list_keywords(
    scope: Optional[str] = Query(None, pattern="^(global|service)$"),
    service_id: Optional[int] = Query(None, ge=1),
    current_user: User = Depends(get_current_user),
):
    """列出关键词。任意登录用户可读。"""
    svc = KeywordService()
    items = await svc.list_all(scope=scope, service_id=service_id)
    return KeywordListResponse(
        items=[_to_response(k) for k in items],
        total=len(items),
        service_id=service_id,
    )


@router.get("/{keyword_id}", response_model=KeywordResponse)
async def get_keyword(
    keyword_id: int,
    current_user: User = Depends(get_current_user),
):
    svc = KeywordService()
    k = await svc.get(keyword_id)
    if not k:
        raise NotFoundError("Keyword", str(keyword_id))
    return _to_response(k)


@router.post("", response_model=KeywordResponse, status_code=201)
async def create_keyword(
    data: KeywordCreate,
    current_user: User = Depends(get_current_superuser),
):
    """新增关键词。需 superuser。"""
    svc = KeywordService()
    try:
        k = await svc.create(
            keyword=data.keyword,
            scope=data.scope,
            service_id=data.service_id,
            weight=data.weight,
            category=data.category,
            description=data.description,
        )
    except ValueError as e:
        raise ValidationError(str(e))
    return _to_response(k)


@router.put("/{keyword_id}", response_model=KeywordResponse)
async def update_keyword(
    keyword_id: int,
    data: KeywordUpdate,
    current_user: User = Depends(get_current_superuser),
):
    """更新关键词。需 superuser。"""
    svc = KeywordService()
    update_data = data.model_dump(exclude_unset=True)
    k = await svc.update(keyword_id, **update_data)
    if not k:
        raise NotFoundError("Keyword", str(keyword_id))
    return _to_response(k)


@router.delete("/{keyword_id}", status_code=204)
async def delete_keyword(
    keyword_id: int,
    current_user: User = Depends(get_current_superuser),
):
    """删除关键词。需 superuser。"""
    svc = KeywordService()
    if not await svc.delete(keyword_id):
        raise NotFoundError("Keyword", str(keyword_id))
