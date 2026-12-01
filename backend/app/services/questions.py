"""Transkriptten çoktan seçmeli soru üretimi (RAG'siz taban çizgisi).

Transkriptin tamamı bağlam olarak LLM'e verilir; RAG Aşama 7'de eklenecek.
Üretimden sonra LLM'e güvenilmez, her soru kodda doğrulanır:
yapı (4 farklı seçenek, geçerli correct_index, boş alan yok), kaynak
alıntısının transkriptte geçmesi ve tekrar eden soruların atılması.
"""

import hashlib
import json
import logging
import random
import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator

from app.services.llm import LLMClient, LLMContentError, LLMError
from app.services.prompts import BLOCK_SECONDS, fill_prompt, load_prompt, transcript_context
from app.services.quotes import QuoteLocator, normalize
from app.services.transcript import Transcript
from app.services.writing_check import numeric_option_values

logger = logging.getLogger(__name__)

# İstem değişirse yeni dosyalar (v2) açılır; her soru hangi istemle üretildiğini taşır
PROMPT_VERSION = "questions-v1"
SYSTEM_PROMPT_FILE = "questions_v1_system.txt"
USER_PROMPT_FILE = "questions_v1_user.txt"
OPTION_COUNT = 4
# Alıntının başındaki [219] ya da [124.5] biçiminde saniye etiketi
_TIME_LABEL = re.compile(r"^\s*\[\d+(?:[.,]\d+)?\]")


@dataclass
class Question:
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    source_quote: str
    source_start_seconds: float | None  # alıntı bulunamazsa None
    verified: bool
    quote_match: Literal["exact", "trimmed"] | None  # alıntı bulunamazsa None
    # Yalnızca çalıştırma kaydı için (API yanıtına girmez): modelin yazdığı ham
    # alıntı ve kırpılan kelimeler (normalleştirilmiş)
    model_quote: str = ""
    trimmed_head: list[str] = field(default_factory=list)
    trimmed_tail: list[str] = field(default_factory=list)
    # Konu tabanlı üretimde (questions-v2/v3) sorunun ait olduğu konu; v1'de None
    topic: str | None = None
    # questions-v3: hedef Bloom düzeyi ve modelin "reasoning" metni (yalnızca kayıt); v1'de boş
    bloom_level: str | None = None
    reasoning: str = ""


# LLM'in döndürdüğü tek bir sorunun beklenen yapısı
class _QuestionModel(BaseModel):
    question: str
    options: list[str]
    correct_index: int
    explanation: str
    source_quote: str
    # questions-v3'te model önce sorunun neden hedef düzeyde olduğunu yazar; v1/v2'de yok
    reasoning: str | None = None

    @field_validator("question", "explanation", "source_quote")
    @classmethod
    def _not_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("boş olamaz")
        return value

    @field_validator("options")
    @classmethod
    def _four_distinct_options(cls, value: list[str]) -> list[str]:
        value = [o.strip() for o in value]
        if len(value) != OPTION_COUNT:
            raise ValueError(f"tam {OPTION_COUNT} seçenek olmalı")
        if any(not o for o in value):
            raise ValueError("boş seçenek olamaz")
        if len({normalize(o) for o in value}) != OPTION_COUNT:
            raise ValueError("seçenekler birbirinden farklı olmalı")
        return value

    @field_validator("correct_index")
    @classmethod
    def _index_in_range(cls, value: int) -> int:
        if not 0 <= value < OPTION_COUNT:
            raise ValueError(f"0 ile {OPTION_COUNT - 1} arasında olmalı")
        return value


def build_user_prompt(transcript: Transcript, count: int, block_seconds: float = BLOCK_SECONDS) -> str:
    """Transkriptin tamamını zaman damgalı bloklar halinde soru istemine yerleştirir."""
    return fill_prompt(
        load_prompt(USER_PROMPT_FILE),
        transcript_context(transcript, block_seconds),
        count=count,
        duration_seconds=int(transcript.duration_seconds),
    )


