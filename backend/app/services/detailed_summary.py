"""Ayrıntılı özet (istem summary-v5.1): transkriptin tamamından tek model çağrısı.

Önceki sürümlerde (v2-v4) özet parçalara bölünerek yazılıyordu; her ara adım yeni hata ekledi. Burada model bütün
özeti tek yanıtta yazar. Kod yalnızca biçimi denetler: başlangıç etiketi, alıntının altyazıda tam cümle olarak geçmesi,
terimin altyazıda geçmesi. Açıklama, maddeler ve tanımlar modelin sözüdür; doğrulukları denetlenmez.

Özetin modeli ayrıdır (get_summary_llm). Eski özet (services/summary.py, /api/summary) bundan ayrıdır ve değişmez.
"""

import json
import math
import re

from app.schemas import DetailedSummary, SummarySection, SummaryTerm
from app.services.chunking import group_into_blocks
from app.services.llm import LLMClient, LLMContentError
from app.services.prompts import BLOCK_SECONDS, fill_prompt, load_prompt, transcript_context
from app.services.quotes import QuoteLocator, normalize, turkish_lower
from app.services.transcript import Segment, Transcript

# İstem değişirse yeni dosyalar (v6) açılır. summary_v2_* - v4_* ve
# summary_v5_system/user kullanılmaz; o sürümlerle üretilmiş özetlerin istemidir
PROMPT_VERSION = "summary-v5.1"
MAX_TOKENS = 32_000  # akıl yürüten modelde bu sınır görünmeyen akıl yürütme tokenlarını da kapsar
MAX_TOKENS_PLAIN = 16_000  # akıl yürütmeyen eski modeller (gpt-4o-mini'nin üst sınırı 16.384)
MAX_KEY_POINTS = 4
MAX_QUOTES = 3
MIN_QUOTE_WORDS = 5


def output_limit(llm: LLMClient) -> int:
    return MAX_TOKENS if getattr(llm, "reasoning_effort", None) else MAX_TOKENS_PLAIN


# --- Ortak yardımcılar -------------------------------------------------------------------


def _json_object(raw: str) -> dict:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMContentError("Özet yanıtı geçerli JSON değil.") from exc
    if not isinstance(data, dict):
        raise LLMContentError("Özet yanıtı beklenen yapıda değil.")
    return data


def _text(value) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def _dicts(value) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _texts(value) -> list[str]:
    return [t for t in map(_text, value) if t] if isinstance(value, list) else []


def _seconds(value) -> float | None:
    """Modelin verdiği başlangıç: 125, 125.0, "125" ya da "[125]"; sayı değilse None."""
    if isinstance(value, str):
        value = value.strip(" []")
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


# --- Terimler ----------------------------------------------------------------------------

_PLURAL = re.compile(r"(?<=\w\w)l[ae]r$")
# Kısa sözcükte ("su", "ısı") her devam ek sayılırsa "sunmak" da "su" olurdu; yalnızca sık ekler kabul edilir
_SUFFIX = re.compile(
    r"(l[ae]r)?([ıiuü]m[ıiuü]z|[ıiuü]n[ıiuü]z|s?[ıiuü]|[ıiuü][mn])?([ny]?[ıiuü]n|[ny]?[ıiuüae]|n?[dt][ae]n?|y?l[ae])?(ki)?([dt][ıiuü]r)?"
)
_POSSESSIVE = re.compile(r"(?<=\w{4})s?[ıiuü]$")  # "kalsiyum iyonu" ~ "kalsiyum iyonları"
_SOFT = {"p": "b", "ç": "c", "t": "d", "k": "ğ"}
_SHORT = 4


def _term_words(text: str) -> list[str]:
    """Metnin karşılaştırılacak sözcükleri; kesme işaretinden sonraki ek atılır ("DNA'nın" → "dna")."""
    words = []
    for token in text.split():
        head = re.split(r"['’]", token.strip("'’"))[0]
        words += normalize(head if len(head) > 1 else token).split()
    return words


def _starts_with(word: str, stem: str) -> bool:
    """Sözcük, terimin ek almış biçimi mi ("kloroplastlarda" ~ "kloroplast", "yaprağın" ~ "yaprak")?"""
    stem = _POSSESSIVE.sub("", _PLURAL.sub("", stem))
    stems = [stem, stem[:-1] + _SOFT[stem[-1]]] if stem[-1] in _SOFT else [stem]
    return any(word.startswith(s) and (len(s) >= _SHORT or _SUFFIX.fullmatch(word[len(s):])) for s in stems)


