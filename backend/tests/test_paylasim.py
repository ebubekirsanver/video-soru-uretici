"""Paylaşım modu ve arka plan işleri (Görev 48). Sahte LLM ve transkript, geçici veritabanı; ağ ve gerçek çağrı yok."""

import json
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import routers_jobs, share
from app.config import BACKEND_DIR, get_settings
from app.main import app
from app.services import protected_videos, store
from app.services.embeddings import EmbeddingUnavailable, get_embedder_provider
from app.services.jobs import KEEP_FINISHED, JobRunner
from app.services.llm import LLMCallError, get_llm, get_summary_llm
from app.services.retrieval import get_index_provider
from app.services.transcript import Segment, Transcript

VID = "dQw4w9WgXcQ"
CODE = "k" * 43
SENTENCE = "mitoz bölünmede kromozom sayısı yavru hücrelerde korunur ve canlı büyür"
DETAILED = {"overview": "Kısaca.", "terms": [],
            "sections": [{"title": "Mitoz", "start_seconds": 0, "description": "Mitoz anlatılır.", "key_points": [], "quotes": []}]}
QUESTION = {"reasoning": "g", "question": "Mitozda ne korunur?", "options": ["Doğru şık", "Yanlış bir", "Yanlış iki", "Yanlış üç"],
            "correct_index": 0, "explanation": "açıklama", "source_quote": SENTENCE}
TOPICS = {"topics": [{"title": f"Konu {i}", "description": f"açıklama {i}"} for i in range(1, 7)]}


def vid(i):
    return f"video{i:06d}"


class FakeLLM:
    """İstem türüne göre yanıt verir. `gate` verilirse çağrı, kapı açılana kadar bekler."""

    model = "fake-model"

    def __init__(self):
        self.calls, self.error, self.gate, self.empty = 0, None, None, False

    def complete(self, system, user, json_mode=False, max_tokens=None):
        self.calls += 1
        if self.gate:
            assert self.gate.wait(10)
        if self.error:
            raise self.error
        if '"overview"' in system + user:
            return json.dumps(DETAILED)
        if '"topics"' in system + user:
            return json.dumps(TOPICS)
        return json.dumps({"questions": [] if self.empty else [QUESTION]})


@pytest.fixture
def env(monkeypatch):
    """Sahte servisler ve temiz iş kuyruğu. `env.seconds` transkriptin süresidir."""
    llm = FakeLLM()
    llm.seconds, llm.fetches = 60.0, []

    def fetch(video_id, languages):
        llm.fetches.append(video_id)
        return Transcript(video_id, "tr", True, [Segment(SENTENCE, 0.0, llm.seconds)])

    def no_embedder():
        raise EmbeddingUnavailable("testte yok")

    monkeypatch.setattr("app.routers.fetch_transcript", fetch)
    monkeypatch.setattr("app.routers_videos.fetch_title", lambda video_id: "Başlık")
    monkeypatch.setattr(routers_jobs, "runner", JobRunner())
    app.dependency_overrides |= {get_llm: lambda: llm, get_summary_llm: lambda: llm,
                                 get_index_provider: lambda: (lambda: None), get_embedder_provider: lambda: no_embedder}
    yield llm
    if llm.gate:
        llm.gate.set()
    worker = routers_jobs.runner._worker
    if worker:
        worker.join(10)
    app.dependency_overrides.clear()


def set_env(monkeypatch, **values):
    for name, value in values.items():
        monkeypatch.setenv(name, str(value))
    get_settings.cache_clear()


@pytest.fixture
def shared(env, monkeypatch):
    set_env(monkeypatch, SHARE_MODE="true", SHARE_CODE=CODE)
    return env


def visitor(code=CODE):
    client = TestClient(app)
    assert client.post("/api/access", json={"code": code}).status_code == 200
    return client


def summary(client, video_id=VID, **extra):
    return client.post("/api/jobs", json={"kind": "summary", "url": video_id, **extra})


def questions(client, video_id=VID, **extra):
    return client.post("/api/jobs", json={"kind": "questions", "url": video_id, "context_mode": "full", "count": 6, **extra})


def wait_for(client, response, *statuses):
    assert response.status_code == 200, response.text
    statuses = statuses or ("done", "failed")
    for _ in range(1000):
        job = client.get(f"/api/jobs/{response.json()['job_id']}").json()
        if job["status"] in statuses:
            return job
        time.sleep(0.01)
    raise AssertionError(f"iş beklenen duruma gelmedi: {job}")


