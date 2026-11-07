from typing import List, Optional
from pydantic import BaseModel, HttpUrl

class EpisodeItem(BaseModel):
    episode_number: int
    title: str
    stream_url: Optional[str] = None
    thumbnail: Optional[str] = None
    duration: Optional[int] = None
    quality: Optional[str] = None
    page_url: Optional[str] = None

class MovieContentResponse(BaseModel):
    platform: str
    title: str
    slug: Optional[str] = None
    description: Optional[str] = None
    poster: Optional[str] = None
    total_episodes: int
    source_url: str
    episodes: List[EpisodeItem] = []

class MovieContentRequest(BaseModel):
    url: str

class PlatformInfo(BaseModel):
    id: str
    name: str
    example_url: str

class MovieDownloadRequest(BaseModel):
    url: str
    output_dir: Optional[str] = "./downloads"
    proxy: Optional[str] = None
    filename: Optional[str] = None

class MovieDownloadResponse(BaseModel):
    success: bool
    message: str
    output_path: Optional[str] = None
    error: Optional[str] = None
    requires_proxy: Optional[bool] = False
