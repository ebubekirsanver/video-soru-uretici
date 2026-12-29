"""Ana deney üretimi: 12 video × 2 koşul × 6 Bloom düzeyi = 144 soru (docs/ana-deney-protokolu.md).

Kuru çalıştırma varsayılandır: hiçbir OpenAI isteği atılmaz, hiçbir dosya yazılmaz; videolar,
önbellek durumu, dondurma denetimi ve tahmini maliyet yazdırılır. --calistir ile gerçek üretim
yapılır; başlamadan önce bütün denetimler (preflight) geçmelidir, biri geçmezse hiçbir istek
atılmaz.

Üretim yalnızca ana-deney-uretim git etiketindeki kodla yapılır: PRODUCTION_PATHS altındaki dosyalar
etiketteki hâliyle aynı olmalı, commit'lenmemiş ya da izlenmeyen dosya olmamalıdır. Etiketten sonra
yalnızca belge commit'i atılmış olması üretimi engellemez.

Akış (her video için, protokol "Adımlar"): konu çıkarma (/api/topics, 6 konu; başarısızsa en
fazla 2 kez daha) → Bloom eşlemesi (services/bloom.py, video kimliği tohumu; istekte bloom_levels
olarak açıkça verilir) → tam transkript → RAG (/api/questions). İstekler FastAPI TestClient ile
yapılır (pilot-2.py gibi); her istek tek bir çalıştırma kaydı (backend/runs) yazar.

Yeniden deneme (protokol, "Yeniden üretim kuralı"): yalnızca hiç yanıt alınamayan teknik hatalar
(bağlantı, zaman aşımı, OpenAI 429 / 5xx) o video-koşul isteği için en fazla 2 kez daha denenir.
API, OpenAI çağrı hatasını 502 ile ve "OpenAI çağrısı başarısız: ..." metniyle döndürür; teknik
olup olmadığı bu metinden TECHNICAL_* listelerine göre anlaşılır. Yanıt dönmüş bir koşul (sorular
boş ya da geçersiz olsa bile) bir daha çalıştırılmaz. OpenAI istemcisinin kendi iç denemeleri
(yanıt alınmadan, en fazla 2) kayda girmez.

Model sürümü: her çağrının döndürdüğü response.model ve system_fingerprint kaydedilir. Sürüm
gpt-4o-mini ile başlamıyorsa yanıt saklanır, sonraki istek atılmadan üretim durur.

Konsola soru, seçenek, konu ya da alıntı metni yazılmaz (değerlendirme kör yapılacak): hata metinleri
console_error ile kısaltılır, uygulamanın uyarı günlükleri değerleri olmadan yazılır.

Transkript: seçim betiği (docs/bulgular/video-secimi/secim.py) altyazıları ["tr"] dil listesiyle
önbelleğe aldı. Üretimde dil listesi TRANSCRIPT_LANGUAGES=tr yapılır; böylece API seçimde ölçülen
transkriptin aynısını önbellekten okur. Betik çalışırken API'nin YouTube'a gitme yolu kapatılır.

Sonuç dosyası <cikti>/<alan>-<video_id>.json, export.py'nin --girdi olarak okuduğu "runs"
biçimindedir (pilot-2-*.json gibi; koşul etiketleri "full" ve "rag"). Koşul bilgisi taşıdığı için
--cikti depo dışında olmalıdır. Dosya varsa video atlanır; --eksik ile yalnızca yanıt dönmemiş
koşullar tamamlanır. Yazmadan önce gizli bilgi taraması yapılır: gerçek API anahtarı deseni (sk-...)
varsa yazılmaz, durulur; diğer desenler "gizli_bilgi_uyarilari" alanına alan ve desen adıyla yazılır.
12 videonun hepsi tamamlanınca <cikti>/uretim-ozeti.md yazılır (dosya özetleri, sonuç sayıları;
soru metni yok); bu özet elle docs/bulgular/ana-deney/ altına kopyalanıp commit'lenir.

Çalıştırma (backend klasöründen):
    python -m experiment.ana_deney --cikti <depo-dışı-klasör>                  # kuru çalıştırma
    python -m experiment.ana_deney --cikti <depo-dışı-klasör> --calistir       # gerçek üretim
    python -m experiment.ana_deney --cikti <depo-dışı-klasör> --calistir --eksik [--video <video_id>]
"""

import argparse
import hashlib
import importlib.metadata
import json
import logging
import os
import platform
import re
import subprocess
import sys
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field as dc_field
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND.parent
SELECTION_FILE = REPO_ROOT / "docs" / "bulgular" / "video-secimi" / "secim.json"
PROTOCOL_FILE = "docs/ana-deney-protokolu.md"
PILOT_1_DIR = REPO_ROOT / "docs" / "bulgular" / "pilot-1"
PILOT_2_DIR = REPO_ROOT / "docs" / "bulgular" / "pilot-2"

# Üretimin yapılacağı kod: bu etiketi kullanıcı atar. Üretimi etkileyen yollar etiketle aynı olmalıdır
PRODUCTION_TAG = "ana-deney-uretim"
PRODUCTION_PATHS = ("backend/app", "backend/experiment", "docs/bulgular/video-secimi/secim.json")
PACKAGES = ("openai", "chromadb", "sentence-transformers", "torch", "fastapi")

# Seçim betiğinin önbelleğe yazdığı dil listesi (secim.py, LANGUAGES); üretim bununla okur
LANGUAGES = ["tr"]
CONDITIONS = ("full", "rag")  # protokol: önce tam transkript, sonra RAG
TOPIC_COUNT = 6
TOPIC_RETRIES = 2  # konu çıkarma: en fazla 2 kez daha
REQUEST_RETRIES = 2  # teknik hata: video-koşul isteği en fazla 2 kez daha
SUMMARY_FILE = "uretim-ozeti.md"
OUTCOMES = ("ok", "empty", "invalid", "duplicate")
COMPLETE, PARTIAL, NO_TOPICS = "tamamlandi", "yarim", "konu_cikarilamadi"

