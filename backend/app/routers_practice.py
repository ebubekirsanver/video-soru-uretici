"""Öğrenci alıştırması: yalnızca onaylı sorular, yalnızca okuma.

Öğrencinin cevabı ve puanı sunucuya gelmez ve saklanmaz. Set kimliği yanıta konmaz: onu bilen onay ekranını açabilir.
"""

from fastapi import APIRouter, HTTPException

from app.schemas import PracticeResponse
from app.services import store

router = APIRouter(prefix="/api/practice", tags=["alıştırma"])


@router.get("/{token}", response_model=PracticeResponse)
def get_practice(token: str) -> PracticeResponse:
    """O anda onaylı sorular; onaylı soru kalmadıysa boş liste."""
    data = store.get_practice(token)
    if data is None:
        raise HTTPException(status_code=404, detail="Bu alıştırma bağlantısı geçerli değil.")
    return PracticeResponse(**data)
