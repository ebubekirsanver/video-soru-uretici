"""Arka plan işleri (Görev 48): arayüz özet ve soru üretimini buradan başlatır, durumu sorarak bekler.

Üretimin kendisi burada yazılmaz; create_video, create_detailed_summary ve create_set çağrılır. Paylaşım modunun
harcama sınırları da buradadır, çünkü o modda üretim yalnızca bu yoldan yapılabilir.
"""

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Annotated, Callable

from fastapi import APIRouter, Body, Depends, HTTPException

from app.config import get_settings
from app.routers import _load_transcript
from app.routers_common import check_not_protected, ensure_database
from app.routers_sets import create_set
from app.routers_videos import create_detailed_summary, create_video
from app.schemas import DetailedSummaryRequest, JobErrorOut, JobOut, QuestionsJobRequest, SetRequest, SummaryJobRequest, VideoRequest
from app.services import store
from app.services.embeddings import get_embedder_provider
from app.services.jobs import Job, JobError, JobKind, runner
from app.services.llm import LLMClient, get_llm, get_summary_llm
from app.services.metrics import scrub_secrets
from app.services.retrieval import get_index_provider
from app.share import DISABLED

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["işler"])

MAX_WAITING = 5
# Türkiye 2016'dan beri yıl boyu UTC+3; Windows'ta saat dilimi veritabanı gerektirmesin diye sabit
TURKEY = timezone(timedelta(hours=3))
QUOTA_MESSAGES: dict[JobKind, str] = {
    "summary": "Bugünlük özet hakkı doldu. Yarın yeniden deneyebilirsiniz.",
    "questions": "Bugünlük soru üretme hakkı doldu. Yarın yeniden deneyebilirsiniz.",
}
GENERIC_MESSAGES = {
    502: "Yapay zekâ servisinden geçerli bir yanıt alınamadı.",
    503: "Üretim şu an yapılamıyor. Bağlantıyı gönderen kişiye haber verin.",
}
# Kullanıcıya gösterilmeyecek ayrıntı: yerel yol, ayar dosyası, anahtar
_INTERNAL = re.compile(r"[A-Za-z]:[\\/]|\\\\|/(?:home|Users|tmp|var|usr|app)/|\.env|sk-|API_KEY", re.IGNORECASE)


def _now() -> datetime:
    return datetime.now(TURKEY)


def _today() -> str:
    return _now().date().isoformat()


def _quota(kind: JobKind) -> int:
    settings = get_settings()
    return settings.share_daily_summaries if kind == "summary" else settings.share_daily_sets


def public_detail(status_code: int, detail) -> str:
    """Hatanın kullanıcıya gidecek metni. Anahtarlar her zaman silinir; paylaşım modunda iç ayrıntı da gösterilmez."""
    text = scrub_secrets(str(detail), (get_settings().openai_api_key,))
    if not get_settings().share_mode:
        return text
    ours = status_code != 502 and (status_code != 503 or "YouTube" in text or "Ana deney" in text)
    if ours and not _INTERNAL.search(text):
        return text
    return GENERIC_MESSAGES.get(status_code, "Sunucuda beklenmeyen bir hata oluştu.")


def _admit(kind: JobKind) -> Callable[[list[Job]], None]:
    """Paylaşım modunda işi sıraya almadan önce: bekleyen iş sayısı ve günlük hak (sıradakiler de sayılır)."""

    def admit(active: list[Job]) -> None:
        if not get_settings().share_mode:
            return
        if sum(job.status == "queued" for job in active) >= MAX_WAITING:
            raise HTTPException(status_code=429, detail="Şu anda çok fazla iş bekliyor. Biraz sonra yeniden deneyin.")
        reserved = sum(job.kind == kind and not job.charged for job in active)
        if store.daily_usage(_today(), kind) + reserved >= _quota(kind):
            raise HTTPException(status_code=429, detail=QUOTA_MESSAGES[kind])

    return admit


