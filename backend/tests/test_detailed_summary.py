"""Ayrıntılı özet (summary-v5.1): tek çağrı, etiket, alıntı ve terim denetimi, saklama. Sahte LLM; ağ ve gerçek model çağrısı yok."""

import json
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app import routers_videos
from app.config import get_settings
from app.main import app
from app.schemas import QuestionsResponse
from app.services import llm as llm_module
from app.services import protected_videos, store
from app.services.detailed_summary import MAX_TOKENS, MAX_TOKENS_PLAIN, SentenceLocator, _term_words, has_punctuation, term_in_words
from app.services.llm import LLMCallError, LLMNotConfigured, LLMTruncated, get_llm, get_summary_llm
from app.services.prompts import load_prompt
from app.services.runs import load_run
from app.services.transcript import Segment, Transcript

VID = "dQw4w9WgXcQ"
URL = f"https://www.youtube.com/watch?v={VID}"
PATH = f"/api/videos/{VID}/summary"
# 10 blok: 0, 30, ..., 270. Her blokta ayırt edici bir sözcük var
SEGMENTS = [Segment(f"Blok{i} içinde kloroplastlarda ışık enerjisi besine çevrilir.", i * 30.0, 30.0) for i in range(10)]

client = TestClient(app)


def section(title, start, **changes):
    return {"title": title, "start_seconds": start, "description": f"{title} anlatımı.", "key_points": ["Gece ışık yoktur"], "quotes": [], **changes}


def reply(*sections, **changes):
    return {"overview": "Bitkiler ışıkla  besin üretir.", "sections": list(sections) or [section("Baş", 0), section("Son", 180)], "terms": [], **changes}


class FakeLLM:
    model, reasoning_effort = "fake-model", "medium"

    def __init__(self):
        self.reply, self.calls, self.segments = reply(), [], SEGMENTS

    def complete(self, system, user, json_mode=False, max_tokens=None):
        assert json_mode and system == load_prompt("summary_v5_1_system.txt")
        self.calls.append((user, max_tokens))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply if isinstance(self.reply, str) else json.dumps(self.reply, ensure_ascii=False)


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr("app.routers.fetch_transcript", lambda video_id, languages: Transcript(VID, "tr", True, fake.segments))
    monkeypatch.setattr("app.routers_videos.fetch_title", lambda video_id: "Başlık")
    app.dependency_overrides[get_summary_llm] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def runs(monkeypatch, tmp_path):
    monkeypatch.setenv("SAVE_RUNS", "true")
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    get_settings.cache_clear()
    return lambda: [load_run(p) for p in sorted((tmp_path / "runs").glob("*.json"))]


def create():
    response = client.post("/api/videos", json={"url": URL})
    assert response.status_code == 200, response.text
    return response.json()["detailed_summary"]


def execute(sql, params=()):
    with closing(sqlite3.connect(get_settings().app_db)) as conn, conn:
        return conn.execute(sql, params).fetchall()


def old_summary():
    """Görev 41'deki gibi eski biçimli özeti olan video."""
    store.ensure_ready()
    execute("INSERT INTO videos (video_id, title, summary, topics, summary_model, summary_at, created_at) VALUES (?, 'Eski', 'Eski özet.', ?, "
            "'gpt-4o-mini', '2026-12-28T03:00:00+03:00', '2026-12-28T03:00:00+03:00')",
            (VID, json.dumps([{"title": "Konu", "start_seconds": 30.0, "start_verified": True}])))


# --- Üretim -----------------------------------------------------------------------------


def test_single_call_with_whole_transcript(llm):
    llm.reply = reply(section("Baş", 0, quotes=[SEGMENTS[1].text]), section("Son", 180), terms=[{"term": "Kloroplast", "definition": "Işığın kullanıldığı yer."}])
    data = create()
    ((user, limit),) = llm.calls
    assert [int(x) for x in re.findall(r"^\[(\d+)\]", user, re.M)] == list(range(0, 300, 30)) and limit == MAX_TOKENS
    assert data["model"] == "fake-model" and data["overview"] == "Bitkiler ışıkla besin üretir."
    assert [(s["title"], s["start_seconds"], s["start_verified"], s["description"], s["key_points"]) for s in data["sections"]] == [
        ("Baş", 0, True, "Baş anlatımı.", ["Gece ışık yoktur"]), ("Son", 180, True, "Son anlatımı.", ["Gece ışık yoktur"])]
    first, last = data["sections"]
    assert (first["quote"], first["quote_start_seconds"], first["quote_verified"], first["quote_boundary"]) == (SEGMENTS[1].text, 30, True, "sentence")
    assert (last["quote"], last["quote_start_seconds"], last["quote_verified"], last["quote_boundary"]) == (None, None, False, None)
    assert data["terms"] == [{"term": "Kloroplast", "definition": "Işığın kullanıldığı yer."}]


