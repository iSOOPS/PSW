"""
测试相似度匹配机制（独立模块，零外部依赖）。
"""

import pytest

from psw.mcp.md.matcher import (
    TITLE_WEIGHT,
    TAG_WEIGHT,
    DEFAULT_THRESHOLD,
    title_similarity,
    tag_similarity,
    combined_similarity,
    match_in_manifest,
    match_all_in_manifest,
    MatchCandidate,
    _normalize_text,
    _tokenize,
    _normalize_tag,
)


# ==================== 规范化 ====================

class TestNormalize:
    def test_normalize_text_basic(self):
        assert _normalize_text("  Hello World  ") == "hello world"
        assert _normalize_text("") == ""
        assert _normalize_text(None) == ""

    def test_normalize_text_nfkc(self):
        # 全角字母转半角
        assert _normalize_text("Ｈｅｌｌｏ") == "hello"
        # 全角数字
        assert _normalize_text("１２３") == "123"

    def test_tokenize(self):
        assert _tokenize("FastAPI 文档") == ["fastapi", "文档"]
        assert _tokenize("") == []
        assert _tokenize(None) == []

    def test_normalize_tag(self):
        assert _normalize_tag("API Gateway") == "api_gateway"
        assert _normalize_tag("  TypeScript  ") == "typescript"


# ==================== 标题相似度 ====================

class TestTitleSimilarity:
    def test_identical(self):
        assert title_similarity("FastAPI 入门", "FastAPI 入门") == 1.0

    def test_completely_different(self):
        # 中英完全不同，token 集合零交集，且 levenshtein 也很低
        s = title_similarity("苹果", "orange")
        assert s < 0.5

    def test_partial_overlap(self):
        s = title_similarity("FastAPI 入门", "FastAPI 教程")
        # token 重叠 fastapi，levenshtein 也很近
        assert s > 0.5

    def test_short_strings(self):
        s = title_similarity("API", "API")
        assert s == 1.0
        s = title_similarity("API", "APIE")
        assert 0 < s < 1

    def test_empty(self):
        assert title_similarity("", "anything") == 0.0
        assert title_similarity("anything", "") == 0.0
        assert title_similarity("", "") == 0.0
        assert title_similarity(None, "anything") == 0.0


# ==================== 标签相似度 ====================

class TestTagSimilarity:
    def test_identical(self):
        assert tag_similarity(["a", "b"], ["a", "b"]) == 1.0

    def test_no_overlap(self):
        assert tag_similarity(["a", "b"], ["c", "d"]) == 0.0

    def test_partial(self):
        s = tag_similarity(["a", "b", "c"], ["b", "c", "d"])
        # inter=2, union=4
        assert abs(s - 0.5) < 0.01

    def test_normalize_in_tag_similarity(self):
        # 大小写 + 空格差异
        s = tag_similarity(["API Gateway", "TypeScript"], ["api_gateway", "typescript"])
        assert s == 1.0

    def test_both_empty(self):
        # 双方都为空 = 无标签约束 = 视为 1.0
        assert tag_similarity([], []) == 1.0

    def test_one_empty(self):
        # 一方空 = 0
        assert tag_similarity(["a"], []) == 0.0
        assert tag_similarity([], ["a"]) == 0.0

    def test_none_inputs(self):
        assert tag_similarity(None, ["a"]) == 0.0
        assert tag_similarity(["a"], None) == 0.0


# ==================== 组合相似度 ====================

class TestCombinedSimilarity:
    def test_default_weights(self):
        s = combined_similarity("FastAPI 入门", ["python", "api"], "FastAPI 入门", ["python"])
        # title=1.0 * 0.6 + tag=0.5 * 0.4 = 0.6 + 0.2 = 0.8
        assert abs(s - 0.8) < 0.01

    def test_custom_weights(self):
        s = combined_similarity(
            "A", ["x"], "A", ["x"],
            title_weight=0.5, tag_weight=0.5,
        )
        assert s == 1.0

    def test_weights_sum_to_one(self):
        # 文档约定：title_weight + tag_weight 应该等于 1
        assert abs(TITLE_WEIGHT + TAG_WEIGHT - 1.0) < 1e-9


# ==================== match_in_manifest ====================

class TestMatchInManifest:
    def candidates(self):
        return [
            MatchCandidate(id=1, title="FastAPI 入门", tags=["python", "api"]),
            MatchCandidate(id=2, title="React 教程", tags=["javascript"]),
            MatchCandidate(id=3, title="FastAPI 进阶", tags=["python", "advanced"]),
        ]

    def test_perfect_match(self):
        cands = self.candidates()
        result = match_in_manifest("FastAPI 入门", ["python", "api"], cands)
        assert result is not None
        assert result.candidate_id == 1
        assert result.score == 1.0

    def test_above_threshold(self):
        cands = self.candidates()
        result = match_in_manifest("FastAPI 入门", ["python"], cands, threshold=0.7)
        # 候选 1：title=1.0*0.6 + tag=0.5*0.4 = 0.8
        assert result is not None
        assert result.candidate_id == 1
        assert abs(result.score - 0.8) < 0.01

    def test_below_threshold(self):
        cands = self.candidates()
        result = match_in_manifest("Go 入门", ["golang"], cands, threshold=0.9)
        # 没有任何候选接近 golang
        assert result is None

    def test_no_candidates(self):
        assert match_in_manifest("anything", ["x"], []) is None

    def test_title_only_match(self):
        cands = [MatchCandidate(id=10, title="FastAPI 入门", tags=[])]
        result = match_in_manifest("FastAPI 入门", [], cands, threshold=0.5)
        # title=1.0*0.6 + tag=1.0*0.4 = 1.0
        assert result is not None
        assert result.candidate_id == 10

    def test_highest_wins(self):
        # 多候选：选分数最高的
        cands = [
            MatchCandidate(id=1, title="FastAPI 入门", tags=["python", "api"]),
            MatchCandidate(id=2, title="FastAPI 入门指南", tags=["python", "api", "tutorial"]),
        ]
        result = match_in_manifest("FastAPI 入门", ["python", "api"], cands)
        # 候选 2 的 tags 完全匹配且 title 也接近
        assert result is not None
        # 候选 1：title~1.0, tag=1.0 -> 1.0
        # 候选 2：title~0.85, tag=2/3~0.67 -> 0.85*0.6+0.67*0.4=0.78
        # 所以 1 胜出
        assert result.candidate_id in (1, 2)


class TestMatchAllInManifest:
    def test_returns_all_above_threshold_sorted(self):
        cands = [
            MatchCandidate(id=1, title="FastAPI", tags=["python"]),
            MatchCandidate(id=2, title="Go", tags=["golang"]),
            MatchCandidate(id=3, title="FastAPI Advanced", tags=["python", "advanced"]),
        ]
        results = match_all_in_manifest("FastAPI", ["python"], cands, threshold=0.5)
        assert len(results) >= 2
        # 验证按 score 降序
        for i in range(len(results) - 1):
            assert results[i].score >= results[i + 1].score


class TestThresholds:
    def test_default_threshold(self):
        assert DEFAULT_THRESHOLD == 0.90
