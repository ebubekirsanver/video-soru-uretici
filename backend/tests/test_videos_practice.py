"""Video kaydı, şema geçişi ve öğrenci alıştırması. Sahte LLM ve sahte oEmbed; ağ ve gerçek model çağrısı yok."""

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.schemas import QuestionsResponse
from app.services import protected_videos, store, video_title
from app.services.llm import LLMCallError, get_llm
from app.services.transcript import Segment, Transcript
from app.services.transcript_cache import write_cached

VID, OTHER = "dQw4w9WgXcQ", "abcdefghijk"
URL = f"https://www.youtube.com/watch?v={VID}"
SUMMARY = {"summary": "Işığın İzmir'deki öyküsü.", "topics": [{"title": "Kırılma", "start_seconds": 0}]}
# Ayrıntılı özetin dört çağrısı tek sözlükte: her adım kendi alanlarını okur (ayrıntılı testler: test_detailed_summary.py)
DETAILED = {"facts": [{"fact": "Işık ortam değiştirince kırılır.", "quote": "ışık ortam değiştirince kırılır"}],
            "overview": "Işığın İzmir'deki öyküsü.", "sections": [{"title": "Kırılma", "facts": [1]}],
            "description": "Işık kırılır.", "key_points": [], "terms": [],
            "results": [{"sentence": 1, "reason": "aynısı", "verdict": "destekleniyor"}]}
SUMMARY_CALLS = 4  # tek pencere, düzenleme, tek bölümün yazımı ve denetimi

client = TestClient(app)


class FakeLLM:
    model = "fake-model"

    def __init__(self, reply):
        self.reply, self.calls = reply, 0

    def complete(self, system, user, json_mode=False, max_tokens=None):
        self.calls += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return json.dumps(self.reply, ensure_ascii=False)


@pytest.fixture
def llm(monkeypatch):
    transcript = Transcript(VID, "tr", True, [Segment("ışık ortam değiştirince kırılır", 0.0, 12.5)])
    monkeypatch.setattr("app.routers.fetch_transcript", lambda video_id, languages: transcript)
    fake = FakeLLM(DETAILED)
    fake.transcript = transcript
    app.dependency_overrides[get_llm] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


class FakeOEmbed:
    def __init__(self):
        self.calls, self.result = [], {"title": "  Işık ve  gölge "}

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params, timeout))
        if isinstance(self.result, Exception):
            raise self.result
        if isinstance(self.result, httpx.Response):
            self.result.request = httpx.Request("GET", url)
            return self.result
        return httpx.Response(200, json=self.result, request=httpx.Request("GET", url))


@pytest.fixture(autouse=True)
def oembed(monkeypatch):
    fake = FakeOEmbed()
    monkeypatch.setattr(video_title.httpx, "get", fake.get)
    return fake


def make_set(times=(30.0, None, 10.0, 10.0), video_id=VID):
    questions = [
        {"question": f"Soru {i}", "options": ["a", "b", "c", "d"], "correct_index": 1, "explanation": "açıklama",
         "source_quote": f"alıntı {i}", "source_start_seconds": t, "verified": t is not None,
         "quote_match": "exact" if t is not None else None, "topic": "Konu: metin", "bloom_level": "Anlama"}
        for i, t in enumerate(times, 1)
    ]
    response = QuestionsResponse(
        video_id=video_id, transcript_mode="clean", model="fake-model", prompt_version="questions-v3", context_mode="rag",
        requested_count=6, returned_count=len(times), verified_count=sum(t is not None for t in times), questions=questions)
    return client.get(f"/api/sets/{store.create_set(response, 100.0)}").json()


