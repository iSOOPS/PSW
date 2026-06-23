"""
=====================================================
相似度匹配机制（独立模块）
=====================================================

为 MD 工具的"标题+标签匹配清单内文档"提供统一相似度计算。

设计原则：
- 完全解耦：不依赖 LLM、不依赖 DB，可独立单元测试
- 权重可调：标题 60% + 标签 40%（默认值，可被调用方覆盖）
- 阈值可调：默认 0.90（90%），低于阈值返回 0 匹配
- 输入容错：None / 空串 / 大小写差异 / 全角空格 都规范化处理

标题相似度算法（token_set_ratio）：
    - 拆词（小写、Unicode-aware）
    - 计算 token Jaccard 系数
    - 再用 Levenshtein 距离修正短词未命中
    - 输出 0-1 浮点

标签相似度算法（tag_overlap）：
    - 标签集合 Jaccard
    - 调用方传入的每个标签与文档标签做归一化后做交集
    - 输出 0-1 浮点

总相似度 = 标题相似度 * TITLE_WEIGHT + 标签相似度 * TAG_WEIGHT

业务方只需要调 match_document()，传入目标 (title, tags) 和 候选列表，
函数会返回 (best_match, score) 或 (None, 0.0)。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

# ==================== 可调常量 ====================

TITLE_WEIGHT: float = 0.60
TAG_WEIGHT: float = 1.00 - TITLE_WEIGHT  # 0.40
DEFAULT_THRESHOLD: float = 0.90

# ==================== 工具：文本规范化 ====================

_TOKEN_RE = re.compile(r"[\w]+", flags=re.UNICODE)
_WHITESPACE_RE = re.compile(r"\s+")


def _normalize_text(text: Optional[str]) -> str:
    """
    归一化文本：去首尾空格、Unicode NFKC（全角→半角）、统一小写。
    """
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    text = text.strip().lower()
    return _WHITESPACE_RE.sub(" ", text)


def _tokenize(text: Optional[str]) -> List[str]:
    """
    拆词：按 Unicode 单词字符（\\w）拆分，保留中英文数字下划线。
    拆完后去重保持出现顺序。
    """
    norm = _normalize_text(text)
    if not norm:
        return []
    tokens = _TOKEN_RE.findall(norm)
    seen = set()
    result = []
    for t in tokens:
        if t not in seen:
            seen.add(t)
            result.append(t)
    return result


def _normalize_tag(tag: str) -> str:
    """标签归一化：去空白、转小写、NFKC。"""
    return _normalize_text(tag).replace(" ", "_")


# ==================== 基础相似度 ====================

def _jaccard(a: Sequence[str], b: Sequence[str]) -> float:
    """两个 token 序列的 Jaccard 系数。"""
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 1.0
    if not sa or not sb:
        return 0.0
    inter = sa & sb
    union = sa | sb
    return len(inter) / len(union)


def _levenshtein(a: str, b: str) -> int:
    """标准 Levenshtein 距离，O(len(a)*len(b))。"""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(
                curr[j - 1] + 1,        # insertion
                prev[j] + 1,            # deletion
                prev[j - 1] + cost,     # substitution
            )
        prev = curr
    return prev[-1]


def _levenshtein_ratio(a: str, b: str) -> float:
    """归一化到 0-1 的 Levenshtein 相似度。"""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    dist = _levenshtein(a, b)
    longer = max(len(a), len(b))
    return 1.0 - dist / longer


# ==================== 高层：标题相似度 ====================

def title_similarity(query: Optional[str], candidate: Optional[str]) -> float:
    """
    标题相似度（0-1）：
    - 归一化 + 拆 token + Jaccard
    - 同时算一次 Levenshtein ratio（对短标题/单字标题更鲁棒）
    - 取两者最大值

    完全相同的标题返回 1.0；完全不相关返回 0.0。
    """
    a = _normalize_text(query)
    b = _normalize_text(candidate)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    tokens_a = _tokenize(a)
    tokens_b = _tokenize(b)
    j = _jaccard(tokens_a, tokens_b)
    lev = _levenshtein_ratio(a, b)
    return max(j, lev)


# ==================== 高层：标签相似度 ====================

def tag_similarity(query_tags: Optional[Iterable[str]], candidate_tags: Optional[Iterable[str]]) -> float:
    """
    标签相似度（0-1）：
    - 双方都为空标签 → 视为 1.0（无标签约束时不扣分）
    - 任意一方为空 → 0.0
    - 否则按归一化集合的 Jaccard 系数
    """
    qa = {_normalize_tag(t) for t in (query_tags or [])}
    qa.discard("")
    qb = {_normalize_tag(t) for t in (candidate_tags or [])}
    qb.discard("")
    if not qa and not qb:
        return 1.0
    if not qa or not qb:
        return 0.0
    inter = qa & qb
    union = qa | qb
    return len(inter) / len(union)


# ==================== 组合相似度 ====================

def combined_similarity(
    query_title: Optional[str],
    query_tags: Optional[Iterable[str]],
    candidate_title: Optional[str],
    candidate_tags: Optional[Iterable[str]],
    *,
    title_weight: float = TITLE_WEIGHT,
    tag_weight: float = TAG_WEIGHT,
) -> float:
    """
    组合相似度（0-1）。
    默认 title_weight=0.60, tag_weight=0.40。
    """
    t = title_similarity(query_title, candidate_title)
    g = tag_similarity(query_tags, candidate_tags)
    return t * title_weight + g * tag_weight


# ==================== 数据类 ====================

@dataclass(frozen=True)
class MatchCandidate:
    """候选文档（来自数据库的 document）。"""
    id: int
    title: Optional[str]
    tags: Optional[List[str]]


@dataclass(frozen=True)
class MatchResult:
    """单次匹配结果。"""
    candidate_id: int
    candidate_title: Optional[str]
    score: float
    title_score: float
    tag_score: float


# ==================== 主入口：清单内匹配 ====================

def match_in_manifest(
    query_title: Optional[str],
    query_tags: Optional[Iterable[str]],
    candidates: Iterable[MatchCandidate],
    *,
    title_weight: float = TITLE_WEIGHT,
    tag_weight: float = TAG_WEIGHT,
    threshold: float = DEFAULT_THRESHOLD,
) -> Optional[MatchResult]:
    """
    从候选清单中找最佳匹配。

    返回：
        MatchResult: 唯一匹配（score >= threshold 且所有候选中分数最高）
        None: 没有任何候选满足阈值（业务上视为"查询不到"）

    算法：
        1. 遍历候选，计算 combined_similarity
        2. 选最高分
        3. 若最高分 >= threshold，返回 MatchResult
        4. 否则返回 None

    注意：
        - 候选列表为空 → 返回 None
        - 多候选达到阈值 → 选分数最高的（不做额外消歧，业务上"标题+标签"已能定位）
    """
    best: Optional[MatchResult] = None
    for c in candidates:
        t_score = title_similarity(query_title, c.title)
        g_score = tag_similarity(query_tags, c.tags)
        combined = t_score * title_weight + g_score * tag_weight
        if best is None or combined > best.score:
            best = MatchResult(
                candidate_id=c.id,
                candidate_title=c.title,
                score=combined,
                title_score=t_score,
                tag_score=g_score,
            )
    if best is not None and best.score >= threshold:
        return best
    return None


# ==================== 批量匹配 ====================

def match_all_in_manifest(
    query_title: Optional[str],
    query_tags: Optional[Iterable[str]],
    candidates: Iterable[MatchCandidate],
    *,
    title_weight: float = TITLE_WEIGHT,
    tag_weight: float = TAG_WEIGHT,
    threshold: float = DEFAULT_THRESHOLD,
) -> List[MatchResult]:
    """
    返回所有 score >= threshold 的候选，按 score 降序。
    业务上一般不用，但保留接口便于排查/批量重建。
    """
    results: List[MatchResult] = []
    for c in candidates:
        t_score = title_similarity(query_title, c.title)
        g_score = tag_similarity(query_tags, c.tags)
        combined = t_score * title_weight + g_score * tag_weight
        if combined >= threshold:
            results.append(
                MatchResult(
                    candidate_id=c.id,
                    candidate_title=c.title,
                    score=combined,
                    title_score=t_score,
                    tag_score=g_score,
                )
            )
    results.sort(key=lambda r: r.score, reverse=True)
    return results
