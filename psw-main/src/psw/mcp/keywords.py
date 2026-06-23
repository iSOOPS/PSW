"""
=====================================================
关键词管理控制器
=====================================================

提供统一接口：
- KeywordService  业务层（CRUD + 组合查询）
- KeywordController 高级封装，把关键词拼成 LLM prompt 友好的文本块

设计要点：
- 两级作用域：global（全局共享）+ service（服务级覆盖）
- 业务上层调用 KeywordController.build_prompt_block(service_id) 即可得到
  喂给 LLM 的字符串，业务方无需关心具体存储/排序逻辑
"""

from __future__ import annotations

import logging
from typing import List, Optional, Dict, Any

from pydantic import BaseModel

from psw.models.silverbullet_models import Keyword
from psw.repositories.repositories import KeywordRepository

logger = logging.getLogger(__name__)


# ==================== 业务层 ====================

class KeywordService:
    """关键词 CRUD 服务（全局 + 服务级共享同一份代码）。"""

    def __init__(self):
        self.repo = KeywordRepository()

    async def list_all(
        self,
        scope: Optional[str] = None,
        service_id: Optional[int] = None,
        limit: int = 200,
    ) -> List[Keyword]:
        """
        列出关键词，可按 scope / service_id 过滤。
        - scope='global'  → 列出全部全局关键词
        - scope='service' → 必须同时传 service_id，列出该服务专属
        - scope=None      → 全部
        """
        if scope == "global":
            return await self.repo.get_global()
        if scope == "service" and service_id is not None:
            return await self.repo.get_for_service(service_id)
        if scope == "service" and service_id is None:
            return []
        if service_id is not None and scope is None:
            return await self.repo.get_combined(service_id)
        # scope=None, service_id=None → 全部
        records = await self.repo.get_all()
        return [Keyword.from_dict(r) for r in records[:limit]]

    async def get(self, keyword_id: int) -> Optional[Keyword]:
        record = await self.repo.get_by_id(keyword_id)
        return Keyword.from_dict(record) if record else None

    async def create(
        self,
        keyword: str,
        scope: str = "global",
        service_id: Optional[int] = None,
        weight: float = 1.0,
        category: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Keyword:
        """新增关键词。"""
        if scope not in ("global", "service"):
            raise ValueError(f"Invalid scope: {scope!r}")
        if scope == "service" and service_id is None:
            raise ValueError("scope='service' requires service_id")

        normalized = (keyword or "").strip()
        if not normalized:
            raise ValueError("keyword cannot be empty")

        record = {
            "scope": scope,
            "service_id": service_id if scope == "service" else None,
            "keyword": normalized,
            "weight": float(weight),
            "category": category,
            "description": description,
        }
        saved = await self.repo.add(record)
        return Keyword.from_dict(saved)

    async def update(self, keyword_id: int, **kwargs) -> Optional[Keyword]:
        """更新关键词字段。"""
        # 不允许通过此接口改 scope/service_id（语义上不合理，需要的话删了重建）
        for forbidden in ("scope", "service_id"):
            if forbidden in kwargs:
                kwargs.pop(forbidden)
        if "keyword" in kwargs and kwargs["keyword"]:
            kwargs["keyword"] = kwargs["keyword"].strip()
        updated = await self.repo.update(keyword_id, **kwargs)
        return Keyword.from_dict(updated) if updated else None

    async def delete(self, keyword_id: int) -> bool:
        return await self.repo.delete(keyword_id)


# ==================== 高级控制器 ====================

class KeywordController:
    """
    高级关键词控制器 — 业务层用这个。
    把关键词拼成 LLM prompt 友好的文本片段。
    """

    def __init__(self):
        self.service = KeywordService()

    async def build_prompt_block(
        self,
        service_id: Optional[int] = None,
        max_items: int = 50,
    ) -> str:
        """
        把（service 级 + global 级）关键词拼成一段 LLM prompt 友好的文本。
        形如：

            业务关键词参考（按相关性排列）：
            - [service] React / TypeScript / FastAPI   (tech)
              说明：本服务主要使用 React+TypeScript 前端、FastAPI 后端
            - [global] 用户 / 订单 / 支付
              说明：业务核心实体

        业务方在拼装 LLM prompt 时直接 + "\\n\\n" + 上面这段。
        """
        items = await self.service.list_all(service_id=service_id, limit=max_items)
        if not items:
            return ""

        # service 级在前，global 级在后；同 scope 内按 weight desc
        items.sort(key=lambda k: (
            0 if k.scope == "service" else 1,
            -float(k.weight or 0),
        ))

        lines: List[str] = ["业务关键词参考（按相关性排列）："]
        for k in items:
            tag = "[service]" if k.scope == "service" else "[global]"
            weight_note = f" (weight={k.weight})" if k.weight and k.weight != 1.0 else ""
            cat_note = f" - {k.category}" if k.category else ""
            line = f"- {tag} {k.keyword}{weight_note}{cat_note}"
            if k.description:
                line += f"\n  说明：{k.description}"
            lines.append(line)
        return "\n".join(lines)

    async def get_combined(
        self,
        service_id: Optional[int] = None,
    ) -> List[Keyword]:
        """直接返回 service+global 合并后的关键词对象列表，供业务层其他用途。"""
        return await self.service.list_all(service_id=service_id)


# 全局单例（无状态安全）
default_keyword_controller = KeywordController()
