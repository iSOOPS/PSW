"""Pydantic 模型与字段清理测试。"""

from datetime import datetime

import pytest

from psw.models.silverbullet_models import User


class TestUserModel:
    def test_required_fields(self):
        u = User(id=1, account="alice", password="hash")
        assert u.account == "alice"
        assert u.username is None
        assert u.is_superuser is False
        assert u.is_active is True

    def test_no_legacy_must_change_password_field(self):
        u = User(id=1, account="alice", password="hash")
        with pytest.raises(AttributeError):
            _ = u.must_change_password

    def test_to_dict_excludes_legacy_fields(self):
        u = User(id=1, account="alice", password="hash")
        d = u.to_dict()
        assert "must_change_password" not in d
        assert "password_changed_at" not in d
        assert d["account"] == "alice"

    def test_from_dict_ignores_legacy_fields(self):
        d = {
            "id": 1,
            "account": "alice",
            "password": "hash",
            "must_change_password": True,
            "password_changed_at": "2025-01-01T00:00:00",
        }
        u = User.from_dict(d)
        assert u.account == "alice"
        with pytest.raises(AttributeError):
            _ = u.must_change_password

    def test_round_trip_serialization(self):
        u = User(
            id=1,
            account="alice",
            password="hash",
            username="Alice",
            is_superuser=True,
        )
        round_trip = User.from_dict(u.to_dict())
        assert round_trip.account == u.account
        assert round_trip.username == u.username
        assert round_trip.is_superuser == u.is_superuser