# Teknik hata sayılanlar (protokol): API bunları 502 ve "OpenAI çağrısı başarısız: ..." ile döndürür
API_LLM_CALL_STATUS = 502
LLM_CALL_PREFIX = "OpenAI çağrısı başarısız:"
TECHNICAL_HTTP_STATUS = (429, *range(500, 600))  # OpenAI'ın yanıt kodu ("Error code: 503 - ...")
TECHNICAL_EXCEPTIONS = {  # openai istisnası -> metni
    "APIConnectionError": "Connection error.",
    "APITimeoutError": "Request timed out.",
}

PRICE_IN, PRICE_OUT = 0.15, 0.60  # USD / 1M token, pilot 1 ve 2 ile aynı liste fiyatı (yalnızca tahmin)

# Gizli bilgi taraması (desenler pilot-2.py'den). Yalnızca gerçek API anahtarı deseni dosya yazımını
# engeller ve üretimi durdurur. Diğerleri durdurmaz: sonuç dosyasına ve özete "gizli_bilgi_uyarilari"
# olarak alan ve desen adıyla yazılır (eşleşen metin yazılmaz). Sonuç dosyaları depo dışındadır; depoya
# kopyalanmadan önce CLAUDE.md kural 5'e göre ayrıca taranır.
BLOCKING_SECRET_PATTERNS = {
    "API anahtarı": r"sk-[A-Za-z0-9_-]{20,}",
}
WARNING_SECRET_PATTERNS = {
    "API anahtarı adı": r"OPENAI_API_KEY",
    "yetki başlığı": r"(?i)authorization|bearer\s+\S",
    "parola/token": r"(?i)password\s*[=:]|parola\s*[=:]|\btoken\s*=",
    ".env": r"\.env\b",
    "e-posta": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "yerel yol": r"[A-Za-z]:[\\/]+Users|/c/Users",
    "paylaşım kodu": r"[?&]si=",
}


WARNINGS_FIELD = "gizli_bilgi_uyarilari"


class ProductionError(Exception):
    """Üretim durdu (denetim geçmedi ya da kurtarılamayan bir hata).

    `console`: konsola yazılacak metin; hata metni soru ya da konu içerebiliyorsa ayrıca verilir.
    """

    def __init__(self, message: str, console: str | None = None):
        super().__init__(message)
        self.console = console or message


class SecretFound(ProductionError):
    """Yazılacak metinde gerçek API anahtarı deseni var; dosya yazılmadı."""


# --- Videolar ve önbellek -----------------------------------------------------------------------


