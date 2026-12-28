"""Ayrıntılı özet için modelleri yan yana karşılaştırma.

Uygulamanın özet kodunu (services/detailed_summary.py) aynı istemle, verilen her video ve model için bir kez
çalıştırır. Karar kullanıcınındır; betik puan vermez.

Kuru çalıştırma varsayılandır: ne yapılacağını, çağrı sayısını ve üst sınır maliyetini yazar; çağrı yapmaz, dosya
yazmaz. --calistir ile her video-model için TEK gerçek (ücretli) çağrı yapılır.

- Transkript yalnızca önbellekten okunur, YouTube'a gidilmez. Ana deney ve yedek videolar reddedilir.
- Uygulama veritabanına ve backend/runs'a yazmaz. Çıktı klasörü depo dışında olmalıdır (tam transkript içerir).
- Var olan çıktı dosyasının üzerine yazmaz; yeni çalıştırma "-2", "-3" ekiyle kaydedilir.

Çalıştırma (backend klasöründen):
    python tools/ozet_karsilastir.py --video <kimlik> [<kimlik> ...] --model gpt-6-luna:medium --cikti <klasör> [--calistir]
"""

import argparse
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:  # "python tools/ozet_karsilastir.py" yalnızca tools klasörünü ekler
    sys.path.insert(0, str(BACKEND))

from app.config import get_settings  # noqa: E402
from app.schemas import DetailedSummary  # noqa: E402
from app.services.chunking import group_into_blocks  # noqa: E402
from app.services.detailed_summary import PROMPT_VERSION, build_messages, build_summary, output_limit  # noqa: E402
from app.services.llm import OpenAIClient  # noqa: E402
from app.services.metrics import RunMetrics, scrub_secrets  # noqa: E402
from app.services.prompts import BLOCK_SECONDS  # noqa: E402
from app.services.protected_videos import ProtectedListUnavailable, protected_video_ids  # noqa: E402
from app.services.text_clean import clean_transcript  # noqa: E402
from app.services.transcript import Transcript  # noqa: E402
from app.services.transcript_cache import read_cached  # noqa: E402
from app.services.youtube import InvalidYouTubeUrl, extract_video_id  # noqa: E402
from evaluation.common import InsideRepoError, check_outside_repo  # noqa: E402
from experiment.ana_deney import PRICE_IN, PRICE_OUT  # noqa: E402

PRICES_DATE = "28 Aralık 2026"
PRICES = {  # USD / 1 milyon token: girdi, çıktı (liste fiyatı; akıl yürütme tokenları çıktıdan sayılır)
    "gpt-6-luna": (0.10, 0.50),
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-4o-mini": (PRICE_IN, PRICE_OUT),
}
EFFORTS = ("none", "low", "medium", "high", "xhigh", "max")
# Üst sınır için bilerek düşük: Türkçe altyazıda gpt-4o-mini ile ölçülen değer yaklaşık 3,25-3,5 karakter / token
CHARS_PER_TOKEN = 2.5
PROBLEMS = {"not_found": "altyazıda bulunamadı", "trimmed": "altyazıya birebir uymuyor", "short": "çok kısa", "question": "soru cümlesi",
            "cut_start": "cümlenin başı kesik", "cut_end": "cümlenin sonu kesik"}


class CompareError(Exception):
    """Karşılaştırma başlamadan durdu; hiçbir çağrı yapılmadı."""


@dataclass
class Model:
    name: str
    effort: str | None  # None: istek eski modellerin biçiminde gider (gpt-4o-mini)

    @property
    def label(self) -> str:
        return f"{self.name}:{self.effort}" if self.effort else self.name

    def client(self) -> OpenAIClient:
        return OpenAIClient(api_key=get_settings().openai_api_key, model=self.name, reasoning_effort=self.effort)


def parse_model(text: str) -> Model:
    name, _, effort = text.partition(":")
    if not name or (effort and effort not in EFFORTS):
        raise CompareError(f"Model anlaşılamadı: {text!r}. Biçim model:düzey; düzey {', '.join(EFFORTS)} değerlerinden biri.")
    if name == "gpt-6.2-sol" and effort == "none":
        raise CompareError("gpt-6.2-sol 'none' düzeyini kabul etmiyor (OpenAI belgesi).")
    return Model(name, effort or None)


