"""Ana deney üretim betiği (experiment/ana_deney.py). Sahte LLM, sahte gömme, sahte transkriptler; ağ yok."""

import hashlib
import json
import logging
import re
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import frozen
from app.config import get_settings
from app.main import app
from app.services.bloom import seeded_mapping
from app.services.embeddings import get_embedder_provider
from app.services import llm as llm_module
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


SNAPSHOT = "gpt-4o-mini-2024-07-18"
CLEAN_GIT = ad.GitState("abc1234", "tag5678")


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
        self.response_models = []  # sıradaki yanıtların bildirdiği model sürümleri; boşsa SNAPSHOT

    def complete(self, system, user, json_mode=False, max_tokens=None):
        text = self._answer(system, user)  # istisna olursa yanıt yoktur, sürüm yazılmaz
        model = self.response_models.pop(0) if self.response_models else SNAPSHOT
        llm_module._last_response.set({"response_model": model, "system_fingerprint": "fp_test"})
        return text

    def _answer(self, system, user):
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
    monkeypatch.setattr(ad, "git_state", lambda: CLEAN_GIT)
    monkeypatch.setenv("OPENAI_API_KEY", "test-anahtari")
    get_settings.cache_clear()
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
    monkeypatch.setattr(ad, "git_state", lambda: ad.GitState("abc1234", "tag5678", uncommitted=[" M backend/app/routers.py"]))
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
    assert "`ana-deney-uretim` (tag5678)" in summary and f"| {SNAPSHOT} | fp_test | 156 |" in summary
    data = [load(p) for p in paths]
    assert f"- Başlangıç: {min(d['started_at'] for d in data)}" in summary
    assert f"- Bitiş: {max(d['finished_at'] for d in data)}" in summary
    assert all(f"{name} {version}" in summary for name, version in ad.package_versions().items())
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


# --- Üretim etiketi (geçici, gerçek git deposu) ---------------------------------------------------


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "depo"

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
                        "-c", "tag.gpgsign=false", *args], cwd=root, check=True, capture_output=True)

    def write(path, text):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")

    root.mkdir()
    git("init")
    for path in ("backend/app/a.py", "backend/experiment/b.py", ad.PRODUCTION_PATHS[2], "docs/gunluk.md"):
        write(path, "ilk\n")
    git("add", ".")
    git("commit", "-m", "ilk")
    monkeypatch.setattr(ad, "REPO_ROOT", root)
    return SimpleNamespace(git=git, write=write)


def test_missing_tag(repo):
    state = ad.git_state()
    assert state.commit and state.tag_commit is None and state.uncommitted == []
    repo.git("branch", ad.PRODUCTION_TAG)  # aynı adlı dal etiket yerine geçmez
    assert ad.git_state().tag_commit is None


def test_docs_only_commit_after_tag_is_accepted(repo):
    repo.git("tag", "-a", ad.PRODUCTION_TAG, "-m", "x")  # açıklamalı etikette de commit'in kimliği alınır
    tagged = ad.git_state()
    assert tagged.tag_commit == tagged.commit
    repo.write("docs/gunluk.md", "ikinci\n")
    repo.git("commit", "-am", "belge")
    repo.write("docs/not.md", "commit'lenmemiş belge\n")
    state = ad.git_state()
    assert state.commit != state.tag_commit == tagged.commit and state.changed == state.uncommitted == []


@pytest.mark.parametrize("path", ["backend/app/a.py", "backend/experiment/b.py", ad.PRODUCTION_PATHS[2]])
def test_code_different_from_tag_is_found(repo, path):
    repo.git("tag", ad.PRODUCTION_TAG)
    repo.write(path, "değişti\n")
    state = ad.git_state()
    assert state.changed == [path] and len(state.uncommitted) == 1
    repo.git("commit", "-am", "kod")  # commit'lenmiş olması yetmez, etiketle aynı olmalı
    state = ad.git_state()
    assert state.changed == [path] and state.uncommitted == []


def test_untracked_file_is_found(repo):
    repo.git("tag", ad.PRODUCTION_TAG)
    repo.write("backend/app/yeni/c.py", "x\n")
    assert ad.git_state().uncommitted == ["backend/app/yeni/c.py (izlenmiyor)"]


def test_line_ending_change_alone_is_not_a_difference(repo):
    repo.git("config", "core.autocrlf", "true")
    repo.git("tag", ad.PRODUCTION_TAG)
    (ad.REPO_ROOT / "backend/app/a.py").write_bytes(b"ilk\r\n")
    state = ad.git_state()
    assert state.changed == state.uncommitted == []


