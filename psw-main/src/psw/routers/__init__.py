from fastapi import APIRouter
from psw.routers.admin import router as admin_router
from psw.routers.auth import router as auth_router
from psw.routers.project import router as project_router
from psw.routers.service import router as service_router
from psw.routers.manifest import router as manifest_router
from psw.routers.silverbullet import router as silverbullet_router
from psw.routers.document import router as document_router
from psw.routers.file_management import router as file_management_router
from psw.routers.system_files import router as system_files_router
from psw.routers.keyword import router as keyword_router
from psw.routers.llm_admin import router as llm_admin_router

router = APIRouter()

router.include_router(auth_router, prefix="/auth", tags=["认证"])
router.include_router(admin_router, prefix="/admin", tags=["超管"])
# LLM 管理端点挂在 /admin 下，沿用 superuser 鉴权
router.include_router(llm_admin_router, prefix="/admin", tags=["LLM管理"])
router.include_router(project_router, prefix="/projects", tags=["项目组"])
router.include_router(service_router, tags=["服务"])
router.include_router(manifest_router, tags=["清单"])
router.include_router(silverbullet_router, tags=["Silverbullet"])
router.include_router(document_router, tags=["文档"])
router.include_router(keyword_router, prefix="/keywords", tags=["关键词管理"])
router.include_router(file_management_router, tags=["文件管理"])
router.include_router(system_files_router, prefix="/system-files", tags=["系统文件"])