def _check_and_charge(job: Job, url: str) -> None:
    """Paylaşım modunda model çağrısından hemen önce: video süresi, sonra günlük haktan düşme."""
    settings = get_settings()
    if not settings.share_mode:
        return
    if _load_transcript(url).duration_seconds > settings.share_max_minutes * 60:
        raise HTTPException(status_code=413, detail=f"Bu video çok uzun. Deneme sürümünde en çok {settings.share_max_minutes} dakikalık videolar kullanılabilir.")
    if not store.use_daily(_today(), job.kind, _quota(job.kind)):
        raise HTTPException(status_code=429, detail=QUOTA_MESSAGES[job.kind])
    job.charged = True


def _submit(kind: JobKind, video_id: str, url: str, generate: Callable[[], str | None]) -> Job:
    def run(job: Job) -> str | None:
        try:
            _check_and_charge(job, url)
            return generate()
        except HTTPException as exc:
            logger.warning("İş başarısız (%s, %s): HTTP %s", kind, video_id, exc.status_code)
            raise JobError(exc.status_code, public_detail(exc.status_code, exc.detail)) from exc

    return runner.submit(kind, video_id, run, _admit(kind))


def _out(job: Job) -> JobOut:
    error = JobErrorOut(status_code=job.error.status_code, detail=job.error.detail) if job.error else None
    return JobOut(job_id=job.id, kind=job.kind, video_id=job.video_id, status=job.status, result_id=job.result_id, error=error)


def _refuse_extras(body: QuestionsJobRequest) -> None:
    """Paylaşım modunda yalnızca arayüzün gönderdiği istek: ek model çağrısı ya da serbest konu metni kabul edilmez."""
    plain = SetRequest(url=body.url, context_mode=body.context_mode, count=6)
    if any(getattr(body, name) != getattr(plain, name) for name in SetRequest.model_fields):
        raise HTTPException(status_code=403, detail=DISABLED)


@router.post("", response_model=JobOut)
def create_job(
    body: Annotated[SummaryJobRequest | QuestionsJobRequest, Body(discriminator="kind")],
    summary_llm: LLMClient = Depends(get_summary_llm),
    llm: LLMClient = Depends(get_llm),
    index_provider=Depends(get_index_provider),
    embedder_provider=Depends(get_embedder_provider),
) -> JobOut:
    """İşi sıraya koyar ve hemen döner. Kayıtlı özet istenirse iş bitmiş olarak döner, model çağrılmaz."""
    video_id = check_not_protected(body.url)
    share_mode = get_settings().share_mode

    if isinstance(body, QuestionsJobRequest):
        if share_mode:
            _refuse_extras(body)
        ensure_database()
        # Yalnızca istekte verilen alanlar geçer: çalıştırma kaydı /api/sets ile aynı kalır
        request = SetRequest(**body.model_dump(exclude_unset=True, exclude={"kind"}))
        return _out(_submit("questions", video_id, body.url, lambda: create_set(request, llm, index_provider, embedder_provider).set_id))

    if share_mode and body.regenerate:
        raise HTTPException(status_code=403, detail=DISABLED)
    ensure_database()
    video = store.get_video(video_id)
    if body.detailed or body.regenerate:
        if video is None:
            raise HTTPException(status_code=404, detail="Bu video kayıtlı değil.")
        ready = bool(video["detailed_summary"]) and not body.regenerate
        options = DetailedSummaryRequest(regenerate=body.regenerate)

        def generate() -> str:
            return create_detailed_summary(video_id, options, summary_llm).video_id
    else:
        ready = bool(video) and bool(video["detailed_summary"] or video["summary"] is not None)

        def generate() -> str:
            return create_video(VideoRequest(url=body.url), summary_llm).video_id

    if ready:
        return _out(runner.add_done("summary", video_id, generate()))  # yalnızca kaydı okur, eksikse başlığı dener
    return _out(_submit("summary", video_id, body.url, generate))


@router.get("", response_model=list[JobOut])
def list_active_jobs(video_id: str) -> list[JobOut]:
    """Videonun süren işleri: sayfa yenilenince ya da başka bir cihazda iş yeniden bulunur."""
    return [_out(job) for job in runner.active(video_id)]


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: str) -> JobOut:
    job = runner.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Bu iş bulunamadı; sunucu yeniden başlamış olabilir.")
    return _out(job)
