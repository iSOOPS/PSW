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
    level=getattr(logging, settings.LOG_LEVEL_DEFAULT, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)


def _apply_logger_levels() -> None:
    """按 env 把每个 psw.* / 第三方 logger 收敛到指定级别。

    关键点：logging.basicConfig 只配 root。httpx / httpcore 默认 INFO，会把每次 HTTP
    调用（users.json / user_projects.json 等）刷到日志里，是"日志打印很多"的主因。
    这里把它们的级别显式抬到 WARNING，业务模块则按 LOG_LEVEL_* 独立控制。
    """
    def _resolve(name: str, fallback: str) -> int:
        return getattr(logging, name, getattr(logging, fallback, logging.INFO))

    # 第三方 HTTP 库：默认 WARNING，屏蔽每次请求的 INFO 刷屏
    for noisy in ("httpx", "httpcore", "urllib3", "asyncio"):
        logging.getLogger(noisy).setLevel(_resolve(settings.LOG_LEVEL_HTTPX, "WARNING"))

    # psw.* 模块：按 LOG_LEVEL_* 独立控制（默认 INFO）
    # 子 logger 走 Python logging 的传播链：精确匹配优先，命中即用；
    # 未命中的子 logger 向上查父 logger level，所以同时配父/子名更稳妥。
    module_levels = {
        "psw.request": settings.LOG_LEVEL_REQUEST,
        "psw.error": settings.LOG_LEVEL_ERROR,
        "psw.main": settings.LOG_LEVEL_OPS,
        "psw.mcp": settings.LOG_LEVEL_MCP,
        "psw.mcp.stdio": settings.LOG_LEVEL_STDIO,
        "psw.mcp.keywords": settings.LOG_LEVEL_KEYWORDS,
        "psw.mcp.llm": settings.LOG_LEVEL_LLM,
        "psw.mcp.llm_controller": settings.LOG_LEVEL_LLM,
        "psw.mcp.server": settings.LOG_LEVEL_MCP,
        "psw.mcp.tools": settings.LOG_LEVEL_MCP,
        "psw.mcp.llm_controller": settings.LOG_LEVEL_LLM,
        "psw.mcp.md.operations": settings.LOG_LEVEL_MCP,
        "psw.mcp.md.retriever": settings.LOG_LEVEL_MCP,
        "psw.cache": settings.LOG_LEVEL_CACHE,
        "psw.cache.redis_cache": settings.LOG_LEVEL_CACHE,
        "psw.cache.silverbullet_cache": settings.LOG_LEVEL_CACHE,
        "psw.repositories": settings.LOG_LEVEL_REPO,
        "psw.repositories.silverbullet_repository": settings.LOG_LEVEL_REPO,
        "psw.repositories.repositories": settings.LOG_LEVEL_REPO,
        "psw.services": settings.LOG_LEVEL_SERVICE,
        "psw.services.user_service": settings.LOG_LEVEL_SERVICE,
        "psw.services.project_service": settings.LOG_LEVEL_SERVICE,
        "psw.services.silverbullet_service": settings.LOG_LEVEL_SERVICE,
        "psw.services.system_files_service": settings.LOG_LEVEL_SERVICE,
        "psw.services.document_service": settings.LOG_LEVEL_SERVICE,
        "psw.services.manifest_service": settings.LOG_LEVEL_SERVICE,
        "psw.services.service_service": settings.LOG_LEVEL_SERVICE,
    }
    for name, level in module_levels.items():
        logging.getLogger(name).setLevel(_resolve(level, "INFO"))


_apply_logger_levels()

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
    if not await _check_silverbullet_connection():
        logger.error("应用启动失败: 无法连接到 SilverBullet 服务")
        sys.exit(1)

    user_service = UserService()
    admin_user = await user_service.get_user_by_account("admin")
    if not admin_user:
        api_key = settings.PSW_ADMIN_API_KEY or UserService.generate_api_key()
        await user_service.create_user(
            account="admin",
            api_key=api_key,
            username="系统管理员",
            is_superuser=True
        )
        if not settings.PSW_ADMIN_API_KEY:
            logger.warning(
                f"PSW_ADMIN_API_KEY 未配置，已自动生成 admin apiKey: {api_key}\n"
                "请妥善保存，后续可在管理后台中管理。"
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
    admin_url = f"{base_url}/"
    api_docs_url = f"{base_url}/docs"
    print()
    print("=" * 60)
    print(f"  🚀 {settings.APP_NAME} v{settings.APP_VERSION} 已就绪")
    print("=" * 60)
    if settings.ADMIN_UI_ENABLED:
        print(f"  📋 管理后台:  {admin_url}")
        print(f"  📋 兼容路径:  {base_url}/static/admin.html (重定向到 /)")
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


# 根路径专用端点：必须定义在 StaticFiles mount 之前（FastAPI/Starlette 按声明顺序匹配）
@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": settings.APP_NAME}


@app.get("/.well-known/appspecific/com.chrome.devtools.json")
async def chrome_devtools_probe():
    """Chrome DevTools 主动发起的探测请求，返回空 JSON 避免 404 噪音。"""
    return {}


_static_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "static")
if settings.ADMIN_UI_ENABLED and os.path.isdir(_static_dir):
    # 兼容老路径：/static/admin.html → 301 重定向到 /（在 mount 之前声明）
    from fastapi.responses import RedirectResponse
    @app.get("/static/admin.html", include_in_schema=False)
    async def _legacy_admin_redirect() -> RedirectResponse:
        return RedirectResponse(url="/", status_code=301)
    # 主入口：/ → index.html（html=True 自动 serve index.html）
    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="admin_index")
    logger.info("✅ 管理后台 UI 已启用: / (index.html), 兼容路径: /static/admin.html")
elif not settings.ADMIN_UI_ENABLED:
    logger.info("ℹ️  管理后台 UI 已禁用 (ADMIN_UI_ENABLED=false)")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
