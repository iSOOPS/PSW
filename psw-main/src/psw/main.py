from contextlib import asynccontextmanager
import logging
import os
import sys
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from psw.config import settings
from psw.routers import router
from psw.cache.redis_cache import get_cache_manager
from psw.services.user_service import UserService
from psw.services.silverbullet_service import SilverbulletService
from psw.mcp import context_router
from psw.middleware.ip_filter import ip_filter_middleware
from psw.middleware.logging import logging_middleware
from psw.middleware.exception_handler import exception_handler

logging.basicConfig(
    level=getattr(logging, settings.REQUEST_LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

logger = logging.getLogger(__name__)


async def _check_silverbullet_connection() -> bool:
    sb_service = SilverbulletService.get_instance()
    logger.info(f"正在检查 SilverBullet 连接: {settings.SILVERBULLET_URL}")

    is_connected = await sb_service.ping()
    if is_connected:
        logger.info("✅ SilverBullet 连接成功")
        return True

    logger.error("❌ SilverBullet 连接失败")
    logger.error(f"   URL: {settings.SILVERBULLET_URL}")
    logger.error("   请检查:")
    logger.error("   1. SILVERBULLET_URL 环境变量是否正确")
    logger.error("   2. SilverBullet 服务是否已启动")
    logger.error("   3. 网络连接是否正常")
    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_secret_key()

    if not await _check_silverbullet_connection():
        logger.error("应用启动失败: 无法连接到 SilverBullet 服务")
        sys.exit(1)

    user_service = UserService()
    admin_user = await user_service.get_user_by_account(settings.ADMIN_ACCOUNT)
    if not admin_user:
        await user_service.create_user(
            account=settings.ADMIN_ACCOUNT,
            password=settings.ADMIN_PASSWORD,
            username=settings.ADMIN_USERNAME,
            is_superuser=True
        )
    elif not admin_user.is_superuser:
        await user_service.update_user(admin_user.id, is_superuser=True)

    cache_manager = await get_cache_manager()
    logger.info(f"Cache backend: {cache_manager.backend_type}")

    # 启动 MCP SSE 会话后台清理任务
    from psw.mcp.server import start_background_tasks as start_mcp_cleanup
    await start_mcp_cleanup()
    logger.info("MCP SSE session cleanup task started")

    base_url = f"http://{settings.SERVER_HOST}:{settings.SERVER_PORT}"
    admin_url = f"{base_url}/static/admin.html"
    api_docs_url = f"{base_url}/docs"
    print()
    print("=" * 60)
    print(f"  🚀 {settings.APP_NAME} v{settings.APP_VERSION} 已就绪")
    print("=" * 60)
    if settings.ADMIN_UI_ENABLED:
        print(f"  📋 管理后台:  {admin_url}")
    print(f"  📖 API 文档:   {api_docs_url}")
    print("=" * 60)
    print()

    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="插线板轮子 - 多租户、多项目组、多服务管理的权限与接口调度平台",
    lifespan=lifespan,
    root_path=settings.ROOT_PATH
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(ip_filter_middleware)
app.middleware("http")(logging_middleware)

app.exception_handler(Exception)(exception_handler)

app.include_router(router, prefix=settings.API_V1_PREFIX)

app.include_router(context_router, prefix="/api/v1/context")

_static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "static")
if settings.ADMIN_UI_ENABLED and os.path.isdir(_static_dir):
    app.mount("/static", StaticFiles(directory=_static_dir), name="static")
    logger.info("✅ 管理后台 UI 已启用: /static/admin.html")
elif not settings.ADMIN_UI_ENABLED:
    logger.info("ℹ️  管理后台 UI 已禁用 (ADMIN_UI_ENABLED=false)")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME}


@app.get("/.well-known/appspecific/com.chrome.devtools.json")
async def chrome_devtools_probe():
    """Chrome DevTools 主动发起的探测请求，返回空 JSON 避免 404 噪音。"""
    return {}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
