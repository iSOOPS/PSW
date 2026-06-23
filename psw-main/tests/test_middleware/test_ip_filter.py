"""IP 过滤中间件测试。"""

import pytest

from psw.middleware.ip_filter import EXEMPT_PATHS, is_ip_allowed


class TestIsIpAllowed:
    @pytest.mark.parametrize(
        "ip",
        [
            "127.0.0.1",
            "10.0.0.5",
            "192.168.1.1",
            "172.16.0.1",
            "169.254.1.1",
            "::1",
            "fc00::1",
            "1.0.0.1",
        ],
    )
    def test_allowed(self, ip: str):
        assert is_ip_allowed(ip) is True

    @pytest.mark.parametrize(
        "ip",
        [
            "8.8.8.8",
            "9.9.9.9",
            "104.16.0.1",
        ],
    )
    def test_blocked(self, ip: str):
        assert is_ip_allowed(ip) is False

    def test_invalid_ip_returns_false(self):
        assert is_ip_allowed("not-an-ip") is False
        assert is_ip_allowed("") is False


def test_exempt_paths_contain_health_and_context_health():
    assert "/health" in EXEMPT_PATHS
    assert "/api/v1/context/health" in EXEMPT_PATHS
