from typing import List, Optional
from pydantic import BaseModel, Field

class BrowseItem(BaseModel):
    id: str = Field(..., description="Unique drama/book ID")
    title: str = Field(..., description="Drama title")
    thumbnail: str = Field(..., description="Poster image URL")
    episodes: Optional[int] = Field(0, description="Number of episodes")
    description: Optional[str] = Field("", description="Short synopsis")
    url: Optional[str] = Field(None, description="Direct page URL")
    views: Optional[str] = Field(None, description="View count formatted")
    likes: Optional[str] = Field(None, description="Like count formatted")

class BannerItem(BaseModel):
    id: str
    title: str
    image: str
    description: Optional[str] = ""
    url: Optional[str] = None
    views: Optional[str] = None
    likes: Optional[str] = None

class ShelfItem(BaseModel):
    id: Optional[str] = None
    name: str
    items: List[BrowseItem] = Field(default_factory=list)
    more_url: Optional[str] = None

class BrowseResponse(BaseModel):
    banners: List[BannerItem] = Field(default_factory=list)
    shelves: List[ShelfItem] = Field(default_factory=list)

class ShelfDetailResponse(BaseModel):
    name: str
    items: List[BrowseItem] = Field(default_factory=list)
    total: int = 0
