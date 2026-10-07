from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from loguru import logger

from services.movie.movie_base import MovieContentResponse, MovieContentRequest, PlatformInfo
from services.movie.movie_service import MovieService

router = APIRouter(prefix="/api/movie", tags=["Movie Content"])
movie_service = MovieService()

@router.post("/content", response_model=MovieContentResponse, summary="Show movie content by URL (POST)")
async def get_movie_content_post(request: MovieContentRequest):
    """
    Get full movie/drama content including title, description, cover poster,
    total episode count, and list of all episodes with streaming/m3u8 links.
    Auto-detects platform (ShortFlix, ReelShort).
    """
    try:
        content = await movie_service.get_movie_content(request.url)
        return content
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Error fetching movie content: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch movie content: {str(e)}")

@router.get("/content", response_model=MovieContentResponse, summary="Show movie content by URL (GET)")
async def get_movie_content_get(
    url: str = Query(..., description="The drama or movie URL from ShortFlix or ReelShort"),
    episode: Optional[int] = Query(None, ge=1, description="Resolve a fresh stream for this episode number"),
):
    """
    Get full movie/drama content including title, description, cover poster,
    total episode count, and list of all episodes with streaming/m3u8 links.
    Auto-detects platform (ShortFlix, ReelShort).
    """
    try:
        content = await movie_service.get_movie_content(url, episode=episode)
        return content
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Error fetching movie content: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch movie content: {str(e)}")

@router.get("/supported-platforms", response_model=List[PlatformInfo], summary="List supported platforms")
async def get_supported_platforms():
    """List all supported drama platforms"""
    return movie_service.get_supported_platforms()

@router.get("/detect", summary="Detect movie platform from URL")
async def detect_platform(url: str = Query(..., description="Movie URL to test")):
    """Test URL and return detected platform name"""
    platform = movie_service.detect_platform(url)
    return {
        "url": url,
        "platform": platform,
        "supported": platform != "unknown"
    }