# --- Paylaşım kapalıyken ------------------------------------------------------------------


def test_off_by_default_and_everything_open(env):
    assert type(get_settings()).model_fields["share_mode"].default is False
    client = TestClient(app)
    for path in ("/health", "/api/videos", "/api/sets", "/openapi.json", "/docs"):
        response = client.get(path)
        assert response.status_code == 200 and "set-cookie" not in response.headers
    assert client.post("/api/videos", json={"url": VID}).status_code == 200  # doğrudan üretim duruyor
    assert client.post("/api/access", json={"code": CODE}).status_code == 404


def test_limits_do_not_apply_when_off(env, monkeypatch):
    set_env(monkeypatch, SHARE_DAILY_SUMMARIES=0, SHARE_DAILY_SETS=0, SHARE_MAX_MINUTES=0)
    client = TestClient(app)
    assert wait_for(client, summary(client))["status"] == "done"
    assert wait_for(client, summary(client, regenerate=True))["status"] == "done" and env.calls == 2
    assert wait_for(client, questions(client, check_support=True))["status"] == "done"
    assert store.daily_usage(routers_jobs._today(), "summary") == 0


# --- Erişim ----------------------------------------------------------------------------------


def test_every_other_endpoint_needs_cookie(shared):
    client = TestClient(app)
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            if (method, path) in {("get", "/health"), ("post", "/api/access"), ("get", "/api/practice/{token}")}:
                continue
            response = client.request(method, re.sub(r"\{\w+\}", "x", path), json={})
            assert response.status_code == 401 and response.json() == {"detail": share.NO_ACCESS}, (method, path)
            checked += 1
    assert checked >= 15
    for path in ("/docs", "/redoc", "/openapi.json", "/yok"):
        assert client.get(path).status_code == 401
    assert client.get("/health").status_code == 200
    assert client.get("/api/practice/yok").status_code == 404  # çerez değil, kod sorulur
    assert client.get("/api/practice/x/y").status_code == client.post("/api/practice/x").status_code == 401
    assert shared.calls == 0


def test_wrong_code_and_forged_cookies(shared):
    client = TestClient(app)
    for code in ("", "yanlış", CODE[:-1], CODE + "k", "ş" * 43):
        response = client.post("/api/access", json={"code": code})
        assert response.status_code == 401 and "set-cookie" not in response.headers
    good = share.make_cookie()
    expires, signature = good.split(".")
    late = f"{int(expires) + 1000}.{signature}"
    for value in ("", CODE, "x", ".", expires, f"{expires}.", late, f"abc.{signature}", good + "0", good[:-1]):
        assert not share.valid_cookie(value), value
        assert client.get("/api/videos", headers={"Cookie": f"{share.COOKIE_NAME}={value}"}).status_code == 401
    assert client.get("/api/videos", headers={"Cookie": f"{share.COOKIE_NAME}={good}"}).status_code == 200


def test_cookie_attributes(shared):
    http = TestClient(app).post("/api/access", json={"code": CODE})
    https = TestClient(app).post("/api/access", json={"code": CODE}, headers={"X-Forwarded-Proto": "https"})
    for response in (http, https):
        cookie = response.headers["set-cookie"]
        assert "HttpOnly" in cookie and "samesite=lax" in cookie.lower() and "Max-Age=604800" in cookie and "Path=/" in cookie
        assert CODE not in cookie and CODE not in response.text
    assert "Secure" not in http.headers["set-cookie"] and "Secure" in https.headers["set-cookie"]


@pytest.mark.parametrize("proto", ["https", "http", "https,http", "", "x"])
def test_forged_proxy_headers_do_not_grant_access(shared, proto):
    """X-Forwarded-Proto yalnızca çerezin Secure işaretini belirler; erişim denetimini etkilemez."""
    headers = {"X-Forwarded-Proto": proto, "X-Forwarded-For": "127.0.0.1", "X-Forwarded-Host": "localhost"}
    client = TestClient(app)
    assert client.get("/api/videos", headers=headers).status_code == 401
    refused = client.post("/api/access", json={"code": "x" * 43}, headers=headers)
    assert refused.status_code == 401 and "set-cookie" not in refused.headers
    cookie = {"Cookie": f"{share.COOKIE_NAME}={share.make_cookie()}"}
    assert client.get("/api/videos", headers=headers | cookie).status_code == 200
    assert client.get("/api/questions", headers=headers | cookie).status_code == 404


