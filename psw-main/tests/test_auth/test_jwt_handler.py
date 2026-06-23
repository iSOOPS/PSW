"""JWT 编解码与依赖注入测试。"""

import time
from datetime import timedelta

import jwt
import pytest

from psw.auth.jwt_handler import create_access_token, verify_token
from psw.config import settings


def test_create_and_verify_round_trip():
    token = create_access_token(data={"sub": "42", "account": "alice"})
    payload = verify_token(token)
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload["account"] == "alice"
    assert "exp" in payload


def test_verify_expired_token_returns_none():
    token = create_access_token(
        data={"sub": "1"},
        expires_delta=timedelta(seconds=-1),
    )
    assert verify_token(token) is None


def test_verify_invalid_signature_returns_none():
    token = create_access_token(data={"sub": "1"})
    parts = token.rsplit(".", 1)
    tampered = parts[0] + ".AAAA" + parts[1][4:]
    assert verify_token(tampered) is None


def test_verify_garbage_returns_none():
    assert verify_token("not-a-jwt") is None
    assert verify_token("") is None
