"""Pydantic Schema 校验测试。"""

import pytest
from pydantic import ValidationError

from psw.schemas.document import DocumentCreate
from psw.schemas.project import ProjectCreate
from psw.schemas.service import ServiceCreate


class TestProjectSchema:
    def test_minimal_valid(self):
        p = ProjectCreate(name="psw")
        assert p.name == "psw"
        assert p.is_public is False
        assert p.name_cn is None

    def test_empty_name_rejected(self):
        with pytest.raises(ValidationError):
            ProjectCreate(name="")


class TestServiceSchema:
    def test_default_service_type_is_zero(self):
        s = ServiceCreate(name="svc")
        assert s.service_type == 0

    def test_invalid_service_type_rejected(self):
        with pytest.raises(ValidationError):
            ServiceCreate(name="svc", service_type=3)

    def test_silverbullet_type_accepted_v3_0_1(self):
        for t in (0, 1, 2):
            s = ServiceCreate(name=f"svc-{t}", service_type=t)
            assert s.service_type == t

    def test_silverbullet_rejected_in_service_update(self):
        from psw.schemas.service import ServiceUpdate
        u = ServiceUpdate(service_type=2)
        assert u.service_type == 2
        with pytest.raises(ValidationError):
            ServiceUpdate(service_type=99)


class TestDocumentSchema:
    def test_minimal_valid(self):
        d = DocumentCreate()
        assert d.title is None
        assert d.file_path is None
        assert d.tags is None
        assert d.content is None

    def test_full_valid(self):
        d = DocumentCreate(
            title="API 规范",
            tags=["api", "doc"],
            file_path="/notes/api.md",
            content="# API\n",
            source_path="/src",
            storage_path="/data",
        )
        assert d.title == "API 规范"
        assert d.tags == ["api", "doc"]
        assert d.file_path == "/notes/api.md"
        assert d.content == "# API\n"

    def test_title_too_long_rejected(self):
        with pytest.raises(ValidationError):
            DocumentCreate(title="a" * 513)

    def test_file_path_too_long_rejected(self):
        with pytest.raises(ValidationError):
            DocumentCreate(file_path="a" * 513)
