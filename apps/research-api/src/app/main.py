from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core.http import security_headers_middleware
from app.core.settings import get_settings
from app.modules.cleanup import router as cleanup_router
from app.modules.datasets.router import router as dataset_router
from app.modules.experiments.router import router as experiments_router
from app.modules.fee_profiles import router as fee_router
from app.modules.health.router import router as health_router
from app.modules.pattern_router import router as patterns_router
from app.modules.runs.router import router as runs_router


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.project_name, version="0.1.0")

    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.trusted_hosts,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(security_headers_middleware)

    app.include_router(cleanup_router, prefix="/api/v1")
    app.include_router(fee_router, prefix="/api/v1")
    app.include_router(patterns_router, prefix="/api/v1")
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(dataset_router, prefix="/api/v1")
    app.include_router(runs_router, prefix="/api/v1")
    app.include_router(experiments_router, prefix="/api/v1")

    @app.get("/")
    def root() -> dict[str, str]:
        return {"message": f"{settings.project_name} API", "environment": settings.app_env}

    return app


app = create_app()
