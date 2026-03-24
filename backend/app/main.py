"""FastAPI application factory."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import auth, strategies, backtests, experiments, data, explanations, analytics, ws
from app.config import get_settings
from app.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    CompilationError,
    DataError,
    EngineError,
    ExplanationError,
    NotFoundError,
    QuantForgeError,
    ValidationError,
)
from app.core.logging import setup_logging
from app.infrastructure.database import create_tables, engine
from app.infrastructure.redis import close_redis


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    settings = get_settings()
    setup_logging("DEBUG" if settings.debug else "INFO")

    # Create tables in dev mode
    if settings.environment == "development":
        await create_tables()

    yield

    # Cleanup
    await close_redis()
    await engine.dispose()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="QuantForge API",
        version=settings.app_version,
        description="Institutional-grade quantitative strategy backtesting platform",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Exception handlers
    @app.exception_handler(NotFoundError)
    async def not_found_handler(request: Request, exc: NotFoundError):
        return JSONResponse(status_code=404, content={"error": exc.message, "detail": exc.detail})

    @app.exception_handler(AuthenticationError)
    async def auth_error_handler(request: Request, exc: AuthenticationError):
        return JSONResponse(status_code=401, content={"error": exc.message})

    @app.exception_handler(AuthorizationError)
    async def authz_error_handler(request: Request, exc: AuthorizationError):
        return JSONResponse(status_code=403, content={"error": exc.message})

    @app.exception_handler(ValidationError)
    async def validation_error_handler(request: Request, exc: ValidationError):
        return JSONResponse(status_code=422, content={"error": exc.message, "detail": exc.detail})

    @app.exception_handler(CompilationError)
    async def compilation_error_handler(request: Request, exc: CompilationError):
        return JSONResponse(status_code=400, content={"error": exc.message, "detail": exc.detail})

    @app.exception_handler(EngineError)
    async def engine_error_handler(request: Request, exc: EngineError):
        return JSONResponse(status_code=500, content={"error": exc.message, "detail": exc.detail})

    @app.exception_handler(DataError)
    async def data_error_handler(request: Request, exc: DataError):
        return JSONResponse(status_code=400, content={"error": exc.message, "detail": exc.detail})

    @app.exception_handler(ExplanationError)
    async def explanation_error_handler(request: Request, exc: ExplanationError):
        return JSONResponse(status_code=500, content={"error": exc.message})

    @app.exception_handler(QuantForgeError)
    async def quantforge_error_handler(request: Request, exc: QuantForgeError):
        return JSONResponse(status_code=500, content={"error": exc.message})

    # Routes
    app.include_router(auth.router, prefix="/api/v1/auth")
    app.include_router(strategies.router, prefix="/api/v1/strategies")
    app.include_router(backtests.router, prefix="/api/v1/backtests")
    app.include_router(experiments.router, prefix="/api/v1/experiments")
    app.include_router(data.router, prefix="/api/v1/data")
    app.include_router(explanations.router, prefix="/api/v1/explanations")
    app.include_router(analytics.router, prefix="/api/v1/analytics")
    app.include_router(ws.router)

    @app.get("/health")
    async def health_check():
        return {"status": "healthy", "version": settings.app_version}

    return app


app = create_app()