@pytest.mark.parametrize("state, message", [
    (ad.GitState("abc", None), "ana-deney-uretim etiketi yok"),
    (ad.GitState("abc", "def", changed=["backend/app/a.py"]), "etiketinden farklı: backend/app/a.py"),
    (ad.GitState("abc", "def", uncommitted=["?? backend/app/c.py"]), "izlenmeyen dosya var: ?? backend/app/c.py"),
])
def test_tag_problems_stop_production_but_not_dry_run(env, monkeypatch, capsys, state, message):
    monkeypatch.setattr(ad, "git_state", lambda: state)
    assert run(env) == 1 and message in capsys.readouterr().out
    assert ad.main(["--cikti", str(env["out"])]) == 0
    out = capsys.readouterr().out
    assert "[GEÇMEDİ]" in out and message in out
    assert env["llm"].calls == [] and not env["out"].exists()


@pytest.mark.parametrize("name, value, message", [("SHARE_MODE", "true", "SHARE_MODE açık"), ("OPENAI_API_KEY", " ", "OPENAI_API_KEY boş")])
def test_share_mode_and_missing_key_stop_production(env, monkeypatch, capsys, name, value, message):
    monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    assert run(env) == 1 and message in capsys.readouterr().out
    assert env["llm"].calls == [] and not env["out"].exists()


def test_dry_run_output_is_complete_evidence(env, capsys):
    assert ad.main(["--cikti", str(env["out"])]) == 0
    out = capsys.readouterr().out
    assert "HEAD commit: abc1234" in out and "ana-deney-uretim, commit tag5678" in out and "[GEÇMEDİ]" not in out
    assert all(value in out for value in frozen.FROZEN_PROMPT_SHA256.values())
    assert all(key in out for key in frozen.FROZEN_SETTINGS)
    assert all(f"{name} {version}" in out for name, version in ad.package_versions().items())
    for _, video_id in VIDEOS:
        assert hashlib.sha256(cache_path(video_id, ["tr"]).read_bytes()).hexdigest() in out
    assert "test-anahtari" not in out and str(env["tmp"]) not in out and "hücre zarı" not in out
    out.encode("cp1254")  # Windows'ta çıktı dosyaya yönlendirilince bu kodlama kullanılır


# --- Model sürümü ve yeni alanlar -----------------------------------------------------------------


def test_new_fields_in_result_file(env):
    _, video_id = VIDEOS[0]
    assert run(env, "--video", video_id) == 0
    data = load(result_file(env))
    assert (data["production_tag"], data["production_tag_commit"]) == ("ana-deney-uretim", "tag5678")
    assert data["packages"] == ad.package_versions() and data["packages"]["openai"] and data["python_version"]
    assert data["transcript_sha256"] == hashlib.sha256(cache_path(video_id, ["tr"]).read_bytes()).hexdigest()
    assert data["observed_models"] == [{"response_model": SNAPSHOT, "system_fingerprint": "fp_test", "calls": 13}]
    assert data["runs"]["rag"]["record_summary"]["llm_calls"][0]["response_model"] == SNAPSHOT


@pytest.mark.parametrize("before, requests, stored", [
    (0, 1, []),  # konu çıkarma
    (1, 2, ["full"]),
    (12, 3, ["full", "rag"]),  # son isteğin son çağrısı
])
def test_unexpected_model_stops_before_next_request_and_keeps_answer(env, capsys, before, requests, stored):
    env["llm"].response_models = [SNAPSHOT] * before + ["gpt-5-mini-2025-08-07"]
    spy = SpyClient()
    assert run(env, client=spy) == 1
    assert len(spy.log) == requests and not result_file(env, 1).exists()
    data = load(result_file(env))
    assert data["topics"] and list(data["runs"]) == stored and data["status"] == ad.PARTIAL
    assert "beklenmeyen model sürümü: gpt-5-mini-2025-08-07" in data["error"]["detail"]
    assert "beklenmeyen model sürümü: gpt-5-mini-2025-08-07" in capsys.readouterr().out


def test_unexpected_model_is_not_retried_after_technical_error(env):
    env["llm"].response_models = [SNAPSHOT, "gpt-5-mini"]
    env["llm"].question_events = [None, call_error(503)]  # ilk konu başka modelden yanıt aldı, ikincisi yanıtsız
    spy = SpyClient()
    assert run(env, client=spy) == 1 and len(spy.log) == 2
    data = load(result_file(env))
    assert data["runs"] == {} and "gpt-5-mini" in data["error"]["detail"]