def term_in_words(term: str, words: list[str]) -> bool:
    """Terimin sözcükleri transkriptte art arda, ekli ya da eksiz geçiyor mu?"""
    parts = _term_words(term)
    return bool(parts) and any(
        all(_starts_with(word, part) for word, part in zip(words[i:], parts)) for i in range(len(words) - len(parts) + 1)
    )


def _term_key(term: str) -> str:
    return " ".join(_PLURAL.sub("", w) for w in _term_words(term))


# --- Alıntı --------------------------------------------------------------------------------

_ABBREVIATIONS = {"vb", "vs", "örn", "bkz", "dr", "prof", "doç", "yy", "m.ö", "m.s"}
SENTENCE_END_EVERY = 100  # altyazıda en az bu kadar sözcükte bir cümle sonu varsa noktalama var sayılır


def _ends_sentence(token: str) -> bool:
    """Sözcük cümle sonu noktalamasıyla mı bitiyor? Kısaltma, sıra sayısı ("10.") ve üç nokta sayılmaz."""
    core = token.rstrip("\"'”’»)")
    if not core or core[-1] not in ".!?" or core.endswith(".."):
        return False
    word = turkish_lower(core[:-1].lstrip("\"'“‘«("))
    return core[-1] != "." or not (word.isdecimal() or len(word) < 2 or word in _ABBREVIATIONS)


def has_punctuation(segments: list[Segment]) -> bool:
    tokens = [token for s in segments for token in s.text.split()]
    return sum(map(_ends_sentence, tokens)) * SENTENCE_END_EVERY >= len(tokens)


def _is_question(*texts: str) -> bool:
    return any(t.rstrip(" \"'”’)»").endswith("?") for t in texts)


class SentenceLocator(QuoteLocator):
    """Alıntıyı altyazıda arar ve tam cümle olup olmadığına bakar. Kırpılarak bulunan alıntı kabul edilmez."""

    def __init__(self, segments: list[Segment]):
        super().__init__(segments)
        self.punctuated = has_punctuation(segments)

    def _problem(self, quote: str, first: int, last: int) -> str | None:
        """`first`-`last` sözcükleri gösterilebilir bir alıntı mı? Noktalamasız altyazıda cümle sınırı kodla bilinemez."""
        if last - first + 1 < MIN_QUOTE_WORDS:
            return "short"
        if _is_question(quote, self._tokens[last]):
            return "question"
        if self.punctuated and first > 0 and not _ends_sentence(self._tokens[first - 1]):
            return "cut_start"
        if self.punctuated and not _ends_sentence(self._tokens[last]):
            return "cut_end"
        return None

    def check(self, quote: str, start: float, end: float) -> dict:
        """Alıntının durumu: `problem` None ise `text` ve `start_seconds` gösterilir.

        Aynı söz birden çok yerde geçebilir (ör. baştaki tanıtım kesitinde): önce bölümün içindeki (`start`-`end`),
        sonra bölümden sonraki, en son bölümden önceki geçiş denenir.
        """
        words = normalize(quote).split()
        found = []
        for position in self._occurrences(words) if words else []:
            first, last = self._word_token[position], self._word_token[position + len(words) - 1]
            time = self._token_starts[first]
            found.append((self._problem(quote, first, last), 0 if start <= time < end else 1 if time >= end else 2, first, last))
        if not found:
            return {"quote": quote, "problem": "trimmed" if self.match(quote) else "not_found", "text": None, "start_seconds": None}
        problem, _, first, last = min(found, key=lambda f: (f[0] is not None, f[1], f[2]))
        shown = problem is None
        return {"quote": quote, "problem": problem, "text": " ".join(self._tokens[first : last + 1]) if shown else None,
                "start_seconds": self._token_starts[first] if shown else None}


# --- Özet ----------------------------------------------------------------------------------

# Konuyu anlatmak yerine haber veren kalıplar. Yalnızca kayda işaretlenir, metin değiştirilmez
_ANNOUNCING = re.compile(
    r"\b(?:bu (?:bölüm|video|ders)[dt][ae]|konuşmacı\w*|ele alın\w*|belirtil(?:mekte|iyor|miştir)\w*|anlatıl(?:makta|ıyor|mıştır)\w*|"
    r"açıklan(?:makta|ıyor|mıştır)\w*|üzerinde durul\w*|bahsedil\w*|değinil\w*)"
)


def announcing_phrases(text: str) -> list[str]:
    return _ANNOUNCING.findall(normalize(text))


