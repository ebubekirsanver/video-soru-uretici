"""Soru setleri ve öğretmen kararları (Aşama 13). Sahte LLM, geçici veritabanı; ağ ve gerçek model çağrısı yok."""

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.services import protected_videos, store
from app.services.embeddings import EmbeddingUnavailable, get_embedder_provider
from app.services.llm import LLMCallError, get_llm
from app.services.retrieval import get_index_provider
from app.services.transcript import Segment, Transcript
from app.services.transcript_cache import write_cached

VID = "dQw4w9WgXcQ"
SENTENCE = "mitoz bölünmede kromozom sayısı yavru hücrelerde korunur ve canlı büyür"
BODY = {"url": VID, "context_mode": "full", "topics": ["Mitoz: ığüşöç İĞÜŞÖÇ", "Mayoz"], "bloom_levels": ["Yaratma", "Hatırlama"]}
STATE_FIELDS = ("status", "reasons", "note", "decided_at")

client = TestClient(app)


def question(text, quote):
    return {"reasoning": "gerekçe", "question": text, "options": ["Doğru şık", "Yanlış bir", "Yanlış iki", "Yanlış üç"],
            "correct_index": 0, "explanation": "Işığın İzmir'deki öyküsü", "source_quote": quote}


# İlk sorunun alıntısı transkriptte var; ikincisininki yok (kaynak zamanı null)
QUESTIONS = [question("Mitozda ığüşöç İĞÜŞÖÇ nedir?", SENTENCE), question("Mayoz hangi hücrede olur?", "bu cümle transkriptte hiç geçmiyor inanın")]


class FakeLLM:
    model = "fake-model"

    def __init__(self, questions):
        self.questions, self.calls = questions, 0

    def complete(self, system, user, json_mode=False, max_tokens=None):
        self.calls += 1
        if isinstance(self.questions, Exception):
            raise self.questions
        if not self.questions:
            return json.dumps({"questions": []})
        return json.dumps({"questions": [self.questions[(self.calls - 1) % len(self.questions)]]}, ensure_ascii=False)


@pytest.fixture
def use(monkeypatch):
    transcript = Transcript(VID, "tr", True, [Segment("giriş", 0.0, 12.5), Segment(SENTENCE, 12.5, 10.0)])
    monkeypatch.setattr("app.routers.fetch_transcript", lambda video_id, languages: transcript)

    def no_embedder():
        raise EmbeddingUnavailable("testte yok")

    def start(questions=QUESTIONS):
        llm = FakeLLM(questions)
        app.dependency_overrides[get_llm] = lambda: llm
        app.dependency_overrides[get_index_provider] = lambda: (lambda: None)
        app.dependency_overrides[get_embedder_provider] = lambda: no_embedder
        return llm

    start.transcript = transcript
    yield start
    app.dependency_overrides.clear()


def create(use):
    use()
    response = client.post("/api/sets", json=BODY)
    assert response.status_code == 200, response.text
    return response.json()


def decide(data, body, index=0, set_id=None):
    return client.post(f"/api/sets/{set_id or data['set_id']}/questions/{data['questions'][index]['question_id']}/decision", json=body)


def db_rows(sql):
    with closing(sqlite3.connect(get_settings().app_db)) as conn:
        return conn.execute(sql).fetchall()


# --- Saklama ----------------------------------------------------------------------------


def test_create_and_read_back(use):
    data = create(use)
    assert client.get(f"/api/sets/{data['set_id']}").json() == data
    assert (data["video_id"], data["context_mode"], data["prompt_version"], data["model"]) == (VID, "full", "questions-v3", "fake-model")
    assert (data["requested_count"], data["returned_count"], data["verified_count"]) == (2, 2, 1)
    assert data["duration_seconds"] is None  # testte transkript önbelleği kapalı
    assert len(data["set_id"]) >= 20 and "support_prompt_version" not in data
    first, second = data["questions"]
    # Türkçe karakterler ve null kaynak zamanı
    assert first["question"] == QUESTIONS[0]["question"] and first["topic"] == BODY["topics"][0]
    assert first["explanation"] == "Işığın İzmir'deki öyküsü" and first["options"][first["correct_index"]] == "Doğru şık"
    assert first["source_start_seconds"] == 12.5 and first["verified"] is True and first["bloom_level"] == "Yaratma"
    assert second["source_start_seconds"] is None and second["verified"] is False and second["quote_match"] is None
    assert [q["position"] for q in data["questions"]] == [1, 2] and "support" not in first
    assert all([q[f] for f in STATE_FIELDS] == ["pending", [], None, None] for q in data["questions"])