@pytest.mark.parametrize("calls, problem", [
    ([{"ok": True, "response_model": SNAPSHOT}, {"ok": False, "response_model": None}], False),  # yanıtsız çağrı
    ([{"ok": True, "response_model": None}], True),  # yanıt var, sürüm bildirilmedi
    ([{"ok": False, "response_model": "gpt-4o"}], True),
])
def test_model_problem(calls, problem):
    assert bool(ad.model_problem(calls)) is problem


def test_eksik_adds_new_fields_to_old_file(env):
    _, video_id = VIDEOS[0]
    env["llm"].question_events = [None] * 6 + [call_error(400)]
    assert run(env, "--video", video_id) == 1
    path = result_file(env)
    data = load(path)
    new = ("production_tag", "production_tag_commit", "python_version", "packages", "transcript_sha256", "observed_models")
    path.write_text(json.dumps({k: v for k, v in data.items() if k not in new}), encoding="utf-8")
    assert run(env, "--video", video_id, "--eksik") == 0
    data = load(path)
    assert data["status"] == ad.COMPLETE and all(data[key] for key in new)
    (resume,) = data["resume_info"]
    assert resume["at"] == data["resumed_at"][0] and resume["production_tag_commit"] == "tag5678"
    # 1 konu + 6 full + 1 yanıtsız + 6 rag
    assert sorted((m["response_model"] or "", m["calls"]) for m in data["observed_models"]) == [("", 1), (SNAPSHOT, 13)]


def test_eksik_refuses_changed_transcript(env, capsys):
    _, video_id = VIDEOS[0]
    env["llm"].question_events = [None] * 6 + [call_error(400)]
    assert run(env, "--video", video_id) == 1
    before, calls = result_file(env).read_bytes(), len(env["llm"].calls)
    with cache_path(video_id, ["tr"]).open("a", encoding="utf-8") as f:
        f.write("\n")
    assert run(env, "--video", video_id, "--eksik") == 1
    assert "transkript ilk çalıştırmadakiyle aynı değil" in capsys.readouterr().out
    assert result_file(env).read_bytes() == before and len(env["llm"].calls) == calls


# --- Konsolda içerik yok --------------------------------------------------------------------------


def test_console_never_shows_question_topic_or_quote(env, capfd):
    """Tekrar eden ve yapısı bozuk sorular (uyarı günlüğü), 422 ve OpenAI hata metni dahil."""
    same = json.dumps({"questions": [{
        "reasoning": "GİZLİGEREKÇE", "question": "GİZLİSORU nedir?", "options": ["GİZLİŞIK", "b", "c", "d"], "correct_index": 0,
        "explanation": "GİZLİAÇIKLAMA", "source_quote": SENTENCE}]}, ensure_ascii=False)
    broken = json.dumps({"questions": [{"question": "GİZLİSORU", "options": ["GİZLİŞIK"]}]}, ensure_ascii=False)
    env["llm"].question_events = [same, same, broken, *[None] * 3, *[None] * 5,
                                  LLMCallError("OpenAI çağrısı başarısız: Error code: 400 - {'error': {'message': 'GİZLİSORU', "
                                               "'code': 'invalid_prompt'}}")]
    # pytest kök günlükçüye kendi yakalayıcısını takar; üretimdeki gibi (yakalayıcı yok) çalışsın
    root = logging.getLogger()
    handlers, root.handlers = root.handlers, []
    try:
        assert run(env) == 1
    finally:
        root.handlers = handlers
    out, err = capfd.readouterr()
    assert "Tekrar eden soru atıldı: [...]" in out and "duplicate 1" in out
    assert "Error code: 400, 'code': 'invalid_prompt'" in out
    for text in ("GİZLİ", "Konu 1", "açıklama 1", SENTENCE):
        assert text not in out + err
    assert "GİZLİSORU" in load(result_file(env))["error"]["detail"]  # ayrıntı dosyada duruyor


@pytest.mark.parametrize("status, error, expected", [
    (None, "ValidationError: 1 hata input_value='GİZLİ'", "ValidationError"),
    (422, '[{"input": "GİZLİ"}]', "HTTP 422 (ayrıntı konsola yazılmaz)"),
    (502, "OpenAI çağrısı başarısız: Connection error.", "OpenAI çağrısı başarısız: APIConnectionError"),
    (502, "Konu yanıtı geçerli JSON değil.", "Konu yanıtı geçerli JSON değil."),
])
def test_console_error(status, error, expected):
    assert ad.console_error({"status": status, "error": error}) == expected
