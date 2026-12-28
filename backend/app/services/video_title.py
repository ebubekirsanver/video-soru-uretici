"""Video başlığı: YouTube oEmbed (API anahtarı istemez). Başlık alınamazsa istek bozulmaz."""

import logging

import httpx

logger = logging.getLogger(__name__)

OEMBED_URL = "https://www.youtube.com/oembed"
TIMEOUT_SECONDS = 4.0


def fetch_title(video_id: str) -> str | None:
    params = {"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"}
    try:
        response = httpx.get(OEMBED_URL, params=params, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        title = response.json()["title"]
        return " ".join(title.split())[:300] or None
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        logger.warning("Video başlığı alınamadı (%s): %s", video_id, type(exc).__name__)
        return None
