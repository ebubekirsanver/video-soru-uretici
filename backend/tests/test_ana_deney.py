"""Ana deney üretim betiği (experiment/ana_deney.py). Sahte LLM, sahte gömme, sahte transkriptler; ağ yok."""

import hashlib
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import frozen
from app.config import get_settings
from app.main import app
from app.services.bloom import seeded_mapping
from app.services.embeddings import get_embedder_provider
from app.services.llm import LLMCallError, get_llm
from app.services.prompts import load_prompt
from app.services.retrieval import TranscriptIndex, get_index_provider
from app.services.transcript import Segment, Transcript
from app.services.transcript_cache import cache_path, write_cached
from evaluation.common import REPO_ROOT
from evaluation.export import export
from experiment import ana_deney as ad

VIDEOS = ad.load_videos()
SENTENCE = "hücre zarı seçici geçirgendir ve madde alışverişini düzenler"
TOPICS_SYSTEM = load_prompt("topics_v1_system.txt")


def call_error(code):
    return LLMCallError(f"OpenAI çağrısı başarısız: Error code: {code} - {{'error': {{'message': 'x'}}}}")


class FakeEmbedder:
    model = "fake-embedder"

    def embed(self, texts):
        return [[1.0, 0.0, 0.0] for _ in texts]


class FakeLLM:
    """Konu çıkarma ve soru üretimi; istenirse konu sayısı, hata ya da özel yanıt verilir."""

    model = "fake-model"

    def __init__(self):
        self.topic_counts = []  # sıradaki konu çıkarma çağrılarının konu sayıları
        self.question_events = []  # sıradaki soru çağrıları: None (normal), istisna ya da metin
        self.override = None  # konu -> yanıt metni (None ise normal)
        self.calls = []

    def complete(self, system, user, json_mode=False, max_tokens=None):
        if system == TOPICS_SYSTEM:
            self.calls.append(("topics", None))
            n = self.topic_counts.pop(0) if self.topic_counts else 6
            return json.dumps({"topics": [{"title": f"Konu {i}", "description": f"açıklama {i}"} for i in range(1, n + 1)]},
                              ensure_ascii=False)
        topic = re.search(r"Konu: (.+)", user).group(1).strip()
        self.calls.append(("question", topic))
        if self.question_events:
            event = self.question_events.pop(0)
            if isinstance(event, Exception):
                raise event
            if isinstance(event, str):
                return event
        if self.override and (text := self.override(topic)) is not None:
            return text
        return json.dumps({"questions": [{
            "reasoning": "gerekçe", "question": f"{topic} hakkında hangisi doğrudur?",
            "options": ["Doğru seçenek", "Yanlış bir", "Yanlış iki", "Yanlış üç"], "correct_index": 0,
            "explanation": "açıklama", "source_quote": SENTENCE}]}, ensure_ascii=False)

    def count(self, kind):
        return sum(1 for k, _ in self.calls if k == kind)


class SpyClient:
    """TestClient'ı sarar; istek yollarını ve koşulları sırasıyla kaydeder."""

    def __init__(self):
        self.client = TestClient(app)
        self.log = []

    def post(self, path, json=None):
        self.log.append((path, (json or {}).get("context_mode")))
        return self.client.post(path, json=json)


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("SAVE_RUNS", "true")
    monkeypatch.setenv("RUNS_DIR", str(tmp_path / "runs"))
    monkeypatch.setenv("TRANSCRIPT_CACHE", "true")
    monkeypatch.setenv("TRANSCRIPT_CACHE_DIR", str(tmp_path / "transcripts"))
    monkeypatch.setenv("TRANSCRIPT_LANGUAGES", "tr")  # main() da bunu yapar; monkeypatch sonunda geri alır
    get_settings.cache_clear()
    for _, video_id in VIDEOS:
        write_cached(Transcript(video_id, "tr", True, [Segment(f"{SENTENCE} {i}", i * 10.0, 10.0) for i in range(5)]), ["tr"])
    monkeypatch.setattr(ad, "git_state", lambda: ("abc1234", []))
    llm = FakeLLM()
    index = TranscriptIndex(FakeEmbedder(), path=tmp_path / "chroma")
    app.dependency_overrides[get_llm] = lambda: llm
    app.dependency_overrides[get_index_provider] = lambda: (lambda: index)
    app.dependency_overrides[get_embedder_provider] = lambda: (lambda: index.embedder)
    yield {"llm": llm, "out": tmp_path / "cikti", "tmp": tmp_path}
    app.dependency_overrides.clear()
    get_settings.cache_clear()