def test_summary_uses_its_own_model(monkeypatch):
    for name in ("SUMMARY_MODEL", "SUMMARY_REASONING_EFFORT", "OPENAI_MODEL"):
        monkeypatch.delenv(name, raising=False)
    defaults = type(get_settings()).model_fields
    assert (defaults["summary_model"].default, defaults["summary_reasoning_effort"].default) == ("gpt-6.2-sol", "medium")
    monkeypatch.setenv("SUMMARY_MODEL", "ozet-modeli")
    monkeypatch.setenv("SUMMARY_REASONING_EFFORT", "")
    monkeypatch.setenv("OPENAI_MODEL", "soru-modeli")
    get_settings.cache_clear()
    assert (get_summary_llm().model, get_summary_llm().reasoning_effort) == ("ozet-modeli", None)
    assert (get_llm().model, get_llm().reasoning_effort) == ("soru-modeli", None)


def test_model_without_reasoning_gets_smaller_limit(llm, runs):
    llm.reasoning_effort = None
    create()
    assert llm.calls[0][1] == MAX_TOKENS_PLAIN and "reasoning_tokens" not in runs()[0]["metrics"]["llm_calls"][0]


# --- Başlangıç etiketleri ----------------------------------------------------------------


def test_labels_are_checked_and_sections_sorted(llm, runs):
    llm.reply = reply(section("C", 9999), section("A", "[30]"), section("B", 100), section("D", None), section("E", True))
    assert [(s["title"], s["start_seconds"], s["start_verified"]) for s in create()["sections"]] == [
        ("A", 30, True), ("B", 90, False), ("D", 90, False), ("E", 90, False), ("C", 270, False)]
    detail = runs()[0]["detailed_summary"]
    assert detail["reordered"] is True and detail["starts"][0] == {"title": "C", "given": 9999, "used": 270}


def test_incomplete_sections_are_left_out(llm, runs):
    llm.reply = reply(section("", 0), section("A", 30, description=" "), "bozuk", section("B", 60, key_points=None, quotes="x"))
    (only,) = create()["sections"]
    assert (only["title"], only["key_points"], only["quote"]) == ("B", [], None) and runs()[0]["detailed_summary"]["incomplete_sections"] == 2


# --- Alıntı -------------------------------------------------------------------------------

SOURCE = ("Tahta yüzeyler neden daha az kayar sizce? Demek ki buzlu yolda sürtünme çok fazla olmuyormuş. Bunu 10. sınıfta gördük vb. örnekler var. "
          "Beş sözcüklü cümle de yeterlidir. Araba buzlu yolda kolayca kayar ve")


@pytest.mark.parametrize("quote, problem", [
    ("Demek ki buzlu yolda sürtünme çok fazla olmuyormuş.", None), ("demek ki buzlu yolda sürtünme çok fazla olmuyormuş", None),
    ("Demek ki buzlu yolda sürtünme çok fazla", "cut_end"),  # olumsuzluk dışarıda kalır, anlam tersine döner
    ("buzlu yolda sürtünme çok fazla olmuyormuş.", "cut_start"), ("ki buzlu yolda sürtünme çok fazla", "cut_start"),
    ("Demek ki buzlu yolda sürtünme çok fazla olmaz.", "trimmed"), ("Yani demek ki buzlu yolda sürtünme çok fazla olmuyormuş.", "trimmed"),
    ("Sürtünme uzayda bambaşka bir biçimde davranır.", "not_found"), ("", "not_found"), ("...", "not_found"),
    ("Tahta yüzeyler neden daha az kayar sizce?", "question"), ("Tahta yüzeyler neden daha az kayar sizce", "question"),
    ("Bunu 10. sınıfta gördük vb.", "cut_end"), ("sürtünme çok fazla olmuyormuş.", "short"), ("Beş sözcüklü cümle de yeterlidir.", None), ("olmuyormuş. Bunu 10. sınıfta gördük vb. örnekler var.", "cut_start"),
    ("Bunu 10. sınıfta gördük vb. örnekler var.", None), ("sınıfta gördük vb. örnekler var. Beş sözcüklü", "cut_start"),  # "10." cümle sonu değildir
    ("Bunu 10. sınıfta gördük vb. örnekler", "cut_end"), ("Araba buzlu yolda kolayca kayar ve", "cut_end"),
])
def test_only_whole_sentences_are_quoted(quote, problem):
    result = SentenceLocator([Segment(SOURCE, 5.0, 10.0)]).check(quote, 0, 100)
    assert result["problem"] == problem and (result["text"] is None) == (problem is not None)


