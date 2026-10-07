from typing import List, Optional
from pydantic import BaseModel, HttpUrl

class EpisodeItem(BaseModel):
    episode_number: int
    title: str
    stream_url: Optional[str] = None
    thumbnail: Optional[str] = None
    duration: Optional[int] = None
    quality: Optional[str] = None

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
