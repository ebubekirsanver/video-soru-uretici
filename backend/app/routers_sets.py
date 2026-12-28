"""Soru setleri ve öğretmen onayı (Aşama 13).

/api/questions'tan ayrıdır: o uç nokta hiçbir şey saklamaz ve ana deney betiği onu kullanır. Buradaki
uç nokta aynı üretim işlevini (get_questions) çağırır, sonucu uygulama veritabanına yazar.
Giriş sistemi yoktur; uygulama yerel bilgisayarda çalışır (geçici paylaşım: app/share.py).
"""

from fastapi import APIRouter, Depends, HTTPException

from app.routers import get_questions
from app.routers_common import check_not_protected, ensure_database, transcript_end
from app.schemas import DecisionRequest, DecisionResponse, PracticeLink, SetRequest, SetResponse, SetSummary
from app.services import store
from app.services.embeddings import get_embedder_provider
from app.services.llm import LLMClient, get_llm
from app.services.retrieval import get_index_provider
from app.share import refuse_when_shared

router = APIRouter(prefix="/api/sets", tags=["öğretmen onayı"])

SET_NOT_FOUND = "Soru seti bulunamadı."


# response_model_exclude_unset: /api/questions gibi, destek kontrolü kapalıyken "support" alanları yanıtta yer almaz
@router.post("", response_model=SetResponse, response_model_exclude_unset=True, dependencies=[Depends(refuse_when_shared)])
def create_set(
    body: SetRequest,
    llm: LLMClient = Depends(get_llm),
    index_provider=Depends(get_index_provider),
    embedder_provider=Depends(get_embedder_provider),
) -> SetResponse:
    """/api/questions ile aynı biçimde soru üretir, saklar ve seti döndürür. Hiç soru çıkmadıysa saklamaz."""
    check_not_protected(body.url)
    ensure_database()

    response = get_questions(body, llm, index_provider, embedder_provider)
    if not response.questions:
        saved = {name: None for name in ("set_id", "created_at", "title", "practice_token", "duration_seconds")}
        return SetResponse(**response.model_dump(exclude_unset=True), **saved)
    set_id = store.create_set(response, transcript_end(response.video_id))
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


@router.post("/{set_id}/practice", response_model=PracticeLink)
def create_practice(set_id: str) -> PracticeLink:
    """Öğrenci alıştırmasının kodunu üretir; kod varsa aynısını döndürür."""
    try:
        token = store.practice_token(set_id)
    except store.NoApprovedQuestion as exc:
        raise HTTPException(status_code=409, detail="Bu sette onaylı soru yok; önce en az bir soruyu onaylayın.") from exc
    if token is None:
        raise HTTPException(status_code=404, detail=SET_NOT_FOUND)
    return PracticeLink(practice_token=token)
