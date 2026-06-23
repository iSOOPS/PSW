"""
=====================================================
mcp.md — MD 文件管理（MCP 接口实现）
=====================================================

一个 mcp 子模块对应一个"mcp 接口能力域"。当前仅 md 一个，未来可能加 timeline / config / 等。
模块内分三层：
    _matcher.py      算法层：相似度匹配（纯函数，零业务依赖）
    path_parser.py   协议/格式层：路径解析（纯字符串处理）
    retriever.py     业务层：[检索步骤] 共享执行器
    operations.py    业务层：3 个 MD 核心操作（query/upsert/delete）

对外只暴露高层 API（parse_md_path、MDQuery 等），内部 _matcher 模块的细节不外露。
"""

from psw.mcp.md.path_parser import (
    PathComponents,
    parse_md_path,
    is_valid_project_name,
    normalize_project_name,
    normalize_service_name,
    normalize_manifest_name,
    join_path,
)
from psw.mcp.md.retriever import MDRetriever, RetrievalResult
from psw.mcp.md.operations import (
    MDQuery,
    MDUpsert,
    MDDelete,
    MDOperationError,
    llm_organize_markdown,
    llm_rewrite_markdown,
)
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
    MatchResult,
)

__all__ = [
    # 路径
    "PathComponents",
    "parse_md_path",
    "is_valid_project_name",
    "normalize_project_name",
    "normalize_service_name",
    "normalize_manifest_name",
    "join_path",
    # 检索
    "MDRetriever",
    "RetrievalResult",
    # 3 个操作
    "MDQuery",
    "MDUpsert",
    "MDDelete",
    "MDOperationError",
    "llm_organize_markdown",
    "llm_rewrite_markdown",
    # 相似度匹配
    "TITLE_WEIGHT",
    "TAG_WEIGHT",
    "DEFAULT_THRESHOLD",
    "title_similarity",
    "tag_similarity",
    "combined_similarity",
    "match_in_manifest",
    "match_all_in_manifest",
    "MatchCandidate",
    "MatchResult",
]