def load_videos(path: Path = SELECTION_FILE) -> list[tuple[str, str]]:
    """secim.json "videos" bölümü: (alan, video_id), dosyadaki sırayla."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [(info["alan"], video_id) for video_id, info in data["videos"].items()]


def cached_transcript(video_id: str):
    from app.services.transcript_cache import read_cached

    return read_cached(video_id, LANGUAGES)


def transcript_sha256(video_id: str) -> str | None:
    """Önbellekteki transkript dosyasının SHA-256 değeri (dosyanın baytları; Get-FileHash ile aynı)."""
    from app.services.transcript_cache import cache_path

    path = cache_path(video_id, LANGUAGES)
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def word_count(transcript) -> int:
    from app.services.text_clean import clean_transcript

    return sum(len(s.text.split()) for s in clean_transcript(transcript).segments)


# --- Denetimler --------------------------------------------------------------------------------


def current_settings() -> dict:
    """Bugünkü (etkin) ayarlar; app.frozen.FROZEN_SETTINGS ile karşılaştırılır."""
    from app.config import get_settings
    from app.schemas import QuestionsRequest
    from app.services.chunking import CHUNKING_VERSION
    from app.services.llm import get_llm
    from app.services.similarity import SIMILARITY_THRESHOLD
    from app.services.topics import PROMPT_VERSION as TOPICS_PROMPT_VERSION

    settings, llm = get_settings(), get_llm()
    return {
        "prompt_version": QuestionsRequest.model_fields["prompt_version"].default,
        "topics_prompt_version": TOPICS_PROMPT_VERSION,
        "openai_model": llm.model,
        "temperature": llm.temperature,
        "k": QuestionsRequest.model_fields["k"].default,
        "chunking": CHUNKING_VERSION,
        "embedding_model": settings.embedding_model,
        "question_max_tokens": settings.question_max_tokens,
        "similarity_threshold": SIMILARITY_THRESHOLD,
    }


def prompt_problems() -> list[str]:
    from app.frozen import FROZEN_PROMPT_SHA256, prompt_hashes

    return [f"istem dosyası değişmiş: {name}" for name, value in prompt_hashes().items() if value != FROZEN_PROMPT_SHA256[name]]


def setting_problems() -> list[str]:
    from app.frozen import FROZEN_SETTINGS

    current = current_settings()
    return [f"ayar dondurulmuş değerde değil: {key} = {current[key]!r} (beklenen {value!r})"
            for key, value in FROZEN_SETTINGS.items() if current[key] != value]


def freeze_problems() -> list[str]:
    """İstem özetleri ve ayarlar dondurulmuş değerlerde mi."""
    return prompt_problems() + setting_problems()


@dataclass
class GitState:
    commit: str | None  # HEAD
    tag_commit: str | None  # PRODUCTION_TAG'in gösterdiği commit; etiket yoksa None
    changed: list[str] = dc_field(default_factory=list)  # PRODUCTION_PATHS altında etiketten farklı dosyalar
    uncommitted: list[str] = dc_field(default_factory=list)  # aynı yollarda commit'lenmemiş ya da izlenmeyen dosyalar


def git_state() -> GitState:
    def git(*args):
        result = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, encoding="utf-8")
        return result.returncode, [line for line in result.stdout.splitlines() if line.strip()]

    def commit_of(ref):
        code, lines = git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
        return lines[0].strip() if code == 0 and lines else None

    tag_ref = f"refs/tags/{PRODUCTION_TAG}"
    state = GitState(commit_of("HEAD"), commit_of(tag_ref))
    # git status değil git diff: status, içeriği aynı ama satır sonu değişmiş dosyayı da değişmiş gösterebiliyor
    code, modified = git("diff", "--name-only", "HEAD", "--", *PRODUCTION_PATHS)
    code_untracked, untracked = git("ls-files", "--others", "--exclude-standard", "--full-name", "--", *PRODUCTION_PATHS)
    state.uncommitted = modified + [f"{path} (izlenmiyor)" for path in untracked]
    if code != 0 or code_untracked != 0:
        state.uncommitted = ["git çalışma klasörünü okuyamadı"]
    if state.tag_commit:
        # Çalışma klasörü etiketle karşılaştırılır; HEAD'in etiketten ileride olması tek başına fark sayılmaz
        code, state.changed = git("diff", "--name-only", tag_ref, "--", *PRODUCTION_PATHS)
        if code != 0:
            state.changed = ["git diff çalışmadı"]
    return state


@dataclass
class Check:
    name: str
    problems: list[str]


def names(items: list[str], limit: int = 10) -> str:
    return ", ".join(i.strip() for i in items[:limit]) + (f" ve {len(items) - limit} dosya daha" if len(items) > limit else "")


def run_checks(videos: list[tuple[str, str]], out_dir: Path, git: GitState) -> list[Check]:
    """--calistir öncesi denetimlerin hepsi; sorunu olmayan denetim geçmiştir."""
    from app.config import get_settings
    from evaluation.common import InsideRepoError, check_outside_repo

    settings = get_settings()
    paths = ", ".join(PRODUCTION_PATHS)
    if git.tag_commit is None:
        tag_diff = [f"kod {PRODUCTION_TAG} etiketiyle karşılaştırılamadı (etiket yok)"]
    else:
        tag_diff = [f"{PRODUCTION_TAG} etiketinden farklı: {names(git.changed)}"] if git.changed else []
    try:
        check_outside_repo(out_dir, "Çıktı klasörü (--cikti)", "sonuç dosyaları koşul bilgisi taşır. Depo dışında bir klasör verin")
        outside = []
    except InsideRepoError as exc:
        outside = [str(exc)]
    missing = [video_id for _, video_id in videos if cached_transcript(video_id) is None]
    languages = settings.transcript_language_list
    return [
        Check("istem dosyaları dondurulmuş özetlerle aynı", prompt_problems()),
        Check("ayarlar dondurulmuş değerlerde", setting_problems()),
        Check("git commit kimliği okundu", [] if git.commit else ["git commit kimliği okunamadı"]),
        Check(f"{PRODUCTION_TAG} etiketi var", [] if git.tag_commit else [f"{PRODUCTION_TAG} etiketi yok"]),
        Check(f"üretim kodu etiketle aynı ({paths})", tag_diff),
        Check("üretim kodunda commit'lenmemiş ya da izlenmeyen dosya yok",
              [f"commit'lenmemiş değişiklik ya da izlenmeyen dosya var: {names(git.uncommitted)}"] if git.uncommitted else []),
        Check("çıktı klasörü depo dışında", outside),
        Check("çalıştırma kaydı açık (SAVE_RUNS)", [] if settings.save_runs else
              ["SAVE_RUNS kapalı; her istekte bir çalıştırma kaydı gerekir"]),
        Check("transkript önbelleği açık (TRANSCRIPT_CACHE)", [] if settings.transcript_cache else
              ["TRANSCRIPT_CACHE kapalı; transkriptler önbellekten okunur"]),
        Check("transkript dil listesi seçimdekiyle aynı", [] if languages == LANGUAGES else
              [f"TRANSCRIPT_LANGUAGES {','.join(LANGUAGES)} olmalı (seçimdeki önbellek); şu an {','.join(languages)}"]),
        Check("transkriptlerin hepsi önbellekte", [f"transkripti önbellekte olmayan video: {', '.join(missing)}"] if missing else []),
        Check("paylaşım modu kapalı (SHARE_MODE)", ["SHARE_MODE açık; üretim paylaşım modunda yapılmaz"] if settings.share_mode else []),
        # Anahtarın değeri hiçbir yere yazılmaz
        Check("OPENAI_API_KEY dolu", [] if settings.openai_api_key.strip() else ["OPENAI_API_KEY boş"]),
    ]


def preflight(videos: list[tuple[str, str]], out_dir: Path) -> tuple[list[str], GitState]:
    """--calistir öncesi denetimler. Döner: (sorunlar, git durumu)."""
    git = git_state()
    return [p for check in run_checks(videos, out_dir, git) for p in check.problems], git


# --- İstekler ----------------------------------------------------------------------------------


def run_files() -> set[Path]:
    from app.config import get_settings

    return set(Path(get_settings().runs_dir).glob("*.json"))


def is_technical(status: int | None, detail: str | None) -> bool:
    """Teknik hata mı: API'nin 502'si ve OpenAI'ın bağlantı / zaman aşımı / 429 / 5xx hatası."""
    if status != API_LLM_CALL_STATUS or not detail or not detail.startswith(LLM_CALL_PREFIX):
        return False
    rest = detail[len(LLM_CALL_PREFIX):]
    if any(text in rest for text in TECHNICAL_EXCEPTIONS.values()):
        return True
    code = re.search(r"Error code: (\d{3})", rest)
    return bool(code) and int(code.group(1)) in TECHNICAL_HTTP_STATUS


def tokens_of(calls: list[dict]) -> dict:
    prompt = sum(c.get("prompt_tokens") or 0 for c in calls)
    completion = sum(c.get("completion_tokens") or 0 for c in calls)
    return {"prompt_tokens": prompt, "completion_tokens": completion, "total_tokens": prompt + completion}


def observed_models(calls: list[dict]) -> list[dict]:
    """Çağrılarda görülen (response_model, system_fingerprint) çiftleri ve çağrı sayıları; yanıt gelmediyse null."""
    counts = Counter()
    for call in calls:
        counts[call.get("response_model"), call.get("system_fingerprint")] += call.get("calls", 1)
    return [{"response_model": model, "system_fingerprint": fingerprint, "calls": n}
            for (model, fingerprint), n in sorted(counts.items(), key=lambda item: [str(v or "") for v in item[0]])]