def _place_sections(items: list[dict], labels: list[int], record: dict) -> list[tuple[int, bool, dict]]:
    """(başlangıç etiketi, etiket modelin verdiği mi, bölüm), video sırasıyla.

    Etiket olmayan başlangıç en yakın etikete çekilir; başlangıcı hiç olmayan bölüm öncekinin yanında kalır.
    """
    placed = []
    for item in items:
        given = _seconds(item.get("start_seconds"))
        start = min(labels, key=lambda label: abs(label - given)) if given is not None else placed[-1][0] if placed else labels[0]
        placed.append((start, start == given, item))
        record["starts"].append({"title": item["title"], "given": given, "used": start})
    record["reordered"] = [p[0] for p in placed] != sorted(p[0] for p in placed)
    return sorted(placed, key=lambda p: p[0])


def parse_summary(raw: str, transcript: Transcript, model: str, record: dict) -> DetailedSummary:
    """Yanıtı doğrular; kayda etiket, alıntı ve terim denetimlerinin ayrıntısını yazar."""
    data = _json_object(raw)
    overview = _text(data.get("overview"))
    items = [item | {"title": _text(item.get("title")), "description": _text(item.get("description"))} for item in _dicts(data.get("sections"))]
    usable = [item for item in items if item["title"] and item["description"]]
    if not overview or not usable:
        raise LLMContentError("Özet yanıtında 'overview' ya da kullanılabilir bölüm yok.")

    locator = SentenceLocator(transcript.segments)
    record |= {"transcript_punctuated": locator.punctuated, "starts": [], "incomplete_sections": len(items) - len(usable), "quotes": [],
               "dropped_terms": [], "announcing_phrases": []}
    labels = [int(b.start) for b in group_into_blocks(transcript.segments, BLOCK_SECONDS)]  # chunking.format_blocks ile aynı etiketler
    placed = _place_sections(usable, labels, record)
    if phrases := announcing_phrases(overview):
        record["announcing_phrases"].append({"section": None, "phrases": phrases})  # None: "Kısaca" metni

    sections = []
    for index, (start, verified, item) in enumerate(placed, 1):
        end = placed[index][0] if index < len(placed) else math.inf
        checked = [locator.check(q, start, end) for q in _texts(item.get("quotes"))[:MAX_QUOTES]]
        quote = next((c for c in checked if c["problem"] is None), None)
        record["quotes"].append({"section": index, "candidates": checked})
        if phrases := announcing_phrases(item["description"]):
            record["announcing_phrases"].append({"section": index, "phrases": phrases})
        sections.append(SummarySection(
            title=item["title"], start_seconds=float(start), start_verified=verified, description=item["description"],
            key_points=_texts(item.get("key_points"))[:MAX_KEY_POINTS],
            quote=quote["text"] if quote else None, quote_start_seconds=quote["start_seconds"] if quote else None,
            quote_verified=quote is not None, quote_boundary=None if quote is None else "sentence" if locator.punctuated else "unknown",
        ))

    words = _term_words(" ".join(s.text for s in transcript.segments))
    terms: dict[str, SummaryTerm] = {}
    for item in _dicts(data.get("terms")):
        term, definition = _text(item.get("term")), _text(item.get("definition"))
        if not term or not definition:
            continue
        key = _term_key(term)
        reason = "not_in_transcript" if not term_in_words(term, words) else "duplicate" if key in terms else None
        if reason:
            record["dropped_terms"].append({"term": term, "reason": reason})
        else:
            terms[key] = SummaryTerm(term=term, definition=definition)
    return DetailedSummary(model=model, overview=overview, sections=sections, terms=list(terms.values()))


def build_messages(transcript: Transcript) -> tuple[str, str]:
    """(sistem, kullanıcı) mesajları; karşılaştırma betiği maliyet tahmininde de kullanır."""
    user = fill_prompt(load_prompt("summary_v5_1_user.txt"), transcript_context(transcript), duration_seconds=int(transcript.duration_seconds))
    return load_prompt("summary_v5_1_system.txt"), user


def build_summary(transcript: Transcript, llm: LLMClient, record: dict) -> DetailedSummary:
    """Özetin tamamını tek çağrıyla üretir. `record` çalıştırma kaydına yazılacak ayrıntılarla doldurulur."""
    system, user = build_messages(transcript)
    limit = output_limit(llm)
    record |= {"prompt_version": PROMPT_VERSION, "model": llm.model, "reasoning_effort": getattr(llm, "reasoning_effort", None), "max_tokens": limit}
    raw = llm.complete(system=system, user=user, json_mode=True, max_tokens=limit)
    return parse_summary(raw, transcript, llm.model, record)
