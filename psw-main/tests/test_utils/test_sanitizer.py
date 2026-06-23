"""输入清洗工具测试。"""

import pytest

from psw.core.sanitizers import Sanitizer


class TestCleanString:
    def test_strips_sql_dangerous_chars(self):
        assert Sanitizer.clean_string("abc';drop--") == "abcdrop--"

    def test_strips_xss_patterns(self):
        assert "<script>alert(1)</script>" not in Sanitizer.clean_string(
            "<script>alert(1)</script>hello"
        )
        assert "javascript:" not in Sanitizer.clean_string("javascript:alert(1)").lower()
        cleaned = Sanitizer.clean_string("<img src=x onerror=alert(1)>")
        assert "onerror" not in cleaned

    def test_truncates_to_max_length(self):
        assert len(Sanitizer.clean_string("a" * 1000, max_length=10)) == 10

    def test_keeps_newlines_and_tabs(self):
        assert Sanitizer.clean_string("a\nb\tc") == "a\nb\tc"

    def test_strips_control_chars(self):
        assert "\x00" not in Sanitizer.clean_string("a\x00b")
        assert "\x01" not in Sanitizer.clean_string("a\x01b")

    def test_none_returns_none(self):
        assert Sanitizer.clean_string(None) is None

    def test_non_string_coerced(self):
        assert Sanitizer.clean_string(123) == "123"


class TestCleanSearchKeyword:
    def test_escapes_like_wildcards(self):
        assert Sanitizer.clean_search_keyword("100%") == "100\\%"
        assert Sanitizer.clean_search_keyword("a_b") == "a\\_b"

    def test_escapes_backslash_or_strips_safely(self):
        result = Sanitizer.clean_search_keyword("a\\b")
        assert ";" not in result
        assert "'" not in result
        assert result.replace("\\", "") == "ab"

    def test_collapses_whitespace(self):
        assert Sanitizer.clean_search_keyword("  a   b  ") == "a b"

    def test_empty_returns_empty_string(self):
        assert Sanitizer.clean_search_keyword("") == ""
        assert Sanitizer.clean_search_keyword(None) == ""


class TestCleanPath:
    def test_strips_traversal_segments(self):
        """路径遍历段（..）被移除，合法目录结构保留"""
        assert Sanitizer.clean_path("../../etc/passwd") == "etc/passwd"
        assert Sanitizer.clean_path("../foo") == "foo"

    def test_preserves_directory_structure(self):
        """合法路径分隔符保留，反斜杠归一化为正斜杠"""
        assert Sanitizer.clean_path("a/b/c") == "a/b/c"
        assert Sanitizer.clean_path("a\\b") == "a/b"

    def test_leading_dot_is_valid_filename(self):
        """点开头的文件名（如 .gitkeep）是合法的"""
        assert Sanitizer.clean_path(".hidden") == ".hidden"
        assert Sanitizer.clean_path("/psw-data/.env") == "psw-data/.env"

    def test_returns_valid_filename(self):
        assert Sanitizer.clean_path("notes.md") == "notes.md"

    def test_empty_or_path_only_returns_none(self):
        assert Sanitizer.clean_path("..") is None
        assert Sanitizer.clean_path("") is None
        assert Sanitizer.clean_path(None) is None
