from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import router
from app.routers_jobs import router as jobs_router
from app.routers_practice import router as practice_router
from app.routers_sets import router as sets_router
from app.routers_videos import router as videos_router
from app.share import ShareGate, check_config
from app.share import router as access_router

settings = get_settings()

# Tarayıcıdan yalnızca yerel Next.js geliştirme sunucusu backend'e istek atabilir.
# Bilerek ortam değişkeninden okunmuyor: başka bir kaynağa izin vermek kod değişikliği gerektirsin.
ALLOWED_ORIGINS = ["http://localhost:3000"]


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_config()  # paylaşım modu kodsuz başlamasın
    yield


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    description="YouTube ders videolarından doğrulanabilir soru üretimi",
    version="0.1.0",
)

app.add_middleware(ShareGate)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
    allow_credentials=False,
)

app.include_router(router)
app.include_router(videos_router)
app.include_router(sets_router)
app.include_router(practice_router)
app.include_router(jobs_router)
app.include_router(access_router)


@app.get("/health", tags=["sistem"])
def health() -> dict[str, str]:
    """Servisin ayakta olduğunu doğrular."""
    return {"status": "ok"}