def test_start_script_is_ascii():
    """Windows PowerShell 5.1, BOM'suz UTF-8 dosyadaki Türkçe karakterleri yanlış okur."""
    assert (BACKEND_DIR.parent / "paylas.ps1").read_bytes().isascii()


def test_old_code_and_expired_cookie(shared, monkeypatch):
    client = visitor()
    assert client.get("/api/videos").status_code == 200
    assert not share.valid_cookie(share.make_cookie(now=time.time() - share.COOKIE_SECONDS - 1))
    set_env(monkeypatch, SHARE_CODE="y" * 43)
    assert client.get("/api/videos").status_code == 401
    assert client.post("/api/access", json={"code": CODE}).status_code == 401


def test_only_needed_paths_open_even_with_cookie(shared):
    client = visitor()
    for method, path in (("GET", "/docs"), ("GET", "/openapi.json"), ("GET", "/redoc"), ("POST", "/api/questions"), ("POST", "/api/summary"),
                         ("POST", "/api/topics"), ("POST", "/api/transcript"), ("GET", "/api/videosx")):
        assert client.request(method, path, json={"url": VID}).status_code == 404, path
    for path in ("/api/videos", f"/api/videos/{VID}/summary", "/api/sets"):  # sınırları atlayan doğrudan üretim
        assert client.post(path, json={"url": VID, "context_mode": "full", "count": 6}).status_code == 403, path
    assert shared.calls == 0


def test_response_headers(shared, monkeypatch):
    client = visitor()
    for response in (client.get("/api/videos"), TestClient(app).get("/api/videos"), client.get("/api/practice/yok")):
        assert (response.headers["x-robots-tag"], response.headers["x-content-type-options"], response.headers["cache-control"]) == (
            "noindex, nofollow", "nosniff", "no-store")
    set_env(monkeypatch, SHARE_MODE="false")
    assert "x-robots-tag" not in client.get("/api/videos").headers


def test_next_forwards_the_same_paths():
    """Next.js'in aktardığı liste ile backend'in izin listesi aynı kalmalı."""
    config = (BACKEND_DIR.parent / "frontend" / "next.config.ts").read_text(encoding="utf-8")
    listed = json.loads(re.search(r"SHARED_PATHS = (\[.*?\]);", config).group(1))
    assert {*listed, "/health"} == set(share._ALLOWED)


@pytest.mark.parametrize("code", ["", "k" * (share.MIN_CODE_LENGTH - 1)])
def test_server_does_not_start_without_code(monkeypatch, code):
    set_env(monkeypatch, SHARE_MODE="true", SHARE_CODE=code)
    with pytest.raises(share.ShareConfigError):
        with TestClient(app):
            pass
    # Başlangıç denetimi atlansa bile boş kod kimseye kapı açmaz
    client = TestClient(app)
    assert client.post("/api/access", json={"code": code}).status_code == 401 and client.get("/api/videos").status_code == 401


def test_server_starts_with_code_or_when_off(monkeypatch):
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
    set_env(monkeypatch, SHARE_MODE="true", SHARE_CODE=CODE)
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200


def test_practice_opens_without_cookie(shared):
    client = visitor()
    data = client.get(f"/api/sets/{wait_for(client, questions(client))['result_id']}").json()
    decision = client.post(f"/api/sets/{data['set_id']}/questions/{data['questions'][0]['question_id']}/decision", json={"decision": "approved"})
    assert decision.status_code == 200
    token = client.post(f"/api/sets/{data['set_id']}/practice").json()["practice_token"]
    student = TestClient(app)
    assert len(student.get(f"/api/practice/{token}").json()["questions"]) == 1
    assert student.get(f"/api/sets/{data['set_id']}").status_code == 401


# --- İşler ------------------------------------------------------------------------------------


def test_job_states_and_repeat_request(env):
    env.gate = threading.Event()
    client = TestClient(app)
    first = summary(client)
    assert first.json()["status"] in ("queued", "running") and first.json()["result_id"] is None
    wait_for(client, first, "running")
    second = summary(client, "abcdefghijk")
    assert client.get(f"/api/jobs/{second.json()['job_id']}").json()["status"] == "queued"  # tek işçi
    assert summary(client, f"https://youtu.be/{VID}").json()["job_id"] == first.json()["job_id"]
    other = questions(client)  # aynı video, başka tür: ayrı iş
    assert other.json()["job_id"] != first.json()["job_id"]
    active = client.get("/api/jobs", params={"video_id": VID}).json()
    assert [j["job_id"] for j in active] == [first.json()["job_id"], other.json()["job_id"]]
    env.gate.set()
    done = wait_for(client, first)
    assert (done["status"], done["result_id"], done["error"]) == ("done", VID, None)
    assert client.get(f"/api/videos/{VID}").json()["title"] == "Başlık"
    assert wait_for(client, second)["result_id"] == "abcdefghijk"
    set_id = wait_for(client, other)["result_id"]
    assert client.get(f"/api/sets/{set_id}").json()["video_id"] == VID
    assert client.get("/api/jobs", params={"video_id": VID}).json() == []
    assert client.get("/api/jobs/yok").status_code == 404


