"""Video kaydı: ayrıntılı özet bir kez üretilir, sonra veritabanından okunur (Aşama 12-13).

/api/summary'den ayrıdır: o uç nokta eski biçimli özeti üretir, hiçbir şey saklamaz ve davranışı değişmez.
Eski biçimli özeti olan videolarda ayrıntılı özet yalnızca istenince (POST .../summary) çıkarılır.
"""

from threading import Lock

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.routers import _load_transcript
from app.routers_common import check_not_protected, ensure_database, transcript_end
from app.schemas import DetailedSummary, DetailedSummaryRequest, VideoRequest, VideoResponse, VideoSummary
from app.services import store
from app.services.detailed_summary import MAX_TOKENS, PROMPT_VERSION, build_summary
from app.services.llm import LLMClient, LLMError, LLMNotConfigured, get_llm
from app.services.metrics import RunMetrics, error_record
from app.services.runs import save_run
from app.services.text_clean import clean_transcript
from app.services.video_title import fetch_title

router = APIRouter(prefix="/api/videos", tags=["video"])

VIDEO_NOT_FOUND = "Bu video kayıtlı değil."
# Üretim sürerken gelen ikinci istek (ör. tarayıcıda zaman aşımından sonra) aynı özeti yeniden ödetmesin
_generating = Lock()
_finished: dict[str, int] = {}  # video başına biten üretim sayısı


def _generate(url: str, video_id: str, endpoint: str, llm: LLMClient, regenerate: bool) -> DetailedSummary:
    """Ayrıntılı özeti üretir ve çalıştırma kaydını yazar (hatalı istekte de)."""
    m = RunMetrics()
    record = {"prompt_version": PROMPT_VERSION, "max_tokens": MAX_TOKENS, "regenerate": regenerate}
    body = VideoRequest(url=url)
    try:
        with m.stage("transcript_fetch"):
            raw = _load_transcript(url, m)
        with m.stage("clean"):
            transcript = clean_transcript(raw)
            if not transcript.segments:
                raise HTTPException(status_code=404, detail="Temizlikten sonra özetlenecek transkript kalmadı.")
        try:
            summary = build_summary(transcript, llm.model, m.stage, lambda purpose, item: m.track(llm, purpose, item), record)
        except LLMNotConfigured as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    except HTTPException as exc:
        # Özet aşamalarının adı, o aşamadaki çağrının amacıyla aynıdır; daha önceki hatada (transkript) amaç kullanılmaz
        purpose = m.failed_stage if m.failed_stage in ("summary_organize", "summary_write") else "summary_extract"
        error = error_record(exc.status_code, exc.detail, m, purpose, known_secrets=(get_settings().openai_api_key,),
                             kind=getattr(exc, "run_kind", None))
        save_run("detailed-summary", video_id, body, None, metrics=m.as_dict(), error=error, detailed_summary=record, endpoint=endpoint)
        raise
    save_run("detailed-summary", video_id, body, summary, metrics=m.as_dict(), detailed_summary=record, endpoint=endpoint)
    return summary


def _ensure_detailed(url: str, video_id: str, endpoint: str, llm: LLMClient, keep_old: bool = False, regenerate: bool = False) -> None:
    """Ayrıntılı özet yoksa üretip saklar.

    `keep_old`: eski biçimli özet varsa o yeterlidir, üretim yapılmaz.
    `regenerate`: kayıtlı özet olsa da üretir; eskisinin yerine ancak üretim başarıyla bitince geçer.
    """
    seen = _finished.get(video_id, 0)

    def ready() -> bool:
        if regenerate:
            return _finished.get(video_id, 0) != seen  # beklerken başka bir istek yeni özeti üretti
        video = store.get_video(video_id)
        return bool(video) and bool(video["detailed_summary"] or (keep_old and video["summary"] is not None))

    if ready():
        return  # kayıtlı özet, başka bir videonun üretimini beklemeden açılır
    with _generating:
        if ready():
            return
        summary = _generate(url, video_id, endpoint, llm, regenerate)
        store.save_detailed_summary(video_id, summary, PROMPT_VERSION, transcript_end(video_id))
        _finished[video_id] = _finished.get(video_id, 0) + 1


@router.post("", response_model=VideoResponse)
def create_video(body: VideoRequest, llm: LLMClient = Depends(get_llm)) -> VideoResponse:
    """Kayıtlı özeti (eski ya da ayrıntılı) döndürür; yoksa ayrıntılı özet üretip saklar.

    Başlık boşsa her seferinde yeniden denenir.
    """
    video_id = check_not_protected(body.url)
    ensure_database()
    _ensure_detailed(body.url, video_id, "/api/videos", llm, keep_old=True)
    if store.get_video(video_id)["title"] is None:
        title = fetch_title(video_id)
        if title:
            store.save_title(video_id, title)
    return VideoResponse(**store.get_video(video_id))


@router.post("/{video_id}/summary", response_model=VideoResponse)
def create_detailed_summary(
    video_id: str, body: DetailedSummaryRequest = DetailedSummaryRequest(), llm: LLMClient = Depends(get_llm)
) -> VideoResponse:
    """Kayıtlı videonun ayrıntılı özetini üretir; varsa ve `regenerate` istenmediyse model çağırmadan döndürür.

    Üretim başarısızsa eski özet yerinde kalır.
    """
    video_id = check_not_protected(video_id)
    ensure_database()
    if store.get_video(video_id) is None:
        raise HTTPException(status_code=404, detail=VIDEO_NOT_FOUND)
    url = f"https://www.youtube.com/watch?v={video_id}"
    _ensure_detailed(url, video_id, "/api/videos/{video_id}/summary", llm, regenerate=body.regenerate)
    return VideoResponse(**store.get_video(video_id))


@router.get("", response_model=list[VideoSummary])
def list_videos() -> list[VideoSummary]:
    """Kayıtlı videolar; en son işlem yapılan üstte."""
    return [VideoSummary(**row) for row in store.list_videos()]


@router.get("/{video_id}", response_model=VideoResponse)
def get_video(video_id: str) -> VideoResponse:
    data = store.get_video(video_id)
    if data is None:
        raise HTTPException(status_code=404, detail=VIDEO_NOT_FOUND)
    return VideoResponse(**data)