def run(env, *extra, client=None):
    return ad.main(["--cikti", str(env["out"]), "--calistir", *extra], client=client)


def result_file(env, index=0):
    field, video_id = VIDEOS[index]
    return env["out"] / f"{field}-{video_id}.json"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


# --- Kuru çalıştırma ve denetimler ------------------------------------------------------------


def test_dry_run_sends_nothing_and_writes_nothing(env, capsys):
    assert ad.main(["--cikti", str(env["out"])]) == 0
    out = capsys.readouterr().out
    assert "KURU ÇALIŞTIRMA" in out and "Dondurma denetimi: geçti" in out and "USD" in out
    assert all(video_id in out for _, video_id in VIDEOS) and "kelime" in out
    assert env["llm"].calls == [] and not env["out"].exists()
    assert not (env["tmp"] / "runs").exists() or not any((env["tmp"] / "runs").iterdir())


def test_frozen_constant_values_unchanged():
    # test_ana_deney_dondurma.py'nin eskiden kendi içinde tuttuğu değerler (taşındıktan sonra aynı)
    assert frozen.FROZEN_PROMPT_SHA256 == {
        "questions_v3_system.txt": "26d2b278157b624ded86e876770cdbe717f28e13f5e1edf94550563eb2b2f200",
        "questions_v3_user.txt": "fb3afd1e683db116fdd39b05eccb9568fa84871eab8ff593ee8f8c2c37dab2f0",
        "bloom_levels.json": "29c6df32b4541d8f3dd0ff59749e1646a539bc9e7f8598588962b6441adbdd95",
        "topics_v1_system.txt": "943ab874bdf9a8786991fff1283797c1438b7efa491fda4dba9a0991ca526660",
        "topics_v1_user.txt": "68969432197ff661ec6a4957b243fc36be24501c7785f9c418a0b0c4962f0f4d",
    }
    assert ad.freeze_problems() == []


def test_changed_prompt_hash_stops_before_requests(env, monkeypatch, capsys):
    monkeypatch.setitem(frozen.FROZEN_PROMPT_SHA256, "questions_v3_system.txt", "0" * 64)
    assert run(env) == 1
    assert "istem dosyası değişmiş: questions_v3_system.txt" in capsys.readouterr().out
    assert env["llm"].calls == [] and not env["out"].exists()


@pytest.mark.parametrize("key,value", [("openai_model", "gpt-4o"), ("temperature", 0.7), ("k", 3)])
def test_changed_setting_stops_before_requests(env, monkeypatch, capsys, key, value):
    original = ad.current_settings
    monkeypatch.setattr(ad, "current_settings", lambda: {**original(), key: value})
    assert run(env) == 1
    assert f"ayar dondurulmuş değerde değil: {key}" in capsys.readouterr().out
    assert env["llm"].calls == [] and not env["out"].exists()