def test_same_questions_as_api_questions(use):
    data = create(use)
    use()
    plain = client.post("/api/questions", json=BODY).json()
    extra = {"question_id", "position", *STATE_FIELDS}
    assert [{k: v for k, v in q.items() if k not in extra} for q in data["questions"]] == plain["questions"]
    assert {k: v for k, v in data.items() if k in plain and k != "questions"} == {k: v for k, v in plain.items() if k != "questions"}


def test_record_survives_restart(use):
    data = create(use)
    assert decide(data, {"decision": "approved"}).status_code == 200
    get_settings.cache_clear()
    with TestClient(app) as reopened:
        questions = reopened.get(f"/api/sets/{data['set_id']}").json()["questions"]
    assert [q["status"] for q in questions] == ["approved", "pending"]
    assert db_rows("PRAGMA user_version") == [(store.SCHEMA_VERSION,)]


def test_duration_from_cached_transcript(use, monkeypatch, tmp_path):
    monkeypatch.setenv("TRANSCRIPT_CACHE", "true")
    monkeypatch.setenv("TRANSCRIPT_CACHE_DIR", str(tmp_path / "transkript"))
    get_settings.cache_clear()
    write_cached(use.transcript, get_settings().transcript_language_list)
    assert create(use)["duration_seconds"] == 22.5


def test_support_result_is_stored(use):
    use([*QUESTIONS, {**QUESTIONS[0]}])
    data = client.post("/api/sets", json={**BODY, "check_support": True}).json()
    assert data["support_prompt_version"] and all(q["support"]["label"] for q in data["questions"])
    assert client.get(f"/api/sets/{data['set_id']}").json() == data


def test_newer_database_is_refused_before_generation(use):
    create(use)
    with closing(sqlite3.connect(get_settings().app_db)) as conn:
        conn.execute("PRAGMA user_version = 99")
    llm = use()
    response = client.post("/api/sets", json=BODY)
    assert response.status_code == 500 and "açılamadı" in response.json()["detail"] and llm.calls == 0


def test_list_newest_first_with_counts(use):
    assert client.get("/api/sets").json() == []
    first, second = create(use), create(use)
    decide(first, {"decision": "approved"})
    decide(first, {"decision": "rejected", "reasons": ["other"]}, index=1)
    rows = client.get("/api/sets").json()
    assert [r["set_id"] for r in rows] == [second["set_id"], first["set_id"]]
    counts = [[r[k] for k in ("question_count", "pending_count", "approved_count", "rejected_count")] for r in rows]
    assert counts == [[2, 2, 0, 0], [2, 0, 1, 1]] and rows[0]["video_id"] == VID


def test_empty_generation_not_stored(use):
    llm = use([])
    response = client.post("/api/sets", json=BODY)
    data = response.json()
    assert response.status_code == 200 and data["set_id"] is None and data["questions"] == []
    assert llm.calls == 2 and data["requested_count"] == 2 and data["returned_count"] == 0
    assert client.get("/api/sets").json() == []


def test_api_questions_stores_nothing(use):
    use()
    assert client.post("/api/questions", json=BODY).status_code == 200
    assert not Path(get_settings().app_db).exists()
    assert client.get("/api/sets").json() == []


def test_context_mode_required_and_errors_same_as_questions(use):
    llm = use()
    assert client.post("/api/sets", json={"url": VID}).status_code == 422
    assert client.post("/api/sets", json={"url": VID, "context_mode": None}).status_code == 422
    assert client.post("/api/sets", json={"url": VID, "context_mode": "full", "count": 5}).status_code == 422
    assert llm.calls == 0
    for body in ({**BODY, "url": "https://example.com/x"}, BODY):
        use(LLMCallError("OpenAI çağrısı başarısız: deneme"))
        one, two = (client.post(path, json=body) for path in ("/api/questions", "/api/sets"))
        assert (one.status_code, one.json()) == (two.status_code, two.json())
    assert two.status_code == 502 and client.get("/api/sets").json() == []


# --- Kararlar ---------------------------------------------------------------------------