def test_quote_at_transcript_start_and_across_segments():
    locator = SentenceLocator([Segment("Bitkinin yaprağı gündüz vakti", 0.0, 5.0), Segment("ışığı besine çevirir. Gece çevirmez.", 5.0, 5.0)])
    result = locator.check("Bitkinin yaprağı gündüz vakti ışığı besine çevirir.", 0, 100)
    assert (result["text"], result["start_seconds"]) == ("Bitkinin yaprağı gündüz vakti ışığı besine çevirir.", 0)


@pytest.mark.parametrize("start, end, expected", [(60, 90, 60), (30, 60, 60), (90, 200, 0), (0, 30, 0)])
def test_repeated_quote_prefers_its_section(start, end, expected):
    """Aynı cümle baştaki tanıtım kesitinde de geçebilir; bölümdeki, sonra bölümden sonraki geçiş seçilir."""
    same = "Buzlu yolda arabalar her zaman kayar."
    locator = SentenceLocator([Segment(same, 0.0, 30.0), Segment("Merhaba.", 30.0, 30.0), Segment(same, 60.0, 30.0)])
    assert locator.check(same, start, end)["start_seconds"] == expected


def test_whole_occurrence_is_preferred_over_a_cut_one():
    sentence = "Buzlu yolda arabalar her zaman kayar."
    locator = SentenceLocator([Segment(f"Demek ki {sentence}", 0.0, 30.0), Segment(sentence, 30.0, 30.0)])
    assert locator.check(sentence, 0, 30) | {"quote": ""} == {"quote": "", "problem": None, "text": sentence, "start_seconds": 30}


def test_first_good_candidate_is_shown(llm, runs):
    llm.segments = [Segment(SOURCE + " durur.", 0.0, 30.0), *SEGMENTS[1:]]
    llm.reply = reply(section("Baş", 0, quotes=["Demek ki buzlu yolda sürtünme çok fazla olmaz.", SEGMENTS[2].text, SEGMENTS[3].text, SEGMENTS[4].text]),
                      section("Son", 180, quotes=["içinde kloroplastlarda ışık enerjisi besine çevrilir."]))
    first, last = create()["sections"]
    assert (first["quote"], first["quote_start_seconds"], last["quote"]) == (SEGMENTS[2].text, 60, None)
    quotes = runs()[0]["detailed_summary"]["quotes"]
    assert [[c["problem"] for c in q["candidates"]] for q in quotes] == [["trimmed", None, None], ["cut_start"]]


def test_transcript_without_punctuation(llm, runs):
    llm.segments = [Segment(s.text.rstrip("."), s.start, s.duration) for s in SEGMENTS]
    llm.reply = reply(section("Baş", 0, quotes=[SEGMENTS[0].text]), section("Son", 180, quotes=["Blok6 içinde kloroplastlarda ışık enerjisi besine çevrilmez"]))
    first, last = create()["sections"]
    assert (first["quote"], first["quote_boundary"]) == (SEGMENTS[0].text.rstrip("."), "unknown") and last["quote"] is None
    assert runs()[0]["detailed_summary"]["transcript_punctuated"] is False


def test_punctuation_detection():
    assert has_punctuation(SEGMENTS) and not has_punctuation([Segment("bir iki " * 200 + "üç.", 0.0, 1.0)])


# --- Kavramlar -------------------------------------------------------------------------------


