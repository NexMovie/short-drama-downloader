from fastapi import APIRouter, Query, HTTPException
from typing import List, Dict, Any
from services.video.reelshort_browse_service import ReelShortBrowseService

router = APIRouter(prefix="/api/browse", tags=["Browse"])

reelshort_browser = ReelShortBrowseService()

@router.get("")
async def get_browse_list(
    service: str = Query("ReelShort"),
    language: str = Query("English")
) -> Dict[str, Any]:
    if service.lower() == "reelshort":
        return await reelshort_browser.get_browse_list_cached(language)
    return {"shelves": [], "banners": []}

@router.get("/services")
async def get_services() -> List[str]:
    return ["ReelShort", "ShortFlix"]

@router.get("/languages")
async def get_languages() -> List[str]:
    return [
        "English", "Indonesian", "Spanish", "Portuguese",
        "German", "French", "Filipino", "Thai",
        "Vietnamese", "Korean", "Japanese", "Malay", "Chinese"
    ]

@router.get("/shelf")
async def get_shelf_list(
    url: str = Query(...),
    service: str = Query("ReelShort"),
    page: int = Query(1)
) -> Dict[str, Any]:
    if service.lower() == "reelshort":
        return await reelshort_browser.get_shelf_list_cached(url, page)
    return {"name": "Collection", "items": []}
