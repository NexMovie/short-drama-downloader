from app.services.base import BaseMovieService
from app.services.shortflix import ShortFlixService
from app.services.reelshort import ReelShortService
from app.services.dramabox import DramaBoxService
from app.services.netshort import NetShortService
from app.services.shortmax import ShortMaxService
from app.services.goodshort import GoodShortService
from app.services.flextv import FlexTVService
from app.services.tencent import TencentService
from app.services.movie_manager import MovieManager, movie_manager

__all__ = [
    "BaseMovieService",
    "ShortFlixService",
    "ReelShortService",
    "DramaBoxService",
    "NetShortService",
    "ShortMaxService",
    "GoodShortService",
    "FlexTVService",
    "TencentService",
    "MovieManager",
    "movie_manager"
]
