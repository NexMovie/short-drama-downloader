from typing import List, Optional
from pydantic import BaseModel, Field

class EpisodeItem(BaseModel):
    episode_number: int = Field(..., description="Episode serial/index number (1-based)")
    title: str = Field(..., description="Episode display title")
    stream_url: Optional[str] = Field(None, description="Direct HLS (.m3u8) or MP4 streaming URL")
    thumbnail: Optional[str] = Field(None, description="Episode preview thumbnail image URL")
    duration: Optional[int] = Field(None, description="Duration in seconds (if available)")
    quality: Optional[str] = Field(None, description="Stream quality resolution, e.g. 1080p, 720p")
    page_url: Optional[str] = Field(None, description="Episode web page URL (usable by yt-dlp when stream_url is unavailable)")

class MovieContentResponse(BaseModel):
    platform: str = Field(..., description="Source platform name ('shortflix' | 'reelshort')")
    title: str = Field(..., description="Drama / movie title")
    slug: Optional[str] = Field(None, description="Drama URL slug identifier")
    description: Optional[str] = Field(None, description="Synopsis or plot overview")
    poster: Optional[str] = Field(None, description="Cover poster / banner image URL")
    total_episodes: int = Field(..., description="Total number of episodes")
    source_url: str = Field(..., description="Original requested URL")
    episodes: List[EpisodeItem] = Field(default_factory=list, description="List of episodes with streams")

class MovieContentRequest(BaseModel):
    url: str = Field(..., description="Short drama or movie page URL to scrape")

class PlatformInfo(BaseModel):
    id: str = Field(..., description="Unique platform identifier")
    name: str = Field(..., description="Human-readable platform name")
    example_url: str = Field(..., description="Example drama URL from this platform")

class DetectPlatformResponse(BaseModel):
    url: str
    platform: str
    supported: bool

# ==================== LISTING, TRENDING & GENRES ====================

class MovieListItem(BaseModel):
    id: str = Field(..., description="Unique drama ID")
    title: str = Field(..., description="Drama title")
    slug: Optional[str] = Field(None, description="Drama URL slug")
    platform: str = Field(..., description="Source platform name ('shortflix' | 'reelshort')")
    thumbnail: Optional[str] = Field(None, description="Poster / cover image URL")
    episodes_count: Optional[int] = Field(0, description="Total episode count")
    description: Optional[str] = Field("", description="Short synopsis")
    genres: List[str] = Field(default_factory=list, description="Genres/tags (e.g. CEO, Werewolf, Romance)")
    url: str = Field(..., description="Full URL to the drama")
    views: Optional[str] = Field(None, description="Formatted view count")
    likes: Optional[str] = Field(None, description="Formatted like count")
    is_trending: Optional[bool] = Field(False, description="Flag indicating trending status")

class MovieListResponse(BaseModel):
    total: int = Field(..., description="Total items available matching filter")
    page: int = Field(1, description="Current page number")
    limit: int = Field(20, description="Items per page")
    total_pages: int = Field(1, description="Total number of pages")
    genre: Optional[str] = Field(None, description="Filter genre applied")
    platform: Optional[str] = Field(None, description="Filter platform applied")
    items: List[MovieListItem] = Field(default_factory=list, description="List of movie items")

class GenreItem(BaseModel):
    name: str = Field(..., description="Display genre name (e.g. CEO, Werewolf, Romance)")
    slug: str = Field(..., description="URL-friendly slug (e.g. ceo, werewolf, romance)")
    count: int = Field(0, description="Number of dramas in this genre")
    platforms: List[str] = Field(default_factory=list, description="Platforms having this genre")

class GenreListResponse(BaseModel):
    total: int
    genres: List[GenreItem]

class TrendingResponse(BaseModel):
    total: int
    platform: Optional[str] = None
    items: List[MovieListItem] = Field(default_factory=list)
