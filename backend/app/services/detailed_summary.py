"""Ayrıntılı özet (istem summary-v4): kısa parçalardan, bilgi bilgi.

Bölme ve kapsama işini kod yapar; model her çağrıda kısa bir metin üzerinde tek bir küçük iş yapar:
1. Transkript yaklaşık 3 dakikalık pencerelere ayrılır; her pencereden bilgiler ve alıntıları çıkarılır.
2. Model numaralı bilgileri bölümlere ayırır; açıkta kalan bilgiyi kod en yakın bölüme ekler.
3. Her bölüm yalnızca kendi bilgilerinden yazılır, sonra cümleleri altyazıyla karşılaştırılır.
   Bu denetim de bir model değerlendirmesidir, kesin sayılmaz. "Kısaca" metni ve tanımlar denetlenmez.

Pencere ve bölüm çağrıları iş parçacıklarında yapılır. İş parçacığı yalnızca sonuç döndürür; çalıştırma
kaydını ana akış sırayla yazar.

Eski özet (services/summary.py, /api/summary) bundan ayrıdır ve değişmez.
"""

import json
import re
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from app.schemas import DetailedSummary, SummaryGap, SummarySection, SummaryTerm
from app.services.chunking import TimeBlock, format_blocks, group_into_blocks
from app.services.llm import LLMClient, LLMContentError, LLMError, LLMNotConfigured
from app.services.metrics import Purpose
from app.services.prompts import BLOCK_SECONDS, fill_prompt, load_prompt
from app.services.quotes import QuoteLocator, QuoteMatch, normalize, turkish_lower
from app.services.transcript import Segment, Transcript

# İstem değişirse yeni dosyalar (v5) açılır. summary_v2_* ve summary_v3_* artık kullanılmaz; o sürümlerle
# üretilmiş kayıtların istemidir
PROMPT_VERSION = "summary-v4"
MAX_TOKENS = {"extract": 4000, "organize": 4000, "write": 2500, "check": 3000}
WINDOW_SECONDS = 180.0
MIN_LAST_WINDOW_SECONDS = 60.0  # daha kısa kalan son pencere öncekine katılır
MAX_PARALLEL = 4
MIN_SECTIONS, MAX_SECTIONS = 4, 10
FACTS_PER_SECTION = 10  # modele önerilen bölüm sayısı bundan hesaplanır
MAX_KEY_POINTS = 4
MAX_TERMS = 3
MIN_SENTENCES = 2  # denetimden sonra açıklamada bundan az cümle kalırsa bilgi listesi gösterilir
MIN_QUOTE_WORDS = 6

# track(amaç, sıra): çağrıyı ölçüme o pencere ya da bölüm numarasıyla yazan istemci
Track = Callable[[Purpose, int | None], LLMClient]


@dataclass
class Window:
    number: int  # 1'den başlar
    blocks: list[TimeBlock]
    previous: TimeBlock | None  # önceki pencerenin son bloğu; yalnızca bağlam

    @property
    def start(self) -> float:
        return self.blocks[0].start


@dataclass
class Fact:
    number: int  # videonun tamamında, 1'den başlar
    window: Window
    text: str
    quote: str
    match: QuoteMatch | None  # None: alıntı altyazıda bulunamadı
    time: float  # alıntının zamanı; bulunamadıysa pencerede ondan önceki bilginin zamanı


@dataclass
class PlannedSection:
    title: str
    facts: list[Fact]


@dataclass
class Plan:
    overview: str
    sections: list[PlannedSection]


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