def test_model_from_environment_is_checked(env, monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4o")
    get_settings.cache_clear()
    assert any("openai_model" in p for p in ad.freeze_problems())


def test_output_inside_repo_refused(env, capsys):
    target = REPO_ROOT / "docs" / "bulgular" / "ana-deney-deneme"
    assert ad.main(["--cikti", str(target), "--calistir"]) == 1
    assert "depo içinde olamaz" in capsys.readouterr().out
    assert env["llm"].calls == [] and not target.exists()


def test_missing_transcript_stops_before_requests(env, capsys):
    cache_path(VIDEOS[3][1], ["tr"]).unlink()
    assert run(env) == 1
    assert f"transkripti önbellekte olmayan video: {VIDEOS[3][1]}" in capsys.readouterr().out
    assert env["llm"].calls == []


def test_dirty_app_tree_and_save_runs_and_languages_checked(env, monkeypatch):
    monkeypatch.setattr(ad, "git_state", lambda: ("abc1234", [" M backend/app/routers.py"]))
    monkeypatch.setenv("SAVE_RUNS", "false")
    monkeypatch.setenv("TRANSCRIPT_LANGUAGES", "tr,en")
    get_settings.cache_clear()
    problems, _ = ad.preflight(VIDEOS, env["out"])
    assert any("commit'lenmemiş değişiklik" in p for p in problems)
    assert any("SAVE_RUNS" in p for p in problems) and any("TRANSCRIPT_LANGUAGES" in p for p in problems)


@pytest.mark.parametrize("status,detail,technical", [
    (502, "OpenAI çağrısı başarısız: Error code: 429 - {'error': 'rate'}", True),
    (502, "OpenAI çağrısı başarısız: Error code: 500 - x", True),
    (502, "OpenAI çağrısı başarısız: Error code: 503 - x", True),
    (502, "OpenAI çağrısı başarısız: Connection error.", True),
    (502, "OpenAI çağrısı başarısız: Request timed out.", True),
    (502, "OpenAI çağrısı başarısız: Error code: 400 - bad request", False),
    (502, "OpenAI çağrısı başarısız: Error code: 401 - auth", False),
    (502, "LLM boş yanıt döndürdü.", False),
    (502, "Konu yanıtı geçerli JSON değil.", False),
    (503, "OpenAI çağrısı başarısız: Error code: 503 - x", False),  # API'nin kendi 503'ü (ör. gömme yok)
    (404, "Bu videoda altyazılar kapalı.", False),
])
def test_technical_error_list(status, detail, technical):
    assert ad.is_technical(status, detail) is technical
    assert 429 in ad.TECHNICAL_HTTP_STATUS and all(c in ad.TECHNICAL_HTTP_STATUS for c in (500, 502, 503, 504))
    assert set(ad.TECHNICAL_EXCEPTIONS) == {"APIConnectionError", "APITimeoutError"}


# --- Akış ---------------------------------------------------------------------------------------


def test_single_video_flow_same_topics_levels_and_full_before_rag(env):
    spy = SpyClient()
    field, video_id = VIDEOS[0]
    assert run(env, "--video", video_id, client=spy) == 0
    assert spy.log == [("/api/topics", None), ("/api/questions", "full"), ("/api/questions", "rag")]
    data = load(result_file(env))
    assert data["status"] == ad.COMPLETE and data["git_commit"] == "abc1234"
    assert data["bloom_levels"] == seeded_mapping(video_id, 6)
    texts = [t["text"] for t in data["topics"]["items"]]
    for mode in ("full", "rag"):
        tg = data["runs"][mode]["topic_generation"]
        assert tg["topics"] == texts and [m["bloom_level"] for m in tg["bloom_mapping"]] == data["bloom_levels"]
        assert tg["bloom_mapping_source"] == "request" and tg["context_mode"] == mode
        assert data["runs"][mode]["response"]["prompt_version"] == "questions-v3"
    assert data["runs"]["rag"]["topic_generation"]["k"] == 5
    assert data["prompt_sha256"] == frozen.FROZEN_PROMPT_SHA256 and data["settings"]["openai_model"] == "gpt-4o-mini"
    assert len(data["attempts"]["topics"]) == len(data["attempts"]["full"]) == len(data["attempts"]["rag"]) == 1
    assert data["tokens"]["total_tokens"] == 0  # sahte LLM token bildirmiyor
    assert env["llm"].count("topics") == 1 and env["llm"].count("question") == 12


def test_technical_error_retried_at_most_twice_and_recorded(env):
    env["llm"].question_events = [call_error(503), call_error(429)]  # full: ilk iki deneme düşer, üçüncüsü olur
    assert run(env, "--video", VIDEOS[0][1]) == 0
    data = load(result_file(env))
    full = data["attempts"]["full"]
    assert [a["status"] for a in full] == [502, 502, 200] and [a["technical"] for a in full] == [True, True, False]
    assert "Error code: 503" in full[0]["error"] and data["status"] == ad.COMPLETE


def test_technical_error_three_times_stops(env, capsys):
    env["llm"].question_events = [call_error(503)] * 3
    assert run(env, "--video", VIDEOS[0][1]) == 1
    data = load(result_file(env))
    assert len(data["attempts"]["full"]) == 3 and "full" not in data["runs"] and data["status"] == ad.PARTIAL
    assert "3 denemede de sürdü" in data["error"]["detail"]
    assert "rag" not in data["runs"] and data["attempts"]["rag"] == []


def test_invalid_and_empty_questions_not_retried(env):
    responses = {"Konu 1: açıklama 1": json.dumps({"questions": []}), "Konu 2: açıklama 2": "bu JSON değil",
                 "Konu 3: açıklama 3": json.dumps({"questions": [{"question": "eksik alanlı"}]})}
    env["llm"].override = lambda topic: responses.get(topic)
    assert run(env, "--video", VIDEOS[0][1]) == 0
    data = load(result_file(env))
    for mode in ("full", "rag"):
        assert len(data["attempts"][mode]) == 1  # yanıt döndü: yeniden deneme yok
        counts = data["runs"][mode]["topic_generation"]["outcome_counts"]
        assert counts == {"ok": 3, "empty": 1, "invalid": 2, "duplicate": 0}
    per_topic = data["runs"]["full"]["topic_generation"]["per_topic"]
    assert per_topic[1]["outcome"] == "invalid" and per_topic[1]["content_error"] == "LLM yanıtı geçerli JSON değil."
    assert env["llm"].count("question") == 12


def test_non_technical_error_stops_and_eksik_keeps_answered_condition(env):
    field, video_id = VIDEOS[0]
    env["llm"].question_events = [None] * 6 + [call_error(400)]  # full tamam, rag 400 ile düşer (teknik değil)
    assert run(env, "--video", video_id) == 1
    data = load(result_file(env))
    assert "full" in data["runs"] and "rag" not in data["runs"] and len(data["attempts"]["rag"]) == 1
    assert data["status"] == ad.PARTIAL and "teknik olmayan hata" in data["error"]["detail"]
    full_before = data["runs"]["full"]
    calls_before = env["llm"].count("question")

    assert run(env, "--video", video_id) == 0  # --eksik olmadan: dosya var, atlanır
    assert env["llm"].count("question") == calls_before
    assert run(env, "--video", video_id, "--eksik") == 0
    data = load(result_file(env))
    assert data["runs"]["full"] == full_before  # yanıt dönmüş koşul yeniden çalışmadı
    assert data["status"] == ad.COMPLETE and env["llm"].count("question") == calls_before + 6
    assert env["llm"].count("topics") == 1 and len(data["resumed_at"]) == 1


def test_topic_extraction_retried_then_stops(env, capsys):
    env["llm"].topic_counts = [5, 4, 7 - 3]
    assert run(env) == 1
    data = load(result_file(env))
    assert data["status"] == ad.NO_TOPICS and len(data["attempts"]["topics"]) == 3
    assert [a["topic_count"] for a in data["attempts"]["topics"]] == [5, 4, 4]
    assert env["llm"].count("question") == 0 and not result_file(env, 1).exists()  # üretim durdu
    assert ad.main(["--cikti", str(env["out"]), "--calistir", "--eksik"], client=None) == 1  # danışmana kalır


def test_topic_extraction_second_attempt_succeeds(env):
    env["llm"].topic_counts = [5]
    assert run(env, "--video", VIDEOS[0][1]) == 0
    data = load(result_file(env))
    assert [a.get("topic_count") for a in data["attempts"]["topics"]] == [5, 6] and data["status"] == ad.COMPLETE


def test_existing_file_not_overwritten(env):
    path = result_file(env)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"status": "yarim", "not": "elle"}), encoding="utf-8")
    assert run(env, "--video", VIDEOS[0][1]) == 0
    assert load(path) == {"status": "yarim", "not": "elle"} and env["llm"].calls == []


