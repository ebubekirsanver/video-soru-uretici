"""Özet model karşılaştırma betiği (tools/ozet_karsilastir.py). Sahte istemci; ağ ve gerçek model çağrısı yok."""

import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from app.config import BACKEND_DIR, get_settings
from app.services import protected_videos
from app.services.llm import OpenAIClient
from app.services.transcript import Segment, Transcript
from app.services.transcript_cache import write_cached
from tools import ozet_karsilastir as tool

VID, OTHER = "dQw4w9WgXcQ", "abcdefghijk"
KEY = "gizli-anahtar-123"
LUNA, SOL = "gpt-6-luna:medium", "gpt-6.2-sol:medium"
SENTENCE = "Buzlu yolda arabalar her zaman kolayca kayar."
REPLY = {"overview": "Buz kaygandır.", "terms": [{"term": "Araba", "definition": "Taşıt."}, {"term": "Asfalt", "definition": "Yol."}],
         "sections": [{"title": "Buzlu yol", "start_seconds": 60, "description": "Araba buzda kayar.", "key_points": ["Kum kaymayı azaltır"],
                       "quotes": ["yolda arabalar her zaman kolayca kayar.", SENTENCE]}]}


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Önbellekte iki video; `replies` model adına göre yanıt ya da hata verir."""
    monkeypatch.setenv("TRANSCRIPT_CACHE_DIR", str(tmp_path / "onbellek"))
    monkeypatch.setenv("TRANSCRIPT_LANGUAGES", "tr,en")
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    get_settings.cache_clear()
    for video in (VID, OTHER):
        write_cached(Transcript(video, "tr", True, [Segment("Merhaba.", 0.0, 60.0), Segment(SENTENCE, 60.0, 30.0)]), ["tr", "en"])
    state = SimpleNamespace(calls=[], replies={}, out=tmp_path / "cikti")
    state.files = lambda: sorted(p.name for p in state.out.iterdir())

    class Completions:
        def create(self, **kwargs):
            state.calls.append(kwargs)
            reply = state.replies.get(kwargs["model"], REPLY)
            if isinstance(reply, Exception):
                raise reply
            usage = SimpleNamespace(prompt_tokens=1_000_000, completion_tokens=2000, total_tokens=1_002_000,
                                    completion_tokens_details=SimpleNamespace(reasoning_tokens=1500))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(reply)), finish_reason="stop")], usage=usage)

    monkeypatch.setattr(OpenAIClient, "_get_client", lambda self: SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
    return state


def run(env, *extra, videos=(VID,), models=(LUNA,), out=None):
    return tool.main(["--video", *videos, *[x for m in models for x in ("--model", m)], "--cikti", str(out or env.out), *extra])


def test_dry_run_makes_no_call_and_writes_nothing(env, capsys):
    assert run(env, videos=(VID, OTHER), models=(LUNA, SOL)) == 0
    text = capsys.readouterr().out
    assert env.calls == [] and not env.out.exists()
    assert "Toplam: 4 çağrı" in text and "Kuru çalıştırma" in text and "bilinmiyor" not in text and KEY not in text


def test_real_run_writes_readable_files(env, capsys):
    assert run(env, "--calistir", models=(LUNA, SOL)) == 0
    assert env.files() == [f"{VID}-gpt-6-luna-medium.md", f"{VID}-gpt-6.2-sol-medium.md", f"transkript-{VID}.txt"]
    assert [(c["model"], c["reasoning_effort"], "temperature" in c) for c in env.calls] == [("gpt-6-luna", "medium", False), ("gpt-6.2-sol", "medium", False)]
    text = (env.out / f"{VID}-gpt-6-luna-medium.md").read_text(encoding="utf-8")
    # 1M girdi × 0,10 + 2000 çıktı × 0,50 / 1M
    for part in ("0,1010 USD", "girdi 1.000.000, çıktı 2.000 (akıl yürütme: 1.500)", "Buz kaygandır.", "## 1. Buzlu yol [1:00]", "Araba buzda kayar.",
                 "- Kum kaymayı azaltır", f'GÖSTERİLİR [1:00]: "{SENTENCE}"', "Gösterilmez, cümlenin başı kesik", "**Araba:** Taşıt.",
                 "Atıldı (altyazıda geçmiyor): Asfalt"):
        assert part in text, part
    assert (env.out / f"transkript-{VID}.txt").read_text(encoding="utf-8") == f"[0:00] Merhaba.\n[1:00] {SENTENCE}\n"
    out = capsys.readouterr().out
    assert out.index("Toplam: 2 çağrı") < out.index("tamam ·")  # tahmin çağrılardan önce yazılır
    assert not get_settings().app_db.exists()


def test_second_run_does_not_overwrite(env):
    run(env, "--calistir")
    run(env, "--calistir")
    assert f"{VID}-gpt-6-luna-medium-2.md" in env.files() and len(env.files()) == 3


def test_failing_model_does_not_stop_the_others(env, capsys):
    env.replies["gpt-6-luna"] = RuntimeError(f"reddedildi: Bearer {KEY} sk-proj-abcdef123456")
    assert run(env, "--calistir", models=(LUNA, SOL), videos=(VID, OTHER)) == 1
    assert len(env.calls) == 4 and len(env.files()) == 6
    text = (env.out / f"{VID}-gpt-6-luna-medium.md").read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert "## HATA" in text and "reddedildi" in text and "2 tamam, 2 hata" in out
    assert not any(secret in text + out for secret in (KEY, "sk-proj"))
    assert "Buz kaygandır." in (env.out / f"{OTHER}-gpt-6.2-sol-medium.md").read_text(encoding="utf-8")


def test_unusable_reply_is_written_with_its_cost(env):
    env.replies["gpt-6-luna"] = {"overview": ""}
    assert run(env, "--calistir") == 1
    text = (env.out / f"{VID}-gpt-6-luna-medium.md").read_text(encoding="utf-8")
    assert "LLMContentError" in text and "0,1010 USD" in text


def test_unknown_price_and_plain_model(env, capsys):
    assert run(env, "--calistir", models=("yeni-model:low", "gpt-4o-mini")) == 0
    assert "Ücret: bilinmiyor" in (env.out / f"{VID}-yeni-model-low.md").read_text(encoding="utf-8")
    assert env.calls[1]["max_tokens"] == 16_000 and "reasoning_effort" not in env.calls[1]
    assert "ücreti bilinmeyen 1 çalıştırma" in capsys.readouterr().out


def stops(env, capsys, message, **options):
    assert run(env, "--calistir", **options) == 2
    out = capsys.readouterr().out
    assert "DURDU" in out and message in out and env.calls == [] and not env.out.exists()


def test_protected_videos_are_refused(env, capsys, monkeypatch, tmp_path):
    data = json.loads(protected_videos.SELECTION_FILE.read_text(encoding="utf-8"))
    reserve = next(r["video_id"] for f in data["alanlar"].values() for r in f["siralama"] if r.get("rol") == "yedek")
    for video in (next(iter(data["videos"])), reserve):
        stops(env, capsys, video, videos=(VID, video))
    monkeypatch.setattr(protected_videos, "SELECTION_FILE", tmp_path / "yok.json")
    stops(env, capsys, "listesi okunamadı")


@pytest.mark.parametrize("folder", [BACKEND_DIR.parent, BACKEND_DIR / "ozet-cikti", BACKEND_DIR.parent / "docs" / "x"], ids=lambda p: p.name)
def test_output_inside_repo_is_refused(env, capsys, folder):
    existed = folder.exists()
    stops(env, capsys, "depo içinde olamaz", out=folder)
    assert folder.exists() == existed


def test_missing_transcript_stops_without_youtube(env, capsys, monkeypatch):
    monkeypatch.setattr("app.services.transcript.fetch_transcript", lambda *a: pytest.fail("YouTube'a gidildi"))
    stops(env, capsys, "önbellekte yok: AAAAAAAAAAA", videos=(VID, "AAAAAAAAAAA"))


@pytest.mark.parametrize("model", ["gpt-6-luna:orta", ":medium", "gpt-6.2-sol:none"])
def test_bad_model_is_refused(env, capsys, model):
    stops(env, capsys, "none", models=(model,)) if "none" in model else stops(env, capsys, "Model anlaşılamadı", models=(model,))


def test_missing_key_stops_only_real_run(env, capsys, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "")
    get_settings.cache_clear()
    assert run(env) == 0
    capsys.readouterr()
    stops(env, capsys, "OPENAI_API_KEY")


def test_runs_as_a_script():
    result = subprocess.run([sys.executable, "tools/ozet_karsilastir.py", "--help"], cwd=BACKEND_DIR, capture_output=True)
    assert result.returncode == 0 and b"--calistir" in result.stdout
