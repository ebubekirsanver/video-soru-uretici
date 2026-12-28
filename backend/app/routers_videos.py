"""Video kaydı: özet bir kez üretilir, sonra veritabanından okunur (Aşama 12-13).

/api/summary'den ayrıdır: o uç nokta hiçbir şey saklamaz ve davranışı değişmez.
"""

from fastapi import APIRouter, Depends, HTTPException

from app.routers import get_summary
from app.routers_common import check_not_protected, ensure_database, transcript_end
from app.schemas import SummaryRequest, VideoRequest, VideoResponse, VideoSummary
from app.services import store
from app.services.llm import LLMClient, get_llm
from app.services.video_title import fetch_title

router = APIRouter(prefix="/api/videos", tags=["video"])


@router.post("", response_model=VideoResponse)
def create_video(body: VideoRequest, llm: LLMClient = Depends(get_llm)) -> VideoResponse:
    """Kayıtlı özeti döndürür; yoksa özeti çıkarıp saklar. Başlık boşsa her seferinde yeniden denenir."""
    video_id = check_not_protected(body.url)
    ensure_database()
    video = store.get_video(video_id)
    if video is None or video["summary"] is None:
        summary = get_summary(SummaryRequest(url=body.url), llm)
        store.save_summary(summary, transcript_end(video_id))
    if video is None or video["title"] is None:
        title = fetch_title(video_id)
        if title:
            store.save_title(video_id, title)
    return VideoResponse(**store.get_video(video_id))


@router.get("", response_model=list[VideoSummary])
def list_videos() -> list[VideoSummary]:
    """Kayıtlı videolar; en son işlem yapılan üstte."""
    return [VideoSummary(**row) for row in store.list_videos()]


@router.get("/{video_id}", response_model=VideoResponse)
def get_video(video_id: str) -> VideoResponse:
    data = store.get_video(video_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Bu video kayıtlı değil.")
    return VideoResponse(**data)