def test_secret_in_response_not_written(env, capsys):
    secret = "sk-" + "A" * 30
    env["llm"].override = lambda topic: json.dumps({"questions": [{
        "reasoning": "r", "question": f"{topic} için {secret} nedir?", "options": ["a", "b", "c", "d"], "correct_index": 0,
        "explanation": "e", "source_quote": SENTENCE}]}, ensure_ascii=False)
    assert run(env, "--video", VIDEOS[0][1]) == 1
    assert "gizli bilgi deseni bulundu (API anahtarı)" in capsys.readouterr().out
    text = result_file(env).read_text(encoding="utf-8")  # konu adımından kalan hâli
    assert secret not in text and '"full"' not in json.dumps(load(result_file(env))["runs"])


def test_other_secret_patterns_warn_but_do_not_stop(env, capsys):
    """Yetki başlığı, e-posta, .env, yerel yol, si= üretimi durdurmaz; alan ve desen adıyla kaydedilir."""
    email, local = "ornek@example.com", r"C:\Users\x\dosya.py"
    env["llm"].override = lambda topic: json.dumps({"questions": [{
        "reasoning": "r", "question": f"{topic}: {email} adresi ve .env dosyası?", "options": ["a", "b", "c", local],
        "correct_index": 0, "explanation": "Authorization başlığı", "source_quote": SENTENCE}]}, ensure_ascii=False)
    assert run(env, "--video", VIDEOS[0][1]) == 0
    data = load(result_file(env))
    assert data["status"] == ad.COMPLETE
    warnings = data[ad.WARNINGS_FIELD]
    kinds = {w["desen"] for w in warnings}
    assert {"e-posta", ".env", "yerel yol", "yetki başlığı"} <= kinds and "API anahtarı" not in kinds
    assert all(w["alan"].startswith("runs.") for w in warnings)
    assert {w["alan"].split(".")[1] for w in warnings} == {"full", "rag"}
    assert email not in json.dumps(warnings) and "Users" not in json.dumps(warnings)  # eşleşen metin yazılmaz
    assert "gizli bilgi uyarısı" in capsys.readouterr().out


