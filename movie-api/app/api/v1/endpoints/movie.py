from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from loguru import logger
from app.schemas.movie import (
    MovieContentResponse,
    MovieContentRequest,
    PlatformInfo,
    DetectPlatformResponse,
    MovieListResponse,
    TrendingResponse,
    GenreListResponse
)
from app.services.movie_manager import movie_manager

router = APIRouter(prefix="/movie", tags=["Movie & Drama Content"])

# ==================== MOVIE CONTENT BY URL ====================

@router.post("/content", response_model=MovieContentResponse, summary="Show movie content by URL (POST)")
async def get_movie_content_post(request: MovieContentRequest):
    """
    Extract complete drama/movie content including:
    - Title, synopsis, and cover poster
    - Total episodes count
    - Full list of episodes with direct HLS (.m3u8) streaming URLs and thumbnails
    
    Supports: ShortFlix, ReelShort (auto-detected).
    """
    try:
        return await movie_manager.get_movie_content(request.url)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Error fetching movie content: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch movie content: {str(e)}")

@router.get("/content", response_model=MovieContentResponse, summary="Show movie content by URL (GET)")
async def get_movie_content_get(
    url: str = Query(..., description="The drama or movie URL"),
    episode: Optional[int] = Query(None, ge=1, description="Resolve a fresh stream for this episode number"),
):
    """
    Extract complete drama/movie content via query string parameter.
    """
    try:
        return await movie_manager.get_movie_content(url, episode=episode)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Error fetching movie content: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch movie content: {str(e)}")

# ==================== TRENDING & LISTING ====================

@router.get("/trending", response_model=TrendingResponse, summary="Get trending / popular dramas")
async def get_trending(
    limit: int = Query(15, ge=1, le=50, description="Max trending items to return"),
    platform: Optional[str] = Query(None, description="Filter by platform: 'reelshort', 'shortflix', or null for all")
):
    """
    Get top trending and popular short drama movies across platforms.
    """
    try:
        return await movie_manager.get_trending(limit=limit, platform=platform)
    except Exception as e:
        logger.error(f"Error fetching trending movies: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/list", response_model=MovieListResponse, summary="List movies with pagination & filters")
@router.get("/listing", response_model=MovieListResponse, include_in_schema=False)
async def get_movie_list(
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    genre: Optional[str] = Query(None, description="Filter by genre, e.g. CEO, Werewolf, Romance, Mafia"),
    platform: Optional[str] = Query(None, description="Filter by platform: 'reelshort', 'shortflix'"),
    search: Optional[str] = Query(None, description="Search keyword in title or description")
):
    """
    Browse paginated drama movies with flexible filtering:
    - Filter by **genre** (e.g. CEO, Billionaire, Romance, Werewolf, Alpha, Mafia, Revenge)
    - Filter by **platform** (ReelShort, ShortFlix)
    - Search by keyword
    """
    try:
        return await movie_manager.get_listing(
            page=page,
            limit=limit,
            genre=genre,
            platform=platform,
            search=search
        )
    except Exception as e:
        logger.error(f"Error fetching movie listing: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== GENRES ====================

@router.get("/genres", response_model=GenreListResponse, summary="List available genres with movie counts")
async def get_genres(
    platform: Optional[str] = Query(None, description="Optional platform filter: 'reelshort', 'shortflix'")
):
    """
    List all available genres and categories with movie count per genre.
    """
    try:
        return await movie_manager.get_genres(platform=platform)
    except Exception as e:
        logger.error(f"Error fetching genres: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/genres/{genre_slug}", response_model=MovieListResponse, summary="Get movies by specific genre")
async def get_movies_by_genre(
    genre_slug: str,
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    platform: Optional[str] = Query(None, description="Optional platform filter")
):
    """
    Convenient shortcut endpoint to retrieve all movies under a specific genre slug.
    Example slugs: `ceo`, `billionaire`, `werewolf`, `romance`, `mafia`, `revenge`, `hidden-identity`.
    """
    try:
        return await movie_manager.get_listing(
            page=page,
            limit=limit,
            genre=genre_slug,
            platform=platform
        )
    except Exception as e:
        logger.error(f"Error fetching movies for genre {genre_slug}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# ==================== PLATFORMS & DETECTION ====================

@router.get("/supported-platforms", response_model=List[PlatformInfo], summary="List supported platforms")
async def get_supported_platforms():
    """List platforms supported by this API along with example URLs."""
    return movie_manager.get_supported_platforms()

@router.get("/detect", response_model=DetectPlatformResponse, summary="Detect platform from URL")
async def detect_platform(url: str = Query(..., description="Target URL")):
    """Test URL and return detected platform name."""
    platform = movie_manager.detect_platform(url)
    return DetectPlatformResponse(
        url=url,
        platform=platform,
        supported=platform != "unknown"
    )