def load_videos(given: list[str]) -> dict[str, Transcript]:
    """Video kimliği → temizlenmiş transkript. Bütün videolar uygun değilse hiçbiri çalıştırılmaz."""
    try:
        ids = list(dict.fromkeys(extract_video_id(v) for v in given))
        protected = protected_video_ids()
    except InvalidYouTubeUrl as exc:
        raise CompareError(str(exc)) from exc
    except ProtectedListUnavailable as exc:
        raise CompareError(f"Ana deney video listesi okunamadı: {exc}") from exc
    if refused := [v for v in ids if v in protected]:
        raise CompareError(f"Ana deney ya da yedek video kullanılamaz: {', '.join(refused)}")
    languages = get_settings().transcript_language_list
    videos = {v: read_cached(v, languages) for v in ids}
    if missing := [v for v, transcript in videos.items() if transcript is None]:
        raise CompareError(f"Transkript önbellekte yok: {', '.join(missing)} (dil listesi {','.join(languages)}). YouTube'a gidilmedi.")
    videos = {v: clean_transcript(t) for v, t in videos.items()}
    if empty := [v for v, t in videos.items() if not t.segments]:
        raise CompareError(f"Transkript temizlikten sonra boş: {', '.join(empty)}")
    return videos


# --- Ücret ----------------------------------------------------------------------------------


def cost(model: str, prompt: int | None, completion: int | None) -> float | None:
    if model not in PRICES or prompt is None or completion is None:
        return None
    price_in, price_out = PRICES[model]
    return (prompt * price_in + completion * price_out) / 1_000_000


def money(value: float | None) -> str:
    return "bilinmiyor" if value is None else f"{value:.4f} USD".replace(".", ",")


def number(value: int | None) -> str:
    return "bilinmiyor" if value is None else f"{value:,}".replace(",", ".")


def print_plan(videos: dict[str, Transcript], models: list[Model], output: Path) -> None:
    print(f"İstem: {PROMPT_VERSION} · Çıktı klasörü: {output}")
    print(f"Fiyat tablosu: {PRICES_DATE}. Üst sınır: girdi bol tutularak, çıktı sınırının tamamı kullanılmış sayılarak.")
    total, unknown = 0.0, 0
    for video, transcript in videos.items():
        print(f"\n{video} · {clock(transcript.duration_seconds)} · {len(transcript.segments)} altyazı parçası · önbellekte var")
        prompt = math.ceil(sum(map(len, build_messages(transcript))) / CHARS_PER_TOKEN)
        for model in models:
            limit = output_limit(model.client())
            top = cost(model.name, prompt, limit)
            total, unknown = total + (top or 0), unknown + (top is None)
            print(f"  {model.label}: 1 çağrı · girdi en çok ~{number(prompt)}, çıktı en çok {number(limit)} token · en çok {money(top)}")
    print(f"\nToplam: {len(videos) * len(models)} çağrı · en çok {money(total)}"
          + (f" + fiyatı bilinmeyen {unknown} çağrı" if unknown else ""))


# --- Çıktı ----------------------------------------------------------------------------------


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def free_path(folder: Path, stem: str, suffix: str) -> Path:
    path, n = folder / f"{stem}{suffix}", 1
    while path.exists():
        n += 1
        path = folder / f"{stem}-{n}{suffix}"
    return path


def transcript_text(transcript: Transcript) -> str:
    return "\n".join(f"[{clock(b.start)}] {b.text}" for b in group_into_blocks(transcript.segments, BLOCK_SECONDS)) + "\n"


def usage_lines(video: str, model: Model, metrics: RunMetrics) -> list[str]:
    call = metrics.llm_calls[0] if metrics.llm_calls else {}
    prompt, completion = call.get("prompt_tokens"), call.get("completion_tokens")
    reasoning = f" (akıl yürütme: {number(call.get('reasoning_tokens'))})" if model.effort else ""
    seconds = f"{call['ms'] / 1000:.1f} saniye".replace(".", ",") if call else "çağrı yapılmadı"
    return [f"# {video} · {model.label}", "", f"- İstem: {PROMPT_VERSION}", f"- Süre: {seconds}",
            f"- Token: girdi {number(prompt)}, çıktı {number(completion)}{reasoning}",
            f"- Ücret: {money(cost(model.name, prompt, completion))} (liste fiyatı, {PRICES_DATE})", ""]