def parse_questions(raw: str) -> list[_QuestionModel]:
    """LLM yanıtını ayrıştırır; yapısı bozuk sorular tek tek atılır.

    Yanıtın tamamı JSON değilse ya da `questions` listesi yoksa LLMContentError (bir
    LLMError) fırlatılır.
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMContentError("LLM yanıtı geçerli JSON değil.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        raise LLMContentError("LLM yanıtında 'questions' listesi yok.")

    valid = []
    for i, item in enumerate(data["questions"]):
        try:
            valid.append(_QuestionModel.model_validate(item))
        except ValidationError as exc:
            logger.warning("Soru %d yapı denetiminden geçemedi, atıldı: %s", i, exc.errors()[0]["msg"])
    return valid


def drop_duplicates(questions: list[_QuestionModel]) -> list[_QuestionModel]:
    """Soru metni aynı olanlardan (harf, boşluk, noktalama farkı yok sayılarak) ilkini tutar."""
    seen: set[str] = set()
    unique = []
    for q in questions:
        key = normalize(q.question)
        if key in seen:
            logger.warning("Tekrar eden soru atıldı: %s", q.question)
            continue
        seen.add(key)
        unique.append(q)
    return unique


def strip_time_label(quote: str) -> str:
    """Alıntının başındaki `[219]` gibi saniye etiketini siler.

    İstem bunu yasaklasa da model blok etiketini alıntıya kopyalayabiliyor
    (bkz. docs/bulgular/asama-6-test-1.md, Bulgu 5).
    """
    return _TIME_LABEL.sub("", quote, count=1).strip()


def shuffle_options(question: str, options: list[str], correct_index: int) -> tuple[list[str], int]:
    """Seçenekleri karıştırır ve doğru cevabın yeni konumunu döndürür.

    Model doğru cevabı belli şıklara yığabildiği için sıra kodda belirlenir.
    Tohum soru metninden türetilir (sha256; Python'un hash() fonksiyonu her
    çalıştırmada değiştiği için kullanılmaz), böylece aynı soru her seferinde
    aynı sırayı verir ve sonuçlar tekrarlanabilir.

    İstisna: seçeneklerin tamamı aynı birimle tek bir sayı ya da yılsa
    karıştırılmaz, küçükten büyüğe sıralanır. Sayısal seçenekleri karışık
    sırada vermek bir soru yazım hatasıdır: Moore vd. (2023), Tablo 1,
    madde 16 (Lost sequence). Sayı tanımı 16. kuralla aynıdır
    (`writing_check.numeric_option_values`).
    """
    values = numeric_option_values(options)
    if values is not None:
        # sorted kararlıdır: eşit değerler modelin verdiği sırada kalır
        order = sorted(range(len(options)), key=lambda i: values[i])
        return [options[i] for i in order], order.index(correct_index)

    seed = int.from_bytes(hashlib.sha256(question.encode("utf-8")).digest()[:8], "big")
    order = list(range(len(options)))
    random.Random(seed).shuffle(order)
    return [options[i] for i in order], order.index(correct_index)


def generate_questions(
    context: Transcript,
    reference: Transcript,
    llm: LLMClient,
    count: int,
    block_seconds: float = BLOCK_SECONDS,
    dropped: dict | None = None,
) -> list[Question]:
    """Soruları üretir ve doğrular.

    context: LLM'e verilen transkript (ham ya da temiz, kullanıcının seçimi).
    reference: alıntıların arandığı temizlenmiş transkript.
    dropped: verilirse yapı denetiminde (`structure_invalid`) ve tekrar olarak
        (`duplicate`) atılan soru sayıları buraya yazılır (çalıştırma kaydı için).
    """
    if not context.segments:
        raise ValueError("Soru üretilecek transkript boş.")

    raw = llm.complete(
        system=load_prompt(SYSTEM_PROMPT_FILE),
        user=build_user_prompt(context, count, block_seconds),
        json_mode=True,
    )
    parsed = parse_questions(raw)
    unique = drop_duplicates(parsed)
    if dropped is not None:
        # parse_questions başarılıysa yanıt bir "questions" listesi içerir
        dropped["structure_invalid"] = len(json.loads(raw)["questions"]) - len(parsed)
        dropped["duplicate"] = len(parsed) - len(unique)
    candidates = unique[:count]

    return verify_candidates(candidates, reference)


def verify_candidates(
    candidates: list[_QuestionModel],
    reference: Transcript,
    topics: list[str] | None = None,
    bloom_levels: list[str] | None = None,
) -> list[Question]:
    """Yapı denetiminden geçmiş soruların alıntısını temiz transkriptte arar ve seçenekleri karıştırır.

    reference: alıntıların arandığı temizlenmiş transkriptin tamamı (RAG koşulunda da).
    topics / bloom_levels: verilirse her soruya sırasıyla konu ve hedef Bloom düzeyi atanır.
    """
    locator = QuoteLocator(reference.segments)
    questions = []
    for n, q in enumerate(candidates):
        found = locator.match(q.source_quote)
        if found:
            # Doğrulanan alıntıda öğrenciye videoda gerçekten geçen metin gösterilir
            # (modelin eklediği [saniye] etiketi ve kırpılan sözcükler gitmiş olur)
            source_quote = found.text
        else:
            source_quote = strip_time_label(q.source_quote)
        options, correct_index = shuffle_options(q.question, q.options, q.correct_index)
        questions.append(
            Question(
                question=q.question,
                options=options,
                correct_index=correct_index,
                explanation=q.explanation,
                source_quote=source_quote,
                source_start_seconds=found.start_seconds if found else None,
                verified=found is not None,
                quote_match=found.match if found else None,
                model_quote=q.source_quote,
                trimmed_head=found.trimmed_head if found else [],
                trimmed_tail=found.trimmed_tail if found else [],
                topic=topics[n] if topics else None,
                bloom_level=bloom_levels[n] if bloom_levels else None,
                reasoning=(q.reasoning or "").strip(),
            )
        )
    return questions
