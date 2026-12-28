"""Soru setleri ve öğretmen onayı (Aşama 13).

/api/questions'tan ayrıdır: o uç nokta hiçbir şey saklamaz ve ana deney betiği onu kullanır. Buradaki
uç nokta aynı üretim işlevini (get_questions) çağırır, sonucu uygulama veritabanına yazar.
Giriş sistemi yoktur; uygulama yalnızca yerel bilgisayarda çalışır.
"""

import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.routers import get_questions
from app.schemas import DecisionRequest, DecisionResponse, SetRequest, SetResponse, SetSummary
from app.services import store
from app.services.embeddings import get_embedder_provider
from app.services.llm import LLMClient, get_llm
from app.services.protected_videos import ProtectedListUnavailable, protected_video_ids
from app.services.retrieval import get_index_provider
from app.services.transcript_cache import read_cached
from app.services.youtube import InvalidYouTubeUrl, extract_video_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/sets", tags=["öğretmen onayı"])

PROTECTED_MESSAGE = "Bu video ana deney listesinde. Ana deney bitmeden bu ekranda soru üretilemez."
LIST_UNAVAILABLE_MESSAGE = "Ana deney listesi okunamadı; bu ekranda soru üretimi kapalı."
SET_NOT_FOUND = "Soru seti bulunamadı."


def _check_not_protected(url: str) -> None:
    """Ana deney videosunda 409, liste okunamıyorsa 503; ikisi de model çağrısından önce."""
    try:
        video_id = extract_video_id(url)
    except InvalidYouTubeUrl as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    try:
        protected = protected_video_ids()
    except ProtectedListUnavailable as exc:
        logger.warning("Ana deney video listesi okunamadı, soru üretimi reddedildi: %s", exc)
        raise HTTPException(status_code=503, detail=LIST_UNAVAILABLE_MESSAGE) from exc
    if video_id in protected:
        raise HTTPException(status_code=409, detail=PROTECTED_MESSAGE)


def _transcript_end(video_id: str) -> float | None:
    """Zaman çizgisi için süre: önbellekteki transkriptin bitişi.

    Altyazının bitişi videonun bitişi olmayabilir (ör. sonda konuşma olmayan bölüm). Önbellek kapalıysa None.
    """
    settings = get_settings()
    if not settings.transcript_cache:
        return None
    transcript = read_cached(video_id, settings.transcript_language_list)
    return (transcript.duration_seconds or None) if transcript else None


# response_model_exclude_unset: /api/questions gibi, destek kontrolü kapalıyken "support" alanları yanıtta yer almaz
@router.post("", response_model=SetResponse, response_model_exclude_unset=True)
def create_set(
    body: SetRequest,
    llm: LLMClient = Depends(get_llm),
    index_provider=Depends(get_index_provider),
    embedder_provider=Depends(get_embedder_provider),
) -> SetResponse:
    """/api/questions ile aynı biçimde soru üretir, saklar ve seti döndürür. Hiç soru çıkmadıysa saklamaz."""
    _check_not_protected(body.url)
    try:
        store.ensure_ready()
    except (sqlite3.Error, OSError) as exc:
        logger.error("Uygulama veritabanı açılamadı: %s", exc)
        raise HTTPException(status_code=500, detail="Soru kayıt dosyası açılamadı; soru üretilmedi.") from exc

    response = get_questions(body, llm, index_provider, embedder_provider)
    if not response.questions:
        return SetResponse(**response.model_dump(exclude_unset=True), set_id=None, created_at=None, duration_seconds=None)
    set_id = store.create_set(response, _transcript_end(response.video_id))
    return SetResponse(**store.get_set(set_id))


@router.get("", response_model=list[SetSummary])
def list_sets() -> list[SetSummary]:
    """Saklanan setler, yeniden eskiye."""
    return [SetSummary(**row) for row in store.list_sets()]


@router.get("/{set_id}", response_model=SetResponse, response_model_exclude_unset=True)
def get_set(set_id: str) -> SetResponse:
    data = store.get_set(set_id)
    if data is None:
        raise HTTPException(status_code=404, detail=SET_NOT_FOUND)
    return SetResponse(**data)


@router.post("/{set_id}/questions/{question_id}/decision", response_model=DecisionResponse)
def decide(set_id: str, question_id: str, body: DecisionRequest) -> DecisionResponse:
    """Öğretmen kararını ekler (eski kararlar silinmez) ve sorunun yeni durumunu döndürür."""
    state = store.add_decision(set_id, question_id, body.decision, body.reasons, body.note)
    if state is None:
        raise HTTPException(status_code=404, detail="Bu sette böyle bir soru yok.")
    return DecisionResponse(**state)