def test_approve_reject_undo_keep_history(use):
    data = create(use)
    approved = decide(data, {"decision": "approved"}).json()
    assert approved["status"] == "approved" and approved["decided_at"]
    rejected = decide(data, {"decision": "rejected", "reasons": ["wording", "caption_error", "wording"], "note": "  ığüş  "}).json()
    assert (rejected["status"], rejected["reasons"], rejected["note"]) == ("rejected", ["wording", "caption_error"], "ığüş")
    stored = client.get(f"/api/sets/{data['set_id']}").json()["questions"][0]
    assert {k: stored[k] for k in STATE_FIELDS} == {k: rejected[k] for k in STATE_FIELDS}
    undone = decide(data, {"decision": "pending"}).json()
    assert (undone["status"], undone["reasons"], undone["note"]) == ("pending", [], None)
    assert [r[0] for r in db_rows("SELECT decision FROM decisions ORDER BY id")] == ["approved", "rejected", "pending"]


@pytest.mark.parametrize("sql", ["UPDATE decisions SET decision = 'pending'", "DELETE FROM decisions"])
def test_decisions_are_append_only(use, sql):
    decide(create(use), {"decision": "approved"})
    with pytest.raises(sqlite3.IntegrityError):
        db_rows(sql)


@pytest.mark.parametrize("body", [
    {"decision": "rejected"},
    {"decision": "rejected", "reasons": []},
    {"decision": "rejected", "reasons": ["bilinmeyen"]},
    {"decision": "approved", "reasons": ["other"]},
    {"decision": "pending", "reasons": ["other"]},
    {"decision": "belki"},
    {"decision": "approved", "note": "a" * 501},
])
def test_invalid_decision_rejected(use, body):
    data = create(use)
    assert decide(data, body).status_code == 422
    assert db_rows("SELECT COUNT(*) FROM decisions") == [(0,)]


def test_note_of_500_characters_accepted(use):
    assert decide(create(use), {"decision": "approved", "note": "ş" * 500}).json()["note"] == "ş" * 500


def test_other_sets_question_and_missing_set(use):
    first, second = create(use), create(use)
    assert decide(first, {"decision": "approved"}, set_id=second["set_id"]).status_code == 404
    assert decide(first, {"decision": "approved"}, set_id="yok").status_code == 404
    assert client.get("/api/sets/yok").status_code == 404
    assert db_rows("SELECT COUNT(*) FROM decisions") == [(0,)]


def test_frontend_reason_labels_match_codes():
    """Etiketler arayüzdedir (frontend/lib/review.ts); kodlar şemadakiyle aynı ve aynı sırada olmalı."""
    from typing import get_args

    from app.schemas import RejectReason

    source = (Path(__file__).resolve().parents[2] / "frontend" / "lib" / "review.ts").read_text(encoding="utf-8")
    assert re.findall(r'code: "(\w+)"', source) == list(get_args(RejectReason))


# --- Ana deney koruması -----------------------------------------------------------------


def selection():
    return json.loads(protected_videos.SELECTION_FILE.read_text(encoding="utf-8"))


def test_protected_list_is_selected_and_reserve_videos():
    data = selection()
    reserves = {r["video_id"] for f in data["alanlar"].values() for r in f["siralama"] if r["rol"] == "yedek"}
    assert len(data["videos"]) == 12 and len(reserves) == 15
    assert protected_videos.protected_video_ids() == set(data["videos"]) | reserves


@pytest.mark.parametrize("kind", ["seçilen", "yedek"])
def test_main_experiment_video_refused_without_model_call(use, kind):
    data, llm = selection(), use()
    if kind == "seçilen":
        video = next(iter(data["videos"]))
    else:
        video = next(r["video_id"] for r in data["alanlar"]["tarih"]["siralama"] if r["rol"] == "yedek")
    response = client.post("/api/sets", json={**BODY, "url": f"https://www.youtube.com/watch?v={video}&t=5"})
    assert response.status_code == 409
    assert response.json()["detail"] == "Bu video ana deney listesinde. Ana deney bitmeden bu ekranda soru üretilemez."
    assert llm.calls == 0 and client.get("/api/sets").json() == []


@pytest.mark.parametrize("content", [None, "{bozuk", "[]", '{"videos": {}, "alanlar": {}}'])
def test_unreadable_list_refuses_generation(use, monkeypatch, tmp_path, caplog, content):
    path = tmp_path / "secim.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    monkeypatch.setattr(protected_videos, "SELECTION_FILE", path)
    llm = use()
    assert client.post("/api/sets", json=BODY).status_code == 503
    assert llm.calls == 0 and "Ana deney video listesi okunamadı" in caplog.text
