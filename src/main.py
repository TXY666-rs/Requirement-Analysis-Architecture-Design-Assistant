"""FastAPI 应用工厂 — v3.0.0"""
import traceback

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from src.config import settings
from src.core.lifespan import lifespan
from src.core.observability import setup_logging, setup_tracing, MetricsMiddleware


def create_app() -> FastAPI:
    """FastAPI 应用工厂"""

    app = FastAPI(
        title="需求分析与架构设计助手 API",
        version=settings.APP_VERSION,
        description="基于 Multi-Agent 的需求分析与架构设计平台",
        lifespan=lifespan,
    )

    # === 中间件 ===
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(MetricsMiddleware)

    # === 注册路由 ===
    from src.routers import auth, projects, knowledge, models, embeddings, admin, health
    app.include_router(auth.router)
    app.include_router(projects.router)
    app.include_router(knowledge.router)
    app.include_router(models.router)
    app.include_router(embeddings.router)
    app.include_router(admin.router)
    app.include_router(health.router)

    # === 全局异常处理 ===
    from src.core.exceptions import AppException

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException):
        """处理业务自定义异常 — 保留原始 status_code 和 detail"""
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "error_code": getattr(exc, "error_code", "")},
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        from src.core.observability import structlog
        logger = structlog.get_logger()
        logger.error("未捕获异常", path=request.url.path, error=str(exc), traceback=traceback.format_exc())
        return JSONResponse(
            status_code=500,
            content={"detail": "服务器内部错误，请稍后重试"},
        )

    # === 前端静态文件 ===
    frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
    dist_dir = frontend_dir / "dist"
    index_file = dist_dir / "index.html"
    legacy_index = frontend_dir / "index.html"

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        # 优先使用 Vite 构建产物
        if index_file.exists():
            return FileResponse(index_file, media_type="text/html")
        # 兜底：旧版单文件前端
        if legacy_index.exists():
            return FileResponse(legacy_index, media_type="text/html")
        return JSONResponse({"message": "Frontend not found. API docs at /docs"}, status_code=404)

    # 挂载 Vite 构建产物
    if dist_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="frontend-assets")
    # 挂载旧版前端目录（兼容）
    if frontend_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(frontend_dir)), name="static")

    # === 可观测性 ===
    setup_logging(settings.LOG_LEVEL)
    try:
        setup_tracing(settings.OTEL_EXPORTER_ENDPOINT, settings.OTEL_SERVICE_NAME)
    except Exception:
        pass

    return app


app = create_app()
