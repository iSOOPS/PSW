"""
测试路径解析器（独立模块，零外部依赖）。
"""

import pytest

from psw.mcp.md import (
    PathComponents,
    parse_md_path,
    is_valid_project_name,
    normalize_project_name,
    join_path,
)


class TestParsePath:
    def test_full_three_levels(self):
        pc = parse_md_path("psw/notes/api-reference")
        assert pc.project == "psw"
        assert pc.service == "notes"
        assert pc.manifest == "api-reference"
        assert pc.levels == 3
        assert pc.is_complete

    def test_leading_trailing_slash(self):
        pc = parse_md_path("/psw/notes/api-reference/")
        assert pc.levels == 3
        assert pc.is_complete

    def test_two_levels(self):
        pc = parse_md_path("psw/notes")
        assert pc.project == "psw"
        assert pc.service == "notes"
        assert pc.manifest is None
        assert pc.levels == 2
        assert not pc.is_complete

    def test_one_level(self):
        pc = parse_md_path("psw")
        assert pc.project == "psw"
        assert pc.service is None
        assert pc.levels == 1

    def test_empty(self):
        pc = parse_md_path("")
        assert pc.levels == 0
        assert not pc.is_complete

    def test_none(self):
        pc = parse_md_path(None)
        assert pc.levels == 0

    def test_only_slashes(self):
        pc = parse_md_path("///")
        assert pc.levels == 0

    def test_extra_whitespace(self):
        pc = parse_md_path("  psw  /  notes  /  api-ref  ")
        assert pc.project == "psw"
        assert pc.service == "notes"
        assert pc.manifest == "api-ref"

    def test_excess_levels_truncated(self):
        # 超过 3 段，截取前三
        pc = parse_md_path("a/b/c/d/e")
        assert pc.project == "a"
        assert pc.service == "b"
        assert pc.manifest == "c"

    def test_missing_levels(self):
        pc = parse_md_path("psw/notes")
        assert pc.missing_levels() == ["manifest"]
        pc = parse_md_path("psw")
        assert pc.missing_levels() == ["service", "manifest"]


class TestIsValidProjectName:
    def test_valid(self):
        assert is_valid_project_name("psw")
        assert is_valid_project_name("my_project_1")
        assert is_valid_project_name("abc")

    def test_invalid_uppercase(self):
        assert not is_valid_project_name("PSW")
        assert not is_valid_project_name("MyProject")

    def test_invalid_start_with_digit(self):
        assert not is_valid_project_name("1psw")

    def test_invalid_special_chars(self):
        assert not is_valid_project_name("my-project")
        assert not is_valid_project_name("my project")
        assert not is_valid_project_name("my.project")

    def test_empty(self):
        assert not is_valid_project_name("")
        assert not is_valid_project_name(None)

    def test_too_long(self):
        assert not is_valid_project_name("a" * 65)


class TestNormalize:
    def test_normalize_project_name(self):
        assert normalize_project_name("PSW") == "psw"
        assert normalize_project_name("  my_proj  ") == "my_proj"

    def test_join_path(self):
        assert join_path("psw", "notes", "api") == "psw/notes/api"
