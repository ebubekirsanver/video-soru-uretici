"""Uygulama ekranının uç noktalarında (setler ve videolar) ortak denetimler."""

import logging
import sqlite3

from fastapi import HTTPException

from app.config import get_settings
from app.services import store
from app.services.protected_videos import ProtectedListUnavailable, protected_video_ids
from app.services.transcript_cache import read_cached
from app.services.youtube import InvalidYouTubeUrl, extract_video_id

logger = logging.getLogger(__name__)

PROTECTED_MESSAGE = "Bu video ana deney listesinde. Ana deney bitmeden bu ekranda soru üretilemez."
LIST_UNAVAILABLE_MESSAGE = "Ana deney listesi okunamadı; bu ekranda soru üretimi kapalı."


def check_not_protected(url: str) -> str:
    """Video kimliğini döndürür. Ana deney videosunda 409, liste okunamıyorsa 503; model çağrısından önce kullanılır."""
    try:
        video_id = extract_video_id(url)
    except InvalidYouTubeUrl as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        protected = protected_video_ids()
    except ProtectedListUnavailable as exc:
        logger.warning("Ana deney video listesi okunamadı, üretim reddedildi: %s", exc)
        raise HTTPException(status_code=503, detail=LIST_UNAVAILABLE_MESSAGE) from exc
    if video_id in protected:
        raise HTTPException(status_code=409, detail=PROTECTED_MESSAGE)
    return video_id


def ensure_database() -> None:
    """Ücretli çağrıdan önce: kayıt dosyası açılamıyorsa üretim yapılmaz."""
    try:
        store.ensure_ready()
    except (sqlite3.Error, OSError) as exc:
        logger.error("Uygulama veritabanı açılamadı: %s", exc)
        raise HTTPException(status_code=500, detail="Kayıt dosyası açılamadı; model çağrılmadı.") from exc


def transcript_end(video_id: str) -> float | None:
    """Süre olarak önbellekteki transkriptin bitişi.

    Altyazının bitişi videonun bitişi olmayabilir (ör. sonda konuşma olmayan bölüm). Önbellek kapalıysa None.
    """
    settings = get_settings()
    if not settings.transcript_cache:
        return None
    transcript = read_cached(video_id, settings.transcript_language_list)
    return (transcript.duration_seconds or None) if transcript else None