def test_terms_are_checked_and_not_repeated(llm, runs):
    term = lambda name: {"term": name, "definition": "tanım"}
    llm.reply = reply(terms=[term("kloroplast"), term("mitokondri"), term("ışık enerjisi"), term("Kloroplastlar"), {"term": "ışık"}, "bozuk"])
    assert [t["term"] for t in create()["terms"]] == ["kloroplast", "ışık enerjisi"]
    assert runs()[0]["detailed_summary"]["dropped_terms"] == [{"term": "mitokondri", "reason": "not_in_transcript"}, {"term": "Kloroplastlar", "reason": "duplicate"}]


@pytest.mark.parametrize("term, text, expected", [
    ("fotosentez", "Fotosentezin sonucu", True), ("DNA", "DNA'nın yapısı", True), ("yaprak", "yaprağın yüzü", True),
    ("kitap", "Kitabı açın", True), ("su", "suyun akışı", True), ("su", "sunmak istedim", False), ("at", "atomlar küçüktür", False),
    ("ısı", "ısıyla genleşir", True), ("hidrotermal bacalar", "hidrotermal bacanın üstü", True), ("kalsiyum iyonu", "kalsiyum iyonları", True),
    ("İyon", "iyonlar", True), ("hidrotermal baca", "baca hidrotermal", False), ("Işık", "IŞIĞI kırar", True), ("...", "bir iki", False),
])
def test_term_matching_with_turkish_suffixes(term, text, expected):
    assert term_in_words(term, _term_words(text)) is expected


# --- Hatalar ----------------------------------------------------------------------------


@pytest.mark.parametrize("bad, kind", [
    (LLMCallError("bağlantı sk-abcdef123456"), "llm_failed"), (LLMTruncated("kesildi"), "llm_failed"), ("{bozuk", "invalid_json"), ("[]", "invalid_json"),
    ({"overview": "", "sections": [section("A", 0)]}, "invalid_json"), ({"overview": "a", "sections": []}, "invalid_json"),
    ({"overview": "a", "sections": [section("A", 0, description="")]}, "invalid_json"), ({"overview": "a", "sections": "x"}, "invalid_json"),
], ids=repr)
def test_unusable_reply_stores_nothing(llm, runs, bad, kind):
    llm.reply = bad
    assert client.post("/api/videos", json={"url": URL}).status_code == 502
    assert len(llm.calls) == 1 and client.get("/api/videos").json() == []
    (record,) = runs()
    assert record["error"]["kind"] == kind and "sk-abc" not in json.dumps(record)
    assert record["error"]["stage"] == ("llm_detailed_summary" if kind == "llm_failed" else "detailed_summary_parse")
    assert record["detailed_summary"]["prompt_version"] == "summary-v5.1"


def test_missing_api_key_is_503(llm, runs):
    llm.reply = LLMNotConfigured("anahtar yok")
    assert client.post("/api/videos", json={"url": URL}).status_code == 503
    assert runs()[0]["error"]["kind"] == "llm_not_configured" and runs()[0]["metrics"]["llm_calls"] == []


# --- Yeniden üretme ve eski sürümler ------------------------------------------------------


def test_regenerate_replaces_only_on_success(llm, runs):
    first = create()
    assert client.post(PATH, json={}).json()["detailed_summary"] == first and len(llm.calls) == 1
    llm.reply = LLMCallError("bağlantı")
    assert client.post(PATH, json={"regenerate": True}).status_code == 502
    assert client.get(f"/api/videos/{VID}").json()["detailed_summary"] == first
    llm.reply = reply(overview="Yeni özet.")
    assert client.post(PATH, json={"regenerate": True}).json()["detailed_summary"]["overview"] == "Yeni özet."
    assert client.get(f"/api/videos/{VID}").json()["detailed_summary"]["overview"] == "Yeni özet."
    assert [r["detailed_summary"]["regenerate"] for r in runs()].count(True) == 2


def test_simultaneous_regenerate_is_paid_once(llm, monkeypatch):
    create()
    llm.calls.clear()
    started, go = Event(), Event()
    inner = llm.complete

    def slow(*args, **kwargs):
        started.set()
        assert go.wait(10)
        return inner(*args, **kwargs)

    # İkinci istek, birincisi sürerken gelmiş sayılsın: kilidi beklemeye başladığı görülünce devam edilir
    waiting, lock = Event(), routers_videos._generating

    class WatchedLock:
        def __enter__(self):
            if lock.locked():
                waiting.set()
            lock.acquire()

        def __exit__(self, *_):
            lock.release()

    monkeypatch.setattr(routers_videos, "_generating", WatchedLock())
    llm.complete = slow
    post = lambda: client.post(PATH, json={"regenerate": True})
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(post)
        assert started.wait(10)
        second = pool.submit(post)
        assert waiting.wait(10)
        go.set()
        assert first.result().json() == second.result().json() and first.result().status_code == 200
    assert len(llm.calls) == 1


