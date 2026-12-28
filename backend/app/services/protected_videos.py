"""Ana deney videoları: uygulama ekranından bu videolara soru üretilmez (Aşama 13).

Gerekçe: ana deney sorularını üretimden önce görmek kör değerlendirmeyi zayıflatır. Liste, video seçiminin
sonucundan (docs/bulgular/video-secimi/secim.json) okunur: seçilen 12 video ve alanlardaki yedek videolar.
"""

import json
from pathlib import Path

from app.config import BACKEND_DIR

SELECTION_FILE = BACKEND_DIR.parent / "docs" / "bulgular" / "video-secimi" / "secim.json"


class ProtectedListUnavailable(Exception):
    """Liste okunamadı; hangi videonun korunduğu bilinmiyor."""


def protected_video_ids(path: Path | None = None) -> set[str]:
    try:
        data = json.loads(Path(path or SELECTION_FILE).read_text(encoding="utf-8"))
        selected = set(data["videos"])
        reserves = {row["video_id"] for field in data["alanlar"].values() for row in field["siralama"] if row.get("rol") == "yedek"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ProtectedListUnavailable(f"{type(exc).__name__}: {exc}") from exc
    if not selected:
        raise ProtectedListUnavailable("listede seçilmiş video yok")
    return selected | reserves
