from fastapi import APIRouter, Query, HTTPException
from typing import List
from app.schemas.browse import BrowseResponse, ShelfDetailResponse, ShelfItem, BrowseItem, BannerItem
from app.services.reelshort import ReelShortService
from app.services.movie_manager import movie_manager

router = APIRouter(prefix="/browse", tags=["Browse & Catalog"])
reelshort_service = ReelShortService()

@router.get("", response_model=BrowseResponse, summary="Browse drama shelves and banners")
async def get_browse_list(
    service: str = Query("ReelShort", description="Service name"),
    language: str = Query("English", description="Target language")
):
    """Browse catalog shelves, trending banners, and top short dramas."""
    svc = service.lower()
    if svc == "reelshort":
        return await reelshort_service.get_browse_list(language)
    
    # Generic browse provider from unified catalog
    movies = await movie_manager.get_all_movies(platform=svc)
    if not movies:
        return BrowseResponse(banners=[], shelves=[])

    banners = [
        BannerItem(
            id=m.id,
            title=m.title,
            image=m.thumbnail or "",
            description=m.description or "",
            views=m.views or "100K",
            likes=m.likes or "50K",
            url=m.url
        )
        for m in movies[:3] if m.thumbnail
    ]

    items = [
        BrowseItem(
            id=m.id,
            title=m.title,
            thumbnail=m.thumbnail or "",
            episodes=m.episodes_count or 0,
            description=m.description or "",
            url=m.url
        )
        for m in movies
    ]

    shelves = [
        ShelfItem(
            id="trending",
            name=f"{service} Popular Titles",
            items=items[:20]
        )
    ]

    if len(items) > 20:
        shelves.append(
            ShelfItem(
                id="more",
                name=f"{service} More Dramas",
                items=items[20:]
            )
        )

    return BrowseResponse(banners=banners, shelves=shelves)

@router.get("/services", response_model=List[str], summary="List browse services")
async def get_services():
    """List available catalog platforms."""
    return ["ReelShort", "ShortFlix", "DramaBox", "NetShort", "ShortMax", "GoodShort", "FlexTV"]

@router.get("/languages", response_model=List[str], summary="List supported languages")
async def get_languages():
    """List available catalog languages."""
    return [
        "English", "Indonesian", "Spanish", "Portuguese",
        "German", "French", "Filipino", "Thai",
        "Vietnamese", "Korean", "Japanese", "Malay", "Chinese"
    ]

@router.get("/shelf", response_model=ShelfDetailResponse, summary="Get shelf category details")
async def get_shelf_list(
    url: str = Query(..., description="Shelf category page URL"),
    service: str = Query("ReelShort", description="Service name"),
    page: int = Query(1, ge=1, description="Page number")
):
    """Paginate through all drama movies in a specific shelf category."""
    if service.lower() == "reelshort":
        return await reelshort_service.get_shelf_list(url, page)
    return ShelfDetailResponse(name="Collection", items=[], total=0)