def test_secret_warnings_paths():
    data = {"a": {"b": ["temiz", "x@y.com"]}, "Authorization": 1, ad.WARNINGS_FIELD: [{"desen": ".env"}],
            "url": "https://youtu.be/abc?si=xyz"}
    assert ad.secret_warnings(data) == [
        {"alan": "a.b[1]", "desen": "e-posta"},
        {"alan": "Authorization", "desen": "yetki başlığı"},
        {"alan": "url", "desen": "paylaşım kodu"},
    ]
    assert ad.secret_warnings({"k": "sk-" + "A" * 30}) == []  # API anahtarı uyarı değil, durdurur


# --- Bütün üretim, export ve özet ------------------------------------------------------------------


def test_full_production_export_and_summary(env, tmp_path):
    assert run(env) == 0
    paths = [env["out"] / f"{f}-{v}.json" for f, v in VIDEOS]
    assert all(load(p)["status"] == ad.COMPLETE for p in paths)
    summary = (env["out"] / ad.SUMMARY_FILE).read_text(encoding="utf-8")
    for p in paths:
        assert f"| {p.name} | `{hashlib.sha256(p.read_bytes()).hexdigest()}` |" in summary
    assert "Toplam soru: 144." in summary and "abc1234" in summary
    assert "hakkında hangisi doğrudur" not in summary and "Konu 1" not in summary  # soru ve konu metni yok
    assert f"## Gizli bilgi uyarıları ({ad.WARNINGS_FIELD})\n\nÜretimi durdurmayan" in summary and "Yok." in summary
    assert all(load(p)[ad.WARNINGS_FIELD] == [] for p in paths)

    key = export(paths, 7, tmp_path / "dagitim", tmp_path / "gizli", ad.SELECTION_FILE, "questions-v3")
    assert key["question_count"] == 144 and len(key["videos"]) == 12 and key["incomplete_pairs"] == []
    assert (tmp_path / "dagitim" / "degerlendirici-A.xlsx").exists() and (tmp_path / "gizli" / "anahtar.json").exists()

    # Tamamlanmış dosyalar yeniden çalıştırılmaz
    calls = len(env["llm"].calls)
    assert run(env) == 0 and len(env["llm"].calls) == calls


def test_summary_lists_secret_warnings(env):
    env["llm"].override = lambda topic: json.dumps({"questions": [{
        "reasoning": "r", "question": f"{topic}: ornek@example.com?", "options": ["a", "b", "c", "d"],
        "correct_index": 0, "explanation": "e", "source_quote": SENTENCE}]}, ensure_ascii=False)
    assert run(env) == 0
    summary = (env["out"] / ad.SUMMARY_FILE).read_text(encoding="utf-8")
    assert "| Dosya | Alan | Desen |" in summary and "| e-posta |" in summary
    assert f"| {VIDEOS[0][0]}-{VIDEOS[0][1]}.json | `runs.full." in summary
    assert "ornek@example.com" not in summary