def decide(data, name, decision, **extra):
    question = next(q for q in data["questions"] if q["question"] == name)
    response = client.post(f"/api/sets/{data['set_id']}/questions/{question['question_id']}/decision",
                           json={"decision": decision, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def names(data):
    return [q["question"] for q in data["questions"]]


def rows(sql):
    with closing(sqlite3.connect(get_settings().app_db)) as conn:
        return conn.execute(sql).fetchall()


# --- Şema geçişi ------------------------------------------------------------------------

# Görev 40'taki (commit edbda12) sürüm 1 şeması. Kodla birlikte değişmesin diye burada ayrıca yazılıdır.
V1 = """
CREATE TABLE question_sets (seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, video_id TEXT NOT NULL,
    duration_seconds REAL, created_at TEXT NOT NULL, context_mode TEXT NOT NULL, transcript_mode TEXT NOT NULL,
    prompt_version TEXT NOT NULL, support_prompt_version TEXT, model TEXT NOT NULL, requested_count INTEGER NOT NULL);
CREATE TABLE questions (id TEXT PRIMARY KEY, set_id TEXT NOT NULL REFERENCES question_sets(id), position INTEGER NOT NULL,
    question TEXT NOT NULL, options TEXT NOT NULL, correct_index INTEGER NOT NULL, explanation TEXT NOT NULL,
    source_quote TEXT NOT NULL, source_start_seconds REAL, verified INTEGER NOT NULL, quote_match TEXT, topic TEXT,
    bloom_level TEXT, support TEXT, UNIQUE (set_id, position));
CREATE TABLE decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, question_id TEXT NOT NULL REFERENCES questions(id),
    decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'pending')), reasons TEXT NOT NULL, note TEXT,
    created_at TEXT NOT NULL);
CREATE INDEX decisions_question ON decisions (question_id, id);
CREATE TRIGGER decisions_no_update BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT, 'kararlar güncellenmez'); END;
CREATE TRIGGER decisions_no_delete BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT, 'kararlar silinmez'); END;
INSERT INTO question_sets VALUES
    (1, 'set-a', 'dQw4w9WgXcQ', NULL, '2026-12-28T02:50:00+03:00', 'rag', 'clean', 'questions-v3', NULL, 'gpt-4o-mini', 6),
    (2, 'set-b', 'dQw4w9WgXcQ', 90.5, '2026-12-28T02:55:00+03:00', 'full', 'clean', 'questions-v3', NULL, 'gpt-4o-mini', 6),
    (3, 'set-c', 'abcdefghijk', NULL, '2026-12-28T02:58:00+03:00', 'rag', 'clean', 'questions-v3', NULL, 'gpt-4o-mini', 6);
INSERT INTO questions VALUES
    ('s1', 'set-a', 1, 'Işık?', '["a","b","c","d"]', 0, 'ç', 'alıntı', 693.2, 1, 'exact', 'Konu', 'Anlama', NULL),
    ('s2', 'set-a', 2, 'Gölge?', '["a","b","c","d"]', 3, 'ç', 'alıntı', NULL, 0, NULL, 'Konu', 'Yaratma', NULL),
    ('s3', 'set-b', 1, 'Ses?', '["a","b","c","d"]', 2, 'ç', 'alıntı', 5.0, 1, 'exact', 'Konu', 'Anlama', NULL),
    ('s4', 'set-c', 1, 'Isı?', '["a","b","c","d"]', 2, 'ç', 'alıntı', 5.0, 1, 'exact', 'Konu', 'Anlama', NULL);
INSERT INTO decisions (question_id, decision, reasons, note, created_at) VALUES
    ('s1', 'approved', '[]', NULL, '2026-12-28T03:00:00+03:00'),
    ('s1', 'pending', '[]', NULL, '2026-12-28T03:01:00+03:00'),
    ('s1', 'approved', '[]', 'iyi', '2026-12-28T03:02:00+03:00'),
    ('s2', 'rejected', '["wording"]', 'ığüş', '2026-12-28T03:03:00+03:00');
PRAGMA user_version = 1;
"""
V1_SET_COLUMNS = ("seq, id, video_id, duration_seconds, created_at, context_mode, transcript_mode, prompt_version, "
                  "support_prompt_version, model, requested_count")
V1_DATA = (f"SELECT {V1_SET_COLUMNS} FROM question_sets", "SELECT * FROM questions", "SELECT * FROM decisions")


@pytest.fixture
def v1_database():
    path = Path(get_settings().app_db)
    path.parent.mkdir(parents=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript(V1)
    return [rows(sql) for sql in V1_DATA]


def test_version_1_database_is_migrated_without_loss(v1_database):
    data = client.get("/api/sets/set-a").json()
    assert rows("PRAGMA user_version") == [(3,)] and [rows(sql) for sql in V1_DATA] == v1_database
    assert [(q["question"], q["status"], q["note"]) for q in data["questions"]] == [
        ("Işık?", "approved", "iyi"), ("Gölge?", "rejected", "ığüş")]
    assert data["practice_token"] is None and data["title"] is None
    # Var olan setlerin videoları özeti boş olarak eklenir
    assert rows("SELECT video_id, duration_seconds, summary, created_at FROM videos ORDER BY video_id") == [
        ("abcdefghijk", None, None, "2026-12-28T02:58:00+03:00"), (VID, 90.5, None, "2026-12-28T02:50:00+03:00")]
    videos = client.get("/api/videos").json()
    assert [(v["video_id"], v["has_summary"], v["last_set"]["set_id"]) for v in videos] == [(VID, False, "set-b"), (OTHER, False, "set-c")]
    # Karar geçmişi hâlâ değiştirilemez ve geçiş ikinci kez çalışmaz
    with pytest.raises(sqlite3.IntegrityError):
        rows("DELETE FROM decisions")
    get_settings.cache_clear()
    assert client.get("/api/sets/set-a").json() == data and len(rows("SELECT * FROM videos")) == 2


def test_failed_migration_is_rolled_back(v1_database, monkeypatch):
    good = store._MIGRATIONS
    monkeypatch.setattr(store, "_MIGRATIONS", (good[0], (*good[1], "INSERT INTO olmayan_tablo VALUES (1)")))
    with pytest.raises(sqlite3.OperationalError):
        store.list_sets()
    assert rows("PRAGMA user_version") == [(1,)] and [rows(sql) for sql in V1_DATA] == v1_database
    assert rows("SELECT COUNT(*) FROM sqlite_master WHERE name = 'videos'") == [(0,)]
    assert "practice_token" not in str(rows("SELECT sql FROM sqlite_master"))
    monkeypatch.setattr(store, "_MIGRATIONS", good)
    assert len(store.list_sets()) == 3


# --- Videolar ---------------------------------------------------------------------------


def test_summary_is_created_once(llm, oembed):
    first = client.post("/api/videos", json={"url": URL})
    assert first.status_code == 200, first.text
    data = first.json()
    assert (data["video_id"], data["title"], data["detailed_summary"]["overview"]) == (VID, "Işık ve gölge", DETAILED["overview"])
    assert data["summary"] is None and data["topics"] == [] and data["sets"] == []
    assert client.post("/api/videos", json={"url": f"https://youtu.be/{VID}?t=9"}).json() == data
    assert llm.calls == SUMMARY_CALLS and len(oembed.calls) == 1
    url, params, timeout = oembed.calls[0]
    assert url == "https://www.youtube.com/oembed" and params["url"] == URL and timeout <= 5
    assert client.get(f"/api/videos/{VID}").json() == data
    assert client.get("/api/videos/yok").status_code == 404


def test_duration_from_cached_transcript(llm, monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSCRIPT_CACHE", "true")
    monkeypatch.setenv("TRANSCRIPT_CACHE_DIR", str(tmp_path / "transkript"))
    get_settings.cache_clear()
    write_cached(llm.transcript, get_settings().transcript_language_list)
    assert client.post("/api/videos", json={"url": URL}).json()["duration_seconds"] == 12.5


def test_video_with_set_but_no_summary_gets_summary(llm):
    data = make_set()
    before = client.get(f"/api/videos/{VID}").json()
    assert before["detailed_summary"] is None and before["summary"] is None and before["duration_seconds"] == 100.0
    after = client.post("/api/videos", json={"url": URL}).json()
    assert llm.calls == SUMMARY_CALLS and after["detailed_summary"]["overview"] == DETAILED["overview"] and after["duration_seconds"] == 100.0
    assert [s["set_id"] for s in after["sets"]] == [data["set_id"]]


@pytest.mark.parametrize("failure", [
    httpx.ConnectTimeout("zaman aşımı"), httpx.ReadTimeout("zaman aşımı"), httpx.ConnectError("ağ yok"),
    httpx.Response(401), httpx.Response(200, text="<html>"), httpx.Response(200, json={}),
    httpx.Response(200, json=[]), httpx.Response(200, json={"title": None}), httpx.Response(200, json={"title": "  "}),
], ids=repr)
def test_title_failure_does_not_break_request_and_is_retried(llm, oembed, failure):
    oembed.result = failure
    response = client.post("/api/videos", json={"url": URL})
    assert response.status_code == 200 and response.json()["title"] is None and response.json()["detailed_summary"]
    oembed.result = {"title": "Sonradan gelen"}
    assert client.post("/api/videos", json={"url": URL}).json()["title"] == "Sonradan gelen"
    assert llm.calls == SUMMARY_CALLS and len(oembed.calls) == 2


def test_failed_summary_is_not_stored(llm, oembed):
    llm.reply = LLMCallError("OpenAI çağrısı başarısız: deneme")
    assert client.post("/api/videos", json={"url": URL}).status_code == 502
    assert client.get("/api/videos").json() == [] and oembed.calls == []
    assert client.post("/api/videos", json={"url": "https://example.com/x"}).status_code == 422


def test_main_experiment_video_refused(llm, oembed):
    video = next(iter(json.loads(protected_videos.SELECTION_FILE.read_text(encoding="utf-8"))["videos"]))
    responses = [client.post(path, json={"url": video, "context_mode": "rag", "count": 6} if path == "/api/sets" else {"url": video})
                 for path in ("/api/videos", "/api/sets")]
    assert [r.status_code for r in responses] == [409, 409] and responses[0].json() == responses[1].json()
    assert llm.calls == 0 and oembed.calls == [] and client.get("/api/videos").json() == []


def test_unreadable_protected_list(llm, oembed, monkeypatch, tmp_path):
    monkeypatch.setattr(protected_videos, "SELECTION_FILE", tmp_path / "yok.json")
    assert client.post("/api/videos", json={"url": URL}).status_code == 503
    assert llm.calls == 0 and oembed.calls == []


def test_unusable_database_refused_before_model_call(llm, oembed):
    make_set()
    rows("PRAGMA user_version = 99")
    assert client.post("/api/videos", json={"url": URL}).status_code == 500
    assert llm.calls == 0 and oembed.calls == []


def test_list_has_last_set_and_newest_activity_first(monkeypatch):
    clock = iter(f"2026-12-28T10:00:{i:02d}+03:00" for i in range(60))
    monkeypatch.setattr(store, "_now", lambda: next(clock))
    first, last = make_set(), make_set((1.0, 2.0))
    make_set(video_id=OTHER)
    assert [v["video_id"] for v in client.get("/api/videos").json()] == [OTHER, VID]
    decide(first, "Soru 1", "approved")  # eski sete verilen karar da videonun son işlemidir
    decide(last, "Soru 1", "approved")
    token = client.post(f"/api/sets/{last['set_id']}/practice").json()["practice_token"]
    videos = client.get("/api/videos").json()
    assert [v["video_id"] for v in videos] == [VID, OTHER]
    shown = videos[0]["last_set"]
    assert (shown["set_id"], shown["pending_count"], shown["approved_count"], shown["rejected_count"]) == (last["set_id"], 1, 1, 0)
    assert shown["practice_token"] == token and videos[1]["last_set"]["practice_token"] is None
    assert [s["set_id"] for s in client.get(f"/api/videos/{VID}").json()["sets"]] == [last["set_id"], first["set_id"]]


def test_summary_and_questions_endpoints_store_nothing(llm):
    llm.reply = SUMMARY
    assert client.post("/api/summary", json={"url": URL}).status_code == 200
    llm.reply = {"questions": []}
    assert client.post("/api/questions", json={"url": URL, "context_mode": "full", "topics": ["Işık"], "bloom_levels": ["Anlama"]}).status_code == 200
    assert not Path(get_settings().app_db).exists()


# --- Onay ekranı: sıra ve yeni gerekçe --------------------------------------------------


def test_questions_ordered_by_source_time():
    data = make_set()
    assert [(q["question"], q["position"]) for q in data["questions"]] == [("Soru 3", 3), ("Soru 4", 4), ("Soru 1", 1), ("Soru 2", 2)]


def test_duplicate_reason():
    assert decide(make_set(), "Soru 4", "rejected", reasons=["duplicate"])["reasons"] == ["duplicate"]


# --- Alıştırma --------------------------------------------------------------------------


def all_keys(value):
    if isinstance(value, dict):
        return set(value).union(*map(all_keys, value.values()))
    return set().union(*map(all_keys, value)) if isinstance(value, list) else set()


def practice(data):
    return client.post(f"/api/sets/{data['set_id']}/practice")


def test_practice_needs_an_approved_question():
    data = make_set()
    decide(data, "Soru 1", "rejected", reasons=["other"])
    assert practice(data).status_code == 409
    decide(data, "Soru 3", "approved")
    first = practice(data)
    assert first.status_code == 200 and list(first.json()) == ["practice_token"]
    token = first.json()["practice_token"]
    assert len(token) >= 20 and token != data["set_id"] and practice(data).json()["practice_token"] == token
    assert client.get(f"/api/sets/{data['set_id']}").json()["practice_token"] == token
    assert client.post("/api/sets/yok/practice").status_code == 404
    assert client.get("/api/practice/yok").status_code == 404
    assert client.get(f"/api/practice/{data['set_id']}").status_code == 404


def test_practice_response_leaks_nothing():
    data = make_set()
    for name in ("Soru 1", "Soru 2", "Soru 3"):
        decide(data, name, "approved", note="gizli not")
    decide(data, "Soru 4", "rejected", reasons=["duplicate"], note="gizli not")
    token = practice(data).json()["practice_token"]
    response = client.get(f"/api/practice/{token}")
    body = response.json()
    assert names(body) == ["Soru 3", "Soru 1", "Soru 2"]  # kaynak zamanına göre, zamanı olmayan sonda
    assert all_keys(body) == {"video_id", "title", "duration_seconds", "questions", "question", "options", "correct_index",
                              "explanation", "source_quote", "source_start_seconds"}
    secrets = [data["set_id"], "gizli not", "duplicate", "approved", "Soru 4", "Anlama", *(q["question_id"] for q in data["questions"])]
    assert not [s for s in secrets if s in response.text]
    # Modelin yazdığı, videoda bulunamayan alıntı öğrenciye gitmez
    assert body["questions"][2]["source_quote"] is None and body["questions"][2]["source_start_seconds"] is None


def test_undone_approval_leaves_practice():
    data = make_set()
    decide(data, "Soru 1", "approved")
    decide(data, "Soru 3", "approved")
    token = practice(data).json()["practice_token"]
    decide(data, "Soru 1", "pending")
    assert names(client.get(f"/api/practice/{token}").json()) == ["Soru 3"]
    decide(data, "Soru 3", "rejected", reasons=["other"])
    response = client.get(f"/api/practice/{token}")
    assert response.status_code == 200 and response.json()["questions"] == []
    decide(data, "Soru 1", "approved")
    assert names(client.get(f"/api/practice/{token}").json()) == ["Soru 1"]


def test_practice_has_no_write_endpoint():
    """Öğrencinin cevabı sunucuya gönderilmez: alıştırma adresleri yalnızca okur."""
    methods = {m for path, item in app.openapi()["paths"].items() if re.match(r"/api/practice", path) for m in item}
    assert methods == {"get"}
