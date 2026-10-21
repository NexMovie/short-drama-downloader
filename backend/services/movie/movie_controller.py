from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from loguru import logger

from services.movie.movie_base import (
    MovieContentResponse,
    MovieContentRequest,
    PlatformInfo,
    MovieDownloadRequest,
    MovieDownloadResponse
)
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

@router.post("/download", response_model=MovieDownloadResponse, summary="Download video from URL")
async def download_movie_video(request: MovieDownloadRequest):
    """
    Download video or episode stream using yt-dlp/ffmpeg.
    Supports proxy configuration for geo-restricted platforms like Tencent Video.
    """
    try:
        res = await movie_service.download_video(
            url=request.url,
            output_dir=request.output_dir or "./downloads",
            filename=request.filename,
            proxy=request.proxy
        )
        return MovieDownloadResponse(
            success=res.get("success", False),
            message=res.get("message") or ("Download initiated/completed" if res.get("success") else "Download failed"),
            output_path=res.get("output_dir"),
            error=res.get("error"),
            requires_proxy=res.get("requires_proxy", False)
        )
    except Exception as e:
        logger.error(f"Error downloading video: {e}")
        return MovieDownloadResponse(
            success=False,
            message="Internal error during download",
            error=str(e),
            requires_proxy=False
        )