def model_problem(calls: list[dict]) -> str | None:
    """Yanıtı beklenen modelin bir sürümü vermediyse nedeni. Hiç yanıt gelmeyen çağrı (teknik hata) sorun sayılmaz."""
    from app.frozen import FROZEN_SETTINGS

    expected = FROZEN_SETTINGS["openai_model"]
    seen = {c.get("response_model") for c in calls if c.get("ok") or c.get("response_model") is not None}
    unexpected = sorted(str(model or "bildirilmedi") for model in seen if not (model or "").startswith(expected))
    return f"beklenmeyen model sürümü: {', '.join(unexpected)} ({expected} ile başlamalı)" if unexpected else None


def console_error(attempt: dict) -> str:
    """Denemenin hatasının konsola yazılacak hâli: soru, konu ya da alıntı metni içerebilecek kısımlar yazılmaz.

    Tam metin sonuç dosyasında (attempts[].error) durur.
    """
    status, error = attempt["status"], attempt["error"] or ""
    if status is None:  # uygulama içi istisna: metni istekten ya da yanıttan parça taşıyabilir
        return error.split(":", 1)[0]
    if error.startswith(LLM_CALL_PREFIX):
        for name, text in TECHNICAL_EXCEPTIONS.items():
            if text in error:
                return f"OpenAI çağrısı başarısız: {name}"
        parts = re.findall(r"Error code: \d{3}|'code': '[a-z0-9_]+'", error)
        return "OpenAI çağrısı başarısız" + (f": {', '.join(parts)}" if parts else "")
    if status in (200, 404, API_LLM_CALL_STATUS):  # metinler koddaki sabit iletiler
        return error
    return f"HTTP {status} (ayrıntı konsola yazılmaz)"


class ConsoleLog(logging.Handler):
    """Uyarı günlüklerini değerleri olmadan yazar: ör. tekrar eden soru uyarısı sorunun metnini taşır."""

    def emit(self, record: logging.LogRecord) -> None:
        text = re.sub(r"%[-0-9.]*[a-z]", "[...]", str(record.msg)) if record.name.split(".")[0] == "app" else f"satır {record.lineno}"
        kind = f" ({record.exc_info[0].__name__})" if record.exc_info and record.exc_info[0] else ""
        print(f"  [günlük] {record.levelname} {record.name}: {text}{kind}")


@contextmanager
def console_without_content():
    """Üretim sürerken uygulama günlükleri konsola yalnızca ConsoleLog ile yazılır.

    OpenAI ve httpx günlükleri de WARNING'e çekilir: OPENAI_LOG=debug istek gövdesini (transkript) yazardı.
    """
    app_logger, handler = logging.getLogger("app"), ConsoleLog(logging.WARNING)
    clients = [logging.getLogger(name) for name in ("openai", "httpx", "httpcore")]
    levels, propagate = [c.level for c in clients], app_logger.propagate
    app_logger.addHandler(handler)
    app_logger.propagate = False
    for client in clients:
        client.setLevel(logging.WARNING)
    try:
        yield
    finally:
        app_logger.removeHandler(handler)
        app_logger.propagate = propagate
        for client, level in zip(clients, levels):
            client.setLevel(level)


def clean_detail(text) -> str:
    from app.config import get_settings
    from app.services.metrics import scrub_secrets

    return scrub_secrets(str(text), (get_settings().openai_api_key,)).replace(str(REPO_ROOT), "<depo>")[:500]


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def post(client, path: str, body: dict) -> tuple[int | None, dict | None, dict | None, dict]:
    """İstek; döner (durum, yanıt, kayıt, deneme bilgisi). Yanıt 200 değilse yanıt None.

    Her istek tek bir yeni çalıştırma kaydı yazmalıdır (başarılıda kayıt, hatalıda -error kaydı).
    """
    from app.services import runs

    before = run_files()
    attempt = {"started_at": now(), "status": None, "technical": False, "error": None, "record": None}
    try:
        response = client.post(path, json=body)
    except Exception as exc:  # uygulama içi beklenmeyen hata: yanıt yok, teknik değil
        attempt["error"] = f"{type(exc).__name__}: {clean_detail(exc)}"
        attempt["finished_at"] = now()
        return None, None, None, attempt
    attempt["status"] = response.status_code
    attempt["finished_at"] = now()
    new = sorted(run_files() - before)
    record = None
    if len(new) == 1:
        record = runs.load_run(new[0])
        attempt["record"] = new[0].name
        calls = (record.get("metrics") or {}).get("llm_calls") or []
        attempt["llm_calls"] = len(calls)
        attempt["tokens"] = tokens_of(calls)
        attempt["models"] = observed_models(calls)
        attempt["model_problem"] = model_problem(calls)
    else:
        attempt["error"] = f"tek bir yeni çalıştırma kaydı bekleniyordu, {len(new)} bulundu (SAVE_RUNS açık mı?)"
    if response.status_code != 200:
        detail = (response.json() or {}).get("detail") if response.headers.get("content-type", "").startswith("application/json") else None
        detail = clean_detail(detail if isinstance(detail, str) else json.dumps(detail, ensure_ascii=False))
        attempt["error"] = detail
        attempt["technical"] = is_technical(response.status_code, detail)
        return response.status_code, None, record, attempt
    if record is None:
        raise ProductionError(f"{path}: {attempt['error']}")
    return 200, response.json(), record, attempt


@contextmanager
def no_youtube():
    """Betik çalışırken API'nin YouTube'a gitme yolunu kapatır: transkript yalnızca önbellekten."""
    import app.routers as routers
    from app.services.transcript import TranscriptUnavailable

    original = routers.fetch_transcript

    def refuse(video_id, languages):
        raise TranscriptUnavailable("Ana deney YouTube'a gitmez; transkript önbellekte yok.")

    routers.fetch_transcript = refuse
    try:
        yield
    finally:
        routers.fetch_transcript = original


# --- Üretim ------------------------------------------------------------------------------------


def frozen_info(commit: str | None) -> dict:
    from app.frozen import FROZEN_SETTINGS, prompt_hashes

    settings = current_settings()
    return {"git_commit": commit, "prompt_sha256": prompt_hashes(), "settings": {k: settings[k] for k in FROZEN_SETTINGS},
            "transcript_languages": LANGUAGES, "check_support": False}