@pytest.mark.parametrize("version", ["summary-v2", "summary-v3"])
def test_older_summaries_are_still_shown(llm, version):
    create()
    base = {"start_seconds": 0.0, "start_verified": True, "quote": None, "quote_start_seconds": None, "quote_verified": False}
    sections = [base | {"title": "A", "failed": False, "description": "d", "key_points": ["k"]},
                base | {"title": "B", "failed": True, "description": "", "key_points": []}]
    stored = {"model": "gpt-4o-mini", "overview": "eski", "terms": [], "sections": sections}
    execute("UPDATE videos SET detailed_summary = ?, detailed_summary_version = ?", (json.dumps(stored), version))
    llm.calls.clear()
    for data in (client.get(f"/api/videos/{VID}").json(), client.post("/api/videos", json={"url": URL}).json(), client.post(PATH).json()):
        shown = data["detailed_summary"]
        assert data["detailed_summary_version"] == version and shown["overview"] == "eski" and shown["gaps"] == []
        assert shown["sections"] == [s | {"facts": [], "checked": None, "quote_boundary": None} for s in sections]
    assert llm.calls == []


def test_v4_summary_is_still_shown(llm):
    create()
    base = {"start_seconds": 12.5, "start_verified": True, "failed": False, "quote": None, "quote_start_seconds": None, "quote_verified": False, "quote_boundary": None}
    stored = {"model": "gpt-4o-mini", "overview": "eski", "terms": [], "gaps": [{"start_seconds": 180.0, "end_seconds": 300.0}], "sections": [
        base | {"title": "A", "description": "", "facts": ["Bilgi 1.", "Bilgi 2."], "key_points": [], "checked": False}]}
    execute("UPDATE videos SET detailed_summary = ?, detailed_summary_version = 'summary-v4'", (json.dumps(stored),))
    data = client.post("/api/videos", json={"url": URL}).json()
    assert data["detailed_summary"] == stored and data["detailed_summary_version"] == "summary-v4" and len(llm.calls) == 1


# --- Saklama ve uç noktalar -------------------------------------------------------------


def test_second_request_makes_no_model_call(llm):
    first = create()
    assert create() == first and client.post(PATH).json()["detailed_summary"] == first and len(llm.calls) == 1
    data = client.get(f"/api/videos/{VID}").json()
    assert data["detailed_summary"] == first and data["detailed_summary_version"] == "summary-v5.1" and data["summary"] is None
    assert client.get("/api/videos").json()[0]["has_summary"] is True


def test_old_summary_stays_until_detailed_is_requested(llm):
    old_summary()
    shown = client.post("/api/videos", json={"url": URL}).json()
    assert shown["summary"] == "Eski özet." and shown["detailed_summary"] is None and llm.calls == []
    llm.reply = LLMCallError("bağlantı")
    assert client.post(PATH).status_code == 502
    assert client.get(f"/api/videos/{VID}").json() == shown
    llm.reply = reply()
    after = client.post(PATH).json()
    assert after["detailed_summary"]["overview"] and (after["summary"], after["topics"], after["title"]) == (shown["summary"], shown["topics"], "Eski")


def test_detailed_summary_guards(llm, monkeypatch, tmp_path):
    protected = next(iter(json.loads(protected_videos.SELECTION_FILE.read_text(encoding="utf-8"))["videos"]))
    protected = protected if re.fullmatch(r"[\w-]{11}", protected) else protected_videos.extract_video_id(protected)
    assert client.post(f"/api/videos/{protected}/summary").status_code == 409
    assert client.post(PATH).status_code == 404 and client.post("/api/videos/kisa/summary").status_code == 422
    execute("PRAGMA user_version = 99")
    assert client.post(PATH).status_code == 500
    monkeypatch.setattr(protected_videos, "SELECTION_FILE", tmp_path / "yok.json")
    assert client.post(PATH).status_code == 503
    assert llm.calls == []


