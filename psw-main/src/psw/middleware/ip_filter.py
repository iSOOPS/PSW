import ipaddress
import os
from fastapi import Request, HTTPException, status
from typing import List, Set


def _resolve_enabled() -> bool:
    """
    IP 过滤开关（默认关闭）。

    环境变量 IP_FILTER_ENABLED:
    - true  / 1  / yes → 开启白名单过滤（拒绝名单外的 IP）
    - false / 0  / no  → 关闭（所有 IP 放行，调试 / 海外部署友好）
    """
    raw = os.getenv("IP_FILTER_ENABLED", "false").strip().lower()
    return raw in ("true", "1", "yes")


ALLOWED_IP_RANGES: List[str] = [
    "10.0.0.0/8",           # 私有网络 A 类
    "172.16.0.0/12",       # 私有网络 B 类
    "192.168.0.0/16",      # 私有网络 C 类
    "127.0.0.0/8",         # 本地回环
    "169.254.0.0/16",      # 链路本地地址
    "::1/128",              # IPv6 本地回环
    "fc00::/7",             # IPv6 唯一本地地址
    # 中国大陆常见 IP 段（示例，可根据实际需求调整）
    "1.0.0.0/8",
    "14.0.0.0/9",
    "27.8.0.0/13",
    "36.0.0.0/10",
    "42.0.0.0/8",
    "49.4.0.0/14",
    "58.0.0.0/7",
    "60.0.0.0/5",
    "61.0.0.0/8",
    "101.0.0.0/9",
    "106.0.0.0/8",
    "110.0.0.0/7",
    "112.0.0.0/5",
    "115.0.0.0/7",
    "117.0.0.0/8",
    "118.0.0.0/6",
    "120.0.0.0/6",
    "121.0.0.0/6",
    "122.0.0.0/7",
    "123.0.0.0/8",
    "124.0.0.0/8",
    "125.0.0.0/8",
    "134.196.0.0/16",
    "139.0.0.0/13",
    "140.0.0.0/12",
    "144.0.0.0/11",
    "150.0.0.0/8",
    "153.0.0.0/16",
    "154.0.0.0/15",
    "155.0.0.0/8",
    "157.0.0.0/8",
    "159.226.0.0/15",
    "161.207.0.0/16",
    "162.105.0.0/16",
    "163.0.0.0/8",
    "166.111.0.0/16",
    "167.139.0.0/16",
    "168.160.0.0/12",
    "171.0.0.0/10",
    "172.16.0.0/12",
    "175.0.0.0/8",
    "180.0.0.0/10",
    "182.0.0.0/8",
    "183.0.0.0/8",
    "202.0.0.0/8",
    "203.86.0.0/17",
    "203.118.0.0/16",
    "210.0.0.0/7",
    "211.0.0.0/9",
    "218.0.0.0/7",
    "219.128.0.0/12",
    "220.181.0.0/16",
    "221.0.0.0/12",
    "222.0.0.0/8",
    "223.0.0.0/11",
]

# 放行的路径（不需要 IP 检查的接口）
EXEMPT_PATHS: Set[str] = {
    "/health",
    "/api/v1/context/health",
    "/docs",
    "/redoc",
    "/openapi.json",
}


def is_ip_allowed(client_ip: str) -> bool:
    """
    检查 IP 是否允许访问
    
    Args:
        client_ip: 客户端 IP 地址（IPv4 或 IPv6）
        
    Returns:
        True 表示允许访问，False 表示禁止访问
    """
    try:
        ip = ipaddress.ip_address(client_ip)
        
        for network_str in ALLOWED_IP_RANGES:
            network = ipaddress.ip_network(network_str)
            if ip in network:
                return True
        
        return False
        
    except ValueError:
        return False


async def ip_filter_middleware(request: Request, call_next):
    """IP 过滤中间件 - 默认关闭；启用后拒绝非白名单 IP（境外 IP）。"""
    
    if not _resolve_enabled():
        # 关闭时直接放行（零开销）
        return await call_next(request)

    path = request.url.path

    if path in EXEMPT_PATHS:
        response = await call_next(request)
        return response

    if path.startswith("/docs") or path.startswith("/redoc"):
        response = await call_next(request)
        return response

    client_ip = request.client.host if request.client else "unknown"

    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()

    real_ip = request.headers.get("X-Real-IP")
    if real_ip:
        client_ip = real_ip.strip()
    
    if not is_ip_allowed(client_ip):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied from this region"
        )
    
    response = await call_next(request)
    
    response.headers["X-Client-IP"] = client_ip
    
    return response