def test_stored_summary_opens_without_queue_or_model(env):
    client = TestClient(app)
    wait_for(client, summary(client))
    env.gate = threading.Event()
    busy = summary(client, "abcdefghijk")
    ready = summary(client).json()  # sırada iş varken de hemen açılır
    assert (ready["status"], ready["result_id"]) == ("done", VID)
    assert summary(client, detailed=True).json()["status"] == "done"
    env.gate.set()
    wait_for(client, busy)
    assert env.calls == 2


def test_regenerate_and_detailed(env):
    client = TestClient(app)
    assert summary(client, detailed=True).status_code == 404  # kayıtlı olmayan video
    wait_for(client, summary(client))
    assert wait_for(client, summary(client, regenerate=True))["status"] == "done" and env.calls == 2


def test_failed_job_can_be_retried(env):
    env.error = LLMCallError("OpenAI çağrısı başarısız: sk-abcdefgh12345678")
    client = TestClient(app)
    failed = wait_for(client, summary(client))
    assert failed["status"] == "failed" and failed["result_id"] is None and failed["error"]["status_code"] == 502
    assert "başarısız" in failed["error"]["detail"] and "abcdefgh" not in failed["error"]["detail"]
    env.error = None
    assert wait_for(client, summary(client))["status"] == "done"


def test_unexpected_error_does_not_stop_worker(env):
    env.error = RuntimeError(r"C:\Users\biri\gizli.txt")
    client = TestClient(app)
    failed = wait_for(client, summary(client))
    assert failed["error"] == {"status_code": 500, "detail": "Sunucuda beklenmeyen bir hata oluştu."}
    env.error = None
    assert wait_for(client, summary(client))["status"] == "done"


def test_no_question_job_is_done_without_set(env):
    env.empty = True
    client = TestClient(app)
    job = wait_for(client, questions(client))
    assert job["status"] == "done" and job["result_id"] is None and client.get("/api/sets").json() == []


def test_bad_requests_start_no_job(env):
    client = TestClient(app)
    assert summary(client, "https://example.com/x").status_code == 422
    assert client.post("/api/jobs", json={"kind": "baska", "url": VID}).status_code == 422
    assert client.post("/api/jobs", json={"kind": "questions", "url": VID}).status_code == 422  # context_mode zorunlu
    assert env.calls == 0 and env.fetches == []


def test_finished_jobs_are_bounded():
    runner = JobRunner()
    jobs = [runner.add_done("summary", VID, VID) for _ in range(KEEP_FINISHED + 5)]
    assert len(runner._jobs) == KEEP_FINISHED and runner.get(jobs[0].id) is None and runner.get(jobs[-1].id) is jobs[-1]


# --- Harcama sınırları ----------------------------------------------------------------------------


def test_daily_limit_and_day_change(shared, monkeypatch):
    set_env(monkeypatch, SHARE_DAILY_SUMMARIES=2, SHARE_DAILY_SETS=1)
    now = [datetime(2026, 12, 29, 20, 59, tzinfo=timezone.utc)]  # Türkiye'de 23.59
    monkeypatch.setattr(routers_jobs, "_now", lambda: now[0].astimezone(routers_jobs.TURKEY))
    client = visitor()
    for i in range(2):
        assert wait_for(client, summary(client, vid(i)))["status"] == "done"
    refused = summary(client, vid(2))
    assert refused.status_code == 429
    assert refused.json()["detail"] == "Bugünlük özet hakkı doldu. Yarın yeniden deneyebilirsiniz."
    assert summary(client, vid(0)).json()["status"] == "done"  # kayıtlı özet açılır
    # Soru hakkı ayrı sayılır
    assert wait_for(client, questions(client, vid(0)))["status"] == "done"
    assert "soru üretme hakkı" in questions(client, vid(0)).json()["detail"]
    now[0] = datetime(2026, 12, 29, 21, 0, tzinfo=timezone.utc)  # Türkiye'de gece yarısı
    assert wait_for(client, summary(client, vid(2)))["status"] == "done"
    assert store.daily_usage("2026-12-29", "summary") == 2 and store.daily_usage("2026-12-30", "summary") == 1