def package_versions() -> dict[str, str | None]:
    """Üretimde kullanılan paketlerin kurulu sürümleri; kurulu değilse None."""
    versions = {}
    for name in PACKAGES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def production_info(git: GitState, video_id: str) -> dict:
    """Üretimin hangi etiket, ortam ve transkriptle yapıldığı."""
    return {"production_tag": PRODUCTION_TAG, "production_tag_commit": git.tag_commit,
            "python_version": platform.python_version(), "packages": package_versions(),
            "transcript_sha256": transcript_sha256(video_id)}


def add_resume(data: dict, git: GitState) -> None:
    """--eksik: sürdürmenin zamanı ve ortamı eklenir; ilk çalıştırmanın değerleri değişmez."""
    info = production_info(git, data["video_id"])
    if data.get("transcript_sha256") not in (None, info["transcript_sha256"]):
        raise ProductionError(f"{data['video_id']}: önbellekteki transkript ilk çalıştırmadakiyle aynı değil; "
                              "iki koşul aynı transkriptle üretilmeli")
    at = now()
    data["resumed_at"] = [*data.get("resumed_at", []), at]
    data["resume_info"] = [*data.get("resume_info", []), {"at": at, "git_commit": git.commit, **info}]
    for key, value in info.items():
        data.setdefault(key, value)


def new_data(field: str, video_id: str, git: GitState) -> dict:
    return {
        "experiment": "ana-deney", "protocol": PROTOCOL_FILE, "alan": field, "video_id": video_id,
        "url": f"https://youtu.be/{video_id}", **frozen_info(git.commit), **production_info(git, video_id),
        "started_at": now(), "finished_at": None, "status": PARTIAL, "error": None,
        "topics": None, "bloom_levels": None, "bloom_mapping_source": None,
        "attempts": {"topics": [], "full": [], "rag": []},
        # export.py'nin okuduğu biçim: runs -> etiket -> {response, topic_generation}
        "runs": {},
        "tokens": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "observed_models": [],
        WARNINGS_FIELD: [],
    }


def scan(text: str, patterns: dict[str, str] = BLOCKING_SECRET_PATTERNS) -> list[str]:
    """Eşleşen desen adlarını döndürür (eşleşen metin döndürülmez)."""
    return [kind for kind, pattern in patterns.items() if re.search(pattern, text)]


def secret_warnings(value, field: str = "") -> list[dict]:
    """Durdurmayan desenler: her eşleşme için {"alan": JSON yolu, "desen": desen adı}; metin yazılmaz."""
    if isinstance(value, dict):
        found = []
        for key, item in value.items():
            if not field and key == WARNINGS_FIELD:
                continue  # uyarı listesinin kendisi (desen adları) taranmaz
            path = f"{field}.{key}" if field else str(key)
            found += [{"alan": path, "desen": kind} for kind in scan(str(key), WARNING_SECRET_PATTERNS)]
            found += secret_warnings(item, path)
        return found
    if isinstance(value, list):
        return [w for i, item in enumerate(value) for w in secret_warnings(item, f"{field}[{i}]")]
    if isinstance(value, str):
        return [{"alan": field, "desen": kind} for kind in scan(value, WARNING_SECRET_PATTERNS)]
    return []


