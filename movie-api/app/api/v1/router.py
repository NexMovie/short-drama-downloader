from fastapi import APIRouter
from app.api.v1.endpoints.movie import router as movie_router
from app.api.v1.endpoints.browse import router as browse_router

api_v1_router = APIRouter()

api_v1_router.include_router(movie_router)
api_v1_router.include_router(browse_router)