def test_run_record(llm, runs):
    llm.reply = reply(section("Baş", 0, quotes=["uydurma sözler hiçbir yerde geçmiyor burada"]), overview="Bu videoda ışık açıklanmaktadır.")
    inner = llm.complete

    def complete(*args, **kwargs):
        llm_module._last_usage.set({"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150, "reasoning_tokens": 30})
        return inner(*args, **kwargs)

    llm.complete = complete
    response = client.post("/api/videos", json={"url": URL})
    (record,) = runs()
    assert (record["record_version"], record["endpoint"], record["outcome"]) == (15, "/api/videos", "ok")
    (call,) = record["metrics"]["llm_calls"]
    assert call.pop("ms") >= 0 and call == {"purpose": "detailed_summary", "model": "fake-model", "ok": True, "prompt_tokens": 100, "completion_tokens": 50,
                                          "total_tokens": 150, "reasoning_effort": "medium", "reasoning_tokens": 30, "response_model": None, "system_fingerprint": None}
    assert {"llm_detailed_summary_ms", "detailed_summary_parse_ms"} <= set(record["metrics"]["stages"])
    detail = record["detailed_summary"]
    assert (detail["prompt_version"], detail["model"], detail["reasoning_effort"], detail["max_tokens"]) == ("summary-v5.1", "fake-model", "medium", MAX_TOKENS)
    assert detail["quotes"][0]["candidates"][0]["problem"] == "not_found"
    assert detail["announcing_phrases"] == [{"section": None, "phrases": ["bu videoda", "açıklanmaktadır"]}]
    assert "uydurma" not in response.text  # ayrıntılar yalnızca kayıttadır


def test_prompt_does_not_use_the_trial_video():
    text = load_prompt("summary_v5_1_system.txt").lower()
    assert not any(word in text for word in ("kemosentez", "karides", "hidrotermal", "bakteri", "nitrit", "fotosentez", "keçi", "gezegen", "haçlı", "malazgirt", "bizans", "selçuklu", "latin"))


def test_version_2_database_is_migrated_without_loss(monkeypatch):
    migrations = store._MIGRATIONS
    monkeypatch.setattr(store, "_MIGRATIONS", migrations[:2])
    monkeypatch.setattr(store, "SCHEMA_VERSION", 2)
    old_summary()
    question = {"question": "S", "options": ["a", "b", "c", "d"], "correct_index": 0, "explanation": "e", "source_quote": "q",
                "source_start_seconds": 1.0, "verified": True, "quote_match": "exact", "topic": "K", "bloom_level": "Anlama"}
    response = QuestionsResponse(video_id=VID, transcript_mode="clean", model="m", prompt_version="questions-v3", context_mode="full",
                                 requested_count=6, returned_count=1, verified_count=1, questions=[question])
    # Sürüm 2'ye karşı çalıştırılan create_set yeni sütunlara dokunmaz
    set_id = store.create_set(response, 100.0)
    tables = ("question_sets", "questions", "decisions")
    columns = "video_id, title, duration_seconds, summary, topics, summary_model, summary_at, created_at"
    snapshot = lambda: [execute(f"SELECT * FROM {t}") for t in tables] + [execute(f"SELECT {columns} FROM videos")]
    before = snapshot()
    monkeypatch.setattr(store, "_MIGRATIONS", migrations)
    monkeypatch.setattr(store, "SCHEMA_VERSION", len(migrations))
    video = client.get(f"/api/videos/{VID}").json()
    assert execute("PRAGMA user_version") == [(len(migrations),)] and snapshot() == before
    assert video["summary"] == "Eski özet." and video["detailed_summary"] is None and video["sets"][0]["set_id"] == set_id


def test_old_summary_endpoint_unchanged(llm):
    monkey = {"summary": "Eski biçim.", "topics": [{"title": "Konu", "start_seconds": 30}]}
    llm.complete = lambda system, user, json_mode=False, max_tokens=None: llm.calls.append(max_tokens) or json.dumps(monkey)
    app.dependency_overrides[get_llm] = lambda: llm
    data = client.post("/api/summary", json={"url": URL}).json()
    assert set(data) == {"video_id", "language", "transcript_mode", "model", "summary", "topics"} and data["summary"] == "Eski biçim."
    assert llm.calls == [None] and not Path(get_settings().app_db).exists()