def summary_lines(summary: DetailedSummary, record: dict) -> list[str]:
    lines = ["## Kısaca", "", summary.overview, ""]
    for index, (section, quotes) in enumerate(zip(summary.sections, record["quotes"]), 1):
        approximate = "" if section.start_verified else " (başlangıç yaklaşık)"
        lines += [f"## {index}. {section.title} [{clock(section.start_seconds)}]{approximate}", "", section.description, ""]
        if section.key_points:
            lines += ["**Akılda kalsın**", "", *(f"- {p}" for p in section.key_points), ""]
        lines += ["**Alıntı adayları**", ""]
        shown = False
        for c in quotes["candidates"]:
            if c["problem"]:
                lines.append(f"- Gösterilmez, {PROBLEMS[c['problem']]}: \"{c['quote']}\"")
            else:
                lines.append(f"- {'Uygun, yedek' if shown else 'GÖSTERİLİR'} [{clock(c['start_seconds'])}]: \"{c['text']}\"")
                shown = True
        lines += ([] if quotes["candidates"] else ["- Model aday vermedi."]) + [""]
    lines += ["## Kavramlar", "", *(f"- **{t.term}:** {t.definition}" for t in summary.terms)]
    lines += [f"- Atıldı ({'altyazıda geçmiyor' if t['reason'] == 'not_in_transcript' else 'tekrar'}): {t['term']}" for t in record["dropped_terms"]]
    if not summary.terms and not record["dropped_terms"]:
        lines.append("- Yok.")
    notes = []
    if not record["transcript_punctuated"]:
        notes.append("- Altyazıda noktalama yok; alıntıların tam cümle olduğu denetlenemedi.")
    if record["reordered"]:
        notes.append("- Model bölümleri video sırasıyla vermedi; kod sıraladı.")
    if record["incomplete_sections"]:
        notes.append(f"- Başlığı ya da açıklaması olmayan {record['incomplete_sections']} bölüm atıldı.")
    return lines + (["", "## Denetim notları", "", *notes] if notes else [])


def run_one(video: str, transcript: Transcript, model: Model, output: Path) -> tuple[bool, float | None]:
    """Tek video-model çalıştırması. Hata da dosyaya yazılır; ikinci değer ücrettir."""
    metrics, record = RunMetrics(), {}
    try:
        summary = build_summary(transcript, metrics.track(model.client(), "detailed_summary"), record)
        body, ok = summary_lines(summary, record), True
    except Exception as exc:  # bir modelin hatası ötekileri durdurmasın
        message = scrub_secrets(f"{type(exc).__name__}: {exc}", (get_settings().openai_api_key,))
        body, ok = ["## HATA", "", message], False
    name = re.sub(r"[^A-Za-z0-9._-]", "_", f"{video}-{model.label.replace(':', '-')}")
    path = free_path(output, name, ".md")
    path.write_text("\n".join(usage_lines(video, model, metrics) + body) + "\n", encoding="utf-8")
    call = metrics.llm_calls[0] if metrics.llm_calls else {}
    spent = cost(model.name, call.get("prompt_tokens"), call.get("completion_tokens"))
    print(f"  {'tamam' if ok else 'HATA'} · {model.label} · {money(spent)} · {path.name}" + ("" if ok else f" · {body[-1]}"))
    return ok, spent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ayrıntılı özet için model karşılaştırması (kuru çalıştırma varsayılan)")
    parser.add_argument("--video", nargs="+", action="extend", required=True, help="Bir ya da birkaç video kimliği")
    parser.add_argument("--model", nargs="+", action="extend", required=True, help="model:düzey, ör. gpt-6-luna:medium; gpt-4o-mini düzeysiz")
    parser.add_argument("--cikti", type=Path, required=True, help="Çıktı klasörü; depo dışında olmalı")
    parser.add_argument("--calistir", action="store_true", help="Gerçek, ücretli model çağrılarını yap")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Windows konsolunda Türkçe harfler
    try:
        check_outside_repo(args.cikti, "Çıktı klasörü", "dosyalarda videonun tam transkripti var")
        models = list({m.label: m for m in map(parse_model, args.model)}.values())
        videos = load_videos(args.video)
        if args.calistir and not get_settings().openai_api_key:
            raise CompareError("OPENAI_API_KEY tanımlı değil.")
    except (CompareError, InsideRepoError) as exc:
        print(f"DURDU: {exc}")
        return 2

    print_plan(videos, models, args.cikti)
    if not args.calistir:
        print("\nKuru çalıştırma: hiçbir çağrı yapılmadı, dosya yazılmadı. Gerçek çalıştırma için --calistir ekleyin.")
        return 0

    args.cikti.mkdir(parents=True, exist_ok=True)
    results = []
    for video, transcript in videos.items():
        print(f"\n{video}")
        (args.cikti / f"transkript-{video}.txt").write_text(transcript_text(transcript), encoding="utf-8")
        results += [run_one(video, transcript, model, args.cikti) for model in models]
    failed = sum(not ok for ok, _ in results)
    unknown = sum(spent is None for _, spent in results)
    print(f"\nBitti: {len(results) - failed} tamam, {failed} hata · {money(sum(s or 0 for _, s in results))}"
          + (f" + ücreti bilinmeyen {unknown} çalıştırma" if unknown else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