def save(path: Path, data: dict) -> None:
    """Sonuç dosyasını yazar. Gerçek API anahtarı deseni bulunursa yazmaz ve durur (dosya varsa önceki
    hâli kalır); diğer desenler gizli_bilgi_uyarilari alanına yazılır."""
    totals = [a.get("tokens") for attempts in data["attempts"].values() for a in attempts if a.get("tokens")]
    data["tokens"] = {key: sum(t[key] for t in totals) for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    data["observed_models"] = observed_models([m for attempts in data["attempts"].values() for a in attempts for m in a.get("models") or []])
    data[WARNINGS_FIELD] = secret_warnings(data)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    hits = scan(text)
    if hits:
        raise SecretFound(f"{path.name}: gizli bilgi deseni bulundu ({', '.join(hits)}); dosya yazılmadı. "
                          "Yanıtlar backend/runs altındaki çalıştırma kayıtlarında duruyor.")
    if data[WARNINGS_FIELD]:
        print(f"  gizli bilgi uyarısı ({len(data[WARNINGS_FIELD])}): "
              + ", ".join(sorted({w['desen'] for w in data[WARNINGS_FIELD]})) + f"; ayrıntı {WARNINGS_FIELD} alanında")
    temp = path.with_suffix(".json.yaziliyor")
    temp.write_text(text, encoding="utf-8", newline="\n")
    temp.replace(path)


def extract_topics_step(client, data: dict) -> bool:
    """Konu çıkarma: 6 konu çıkana kadar en çok 1 + TOPIC_RETRIES deneme."""
    for number in range(1, TOPIC_RETRIES + 2):
        status, response, record, attempt = post(client, "/api/topics", {"url": data["url"], "count": TOPIC_COUNT})
        attempt["attempt"] = number
        if status == 200:
            topics = response["topics"]
            attempt["topic_count"] = len(topics)
            if len(topics) == TOPIC_COUNT:
                data["attempts"]["topics"].append(attempt)
                data["topics"] = {"prompt_version": response["prompt_version"], "model": response["model"],
                                  "items": topics, "extraction": record.get("topic_extraction"), "record": attempt["record"]}
                if attempt.get("model_problem"):
                    raise ProductionError(f"konu çıkarma: {attempt['model_problem']}")
                return True
            attempt["error"] = f"{TOPIC_COUNT}'dan farklı sayıda konu: {len(topics)}"
        data["attempts"]["topics"].append(attempt)
        print(f"  konu çıkarma denemesi {number}: {console_error(attempt)}")
        if attempt.get("model_problem"):
            raise ProductionError(f"konu çıkarma: {attempt['model_problem']}")
    return False


def record_summary(record: dict, attempt: dict) -> dict:
    metrics = record.get("metrics") or {}
    tg = record["topic_generation"]
    return {"record": attempt["record"], "transcript_source": metrics.get("transcript_source"), "stages": metrics.get("stages"),
            "llm_calls": metrics.get("llm_calls"), "dropped": metrics.get("dropped"), "outcome_counts": tg.get("outcome_counts"),
            "writing_check": record.get("writing_check"), "similarity_check": record.get("similarity_check")}


def condition_step(client, data: dict, mode: str) -> None:
    """Bir koşulun isteği; teknik hatada en çok REQUEST_RETRIES kez daha. Yanıt dönerse koşul tamamdır."""
    from app.frozen import FROZEN_SETTINGS
    from app.services.bloom import seeded_mapping

    texts = [t["text"] for t in data["topics"]["items"]]
    body = {"url": data["url"], "topics": texts, "bloom_levels": data["bloom_levels"], "context_mode": mode}
    if mode == "rag":
        body["k"] = FROZEN_SETTINGS["k"]
    for number in range(1, REQUEST_RETRIES + 2):
        status, response, record, attempt = post(client, "/api/questions", body)
        attempt["attempt"] = number
        data["attempts"][mode].append(attempt)
        if status == 200:
            tg = record["topic_generation"]
            data["runs"][mode] = {"label": mode, "mode": mode, "response": response, "topic_generation": tg,
                                  "record_summary": record_summary(record, attempt), "tokens": attempt.get("tokens")}
            # Yanıt döndü: koşul bir daha çalıştırılmaz; tutarlılık denetimleri yanıt saklandıktan sonra
            expected = seeded_mapping(data["video_id"], TOPIC_COUNT)
            mapping = [m["bloom_level"] for m in tg.get("bloom_mapping") or []]
            problems = [attempt["model_problem"]] if attempt.get("model_problem") else []
            if not response["prompt_version"] == tg["prompt_version"] == FROZEN_SETTINGS["prompt_version"]:
                problems.append(f"istem sürümü {tg['prompt_version']}")
            if tg["context_mode"] != mode or tg["topics"] != texts:
                problems.append("koşul ya da konular istekle aynı değil")
            if mapping != data["bloom_levels"] or mapping != expected:
                problems.append("Bloom eşlemesi services/bloom.py ile aynı değil")
            if (record.get("metrics") or {}).get("transcript_source") != "cache":
                problems.append("transkript önbellekten gelmedi")
            if problems:
                raise ProductionError(f"{mode}: yanıt alındı ve saklandı ama tutarsız: {'; '.join(problems)}")
            counts = tg.get("outcome_counts") or {}
            print(f"  [{mode}] " + ", ".join(f"{o} {counts.get(o, 0)}" for o in OUTCOMES))
            return
        print(f"  [{mode}] deneme {number}: durum {status}, {'teknik hata' if attempt['technical'] else 'hata'}: {console_error(attempt)}")
        if attempt.get("model_problem"):
            raise ProductionError(f"{mode}: {attempt['model_problem']}")
        if not attempt["technical"]:
            raise ProductionError(f"{mode}: teknik olmayan hata, yeniden denenmez ({status}): {attempt['error']}",
                                  console=f"{mode}: teknik olmayan hata, yeniden denenmez ({status}): {console_error(attempt)}")
    raise ProductionError(f"{mode}: teknik hata {REQUEST_RETRIES + 1} denemede de sürdü")


def process_video(client, data: dict, path: Path, created: bool) -> bool:
    """Videoyu işler; her adımdan sonra dosyayı yazar. Döner: video tamamlandı mı."""
    from app.services.bloom import seeded_mapping

    def write():
        nonlocal created
        if not created and path.exists():
            raise ProductionError(f"{path.name} zaten var; üzerine yazılmaz.")
        save(path, data)  # gizli bilgi bulunursa hiç dosya oluşmaz
        created = True

    print(f"=== {data['alan']} ({data['video_id']}) ===")
    try:
        if data["topics"] is None:
            if not extract_topics_step(client, data):
                data["status"] = NO_TOPICS
                data["error"] = {"type": "KonuCikarilamadi",
                                 "detail": f"{TOPIC_RETRIES + 1} denemede {TOPIC_COUNT} konu çıkmadı; danışmanla karar verilir."}
                write()
                print("  konu çıkarılamadı; üretim durdu")
                return False
            write()
        expected = seeded_mapping(data["video_id"], TOPIC_COUNT)
        if data["bloom_levels"] is not None and data["bloom_levels"] != expected:
            raise ProductionError("dosyadaki Bloom düzeyleri services/bloom.py eşlemesiyle aynı değil")
        data["bloom_levels"], data["bloom_mapping_source"] = expected, "services/bloom.py seeded_mapping (istekte bloom_levels)"
        for mode in CONDITIONS:
            if mode in data["runs"]:
                continue  # yanıt dönmüş koşul bir daha çalıştırılmaz
            condition_step(client, data, mode)  # hata olursa aşağıda biten kısım ve hata yazılır
            data["error"] = None
            write()
        data["status"], data["finished_at"], data["error"] = COMPLETE, now(), None
        write()
        return True
    except ProductionError as exc:
        data["status"] = PARTIAL if data["topics"] else data["status"]
        data["error"] = {"type": "ProductionError", "detail": clean_detail(exc)}
        if not isinstance(exc, SecretFound):
            write()
        print(f"  DURDU: {exc.console}")
        return False


def write_summary(out_dir: Path, videos: list[tuple[str, str]]) -> Path:
    """12 video tamamlanınca: dosya adları ve SHA-256, video-koşul sonuç sayıları, toplamlar. Soru metni yok."""
    rows, counts_rows, warning_rows, commits = [], [], [], set()
    models, starts, ends, tags, environments = [], [], [], set(), set()
    total_questions = total_tokens = 0
    for field, video_id in videos:
        path = out_dir / f"{field}-{video_id}.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        rows.append(f"| {path.name} | `{hashlib.sha256(path.read_bytes()).hexdigest()}` |")
        warning_rows += [f"| {path.name} | `{w['alan']}` | {w['desen']} |" for w in data.get(WARNINGS_FIELD) or []]
        models += data.get("observed_models") or []
        starts.append(data["started_at"])
        ends.append(data["finished_at"])
        for info in (data, *data.get("resume_info", [])):
            commits.add(info["git_commit"])
            tags.add(f"`{info.get('production_tag')}` ({info.get('production_tag_commit')})")
            environments.add(f"Python {info.get('python_version')}, " + ", ".join(
                f"{name} {version or 'kurulu değil'}" for name, version in (info.get("packages") or {}).items()))
        total_tokens += data["tokens"]["total_tokens"]
        for mode in CONDITIONS:
            run = data["runs"][mode]
            counts = run["topic_generation"]["outcome_counts"]
            total_questions += run["response"]["returned_count"]
            counts_rows.append(f"| {field} | {video_id} | {mode} | " + " | ".join(str(counts.get(o, 0)) for o in OUTCOMES)
                               + f" | {run['response']['returned_count']} |")
    lines = ["# Ana deney üretim özeti", "",
             f"Protokol: `{PROTOCOL_FILE}`. Commit: {', '.join(sorted(c or 'bilinmiyor' for c in commits))}.", "",
             "Sonuç dosyaları koşul bilgisi taşıdığı için puanlama bitene kadar depo dışındadır; bu özet değerleri "
             "dosyaların sonradan değişmediğini gösterir.", "",
             "## Üretim ortamı", "", f"- Etiket: {', '.join(sorted(tags))}",
             f"- Başlangıç: {min(starts, key=datetime.fromisoformat)}", f"- Bitiş: {max(ends, key=datetime.fromisoformat)}",
             *(f"- Sürümler: {e}" for e in sorted(environments)), "",
             "## Yanıt veren model sürümleri", "", "Bütün denemelerdeki model çağrıları (konu çıkarma dahil).", "",
             "| response.model | system_fingerprint | Çağrı |", "|---|---|---|",
             *(f"| {m['response_model'] or 'yanıt yok'} | {m['system_fingerprint'] or 'yok'} | {m['calls']} |"
               for m in observed_models(models)), "", "## Dosyalar", "", "| Dosya | SHA-256 |", "|---|---|", *rows, "",
             "## Video-koşul sonuçları", "", "| Alan | Video | Koşul | ok | empty | invalid | duplicate | Dönen soru |",
             "|---|---|---|---|---|---|---|---|", *counts_rows, "",
             f"Toplam soru: {total_questions}. Toplam token (bütün denemeler dahil): {total_tokens}.", "",
             f"## Gizli bilgi uyarıları ({WARNINGS_FIELD})", "",
             "Üretimi durdurmayan desen eşleşmeleri; eşleşen metin yazılmaz. Dosyalar depoya kopyalanmadan önce "
             "ayrıca taranır.", ""]
    if warning_rows:
        lines += ["| Dosya | Alan | Desen |", "|---|---|---|", *warning_rows, ""]
    else:
        lines += ["Yok.", ""]
    text = "\n".join(lines)
    hits = scan(text)
    if hits:
        raise SecretFound(f"{SUMMARY_FILE}: gizli bilgi deseni bulundu ({', '.join(hits)}); yazılmadı.")
    path = out_dir / SUMMARY_FILE
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def produce(videos: list[tuple[str, str]], out_dir: Path, client, git: GitState, complete_missing: bool = False) -> dict:
    """Üretim; bir video durursa üretim de durur (yarım dosya yazılır, --eksik ile tamamlanır)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    done = []
    with no_youtube(), console_without_content():
        for field, video_id in videos:
            path = out_dir / f"{field}-{video_id}.json"
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("status") == COMPLETE:
                    print(f"{path.name}: tamamlanmış, atlandı")
                    done.append(video_id)
                    continue
                if not complete_missing:
                    print(f"{path.name}: dosya var, atlandı (yarım; tamamlamak için --eksik)")
                    continue
                if data.get("status") == NO_TOPICS or not data.get("topics"):
                    raise ProductionError(f"{path.name}: konu çıkarılamamış; protokole göre danışmanla karar verilir.")
                add_resume(data, git)
                ok = process_video(client, data, path, created=True)
            else:
                ok = process_video(client, new_data(field, video_id, git), path, created=False)
            if not ok:
                return {"stopped": True, "done": done}
            done.append(video_id)
    summary = None
    all_videos = load_videos()
    if all((out_dir / f"{f}-{v}.json").exists() and
           json.loads((out_dir / f"{f}-{v}.json").read_text(encoding="utf-8")).get("status") == COMPLETE for f, v in all_videos):
        summary = write_summary(out_dir, all_videos)
        print(f"Üretim özeti yazıldı: {summary.name}")
    return {"stopped": False, "done": done, "summary": summary}


# --- Kuru çalıştırma ---------------------------------------------------------------------------


def estimate() -> dict:
    """Pilot 2 (questions-v3) ve pilot 1 (konu çıkarma) token kullanımına göre tahmini istek ve maliyet."""
    per_mode = {m: [] for m in CONDITIONS}
    for path in sorted(PILOT_2_DIR.glob("pilot-2-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for mode in CONDITIONS:
            run = data.get("runs", {}).get(f"v3-{mode}")
            if run:
                per_mode[mode].append(run["tokens"])
    topics = []
    for path in sorted(PILOT_1_DIR.glob("pilot-1-*.json")):
        tokens = (json.loads(path.read_text(encoding="utf-8")).get("topics") or {}).get("tokens")
        if tokens:
            topics.append(tokens)

    def mean(items, key):
        return sum(t[key] for t in items) / len(items) if items else 0.0

    videos = len(load_videos())
    rows = {"topics": topics, **per_mode}
    prompt = videos * sum(mean(items, "prompt_tokens") for items in rows.values())
    completion = videos * sum(mean(items, "completion_tokens") for items in rows.values())
    return {"videos": videos, "api_requests": videos * (1 + len(CONDITIONS)), "llm_calls": videos * (1 + len(CONDITIONS) * TOPIC_COUNT),
            "samples": {k: len(v) for k, v in rows.items()}, "prompt_tokens": round(prompt), "completion_tokens": round(completion),
            "cost_usd": (prompt * PRICE_IN + completion * PRICE_OUT) / 1_000_000}


def dry_run(videos: list[tuple[str, str]], out_dir: Path) -> list[str]:
    """İstek atmaz, dosya yazmaz. Çıktı, üretimin hangi kod, ayar ve ortamla yapılacağını tek başına gösterir.

    Yerel yol ve anahtar değeri yazılmaz. Döner: denetimlerde bulunan sorunlar.
    """
    from openai import DEFAULT_MAX_RETRIES

    from app.frozen import FROZEN_PROMPT_SHA256, FROZEN_SETTINGS, prompt_hashes
    from app.schemas import QuestionsRequest

    def match(ok):
        return "eşit" if ok else "FARKLI"

    git = git_state()
    print("KURU ÇALIŞTIRMA: OpenAI isteği atılmaz, dosya yazılmaz.\n")
    print(f"Tarih: {now()}")
    print(f"HEAD commit: {git.commit or 'okunamadı'}")
    print(f"Üretim etiketi: {PRODUCTION_TAG}, " + (f"commit {git.tag_commit}" if git.tag_commit else "ETİKET YOK"))
    print(f"Python: {platform.python_version()}")
    print("Paketler: " + ", ".join(f"{name} {version or 'KURULU DEĞİL'}" for name, version in package_versions().items()))

    print("\nİstem dosyaları (SHA-256, satır sonları LF; beklenen değer app/frozen.py):")
    for name, value in prompt_hashes().items():
        print(f"  {name:25} {value}  {match(value == FROZEN_PROMPT_SHA256[name])}")
    current = current_settings()
    print("\nDondurulmuş ayarlar (etkin değer / beklenen):")
    for key, value in FROZEN_SETTINGS.items():
        print(f"  {key:25} {current[key]} / {value}  {match(current[key] == value)}")
    print("\nÖteki üretim ayarları:")
    print(f"  transkript dil listesi    {','.join(LANGUAGES)}")
    print(f"  transkript biçimi         {QuestionsRequest.model_fields['transcript_mode'].default}")
    print(f"  koşul sırası              {', '.join(CONDITIONS)}; video başına {TOPIC_COUNT} konu, konu başına 1 soru")
    print("  destek kontrolü           kapalı")
    print(f"  konu çıkarma              en fazla {TOPIC_RETRIES} kez daha denenir")
    print(f"  teknik hata               video-koşul isteği en fazla {REQUEST_RETRIES} kez daha denenir")
    print(f"  OpenAI istemcisi          kendi içinde en fazla {DEFAULT_MAX_RETRIES} kez daha dener (kayda girmez)")

    print(f"\nVideolar ({len(videos)}, {SELECTION_FILE.relative_to(REPO_ROOT).as_posix()}; önbellek dil listesi {','.join(LANGUAGES)}; "
          "önbellek dosyasının SHA-256 değeri):")
    for field, video_id in videos:
        transcript = cached_transcript(video_id)
        state = f"önbellekte, {word_count(transcript)} kelime, {transcript_sha256(video_id)}" if transcript else "ÖNBELLEKTE YOK"
        print(f"  {field:10} {video_id}  {state}")

    freeze = freeze_problems()
    print("\nDondurma denetimi: " + ("geçti (istem özetleri ve ayarlar dondurulmuş değerlerde)" if not freeze else "; ".join(freeze)))
    checks = run_checks(videos, out_dir, git)
    problems = [p for check in checks for p in check.problems]
    print("--calistir öncesi denetimler:")
    for check in checks:
        print(f"  [{'GEÇMEDİ' if check.problems else 'geçti'}] {check.name}")
        for problem in check.problems:
            print(f"      - {problem}")
    failed = sum(1 for check in checks if check.problems)
    print("Sonuç: " + (f"{len(checks)} denetimin {failed} tanesi geçmedi; bu durumda --calistir hiçbir istek atmaz"
                       if failed else f"{len(checks)} denetimin hepsi geçti"))
    e = estimate()
    print(f"\nTahmin (pilot 2 questions-v3 ve pilot 1 konu çıkarma ortalamalarıyla; örnek sayısı {e['samples']}):")
    print(f"  {e['api_requests']} API isteği ({e['videos']} video × konu çıkarma + 2 koşul), yaklaşık {e['llm_calls']} model çağrısı "
          "(yeniden denemeler hariç)")
    print(f"  ~{e['prompt_tokens']} girdi + ~{e['completion_tokens']} çıktı token; ~{e['cost_usd']:.2f} USD "
          f"(liste fiyatı {PRICE_IN} / {PRICE_OUT} USD / 1M token)")
    return problems


def configure_environment() -> None:
    """Üretimin dil listesi: seçimdeki önbellekle aynı (TRANSCRIPT_LANGUAGES=tr)."""
    from app.config import get_settings

    os.environ["TRANSCRIPT_LANGUAGES"] = ",".join(LANGUAGES)
    get_settings.cache_clear()


def main(argv: list[str] | None = None, client=None) -> int:
    parser = argparse.ArgumentParser(description="Ana deney üretimi (docs/ana-deney-protokolu.md).")
    parser.add_argument("--cikti", type=Path, required=True, help="Sonuç dosyalarının klasörü; depo dışında olmalı")
    parser.add_argument("--calistir", action="store_true", help="Gerçek üretim (verilmezse kuru çalıştırma)")
    parser.add_argument("--video", help="Yalnızca bu video (secim.json'daki kimlik)")
    parser.add_argument("--eksik", action="store_true", help="Var olan yarım dosyalarda yanıt dönmemiş koşulları tamamlar")
    args = parser.parse_args(argv)
    configure_environment()
    videos = load_videos()
    if args.video:
        videos = [(f, v) for f, v in videos if v == args.video]
        if not videos:
            print(f"Hata: {args.video} secim.json'da yok.")
            return 1
    if not args.calistir:
        dry_run(videos, args.cikti)
        return 0
    problems, git = preflight(videos, args.cikti)
    if problems:
        print("Denetimler geçmedi; hiçbir istek atılmadı:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    if client is None:
        from fastapi.testclient import TestClient

        from app.main import app

        client = TestClient(app)
    try:
        result = produce(videos, args.cikti, client, git, args.eksik)
    except ProductionError as exc:
        print(f"Hata: {exc.console}")
        return 1
    return 1 if result["stopped"] else 0


if __name__ == "__main__":
    sys.path.insert(0, str(BACKEND))
    raise SystemExit(main())
