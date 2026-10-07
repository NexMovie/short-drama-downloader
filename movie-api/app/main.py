from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from datetime import datetime
from loguru import logger

from app.core.config import settings
from app.api.v1.router import api_v1_router

def create_app() -> FastAPI:
    """Application factory for Short Drama & Movie API."""
    app = FastAPI(
        title=settings.PROJECT_NAME,
        description="High-performance, modular REST API to extract and display short drama movie contents, episodes, and stream URLs.",
        version=settings.VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json"
    )

    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials="*" not in settings.CORS_ORIGINS,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Mount API routers (both /api and /api/v1 for compatibility)
    app.include_router(api_v1_router, prefix=settings.V1_PREFIX)
    app.include_router(api_v1_router, prefix=settings.API_PREFIX)

    @app.get("/", tags=["Health"])
    async def root():
        return {
            "name": settings.PROJECT_NAME,
            "version": settings.VERSION,
            "status": "online",
            "docs": "/docs",
            "endpoints": [
                f"{settings.API_PREFIX}/movie/content",
                f"{settings.API_PREFIX}/movie/supported-platforms",
                f"{settings.API_PREFIX}/movie/detect",
                f"{settings.API_PREFIX}/browse"
            ]
        }

    @app.get("/health", tags=["Health"])
    async def health():
        return {
            "status": "healthy",
            "timestamp": datetime.now().isoformat()
        }

    return app

app = create_app()
