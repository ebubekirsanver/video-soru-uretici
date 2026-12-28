"""Paylaşım modu (Görev 48): davet kodu, erişim çerezi ve dışarıya açık yolların denetimi.

SHARE_MODE kapalıyken buradaki hiçbir denetim çalışmaz. Kalıcı bir giriş sistemi değildir: bağlantıyı bilen herkes
aynı yetkiyle girer. Başlatma: depo kökündeki paylas.ps1; sınırlar ve riskler: docs/paylasim.md.
"""

import hashlib
import hmac
import re
import secrets
import time

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.config import get_settings

COOKIE_NAME = "paylasim"
COOKIE_SECONDS = 7 * 24 * 3600
MIN_CODE_LENGTH = 22  # base64url ile 128 bit
NO_ACCESS = "Bu sayfayı açmak için size gönderilen davet bağlantısını kullanın."
DISABLED = "Bu özellik deneme sürümünde kapalı."

# Çerezsiz açılanlar; öğrenci alıştırması yalnızca okur ve kodu tahmin edilemez
_OPEN = {("GET", "/health"), ("POST", "/api/access")}
_PRACTICE = re.compile(r"/api/practice/[^/]+")
# Çerezle bile yalnızca bunlar açılır. Next.js de yalnızca bunları aktarır (frontend/next.config.ts); bu ikinci kilittir
_ALLOWED = ("/health", "/api/access", "/api/jobs", "/api/videos", "/api/sets", "/api/practice")
# Next.js'in aktardığı yanıtlara kendi başlıkları eklenmez; API yanıtlarına burada eklenir
_HEADERS = [(b"x-robots-tag", b"noindex, nofollow"), (b"x-content-type-options", b"nosniff"), (b"cache-control", b"no-store")]

router = APIRouter(prefix="/api/access", tags=["paylaşım"])


class ShareConfigError(RuntimeError):
    """Paylaşım modu açık ama davet kodu yok ya da kısa; sunucu başlatılmaz."""


def check_config() -> None:
    settings = get_settings()
    if settings.share_mode and len(settings.share_code) < MIN_CODE_LENGTH:
        raise ShareConfigError(f"SHARE_MODE açık ama SHARE_CODE boş ya da {MIN_CODE_LENGTH} karakterden kısa. paylas.ps1 ile başlatın.")


def _usable_code() -> bytes | None:
    code = get_settings().share_code
    return code.encode() if len(code) >= MIN_CODE_LENGTH else None


def _signature(code: bytes, expires: str) -> str:
    return hmac.new(code, f"paylasim-cerezi:{expires}".encode(), hashlib.sha256).hexdigest()


def make_cookie(now: float | None = None) -> str:
    """Bitiş zamanı ve kodla imzası; kodun kendisi çerezde yoktur, kod değişince imza tutmaz."""
    expires = str(int((time.time() if now is None else now) + COOKIE_SECONDS))
    return f"{expires}.{_signature(_usable_code(), expires)}"


def valid_cookie(value: str | None) -> bool:
    code = _usable_code()
    if not value or code is None:
        return False
    expires, _, signature = value.partition(".")
    if not secrets.compare_digest(signature.encode(), _signature(code, expires).encode()):
        return False
    return int(expires) > time.time()  # imza tuttuğu için sayıyı biz yazdık


class ShareGate:
    """Paylaşım modunda her istekten önce yolu ve çerezi denetler."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not get_settings().share_mode:
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), *_HEADERS]
            await send(message)

        await (self._refusal(Request(scope)) or self.app)(scope, receive, send_with_headers)

    @staticmethod
    def _refusal(request: Request) -> JSONResponse | None:
        path = request.scope["path"]
        if (request.method, path) in _OPEN or (request.method == "GET" and _PRACTICE.fullmatch(path)):
            return None
        if not valid_cookie(request.cookies.get(COOKIE_NAME)):
            return JSONResponse({"detail": NO_ACCESS}, status_code=401)
        if not any(path == p or path.startswith(p + "/") for p in _ALLOWED):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        return None


def refuse_when_shared() -> None:
    """Doğrudan üretim uç noktaları: paylaşım modunda sınırlar atlanmasın diye üretim yalnızca /api/jobs ile yapılır."""
    if get_settings().share_mode:
        raise HTTPException(status_code=403, detail=DISABLED)


class AccessRequest(BaseModel):
    code: str = Field(max_length=200)


@router.post("")
def open_access(body: AccessRequest, request: Request, response: Response) -> dict[str, str]:
    """Davet kodu doğruysa 7 günlük erişim çerezi verir."""
    if not get_settings().share_mode:
        raise HTTPException(status_code=404, detail="Paylaşım modu kapalı.")
    code = _usable_code()
    if code is None or not secrets.compare_digest(body.code.encode("utf-8", "surrogatepass"), code):
        raise HTTPException(status_code=401, detail=NO_ACCESS)
    # Tünel https ile gelir, Next.js backend'e http ile aktarır; asıl şema bu başlıktadır
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    response.set_cookie(COOKIE_NAME, make_cookie(), max_age=COOKIE_SECONDS, httponly=True, samesite="lax", secure=scheme == "https", path="/")
    return {"status": "ok"}