def test_waiting_jobs_count_towards_limits(shared, monkeypatch):
    shared.gate = threading.Event()
    client = visitor()
    wait_for(client, summary(client, vid(0)), "running")
    waiting = [summary(client, vid(i)) for i in range(1, 6)]
    assert all(r.status_code == 200 for r in waiting)
    refused = summary(client, vid(6))
    assert refused.status_code == 429 and "bekliyor" in refused.json()["detail"]
    assert summary(client, vid(5)).json()["job_id"] == waiting[4].json()["job_id"]  # var olan iş yine döner
    shared.gate.set()
    wait_for(client, waiting[-1])
    # 6 hak kullanıldı. Sıradaki işler de haktan sayılır: sınır 8 iken iki iş alınır, üçüncüsü alınmaz
    set_env(monkeypatch, SHARE_DAILY_SUMMARIES=8)
    shared.gate = threading.Event()
    last = [summary(client, vid(i)) for i in range(7, 9)]
    assert "hakkı doldu" in summary(client, vid(9)).json()["detail"]
    shared.gate.set()
    assert [wait_for(client, r)["status"] for r in last] == ["done", "done"]


def test_use_daily_never_exceeds_limit():
    assert [store.use_daily("g", "summary", 2) for _ in range(3)] == [True, True, False] and store.daily_usage("g", "summary") == 2


def test_long_video_is_refused_before_model_and_not_counted(shared):
    client = visitor()
    shared.seconds = 3601.0
    for send in (summary, questions):
        job = wait_for(client, send(client))
        assert job["error"]["status_code"] == 413 and "60 dakika" in job["error"]["detail"]
    assert shared.calls == 0 and [store.daily_usage(routers_jobs._today(), k) for k in ("summary", "questions")] == [0, 0]
    shared.seconds = 3600.0
    assert wait_for(client, summary(client))["status"] == "done"


@pytest.mark.parametrize("extra", [{"check_support": True}, {"topics": ["a"] * 6}, {"transcript_mode": "raw"},
                                   {"prompt_version": "questions-v4"}, {"k": 10}], ids=str)
def test_extra_question_options_refused(shared, extra):
    assert questions(visitor(), **extra).status_code == 403 and shared.calls == 0


def test_regenerate_refused(shared):
    client = visitor()
    wait_for(client, summary(client))
    assert summary(client, regenerate=True).status_code == 403 and shared.calls == 1


def test_main_experiment_video_still_refused(shared):
    video = next(iter(json.loads(protected_videos.SELECTION_FILE.read_text(encoding="utf-8"))["videos"]))
    client = visitor()
    assert [send(client, video).status_code for send in (summary, questions)] == [409, 409]
    assert shared.calls == 0 and shared.fetches == [] and not Path(get_settings().app_db).exists()


@pytest.mark.parametrize("status, detail", [
    (502, "OpenAI çağrısı başarısız: Incorrect API key provided: sk-abc***"),
    (503, "OPENAI_API_KEY tanımlı değil (.env dosyasını kontrol et)."),
    (503, r"Gömme modeli yüklenemedi: C:\Users\biri\.cache\model"),
    (500, "sqlite: /home/biri/veri.db"),
    (404, r"C:\Users\biri\transcripts"),
])
def test_no_internal_detail_in_share_mode(shared, status, detail):
    shown = routers_jobs.public_detail(status, detail)
    assert not re.search(r"[A-Za-z]:\\|/home|\.env|sk-|API|biri|sqlite", shown) and shown.endswith(".")


def test_useful_messages_are_kept_in_share_mode(shared):
    for status, detail in ((404, "Bu videoda altyazılar kapalı."), (503, "YouTube bu ağdan gelen istekleri geçici olarak engelledi; bekleyin.")):
        assert routers_jobs.public_detail(status, detail) == detail


def test_embedding_path_does_not_reach_the_visitor(shared):
    def broken():
        raise EmbeddingUnavailable(r"C:\Users\biri\.cache\model bulunamadı")

    app.dependency_overrides[get_index_provider] = lambda: broken
    client = visitor()
    job = wait_for(client, questions(client, context_mode="rag"))
    assert job["error"] == {"status_code": 503, "detail": routers_jobs.GENERIC_MESSAGES[503]}
