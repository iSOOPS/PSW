"""UserService 密码强度校验测试。"""

import pytest

from psw.services.user_service import validate_password_strength


class TestValidatePasswordStrength:
    @pytest.mark.parametrize(
        "pw",
        [
            "Aa1!aaaa",
            "GoodPass1",
            "strongP@ss",
            "12345aB!",
        ],
    )
    def test_accepts_strong_passwords(self, pw: str):
        validate_password_strength(pw)

    @pytest.mark.parametrize(
        "pw,reason",
        [
            ("short", "too short"),
            ("password", "weak list"),
            ("12345678", "weak list"),
            ("admin123", "weak list"),
            ("onlyalphabets", "only one category"),
            ("ONLYALPHAS", "only one category"),
            ("12345678", "weak list"),
        ],
    )
    def test_rejects_weak_passwords(self, pw: str, reason: str):
        with pytest.raises(ValueError):
            validate_password_strength(pw)

    def test_minimum_length_enforced(self):
        with pytest.raises(ValueError, match="at least 8"):
            validate_password_strength("Aa1!")

    def test_weak_password_rejected(self):
        with pytest.raises(ValueError, match="common"):
            validate_password_strength("password")

    def test_complexity_requires_two_categories(self):
        with pytest.raises(ValueError, match="two of"):
            validate_password_strength("alllowerletter")