def _number(value) -> int | None:
    """Modelin verdiği sıra numarası: 3, 3.0 ya da "3"; değilse None."""
    if isinstance(value, str) and value.strip().isdecimal():
        return int(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


_TAGS = re.compile(r"</?(?:transkript|baglam|bilgiler|cumleler)>")


def _data(text: str) -> str:
    """İsteme veri olarak konan metin; içinde sınır etiketi geçerse veri bölümünün dışına taşmasın."""
    return _TAGS.sub("", text)


def _complete(llm: LLMClient, step: str, transcript_text: str = "", **values) -> dict:
    raw = llm.complete(
        system=load_prompt(f"summary_v4_{step}_system.txt"),
        user=fill_prompt(load_prompt(f"summary_v4_{step}_user.txt"), _data(transcript_text), **values),
        json_mode=True,
        max_tokens=MAX_TOKENS[step],
    )
    return _json_object(raw)


def _parallel(work: Callable, items: Sequence) -> list:
    """İşleri en çok `MAX_PARALLEL` iş parçacığında yapar; sonuçlar `items` sırasındadır."""
    with ThreadPoolExecutor(MAX_PARALLEL) as pool:
        return list(pool.map(work, items))


def _fact_lines(facts: list[Fact]) -> str:
    return _data("\n".join(f"- {f.text}" for f in facts))


# --- 1. adım: pencereler ve bilgiler ------------------------------------------------------


def split_windows(blocks: list[TimeBlock]) -> list[Window]:
    """Blokları yaklaşık `WINDOW_SECONDS` uzunluğunda pencerelere böler; her blok tam bir pencerededir."""
    groups: list[list[TimeBlock]] = []
    for block in blocks:
        if not groups or block.start - groups[-1][0].start >= WINDOW_SECONDS:
            groups.append([])
        groups[-1].append(block)
    if len(groups) > 1 and groups[-1][-1].end - groups[-1][0].start < MIN_LAST_WINDOW_SECONDS:
        last = groups.pop()
        groups[-1] += last
    return [Window(i + 1, group, groups[i - 1][-1] if i else None) for i, group in enumerate(groups)]


def _between(segments: list[Segment], first: TimeBlock, last: TimeBlock) -> list[Segment]:
    # Bloklar segmentleri bölmez; son bloğun segmentleri bir sonraki bloktan önce başlar
    return [s for s in segments if first.start <= s.start < last.start + BLOCK_SECONDS]


def _find_quote(quote: str, own: QuoteLocator, wide: QuoteLocator) -> QuoteMatch | None:
    """Alıntıyı önce pencerede arar; tam bulunamazsa önceki pencerenin son bloğuyla birlikte (sınırda bölünen cümle)."""
    match = own.match(quote)
    return match if match and match.match == "exact" else wide.match(quote) or match


def extract_facts(transcript: Transcript, track: Track, record: dict) -> tuple[list[Fact], list[SummaryGap]]:
    """Her pencereden bilgileri çıkarır. İkinci değer, çağrısı başarısız olan pencerelerin zaman aralıklarıdır."""
    windows = split_windows(group_into_blocks(transcript.segments, BLOCK_SECONDS))

    def work(window: Window) -> list[dict] | LLMError:
        context = _data(format_blocks([window.previous])) if window.previous else "(yok: videonun başı)"
        try:
            data = _complete(track("summary_extract", window.number), "extract", format_blocks(window.blocks), context=context)
            items = [i for i in _dicts(data.get("facts")) if _text(i.get("fact"))]
            if not items and data.get("facts") != []:
                raise LLMContentError("Bilgi yanıtında kullanılabilir 'facts' listesi yok.")
            return items
        except LLMNotConfigured:
            raise
        except LLMError as exc:
            return exc

    record |= {"windows": [], "facts": []}
    facts: list[Fact] = []
    gaps: list[SummaryGap] = []
    errors: list[LLMError] = []
    for window, result in zip(windows, _parallel(work, windows)):
        failed = isinstance(result, LLMError)
        record["windows"].append({
            "window": window.number, "blocks": [int(b.start) for b in window.blocks],
            "outcome": "failed" if failed else "ok" if result else "empty", "reason": type(result).__name__ if failed else None,
        })
        if failed:
            errors.append(result)
            gaps.append(SummaryGap(start_seconds=window.start, end_seconds=window.blocks[-1].end))
            continue
        first = window.previous or window.blocks[0]
        own = QuoteLocator(_between(transcript.segments, window.blocks[0], window.blocks[-1]))
        wide = QuoteLocator(_between(transcript.segments, first, window.blocks[-1]))
        time = window.start
        for item in result:
            quote = _text(item.get("quote"))
            match = _find_quote(quote, own, wide)
            time = match.start_seconds if match else time
            facts.append(Fact(len(facts) + 1, window, _text(item["fact"]), quote, match, time))
    record["facts"] = [
        {"number": f.number, "window": f.window.number, "fact": f.text, "quote": f.quote, "quote_verified": f.match is not None,
         "match": f.match.match if f.match else None, "start_seconds": f.match.start_seconds if f.match else None}
        for f in facts
    ]
    record["quotes_verified"] = sum(f.match is not None for f in facts)
    record["quotes_unverified"] = len(facts) - record["quotes_verified"]
    if not facts:
        reason = f"Son hata: {errors[-1]}" if errors else "Model hiçbir parçada ders içeriği bulmadı."
        raise LLMError(f"Videodan bilgi çıkarılamadı. {reason}") from (errors[-1] if errors else None)
    return facts, gaps


# --- 2. adım: bölümlere ayırma ------------------------------------------------------------


def _section_hint(count: int) -> str:
    if count < 3 * MIN_SECTIONS:
        return f"Bilgi az: en çok {MIN_SECTIONS} bölüm yaz, gerekiyorsa tek bölüm yeterli."
    target = min(max(round(count / FACTS_PER_SECTION), MIN_SECTIONS), MAX_SECTIONS)
    return f"Bilgileri yaklaşık {target} bölüme ayır (en az {MIN_SECTIONS}, en çok {MAX_SECTIONS})."


def _merged(data: dict, placed: set[int], count: int) -> dict[int, int]:
    """Tekrar sayılan bilgi → yinelediği bilgi. Bölüme de konmuş, hedefi geçersiz ya da döngüye giren tekrar sayılmaz."""
    given = {}
    for item in _dicts(data.get("duplicates")):
        fact, same = _number(item.get("fact")), _number(item.get("same_as"))
        if fact in range(1, count + 1) and same in range(1, count + 1) and fact not in placed:
            given[fact] = same
    merged = {}
    for fact in given:
        seen, target = {fact}, given[fact]
        while target in given and target not in seen:
            seen.add(target)
            target = given[target]
        if target not in given:
            merged[fact] = target
    return merged


def parse_plan(data: dict, facts: list[Fact], record: dict) -> Plan:
    """Modelin bölümlerini doğrular; her bilgi sonunda ya bir bölümde ya da birleştirilenler arasındadır."""
    overview = _text(data.get("overview"))
    if not overview or not isinstance(data.get("sections"), list):
        raise LLMContentError("Özet düzeninde 'overview' ya da 'sections' yok.")
    by_number = {f.number: f for f in facts}
    placed: set[int] = set()
    invalid: list = []
    sections: list[PlannedSection] = []
    for item in _dicts(data["sections"]):
        title, numbers = _text(item.get("title")), item.get("facts")
        chosen = []
        for given in numbers if isinstance(numbers, list) else []:
            number = _number(given)
            if number not in by_number:
                invalid.append(given)  # uydurma numara
            elif title and number not in placed:  # iki bölüme konan bilgi ilkinde kalır
                placed.add(number)
                chosen.append(by_number[number])
        if chosen:
            sections.append(PlannedSection(title, chosen))
    if not sections:
        raise LLMContentError("Özet düzeninde kullanılabilir bölüm yok.")

    merged = _merged(data, placed, len(facts))
    originals = [(s, list(s.facts)) for s in sections]  # eklenen bilgi, sonrakilerin en yakın bölümünü değiştirmesin
    unplaced = [f for f in facts if f.number not in placed and f.number not in merged]
    added = []
    for fact in unplaced:
        nearest = min(originals, key=lambda pair: min((abs(f.time - fact.time), abs(f.number - fact.number)) for f in pair[1]))[0]
        nearest.facts.append(fact)
        added.append((fact, nearest))
    for section in sections:
        section.facts.sort(key=lambda f: f.number)
    sections.sort(key=lambda s: (min(f.time for f in s.facts), s.facts[0].number))
    while len(sections) > MAX_SECTIONS:
        # En az bilgisi olan komşu iki bölüm birleşir; bilgi kaybolmaz
        i = min(range(1, len(sections)), key=lambda i: len(sections[i - 1].facts) + len(sections[i].facts))
        second = sections.pop(i)
        sections[i - 1].title += f" / {second.title}"
        sections[i - 1].facts = sorted(sections[i - 1].facts + second.facts, key=lambda f: f.number)

    section_of = {f.number: i for i, s in enumerate(sections, 1) for f in s.facts}
    record |= {
        "sections": [{"section": i, "title": s.title, "facts": [f.number for f in s.facts]} for i, s in enumerate(sections, 1)],
        "invalid_numbers": invalid,
        "unplaced_facts": [{"fact": f.number, "added_to": section_of[f.number]} for f, _ in added],
        "merged_facts": [{"fact": fact, "same_as": same} for fact, same in merged.items()],
    }
    return Plan(overview, sections)


def organize(facts: list[Fact], track: Track, record: dict) -> Plan:
    """Numaralı bilgi listesinden bölümler ve "Kısaca" metni (tek çağrı)."""
    lines = _data("\n".join(f"{f.number}. {f.text}" for f in facts))
    data = _complete(track("summary_organize", None), "organize", fact_count=len(facts), section_hint=_section_hint(len(facts)), facts=lines)
    return parse_plan(data, facts, record)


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


# --- Cümleler ve alıntı -------------------------------------------------------------------

_ABBREVIATIONS = {"vb", "vs", "örn", "bkz", "dr", "prof", "doç", "yy", "m.ö", "m.s"}
SENTENCE_END_EVERY = 100  # altyazıda en az bu kadar sözcükte bir cümle sonu varsa noktalama var sayılır


def _ends_sentence(token: str) -> bool:
    """Sözcük cümle sonu noktalamasıyla mı bitiyor? Kısaltma, sıra sayısı ("10.") ve üç nokta sayılmaz."""
    core = token.rstrip("\"'”’»)")
    if not core or core[-1] not in ".!?" or core.endswith(".."):
        return False
    word = turkish_lower(core[:-1].lstrip("\"'“‘«("))
    return core[-1] != "." or not (word.isdecimal() or len(word) < 2 or word in _ABBREVIATIONS)


def split_sentences(text: str) -> list[str]:
    tokens = text.split()
    sentences, current = [], []
    for token, following in zip(tokens, [*tokens[1:], ""]):
        current.append(token)
        if not following or (_ends_sentence(token) and not following.lstrip("\"'“‘«(")[:1].islower()):
            sentences.append(" ".join(current))
            current = []
    return sentences


def has_punctuation(segments: list[Segment]) -> bool:
    tokens = [token for s in segments for token in s.text.split()]
    return sum(map(_ends_sentence, tokens)) * SENTENCE_END_EVERY >= len(tokens)


def _is_question(*texts: str) -> bool:
    return any(t.rstrip(" \"'”’)»").endswith("?") for t in texts)


def quote_problem(quote: str, match: QuoteMatch | None, punctuated: bool) -> str | None:
    """Alıntı neden gösterilemez? None: tam cümle sayılır.

    Noktalamasız altyazıda cümle sonu kodla bilinemez; orada yalnızca sonu altyazıya uymayan (kırpılan) alıntı elenir.
    """
    if match is None:
        return "not_found"
    if len(match.text.split()) < MIN_QUOTE_WORDS:
        return "short"
    if _is_question(quote, match.text):
        return "question"
    cut = not _ends_sentence(match.text.split()[-1]) if punctuated else bool(match.trimmed_tail)
    return "cut" if cut else None


def choose_quote(facts: list[Fact], punctuated: bool) -> tuple[QuoteMatch | None, dict]:
    """Bölümün bilgilerinden, gösterilebilir ilk alıntı. İkinci değer kayıt içindir."""
    tried = [(f, quote_problem(f.quote, f.match, punctuated)) for f in facts]
    chosen = next((f for f, problem in tried if problem is None), None)
    return chosen.match if chosen else None, {
        "fact": chosen.number if chosen else None,
        "quote": chosen.match.text if chosen else None,
        "quote_boundary": None if chosen is None else "sentence" if punctuated else "unknown",
        "rejected": [{"fact": f.number, "reason": problem} for f, problem in tried if problem],
    }


# --- 3. adım: yazma ve denetim ------------------------------------------------------------


@dataclass
class _SectionText:
    description: list[str]  # cümleler
    key_points: list[str]
    terms: list[SummaryTerm]
    repeated_points: list[str]  # açıklamada aynen geçtiği için atılanlar


def parse_text(data: dict) -> _SectionText:
    description = _text(data.get("description"))
    if not description:
        raise LLMContentError("Bölüm yanıtında 'description' yok.")
    points = data.get("key_points")
    points = [t for t in map(_text, points) if t] if isinstance(points, list) else []
    whole = f" {normalize(description)} "
    repeated = [p for p in points if f" {normalize(p)} " in whole]
    pairs = [(_text(t.get("term")), _text(t.get("definition"))) for t in _dicts(data.get("terms"))]
    return _SectionText(
        description=split_sentences(description),
        key_points=[p for p in points if p not in repeated][:MAX_KEY_POINTS],
        terms=[SummaryTerm(term=t, definition=d) for t, d in pairs if t and d][:MAX_TERMS],
        repeated_points=repeated,
    )


# Konuyu anlatmak yerine haber veren kalıplar. Yalnızca kayda işaretlenir, metin değiştirilmez
_ANNOUNCING = re.compile(
    r"\b(?:bu (?:bölüm|video|ders)[dt][ae]|konuşmacı\w*|ele alın\w*|belirtil(?:mekte|iyor|miştir)\w*|anlatıl(?:makta|ıyor|mıştır)\w*|"
    r"açıklan(?:makta|ıyor|mıştır)\w*|üzerinde durul\w*|bahsedil\w*|değinil\w*)"
)


def announcing_phrases(text: str) -> list[str]:
    return _ANNOUNCING.findall(normalize(text))


SUPPORTED = "destekleniyor"
VERDICTS = (SUPPORTED, "çelişiyor", "altyazıda yok")


def parse_check(data: dict, count: int) -> dict[int, tuple[str, str]]:
    """Cümle numarası → (karar, gerekçe). Tanınmayan karar ve olmayan numara atlanır; hiç karar yoksa hata."""
    results = {}
    for item in _dicts(data.get("results")):
        number, verdict = _number(item.get("sentence")), turkish_lower(_text(item.get("verdict"))).strip(" .\"")
        if number in range(1, count + 1) and verdict in VERDICTS:
            results.setdefault(number, (verdict, _text(item.get("reason"))))
    if not results:
        raise LLMContentError("Denetim yanıtında kullanılabilir karar yok.")
    return results


def _source_blocks(facts: list[Fact], blocks: list[TimeBlock]) -> list[TimeBlock]:
    """Bilgilerin söylendiği bloklar ve komşuları; alıntısı bulunamayan bilgi için pencerenin tamamı."""
    wanted: set[int] = set()
    for fact in facts:
        if fact.match is None:
            wanted |= {i for i, b in enumerate(blocks) if b in fact.window.blocks}
        else:
            index = max(i for i, b in enumerate(blocks) if b.start <= fact.time)
            wanted |= {index - 1, index, index + 1}
    return [b for i, b in enumerate(blocks) if i in wanted]


@dataclass
class _Written:
    text: _SectionText | None = None
    error: LLMError | None = None
    verdicts: dict[int, tuple[str, str]] = field(default_factory=dict)
    check_error: LLMError | None = None


def _write(number: int, section: PlannedSection, blocks: list[TimeBlock], track: Track) -> _Written:
    """Bir bölümü yazar ve denetletir (iş parçacığında çalışır; ortak hiçbir şeyi değiştirmez)."""
    facts = _fact_lines(section.facts)
    try:
        text = parse_text(_complete(track("summary_write", number), "write", title=_data(section.title), fact_count=len(section.facts), facts=facts))
    except LLMNotConfigured:
        raise
    except LLMError as exc:
        return _Written(error=exc)
    sentences = text.description + text.key_points
    numbered = _data("\n".join(f"{i}. {s}" for i, s in enumerate(sentences, 1)))
    try:
        data = _complete(track("summary_check", number), "check", format_blocks(_source_blocks(section.facts, blocks)),
                         sentence_count=len(sentences), sentences=numbered, facts=facts)
        return _Written(text=text, verdicts=parse_check(data, len(sentences)))
    except LLMError as exc:
        return _Written(text=text, check_error=exc)


def write_sections(plan: Plan, gaps: list[SummaryGap], transcript: Transcript, model: str, track: Track, record: dict) -> DetailedSummary:
    """Her bölümü ayrı çağrıyla yazar, ayrı çağrıyla denetletir.

    Yazılamayan ya da denetimden sonra çok az cümlesi kalan bölümde bilgi listesi gösterilir. Hiçbiri yazılamadıysa LLMError.
    """
    blocks = group_into_blocks(transcript.segments, BLOCK_SECONDS)
    words = _term_words(" ".join(s.text for s in transcript.segments))
    punctuated = has_punctuation(transcript.segments)
    numbered = list(enumerate(plan.sections, 1))
    results = _parallel(lambda item: _write(*item, blocks, track), numbered)

    record |= {"section_count": len(numbered), "failed_sections": [], "unchecked_sections": [], "removed_sentences": [], "fact_list_sections": [],
               "quotes": [], "dropped_terms": [], "repeated_points": [], "announcing_phrases": [], "transcript_punctuated": punctuated}
    if phrases := announcing_phrases(plan.overview):
        record["announcing_phrases"].append({"section": None, "phrases": phrases})  # None: "Kısaca" metni
    if all(r.error for r in results):
        raise LLMError(f"Hiçbir bölümün özeti yazılamadı. Son hata: {results[-1].error}") from results[-1].error

    sections: list[SummarySection] = []
    terms: dict[str, SummaryTerm] = {}
    for (index, section), result in zip(numbered, results):
        description, points = "", []
        if result.text is None:
            record["failed_sections"].append({"section": index, "title": section.title, "reason": type(result.error).__name__})
        else:
            text, kept = result.text, {"description": [], "key_point": []}
            kinds = ["description"] * len(text.description) + ["key_point"] * len(text.key_points)
            for number, (kind, sentence) in enumerate(zip(kinds, text.description + text.key_points), 1):
                verdict, reason = result.verdicts.get(number, (None, ""))
                if verdict in (None, SUPPORTED):
                    kept[kind].append(sentence)
                else:
                    record["removed_sentences"].append({"section": index, "kind": kind, "sentence": sentence, "verdict": verdict, "reason": reason})
            points = kept["key_point"]
            removed = len(kept["description"]) < len(text.description)
            if not removed or len(kept["description"]) >= MIN_SENTENCES:
                description = " ".join(kept["description"])
            unjudged = len(kinds) - len(result.verdicts)
            if unjudged:
                record["unchecked_sections"].append(
                    {"section": index, "reason": type(result.check_error).__name__ if result.check_error else "missing_verdicts", "sentences": unjudged})
            if phrases := announcing_phrases(" ".join(text.description)):
                record["announcing_phrases"].append({"section": index, "phrases": phrases})
            record["repeated_points"] += [{"section": index, "point": p} for p in text.repeated_points]
            for term in text.terms:
                key = _term_key(term.term)
                reason = "not_in_transcript" if not term_in_words(term.term, words) else "duplicate" if key in terms else None
                if reason:
                    record["dropped_terms"].append({"section": index, "term": term.term, "reason": reason})
                else:
                    terms[key] = term
        if not description:
            record["fact_list_sections"].append(index)
        quote, trace = choose_quote(section.facts, punctuated)
        record["quotes"].append({"section": index, **trace})
        verified = [f.time for f in section.facts if f.match]
        sections.append(SummarySection(
            title=section.title, start_seconds=min(verified or [f.time for f in section.facts]), start_verified=bool(verified),
            description=description, facts=[] if description else [f.text for f in section.facts], key_points=points,
            checked=result.text is not None and not unjudged,
            quote=quote.text if quote else None, quote_start_seconds=quote.start_seconds if quote else None,
            quote_verified=quote is not None, quote_boundary=trace["quote_boundary"],
        ))
    return DetailedSummary(model=model, overview=plan.overview, sections=sections, terms=list(terms.values()), gaps=gaps)


def build_summary(transcript: Transcript, model: str, metrics_stage: Callable, track: Track, record: dict) -> DetailedSummary:
    """Üç adımı sırayla yapar. Aşama adları (metrics.stages) ölçüm amaçlarıyla aynıdır; süreler duvar saatidir."""
    with metrics_stage("summary_extract"):
        facts, gaps = extract_facts(transcript, track, record)
    with metrics_stage("summary_organize"):
        plan = organize(facts, track, record)
    with metrics_stage("summary_write"):
        return write_sections(plan, gaps, transcript, model, track, record)
