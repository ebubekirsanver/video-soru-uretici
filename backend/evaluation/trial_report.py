"""Deneme etiketlemesinin sonuç raporu: en çok ayrışılan ölçüt, madde bazında ayrışma, puanlama süresi.

İki değerlendiricinin tartışmadan önceki dosyalarıyla çalışır. agreement.py'nin uyum
hesabını (compute_kappas, KAPPAS) ve validity.py'nin ağırlıksız cevaplanabilirlik ekini
yeniden kullanır; onlara ek olarak şunları verir:

- ölçütlerin ham uyuma göre sıralanması, en düşük ham uyumlu ve en düşük kappalı ölçüt
  (kategoriler dengesizse ikisi farklı çıkabilir; kappa sıralamasında ağırlıksız kappa),
- Bloom düzeyinde 6×6 çapraz tablo (satır A, sütun B) ve en sık karışan üç düzey çifti,
- cevaplanabilirlikte (1-5) 5×5 çapraz tablo (satır A, sütun B), ayrışan soru sayısı ve en sık
  ayrışan üç puan çifti (2026-12-12),
- --ortak-bloom verilirse (yazılı tartışma bittikten sonra, 2026-12-12) hedef düzey × uzlaşılan düzey
  matrisi ve hedefe uyum özeti (bkz. target_comparison); Hatırlama dışı hedefler, ortak kararların yönü ve
  duyarlılık satırları (2026-12-16; bkz. joint_directions, target_sensitivity),
- yazım maddeleri (1-19 ve A) bazında yalnız A / yalnız B / ikisi birlikte sayıları,
- birincil (A kuralıyla) ve ek (yalnızca 19 madde) kabul edilebilirlik,
- puanlama süresi (--sure-a / --sure-b),
- ölçüt başına ağırlıksız Gwet AC1 ve bootstrap aralığı (2026-12-02; agreement.ac1_rows,
  B = 2000, tohum 20261202; kappa birincildir).

Raporda koşul ve modelin hedeflediği Bloom düzeyi yoktur (tartışma kör
yapılır; agreement.py'deki kuralla aynı). Tek istisna --ortak-bloom ile eklenen hedef düzey bölümüdür:
yalnızca tartışma bittikten sonra kullanılır ve koşul bilgisi orada da yoktur. deneme-raporu.md soru metni ve kimlik içermez;
deneme-raporu-ek.xlsx anlaşmazlıklarda soru kimliği ve metni içerir. Bu yüzden --cikti
depo dışında olmalıdır; özet rapor depoya sonra elle konur.

Süre biçimi: oturumlar noktalı virgülle ayrılır, her oturum "SS:DD-SS:DD/soru sayısı"
(ör. "14:00-15:10/35; 20:30-21:25/34"). Bitiş saati başlangıçtan küçükse oturum gece
yarısını geçmiştir.

Çalıştırma (backend klasöründen):
    python -m evaluation.trial_report --a <A.xlsx> --b <B.xlsx> --anahtar <anahtar.json> --cikti <depo-dışı-klasör> \\
        [--sure-a "<oturumlar>"] [--sure-b "<oturumlar>"] [--ortak-bloom <ortak-bloom.json>] [--teslim-kaydi <json>]

--teslim-kaydi verilirse A ve B dosyaları evaluation.intake.verify_registered ile (tür puanlama) denetlenir;
verilmezse ekrana tek satırlık uyarı yazılır, rapor değişmez.

ortak-bloom.json (depo dışında): {"bloom": {"<kimlik>": "<düzey>", ...}}; kimlikler, Bloom'da iki
değerlendiricinin ayrıştığı sorularla tam olarak aynı olmalıdır.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font

from evaluation.agreement import AC1_BOOTSTRAP_NOTE, AC1_REPLICATES, AC1_SEED, ac1_cells, ac1_rows, disagreements
from evaluation.common import (
    BLOOM_LEVELS,
    COL_ID,
    COL_QUESTION,
    DEFAULT_ALPHA,
    GUIDE_FILE,
    DESCRIPTION_LABEL,
    KEY_WRONG_MARK,
    KEY_WRONG_NAME,
    MAX_FLAWS,
    REPO_ROOT,
    SHEET_QUESTIONS,
    InsideRepoError,
    check_outside_repo,
    interval,
    load_key,
    num,
    table,
)
from evaluation.intake import IntakeError, check_inputs
from evaluation.labels import Label, Problem, read_labels
from evaluation.stats import wilson
from evaluation.validity import all_kappas

REPORT_FILE = "deneme-raporu.md"
APPENDIX_FILE = "deneme-raporu-ek.xlsx"
NOTE = ("Deneme etiketlemesi pilot sorularla yapılmıştır; sonuçlar ana deneye girmez, yönergenin netleştirilmesi için "
        "kullanılır. 69 soru kappa için küçük bir örneklemdir; güven aralıklarıyla birlikte yorumlanmalıdır.")
AC1_SENTENCE = ("Ham uyumu yüksek ama kappası düşük bir ölçütte AC1 de verilmiştir; kategoriler dengesizse AC1 kappadan "
                "yüksek çıkabilir (Gwet, 2008).")
CORRECTIONS_TITLE = "Düzeltilmesi gereken hücreler"
CANDIDATE_COUNT = 5  # "yönerge 2. sürümünde netleştirilecek adaylar"
CONFUSED_PAIRS = 3
UNPRODUCED_COLUMN = "Üretilemedi"  # analysis.py'deki sütun adıyla aynı
UPPER_TARGETS = BLOOM_LEVELS[2:]  # Uygulama, Çözümleme, Değerlendirme, Yaratma
LOWER_LEVELS = BLOOM_LEVELS[:2]  # Hatırlama, Anlama
TARGET_TITLE = "Hedef düzey ile uzlaşılan düzey"
TARGET_SHEET = "Hedef ve uzlaşılan düzey"  # Excel sayfa adı en çok 31 karakter
SENSITIVITY_TITLE = "Duyarlılık: ayrışan sorularda başka etiket kullanılırsa"
SENSITIVITY_HEADERS = ["Ayrışan sorularda kullanılan etiket", "Hedefe uyan (üretilen sorular)", "Hedefe uyan (bütün konular)"]
SENSITIVITY_NOTE = ("Bu satırlar, sonucun yazılı tartışma kararlarına ne kadar bağlı olduğunu gösterir. İki değerlendiricinin "
                    "aynı düzeyi verdiği sorularda her satırda o düzey kullanılır.")
ANSWERABLE_SCORES = [1, 2, 3, 4, 5]  # cevaplanabilirlik ölçeği (labels.py: 1-5 arası tam sayı)
SESSION_RE = re.compile(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*/\s*(\d+)")
SESSION_FORMAT = "SS:DD-SS:DD/soru sayısı, oturumlar noktalı virgülle (ör. 14:00-15:10/35; 20:30-21:25/34)"


class TrialReportError(Exception):
    """Girdi anlaşılamadı (ör. süre biçimi)."""


def flaw_names(guide_path: Path = GUIDE_FILE) -> dict[int, str]:
    """19 maddenin Türkçe adları: değerlendirme yönergesinin Bölüm 4 tablosundan ("| 1 | Belirsiz ... | ... |").

    Yalnızca "## 4." ile sonraki "## " başlığı arasındaki satırlar okunur (başka bölümlerin sayıyla
    başlayan tabloları karışmasın). 1-19 eksiksiz bulunamazsa TrialReportError.
    """
    text = Path(guide_path).read_text(encoding="utf-8").replace("\r\n", "\n")
    match = re.search(r"^## 4\..*?$(.*?)(?=^## )", text, re.MULTILINE | re.DOTALL)
    rows = re.findall(r"^\| (\d+) \| ([^|]+?) \| [^|]+? \|", match.group(1) if match else "", re.MULTILINE)
    names = {int(n): name.strip() for n, name in rows}
    if sorted(names) != list(range(1, MAX_FLAWS + 1)):
        raise TrialReportError(f"{Path(guide_path).name}: Bölüm 4'te 1-{MAX_FLAWS} arası madde adları bulunamadı.")
    return names


# --- Puanlama süresi ---------------------------------------------------------------------------


def parse_sessions(text: str) -> list[dict]:
    """"14:00-15:10/35; 23:40-00:30/20" -> oturumlar (başlangıç, bitiş, dakika, soru). Hatalıysa TrialReportError."""
    sessions = []
    parts = [p.strip() for p in str(text).split(";")]
    if not any(parts):
        raise TrialReportError(f"Süre bilgisi boş. Beklenen biçim: {SESSION_FORMAT}.")
    for part in parts:
        if not part:
            continue
        match = SESSION_RE.fullmatch(part)
        if not match:
            raise TrialReportError(f"Süre biçimi anlaşılamadı: \"{part}\". Beklenen: {SESSION_FORMAT}.")
        h1, m1, h2, m2, count = (int(g) for g in match.groups())
        if h1 > 23 or h2 > 23 or m1 > 59 or m2 > 59:
            raise TrialReportError(f"Geçersiz saat: \"{part}\" (saat 0-23, dakika 0-59 olmalı).")
        start, end = h1 * 60 + m1, h2 * 60 + m2
        minutes = (end - start) % (24 * 60)  # bitiş başlangıçtan küçükse gece yarısı geçilmiştir
        if minutes == 0:
            raise TrialReportError(f"Oturumun başlangıcı ve bitişi aynı: \"{part}\".")
        if count < 1:
            raise TrialReportError(f"Oturumdaki soru sayısı en az 1 olmalı: \"{part}\".")
        sessions.append({"start": f"{h1:02d}:{m1:02d}", "end": f"{h2:02d}:{m2:02d}", "minutes": minutes, "questions": count})
    return sessions


def timing(sessions: list[dict], question_count: int) -> dict:
    minutes = sum(s["minutes"] for s in sessions)
    questions = sum(s["questions"] for s in sessions)
    warning = None
    if questions != question_count:
        warning = (f"Oturumlardaki soru sayısı toplamı ({questions}) dosyadaki soru sayısını ({question_count}) tutmuyor; "
                   "hesap yine de yapıldı.")
    return {"sessions": sessions, "minutes": minutes, "questions": questions,
            "per_question": minutes / questions if questions else None, "warning": warning}


# --- Uyum ----------------------------------------------------------------------------------------


def _used(a: dict[str, Label], b: dict[str, Label], ids: list[str], field: str) -> list[tuple]:
    pairs = [(getattr(a[i], field), getattr(b[i], field)) for i in ids if i in a and i in b]
    return [(x, y) for x, y in pairs if x is not None and y is not None]


def criteria(a: dict[str, Label], b: dict[str, Label], ids: list[str], alpha: float) -> list[dict]:
    """Ölçüt başına bir satır: n, ham uyum (Wilson), ağırlıksız kappa ve varsa doğrusal ağırlıklı kappa.

    Ölçütler agreement.KAPPAS sırasıyla; ağırlıksız cevaplanabilirlik validity.py'deki ekten gelir.
    """
    rows = all_kappas(a, b, ids, alpha)
    result: dict[str, dict] = {}
    for row in rows:
        item = result.setdefault(row["field"], {"field": row["field"], "name": None, "plain": None, "weighted": None})
        if row["weighted"]:
            item["weighted"] = row
            item["name"] = item["name"] or row["name"].replace(" (doğrusal ağırlıklı)", "")
        else:
            item["plain"] = row
            item["name"] = row["name"]
    out = []
    for item in result.values():
        used = _used(a, b, ids, item["field"])
        same = sum(x == y for x, y in used)
        out.append({**item, "n": len(used), "raw": wilson(same, len(used), alpha)})
    return out


def ranking(rows: list[dict]) -> dict:
    """Ham uyuma göre küçükten büyüğe sıra; en düşük ham uyumlu ve en düşük (ağırlıksız) kappalı ölçüt."""
    rated = [r for r in rows if r["raw"]["rate"] is not None]
    ordered = sorted(rated, key=lambda r: r["raw"]["rate"])  # sorted kararlıdır: eşitlikte KAPPAS sırası
    with_kappa = [r for r in rows if r["plain"] and r["plain"]["kappa"] is not None]
    lowest_kappa = min(with_kappa, key=lambda r: r["plain"]["kappa"]) if with_kappa else None
    return {"order": [r["field"] for r in ordered],
            "lowest_raw": ordered[0]["field"] if ordered else None,
            "lowest_kappa": lowest_kappa["field"] if lowest_kappa else None}


def bloom_crosstab(a: dict[str, Label], b: dict[str, Label], ids: list[str]) -> dict:
    """Satır A, sütun B; en sık karışan düzey çiftleri (sıra gözetmeden, çoktan aza)."""
    matrix = {x: {y: 0 for y in BLOOM_LEVELS} for x in BLOOM_LEVELS}
    for x, y in _used(a, b, ids, "bloom"):
        matrix[x][y] += 1
    pairs = []
    for i, x in enumerate(BLOOM_LEVELS):
        for y in BLOOM_LEVELS[i + 1:]:
            count = matrix[x][y] + matrix[y][x]
            if count:
                pairs.append({"levels": (x, y), "count": count, "a_b": matrix[x][y], "b_a": matrix[y][x]})
    pairs.sort(key=lambda p: -p["count"])  # eşitlikte düzey sırası korunur
    return {"matrix": matrix, "confused": pairs[:CONFUSED_PAIRS], "all_pairs": pairs}


def answerable_crosstab(a: dict[str, Label], b: dict[str, Label], ids: list[str]) -> dict:
    """Cevaplanabilirlik (1-5) için 5×5 çapraz tablo: satır A, sütun B (2026-12-12).

    Bloom tablosuyla aynı yol: yalnızca iki tarafta da puanı geçerli olan sorular sayılır (_used).
    Ayrıca köşegen dışındaki toplam (ayrışan soru) ve ayrışan puan çiftleri (sıra gözetmeden, çoktan aza;
    a_b = A küçük puan / B büyük puan, b_a = tersi) döner.
    """
    matrix = {x: {y: 0 for y in ANSWERABLE_SCORES} for x in ANSWERABLE_SCORES}
    for x, y in _used(a, b, ids, "answerable"):
        matrix[x][y] += 1
    disagreements = sum(matrix[x][y] for x in ANSWERABLE_SCORES for y in ANSWERABLE_SCORES if x != y)
    pairs = []
    for i, x in enumerate(ANSWERABLE_SCORES):
        for y in ANSWERABLE_SCORES[i + 1:]:
            count = matrix[x][y] + matrix[y][x]
            if count:
                pairs.append({"scores": (x, y), "count": count, "a_b": matrix[x][y], "b_a": matrix[y][x]})
    pairs.sort(key=lambda p: -p["count"])  # eşitlikte puan sırası korunur
    return {"matrix": matrix, "disagreements": disagreements, "confused": pairs[:CONFUSED_PAIRS], "all_pairs": pairs}


def load_joint_bloom(path: Path) -> tuple[dict[str, str], str]:
    """Yazılı tartışmadaki ortak Bloom kararları ve dosyanın SHA-256 özeti.

    Dosya depo içindeyse InsideRepoError (kimlik ve karar içerir); biçim bozuksa ya da düzey adı
    geçersizse TrialReportError.
    """
    check_outside_repo(path, "Ortak Bloom kararları dosyası (--ortak-bloom)",
                       "dosyada soru kimlikleri ve kararlar var. Depo dışında bir dosya verin")
    raw = Path(path).read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TrialReportError(f"Ortak Bloom kararları dosyası okunamadı: {exc}") from exc
    decisions = data.get("bloom") if isinstance(data, dict) else None
    if not isinstance(decisions, dict):
        raise TrialReportError("Ortak Bloom kararları dosyasında \"bloom\" sözlüğü yok.")
    wrong = sorted(i for i, level in decisions.items() if level not in BLOOM_LEVELS)
    if wrong:
        raise TrialReportError(f"Ortak Bloom kararlarında geçersiz düzey adı: {', '.join(wrong)}.")
    return {str(i): level for i, level in decisions.items()}, hashlib.sha256(raw).hexdigest()


def agreed_bloom(a: dict[str, Label], b: dict[str, Label], ids: list[str], decisions: dict[str, str]) -> dict[str, str]:
    """Uzlaşılan düzey: iki değerlendirici aynıysa o düzey, ayrıştıysa ortak karar.

    Ortak kararların kimlikleri, Bloom'da ayrışan sorularla tam olarak aynı olmalı; değilse ya da
    bir soruda iki taraftan birinin Bloom hücresi geçersizse TrialReportError (tahmin edilmez).
    """
    invalid = [i for i in ids if a.get(i) is None or b.get(i) is None or a[i].bloom is None or b[i].bloom is None]
    if invalid:
        raise TrialReportError(f"Bloom düzeyi bir değerlendiricide geçersiz ya da eksik: {', '.join(invalid)}; "
                               "uzlaşılan düzey belirlenemiyor.")
    split = {i for i in ids if a[i].bloom != b[i].bloom}
    missing, extra = sorted(split - set(decisions)), sorted(set(decisions) - split)
    if missing or extra:
        parts = ([f"ortak kararı olmayan ayrışan soru: {', '.join(missing)}"] if missing else []) + \
                ([f"ayrışmayan ya da anahtarda olmayan kimlik: {', '.join(extra)}"] if extra else [])
        raise TrialReportError("Ortak Bloom kararları ayrışan sorularla uyuşmuyor (" + "; ".join(parts) + ").")
    return {i: decisions[i] if i in split else a[i].bloom for i in ids}


def target_comparison(key: dict, agreed: dict[str, str], decided: int, sha256: str, alpha: float) -> dict:
    """Hedef (anahtardaki bloom_target) × uzlaşılan düzey; koşul bilgisi kullanılmaz.

    Hedefe uyum iki paydayla: üretilen sorular ve bütün konular (üretilemeyen konu uyumsuz sayılır;
    AS2'deki birincil kural, analysis.as2). Düşük / aynı / yüksek: BLOOM_LEVELS sırasına göre,
    yalnızca üretilen sorularda.
    """
    unproduced = key.get("unproduced", [])
    matrix = {t: {g: 0 for g in [*BLOOM_LEVELS, UNPRODUCED_COLUMN]} for t in BLOOM_LEVELS}
    order = {level: n for n, level in enumerate(BLOOM_LEVELS)}
    hits = lower = higher = upper_total = upper_low = 0
    for item_id, level in agreed.items():
        target = key["questions"][item_id]["bloom_target"]
        matrix[target][level] += 1
        hits += level == target
        lower += order[level] < order[target]
        higher += order[level] > order[target]
        if target in UPPER_TARGETS:
            upper_total += 1
            upper_low += level in LOWER_LEVELS
    for info in unproduced:
        matrix[info["bloom_target"]][UNPRODUCED_COLUMN] += 1
    produced = len(agreed)
    recall = BLOOM_LEVELS[0]
    recall_hits = matrix[recall][recall]
    beyond_recall = produced - sum(matrix[recall][g] for g in BLOOM_LEVELS)  # hedefi Hatırlama olmayan üretilen soru
    return {"sha256": sha256, "decided": decided, "matrix": matrix, "unproduced": len(unproduced),
            "produced": wilson(hits, produced, alpha), "all_topics": wilson(hits, produced + len(unproduced), alpha),
            "upper_total": upper_total, "upper_to_lower": upper_low,
            "lower": lower, "same": hits, "higher": higher,
            "beyond_recall": wilson(hits - recall_hits, beyond_recall, alpha), "recall_hits": recall_hits}


def joint_directions(a: dict[str, Label], b: dict[str, Label], decisions: dict[str, str]) -> dict[str, int]:
    """Ayrışan sorularda ortak karar iki etiketten düşük olanı mı, yüksek olanı mı, başka bir düzeyi mi seçti."""
    counts = {"lower": 0, "higher": 0, "other": 0}
    for item_id, level in decisions.items():
        low, high = sorted((a[item_id].bloom, b[item_id].bloom), key=BLOOM_LEVELS.index)
        counts["lower" if level == low else "higher" if level == high else "other"] += 1
    return counts


def target_sensitivity(key: dict, a: dict[str, Label], b: dict[str, Label], agreed: dict[str, str], alpha: float) -> list[dict]:
    """Ayrışan sorularda ortak karar yerine başka etiket kullanılırsa hedefe uyum.

    İki değerlendirici aynı düzeyi verdiyse dört satırda da o düzey kullanılır (a = b = yüksek olan =
    uzlaşılan). Paydalar target_comparison ile aynı.
    """
    choices = [
        ("Ortak karar", agreed),
        ("Yalnız değerlendirici A", {i: a[i].bloom for i in agreed}),
        ("Yalnız değerlendirici B", {i: b[i].bloom for i in agreed}),
        ("İki etiketten yüksek olan", {i: max(a[i].bloom, b[i].bloom, key=BLOOM_LEVELS.index) for i in agreed}),
    ]
    produced, topics = len(agreed), len(agreed) + len(key.get("unproduced", []))
    rows = []
    for name, levels in choices:
        hits = sum(level == key["questions"][i]["bloom_target"] for i, level in levels.items())
        rows.append({"name": name, "levels": levels, "produced": wilson(hits, produced, alpha),
                     "all_topics": wilson(hits, topics, alpha)})
    return rows


def guide_for_key(key: dict) -> Path:
    """Anahtarda kayıtlı yönerge (export, "guide"); depoda varsa o dosya, yoksa varsayılan yönerge.

    2026-12-14: varsayılan yönerge v2 oldu; deneme anahtarında v1 kayıtlı olduğu için deneme raporundaki
    madde adları v1'den gelir ve rapor değişmez.
    """
    recorded = (key.get("guide") or {}).get("file")
    candidate = REPO_ROOT / "docs" / recorded if recorded else None
    return candidate if candidate is not None and candidate.is_file() else GUIDE_FILE


def flaw_disagreement(a: dict[str, Label], b: dict[str, Label], ids: list[str], guide_path: Path = GUIDE_FILE) -> dict:
    """1-19 ve A için yalnız A / yalnız B / ikisi birlikte. Yalnızca iki tarafta da "Hatalı maddeler"i geçerli sorular."""
    names = flaw_names(guide_path)  # Türkçe adlar (yönerge, Bölüm 4); A için common.KEY_WRONG_NAME
    compared = [i for i in ids if i in a and i in b and a[i].flaws is not None and b[i].flaws is not None
                and a[i].key_wrong is not None and b[i].key_wrong is not None]

    def marked(label: Label, item) -> bool:
        return label.key_wrong if item == KEY_WRONG_MARK else item in label.flaws

    items = []
    for item in [*range(1, MAX_FLAWS + 1), KEY_WRONG_MARK]:
        only_a = sum(marked(a[i], item) and not marked(b[i], item) for i in compared)
        only_b = sum(marked(b[i], item) and not marked(a[i], item) for i in compared)
        both = sum(marked(a[i], item) and marked(b[i], item) for i in compared)
        items.append({"item": str(item), "name": KEY_WRONG_NAME if item == KEY_WRONG_MARK else names.get(item, ""),
                      "only_a": only_a, "only_b": only_b, "both": both, "disagreement": only_a + only_b})
    items.sort(key=lambda r: -r["disagreement"])  # eşitlikte madde sırası korunur
    candidates = [r for r in items if r["disagreement"] > 0][:CANDIDATE_COUNT]
    return {"compared": len(compared), "items": items, "candidates": candidates}


def acceptability(a: dict[str, Label], b: dict[str, Label], ids: list[str], alpha: float) -> list[dict]:
    """Birincil (A kuralıyla) ve ek (yalnızca 19 madde) kabul edilebilirlikte iki tarafın oranı ve karar uyumu."""
    result = []
    for name, field in (("Birincil (anahtar yanlış kuralıyla)", "acceptable"), ("Ek (yalnızca 19 madde)", "acceptable_flaws_only")):
        values_a = [getattr(a[i], field) for i in ids if i in a and getattr(a[i], field) is not None]
        values_b = [getattr(b[i], field) for i in ids if i in b and getattr(b[i], field) is not None]
        used = _used(a, b, ids, field)
        result.append({"name": name, "field": field,
                       "a": wilson(sum(values_a), len(values_a), alpha), "b": wilson(sum(values_b), len(values_b), alpha),
                       "agree": sum(x == y for x, y in used), "disagree": sum(x != y for x, y in used), "n": len(used)})
    return result


# --- Geçersiz hücreler ---------------------------------------------------------------------------


def row_numbers(path: Path) -> dict[str, int]:
    """Kimlik -> Excel satır numarası ("Sorular" sayfası)."""
    sheet = load_workbook(path, data_only=True)[SHEET_QUESTIONS]
    header = [c.value for c in sheet[1]]
    column = header.index(COL_ID) + 1
    rows = {}
    for row in range(2, sheet.max_row + 1):
        value = sheet.cell(row, column).value
        if value and value != DESCRIPTION_LABEL:
            rows.setdefault(str(value), row)
    return rows


def corrections(problems: list[Problem], rater: str, path: Path) -> list[dict]:
    rows = row_numbers(path)
    return [{"rater": rater, "row": rows.get(p.id), "id": p.id, "column": p.column, "value": p.value, "reason": p.reason}
            for p in problems]


def question_texts(path: Path) -> dict[str, str]:
    rows = load_workbook(path, data_only=True)[SHEET_QUESTIONS].iter_rows(values_only=True)
    header = list(next(rows))
    i, q = header.index(COL_ID), header.index(COL_QUESTION)
    return {str(r[i]): r[q] for r in rows if r[i] and r[i] != DESCRIPTION_LABEL}


# --- Rapor ---------------------------------------------------------------------------------------


def build(a_path: Path, b_path: Path, key_path: Path, alpha: float = DEFAULT_ALPHA,
          sure_a: str | None = None, sure_b: str | None = None, joint_bloom: Path | None = None) -> dict:
    """Bütün sonuçlar. Süre biçimi hatalıysa hiçbir şey hesaplanmadan TrialReportError.

    joint_bloom (--ortak-bloom) verilirse sonuçta "target" (hedef × uzlaşılan düzey) de olur.
    """
    decisions = load_joint_bloom(joint_bloom) if joint_bloom is not None else None
    key = load_key(key_path)
    ids = sorted(key["questions"])
    times = {}
    for rater, text in (("A", sure_a), ("B", sure_b)):
        if text is not None:
            times[rater] = parse_sessions(text)
    a, problems_a = read_labels(a_path, ids)
    b, problems_b = read_labels(b_path, ids)
    rows = criteria(a, b, ids, alpha)
    # AC1 (ek ölçü): ölçüt başına, ağırlıksız; tek üreteç random.Random(AC1_SEED), ölçütler sırayla
    plain = [{"field": r["field"], "weighted": False} for r in rows]
    rows = [{**r, "ac1": item} for r, item in zip(rows, ac1_rows(plain, a, b, ids, alpha=alpha))]
    timings = {rater: timing(sessions, len(ids)) for rater, sessions in times.items()}
    target = None
    if decisions is not None:
        joint, sha256 = decisions
        agreed = agreed_bloom(a, b, ids, joint)
        target = {**target_comparison(key, agreed, len(joint), sha256, alpha),
                  "directions": joint_directions(a, b, joint),
                  "sensitivity": target_sensitivity(key, a, b, agreed, alpha)}
    return {
        "alpha": alpha,
        "question_count": len(ids),
        "corrections": corrections(problems_a, "A", a_path) + corrections(problems_b, "B", b_path),
        "criteria": rows,
        "ranking": ranking(rows),
        "bloom": bloom_crosstab(a, b, ids),
        "answerable": answerable_crosstab(a, b, ids),
        "flaws": flaw_disagreement(a, b, ids, guide_for_key(key)),
        "acceptability": acceptability(a, b, ids, alpha),
        "timing": timings,
        "disagreements": disagreements(a, b, ids),
        "target": target,  # --ortak-bloom verilmediyse None
    }


def _name(result: dict, field: str | None) -> str:
    return next((r["name"] for r in result["criteria"] if r["field"] == field), "yok")


def _kappa_cells(row: dict | None) -> list[str]:
    if row is None:
        return ["—", "—"]
    return [num(row["kappa"]), interval(row["ci_low"], row["ci_high"])]


def render(result: dict) -> str:
    level = round((1 - result["alpha"]) * 100)
    lines = ["# Deneme etiketlemesi raporu", ""]
    if result["corrections"]:
        lines += [f"## {CORRECTIONS_TITLE}", "",
                  "Aşağıdaki hücreler geçersiz ya da eksik; değerlendiriciye düzelttirilmeli. Analiz geçerli hücrelerle yapıldı.", ""]
        lines += table(["Değerlendirici", "Satır", "Sütun", "Değer", "Hata"],
                       [[c["rater"], c["row"] if c["row"] else "dosyada yok", c["column"],
                         "(kimlik)" if c["column"] == COL_ID else c["value"], c["reason"]] for c in result["corrections"]])
        lines.append("")
    lines += [f"**Yöntem notu:** {NOTE}", "",
              f"Soru: {result['question_count']}. Tartışmadan önceki etiketler. Raporda koşul ve modelin istemde istediği "
              "Bloom düzeyi yer almaz (tartışma kör yapılır).", "", "## Ölçüt bazında uyum", ""]
    lines += table(["Ölçüt", "n", "Ham uyum", f"%{level} GA (Wilson)", "Kappa", f"%{level} GA", "Ağırlıklı kappa",
                    f"%{level} GA (ağırlıklı)", "Not", "AC1", f"AC1 %{level} GA (bootstrap)"],
                   [[r["name"], r["n"], num(r["raw"]["rate"]), interval(r["raw"]["ci_low"], r["raw"]["ci_high"]),
                     *_kappa_cells(r["plain"]), *_kappa_cells(r["weighted"]),
                     (r["plain"] or r["weighted"])["note"] or "", *ac1_cells(r.get("ac1"))] for r in result["criteria"]])
    lines += ["", "Ham uyum: iki değerlendiricinin aynı kategoriyi verdiği soruların oranı. Ağırlıklı kappa doğrusal "
              "ağırlıklıdır (yalnızca sıralı ölçütlerde). Kappa güven aralığı büyük örneklem yaklaşımıdır.",
              "AC1: Gwet (2008), ek ölçü (kappa birincildir); ağırlıksız, sıralı ölçütlerde de. "
              + AC1_BOOTSTRAP_NOTE.format(replicates=AC1_REPLICATES, seed=AC1_SEED), "",
              "## En çok ayrışılan ölçüt", ""]
    by_field = {r["field"]: r for r in result["criteria"]}
    lines += table(["Sıra", "Ölçüt", "n", "Ham uyum", "Kappa", "AC1"],
                   [[i, by_field[f]["name"], by_field[f]["n"], num(by_field[f]["raw"]["rate"]),
                     num(by_field[f]["plain"]["kappa"]) if by_field[f]["plain"] else "—",
                     *ac1_cells(by_field[f].get("ac1"), with_interval=False)]
                    for i, f in enumerate(result["ranking"]["order"], 1)])
    low_raw, low_kappa = result["ranking"]["lowest_raw"], result["ranking"]["lowest_kappa"]
    lines += ["", f"- En düşük ham uyumlu ölçüt: **{_name(result, low_raw)}**.",
              f"- En düşük kappalı ölçüt: **{_name(result, low_kappa)}**."]
    if low_raw and low_kappa and low_raw != low_kappa:
        lines.append("- İkisi farklı: kategoriler dengesiz dağıldığında kappa ham uyumdan farklı bir tablo gösterebilir.")
    lines += ["", AC1_SENTENCE]
    bloom = result["bloom"]
    lines += ["", "### Bloom düzeyinde ayrışmanın yönü", "", "Satır değerlendirici A, sütun değerlendirici B.", ""]
    lines += table(["A \\ B", *BLOOM_LEVELS], [[x, *(bloom["matrix"][x][y] for y in BLOOM_LEVELS)] for x in BLOOM_LEVELS])
    lines += ["", "En sık karışan düzey çiftleri:", ""]
    lines += [f"- {p['levels'][0]} ↔ {p['levels'][1]}: {p['count']} soru (A {p['levels'][0]} / B {p['levels'][1]}: {p['a_b']}; "
              f"A {p['levels'][1]} / B {p['levels'][0]}: {p['b_a']})" for p in bloom["confused"]] or ["- Karışan çift yok."]
    # Cevaplanabilirlik: Bloom bölümüyle aynı biçimde 5×5 tablo (2026-12-12)
    answer = result["answerable"]
    lines += ["", "### Cevaplanabilirlikte ayrışmanın yönü", "", "Satır değerlendirici A, sütun değerlendirici B.", ""]
    lines += table(["A \\ B", *(str(y) for y in ANSWERABLE_SCORES)],
                   [[x, *(answer["matrix"][x][y] for y in ANSWERABLE_SCORES)] for x in ANSWERABLE_SCORES])
    lines += ["", f"Ayrışan soru: {answer['disagreements']}.", "", "En sık ayrışan puan çiftleri:", ""]
    lines += [f"- {p['scores'][0]} ↔ {p['scores'][1]}: {p['count']} soru (A {p['scores'][0]} / B {p['scores'][1]}: {p['a_b']}; "
              f"A {p['scores'][1]} / B {p['scores'][0]}: {p['b_a']})" for p in answer["confused"]] or ["- Ayrışan çift yok."]
    if result.get("target"):
        lines += _target_section(result["target"], level)
    flaws = result["flaws"]
    lines += ["", "## Yazım maddeleri bazında ayrışma", "",
              f"İki değerlendiricinin de \"Hatalı maddeler\" hücresi geçerli olan soru: {flaws['compared']}. "
              f"{KEY_WRONG_MARK} = {KEY_WRONG_NAME.lower()} (Moore vd. listesinin maddesi değil). Ayrışma = yalnız değerlendirici A + yalnız değerlendirici B.", ""]
    lines += table(["Madde", "Ad", "Yalnız değerlendirici A", "Yalnız değerlendirici B", "İkisi birlikte", "Ayrışma"],
                   [[r["item"], r["name"], r["only_a"], r["only_b"], r["both"], r["disagreement"]] for r in flaws["items"]])
    lines += ["", "**Yönerge 2. sürümünde netleştirilecek adaylar** (en çok ayrışılan maddeler):", ""]
    lines += [f"{i}. Madde {r['item']} ({r['name']}): {r['disagreement']} soruda ayrışma" for i, r in enumerate(flaws["candidates"], 1)] \
        or ["Ayrışılan madde yok."]
    lines += ["", "## Kabul edilebilirlik", ""]
    lines += table(["", "A: kabul edilebilir", "A oranı", "B: kabul edilebilir", "B oranı", "Kararda uyuşan", "Kararda uyuşmayan"],
                   [[r["name"], f"{r['a']['k']} / {r['a']['n']}", num(r["a"]["rate"]), f"{r['b']['k']} / {r['b']['n']}",
                     num(r["b"]["rate"]), r["agree"], r["disagree"]] for r in result["acceptability"]])
    lines += ["", "Birincil: anahtar yanlış (A) işaretli soru kabul edilemez; ek: A hesaba katılmadan, yalnızca 19 maddeye göre.",
              "", "## Puanlama süresi", ""]
    if not result["timing"]:
        lines.append("Süre bilgisi girilmedi.")
    else:
        rows, per = [], []
        for rater, t in result["timing"].items():
            rows.append([rater, len(t["sessions"]), t["minutes"], t["questions"], num(t["per_question"], 2)])
            if t["per_question"] is not None:
                per.append(t["per_question"])
        lines += table(["Değerlendirici", "Oturum", "Toplam dakika", "Toplam soru", "Soru başına dakika"], rows)
        if len(per) == 2:
            lines += ["", f"İki değerlendiricinin soru başına ortalaması: {num(sum(per) / 2, 2)} dakika."]
        for rater, t in result["timing"].items():
            if t["warning"]:
                lines += ["", f"**Uyarı ({rater}):** {t['warning']}"]
    return "\n".join(lines).rstrip("\n") + "\n"


def _rate(w: dict, level: int) -> str:
    return f"{w['k']} / {w['n']} ({num(w['rate'])}; %{level} GA (Wilson) {interval(w['ci_low'], w['ci_high'])})"


def _target_extra(target: dict, level: int) -> list[tuple[str, str]]:
    """Özete 2026-12-16'da eklenen satırlar (açıklama, değer); rapor ve Excel aynı satırları kullanır."""
    ways, recall = target["directions"], BLOOM_LEVELS[0]
    return [
        (f"Hedefi {recall} dışında olan üretilen soru", str(target["beyond_recall"]["n"])),
        (f"Hedefi {recall} dışında olan sorulardan uzlaşılan düzeyi hedefle aynı olan", _rate(target["beyond_recall"], level)),
        (f"Hedefe uyan sorulardan hedefi {recall} olan", f"{target['recall_hits']} / {target['same']}"),
        ("Ayrışan soru", str(target["decided"])),
        ("Ortak kararın iki etiketten düşük olanı seçtiği soru", str(ways["lower"])),
        ("Ortak kararın iki etiketten yüksek olanı seçtiği soru", str(ways["higher"])),
        ("Ortak kararın iki etiketten farklı bir düzeyi seçtiği soru", str(ways["other"])),
    ]


def _sensitivity_rows(target: dict, level: int) -> list[list[str]]:
    return [[r["name"], _rate(r["produced"], level), _rate(r["all_topics"], level)] for r in target["sensitivity"]]


def _target_section(target: dict, level: int) -> list[str]:
    """Hedef düzey ile uzlaşılan düzey bölümü (yalnızca --ortak-bloom ile). Koşul bilgisi yoktur."""
    lines = ["", f"## {TARGET_TITLE}", "",
             "Bu bölüm yazılı tartışma bittikten sonra eklenmiştir; raporun başındaki, modelin istediği Bloom düzeyinin "
             "yer almadığı notu tartışmadan önceki bölümler içindir.", "",
             "Satır anahtardaki hedef Bloom düzeyi, sütun uzlaşılan düzeydir. Uzlaşılan düzey: iki değerlendirici aynı "
             f"düzeyi verdiyse o düzey; ayrıştıysa yazılı tartışmadaki ortak karar ({target['decided']} soru). "
             f"\"{UNPRODUCED_COLUMN}\": soru üretilemeyen konu. Ortak kararlar dosyasının SHA-256 özeti: `{target['sha256']}`.", ""]
    columns = [*BLOOM_LEVELS, UNPRODUCED_COLUMN]
    lines += table(["Hedef \\ Uzlaşılan", *columns], [[t, *(target["matrix"][t][g] for g in columns)] for t in BLOOM_LEVELS])
    produced = target["produced"]["n"]
    lines += ["", "Özet:", "",
              f"- Hedefe uyan soru, üretilen sorular içinde: {_rate(target['produced'], level)}.",
              f"- Hedefe uyan soru, bütün konular içinde (üretilemeyen konu uyumsuz sayılır; AS2'deki birincil kural): "
              f"{_rate(target['all_topics'], level)}.",
              f"- Hedefi {', '.join(UPPER_TARGETS[:-1])} ya da {UPPER_TARGETS[-1]} olan soru: {target['upper_total']}; "
              f"bunlardan uzlaşılan düzeyi {LOWER_LEVELS[0]} ya da {LOWER_LEVELS[1]} olan: {target['upper_to_lower']}.",
              f"- Uzlaşılan düzey hedeften düşük: {target['lower']}, aynı: {target['same']}, yüksek: {target['higher']} "
              f"(üretilen {produced} soru; düzey sırası {' < '.join(BLOOM_LEVELS)})."]
    lines += [f"- {text}: {value}." for text, value in _target_extra(target, level)]
    lines += ["", f"### {SENSITIVITY_TITLE}", "", *table(SENSITIVITY_HEADERS, _sensitivity_rows(target, level)), "",
              SENSITIVITY_NOTE]
    return lines


def _sheet(wb: Workbook, title: str, headers: list[str], rows: list[list], widths: dict | None = None) -> None:
    sheet = wb.create_sheet(title)
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in rows:
        sheet.append(row)
    for letter, width in (widths or {}).items():
        sheet.column_dimensions[letter].width = width
    sheet.freeze_panes = "A2"


def write_appendix(path: Path, result: dict, a_path: Path) -> None:
    """Madde bazında ayrışma, Bloom ve cevaplanabilirlik çapraz tabloları, anlaşmazlıklar (kimlik ve soru metniyle) ve düzeltilecek hücreler."""
    wb = Workbook()
    wb.properties.creator = ""
    wb.remove(wb.active)
    _sheet(wb, "Madde bazında ayrışma", ["Madde", "Ad", "Yalnız değerlendirici A", "Yalnız değerlendirici B", "İkisi birlikte", "Ayrışma"],
           [[r["item"], r["name"], r["only_a"], r["only_b"], r["both"], r["disagreement"]] for r in result["flaws"]["items"]],
           {"B": 40})
    matrix = result["bloom"]["matrix"]
    _sheet(wb, "Bloom çapraz tablosu", ["A \\ B", *BLOOM_LEVELS], [[x, *(matrix[x][y] for y in BLOOM_LEVELS)] for x in BLOOM_LEVELS],
           {"A": 16})
    answer = result["answerable"]["matrix"]
    # Excel sayfa adı en çok 31 karakter olabildiği için "tablosu" değil "tablo"
    _sheet(wb, "Cevaplanabilirlik çapraz tablo", ["A \\ B", *ANSWERABLE_SCORES],
           [[x, *(answer[x][y] for y in ANSWERABLE_SCORES)] for x in ANSWERABLE_SCORES])
    if result.get("target"):
        columns = [*BLOOM_LEVELS, UNPRODUCED_COLUMN]
        target, level = result["target"]["matrix"], round((1 - result["alpha"]) * 100)
        # Matrisin altına: özet satırları ve duyarlılık tablosu (2026-12-16)
        extra = [[], *(list(row) for row in _target_extra(result["target"], level)),
                 [], SENSITIVITY_HEADERS, *_sensitivity_rows(result["target"], level), [], [SENSITIVITY_NOTE]]
        _sheet(wb, TARGET_SHEET, ["Hedef \\ Uzlaşılan", *columns],
               [*([t, *(target[t][g] for g in columns)] for t in BLOOM_LEVELS), *extra], {"A": 45, "B": 32, "C": 32})
    texts = question_texts(a_path)
    _sheet(wb, "Anlaşmazlıklar", [COL_ID, COL_QUESTION, "Alan", "Değerlendirici A", "Değerlendirici B"],
           [[d["id"], texts.get(d["id"], ""), d["field"], d["a"], d["b"]] for d in result["disagreements"]],
           {"B": 60, "C": 28})
    _sheet(wb, CORRECTIONS_TITLE, ["Değerlendirici", "Satır", COL_ID, "Sütun", "Değer", "Hata"],
           [[c["rater"], c["row"], c["id"], c["column"], c["value"], c["reason"]] for c in result["corrections"]],
           {"F": 60})
    for sheet in wb:
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # "= 10" gibi bir metin formüle dönüşmesin
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(path)


def run(a_path: Path, b_path: Path, key_path: Path, out_dir: Path, alpha: float = DEFAULT_ALPHA,
        sure_a: str | None = None, sure_b: str | None = None, joint_bloom: Path | None = None) -> dict:
    # Ek dosyada soru metinleri ve kimlikler var: depo içine yazılmaz (hiçbir şey oluşturulmadan denetlenir)
    check_outside_repo(out_dir, "Deneme raporu klasörü (--cikti)",
                       "rapor ekinde soru metinleri ve kimlikler var; özet rapor depoya sonra elle konur. "
                       "Depo dışında bir klasör verin")
    result = build(a_path, b_path, key_path, alpha, sure_a, sure_b, joint_bloom)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / REPORT_FILE).write_text(render(result), encoding="utf-8", newline="\n")
    write_appendix(out_dir / APPENDIX_FILE, result, a_path)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deneme etiketlemesinin sonuç raporunu üretir.")
    parser.add_argument("--a", type=Path, required=True, help="Değerlendirici A dosyası (tartışma öncesi)")
    parser.add_argument("--b", type=Path, required=True, help="Değerlendirici B dosyası (tartışma öncesi)")
    parser.add_argument("--anahtar", type=Path, required=True)
    parser.add_argument("--cikti", type=Path, required=True, help="Rapor klasörü; depo dışında olmalı")
    parser.add_argument("--sure-a", help=f"A'nın oturumları: {SESSION_FORMAT}")
    parser.add_argument("--sure-b", help=f"B'nin oturumları: {SESSION_FORMAT}")
    parser.add_argument("--alfa", type=float, default=DEFAULT_ALPHA)
    parser.add_argument("--ortak-bloom", type=Path,
                        help="Yazılı tartışmadaki ortak Bloom kararları (JSON, depo dışında); verilirse hedef düzey bölümü eklenir")
    parser.add_argument("--teslim-kaydi", type=Path,
                        help="Teslim kaydı (evaluation.intake); verilirse okunan her dosyanın kayıtta uyarısız teslim olarak bulunduğu denetlenir")
    args = parser.parse_args(argv)
    try:
        check_inputs(args.teslim_kaydi, [(args.a, "puanlama"), (args.b, "puanlama")])
        result = run(args.a, args.b, args.anahtar, args.cikti, args.alfa, args.sure_a, args.sure_b, args.ortak_bloom)
    except (TrialReportError, InsideRepoError, IntakeError) as exc:
        print(f"Hata: {exc}")
        return 1
    counts = {r: sum(c["rater"] == r for c in result["corrections"]) for r in ("A", "B")}
    print(f"Geçersiz ya da eksik hücre: A dosyasında {counts['A']}, B dosyasında {counts['B']}.")
    print(f"Rapor yazıldı: {Path(args.cikti) / REPORT_FILE} ve {APPENDIX_FILE}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
