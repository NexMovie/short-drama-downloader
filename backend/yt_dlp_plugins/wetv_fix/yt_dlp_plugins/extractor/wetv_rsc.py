"""yt-dlp extractor plugin for WeTV Next.js App Router (RSC) pages."""

import json
import re

from yt_dlp.extractor.tencent import WeTvBaseIE, WeTvEpisodeIE, WeTvSeriesIE
from yt_dlp.utils import int_or_none, traverse_obj


def _extract_rsc_player_props(webpage: str) -> dict | None:
    """Extract the player props dict from Next.js App Router self.__next_f chunks."""
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', webpage, re.S)
    if not chunks:
        return None
    decoded_parts = []
    for chunk in chunks:
        try:
            decoded_parts.append(json.loads(f'"{chunk}"'))
        except json.JSONDecodeError:
            continue
    decoded = ''.join(decoded_parts)
    match = re.search(r'\{"locale":"[^"]+","cid":"[^"]*"', decoded)
    if not match:
        return None
    try:
        props, _ = json.JSONDecoder().raw_decode(decoded, match.start())
        return props if isinstance(props, dict) else None
    except json.JSONDecodeError:
        return None


def _wetv_get_webpage_metadata(self, webpage, video_id):
    nextjs_data = self._search_nextjs_data(webpage, video_id, default=None)
    if nextjs_data:
        legacy = self._parse_json(
            traverse_obj(nextjs_data, ('props', 'pageProps', 'data')),
            video_id,
            fatal=False,
        )
        if legacy:
            return legacy

    props = _extract_rsc_player_props(webpage)
    if props:
        episodes = props.get('episodes') or []
        return {
            'coverInfo': props.get('album') or {},
            'videoInfo': props.get('video') or {},
            'videoList': [
                {'vid': ep['id'], **ep}
                for ep in episodes
                if isinstance(ep, dict) and ep.get('id')
            ],
        }
    return {}


def _wetv_extract_episode(self, url):
    video_id, series_id = self._match_valid_url(url).group('id', 'series_id')
    webpage = self._download_webpage(url, video_id)
    webpage_metadata = self._get_webpage_metadata(webpage, video_id) or {}

    formats, subtitles = self._extract_all_video_formats_and_subtitles(url, video_id, series_id)
    raw_title = (
        traverse_obj(webpage_metadata, ('videoInfo', 'title'))
        or traverse_obj(webpage_metadata, ('coverInfo', 'title'))
        or self._og_search_title(webpage, default=None)
    )
    return {
        'id': video_id,
        'title': self._get_clean_title(raw_title) or video_id,
        'description': (
            traverse_obj(webpage_metadata, ('coverInfo', 'description'))
            or self._og_search_description(webpage, default=None)
        ),
        'formats': formats,
        'subtitles': subtitles,
        'thumbnail': (
            traverse_obj(
                webpage_metadata,
                ('videoInfo', 'pic_1280_720'),
                ('videoInfo', 'pic_latest_hz'),
                ('videoInfo', 'pic_496_280'),
            )
            or self._og_search_thumbnail(webpage, default=None)
        ),
        'duration': int_or_none(traverse_obj(webpage_metadata, ('videoInfo', 'duration'))),
        'series': traverse_obj(webpage_metadata, ('coverInfo', 'title')),
        'episode_number': int_or_none(traverse_obj(webpage_metadata, ('videoInfo', 'episode'))),
    }


WeTvBaseIE._get_webpage_metadata = _wetv_get_webpage_metadata
WeTvBaseIE._extract_episode = _wetv_extract_episode


class WeTvRscEpisodeIE(WeTvEpisodeIE):
    IE_NAME = 'wetv:rsc:episode'
    _VALID_URL = (
        r'https?://(?:www\.)?wetv\.vip/(?:[^?#]+/)?play/'
        r'(?P<series_id>[A-Za-z0-9]+)(?:-[^/?#]+)?/(?P<id>[A-Za-z0-9]+)(?:-[^/?#]+)?'
    )


class WeTvRscSeriesIE(WeTvSeriesIE):
    IE_NAME = 'wetv:rsc:series'
    _VALID_URL = (
        r'https?://(?:www\.)?wetv\.vip/(?:[^?#]+/)?play/'
        r'(?P<id>[A-Za-z0-9]+)(?:-[^/?#]+)?/?(?:[?#]|$)'
    )
