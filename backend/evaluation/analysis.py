"""Ortak etiketlerle AS1 ve AS2 analizi.

Koşullar "rag" ve "full"; farklar her yerde rag - full yönündedir.

Üretilemeyen konu (empty / invalid / duplicate):
- AS1 kabul edilebilirlik ve kaynağa dayalılıkta o koşulda "hayır" sayılır.
- Cevaplanabilirliği yoktur: çift Wilcoxon'dan çıkarılır, kaç çiftin çıktığı raporlanır.
- AS2'de birincil sonuç "bütün konular"dır: üretilemeyen konu hedef düzeye uyumsuz
  sayılır (kullanıcı kararı). "Yalnızca üretilen sorular" ikincil olarak verilir.

"Anahtar yanlış" kuralı (yönerge, Bölüm 4; 2026-11-25, puanlamadan önce): AS1'in birincil
kabul edilebilirliği `Label.acceptable` ile hesaplanır (A işaretli soru kabul edilemez). Ek
olarak aynı istatistiklerle kural uygulanmadan, yalnızca 19 maddeye göre
(`Label.acceptable_flaws_only`) verilir. Koşul bazında A işaretli soru sayısı raporlanır.
Üretilemeyen konunun kuralı değişmedi (iki sonuçta da "hayır").

Duyarlılık ve alt grup analizleri (Hafta-3; birincil sonuç bütün videolarla ve bütün
sorularla kalır):
- Tanıma hatası kaynaklı sorular hariç: AS1'de iki sorudan biri işaretli olan çift
  çıkarılır; AS2'de işaretli soru çıkarılır. İşareti eksik olan çift ya da soru da
  çıkarılır ve ayrı sayılır.
- İki dilli videolar hariç AS1 ve AS2.
- Altyazı türüne göre kabul edilebilir oranı ve hedef düzeye uyum; betimsel, test yok.

AS2 duyarlılık satırları (2026-12-28, ana puanlamadan önce; deneme raporundaki satırların aynısı). Yalnızca
--degerlendirici-a ve --degerlendirici-b (değerlendiricilerin tartışmadan önceki dosyaları) birlikte verilirse
eklenir; verilmezse rapor ve JSON değişmez (bkz. as2_label_sensitivity):
- Hedefi Hatırlama dışında olan konularda uyum ve hedefe uyanlardan hedefi Hatırlama olanlar (ortak etiketle).
- A ile B'nin Bloom'da ayrıştığı sorularda ortak etiketin yönü (düşük olan / yüksek olan / farklı / eksik).
- Ortak etiket yerine yalnız A, yalnız B ya da iki etiketten yüksek olan kullanılırsa uyum. Birincil sonuç ortak
  etiketle hesaplanan satırdır ve AS2'nin birincil sonucuyla aynıdır.

Yöntemler `evaluation/stats.py` başındadır. Eksik ya da geçersiz ortak etiket
sessizce geçilmez: raporda listelenir ve o ölçütün hesabından çıkar.

Çalıştırma (backend klasöründen):
    python -m evaluation.analysis --ortak <ortak.xlsx> --anahtar <anahtar.json> --cikti <klasör>
        [--degerlendirici-a <A.xlsx> --degerlendirici-b <B.xlsx>] [--teslim-kaydi <json>]

--teslim-kaydi verilirse ortak etiket dosyası (tür ortak) ve verildiyse iki değerlendirici dosyası (tür puanlama)
evaluation.intake.verify_registered ile denetlenir;
verilmezse ekrana tek satırlık uyarı yazılır, çıktılar değişmez.
"""

import argparse
from collections import Counter
from pathlib import Path

from evaluation.common import (
    BLOOM_LEVELS,
    COL_BLOOM,
    COL_ID,
    CONDITIONS,
    DEFAULT_ALPHA,
    SUBTITLE_TYPES,
    higher_level,
    interval,
    joint_direction,
    load_key,
    num,
    table,
    write_json,
)
from evaluation.intake import IntakeError, check_inputs
from evaluation.labels import Label, read_labels
from evaluation.stats import mcnemar_exact, paired_difference, wilcoxon_signed_rank, wilson

UNPRODUCED_COLUMN = "Üretilemedi"
LABEL_SENSITIVITY_TITLE = "Duyarlılık: hedef düzeye uyum ve ortak kararlar"
LABEL_SENSITIVITY_NOTE = ("Bu satırlar, AS2 sonucunun ayrışan sorulardaki ortak kararlara ne kadar bağlı olduğunu gösterir; "
                          "birincil sonuç ortak etiketle hesaplanan satırdır.")
ONE_RATER_ERROR = "--degerlendirici-a ve --degerlendirici-b birlikte verilmeli; yalnızca biri verildi."
FLAWS_ONLY_NAME = "Kabul edilebilirlik, anahtar kuralı uygulanmadan (yalnızca 19 madde)"
KEY_WRONG_NOTE = "Anahtar yanlış kuralı 25 Kasım 2026'da, puanlamadan önce eklenmiştir; kural uygulanmadan hesaplanan sonuç ek olarak verilir."


def build_pairs(key: dict) -> dict[str, dict]:
    """Çift kimliği -> koşul -> yuva. Yuvada `id` varsa soru üretilmiştir, None ise üretilememiştir."""
    pairs: dict[str, dict] = {}
    for item_id, info in key["questions"].items():
        pairs.setdefault(info["pair_id"], {})[info["condition"]] = {**info, "id": item_id}
    for info in key["unproduced"]:
        pairs.setdefault(info["pair_id"], {})[info["condition"]] = {**info, "id": None}
    return pairs


def _binary(slot: dict, labels: dict[str, Label], field: str) -> bool | None:
    """Üretilemeyen konu False; etiketi eksik soru None."""
    if slot["id"] is None:
        return False
    label = labels.get(slot["id"])
    return None if label is None else getattr(label, field)


def as1_binary(pairs: dict, labels: dict[str, Label], field: str, alpha: float) -> dict:
    """Kesin McNemar, koşul oranları ve oran farkı. Bir tarafı eksik olan çift çıkarılır."""
    both = rag_only = full_only = neither = excluded = 0
    for pair in pairs.values():
        if len(pair) < 2:
            continue
        rag, full = _binary(pair["rag"], labels, field), _binary(pair["full"], labels, field)
        if rag is None or full is None:
            excluded += 1
        elif rag and full:
            both += 1
        elif rag:
            rag_only += 1
        elif full:
            full_only += 1
        else:
            neither += 1
    n = both + rag_only + full_only + neither
    return {
        "pairs": n, "excluded_missing_label": excluded,
        "both": both, "rag_only": rag_only, "full_only": full_only, "neither": neither,
        "rag": wilson(both + rag_only, n, alpha), "full": wilson(both + full_only, n, alpha),
        "mcnemar": mcnemar_exact(rag_only, full_only),
        "difference": paired_difference(both, rag_only, full_only, neither, alpha),
    }


def as1_answerable(pairs: dict, labels: dict[str, Label]) -> dict:
    """Wilcoxon; üretilemeyen konulu ve etiketi eksik çiftler ayrı sayılarak çıkarılır."""
    differences, unproduced, missing = [], 0, 0
    for pair in pairs.values():
        if len(pair) < 2:
            continue
        if pair["rag"]["id"] is None or pair["full"]["id"] is None:
            unproduced += 1
            continue
        rag, full = labels.get(pair["rag"]["id"]), labels.get(pair["full"]["id"])
        if rag is None or full is None or rag.answerable is None or full.answerable is None:
            missing += 1
            continue
        differences.append(rag.answerable - full.answerable)
    return {"excluded_unproduced": unproduced, "excluded_missing_label": missing, **wilcoxon_signed_rank(differences)}


def _slots(pairs: dict) -> list[dict]:
    return [slot for pair in pairs.values() if len(pair) == 2 for slot in pair.values()]


def as2(pairs: dict, labels: dict[str, Label], alpha: float, exclude: frozenset = frozenset()) -> dict:
    """Hedef düzeye uyum. `all_topics` (birincil): üretilemeyenler uyumsuz sayılarak; `produced` (ikincil): üretilen sorular.

    `exclude`: hesaba hiç girmeyecek soru kimlikleri (duyarlılık analizi).
    """
    slots = [s for s in _slots(pairs) if s["id"] not in exclude]
    labelled = [s for s in slots if s["id"] is not None and s["id"] in labels and labels[s["id"]].bloom is not None]
    missing = sum(1 for s in slots if s["id"] is not None) - len(labelled)
    unproduced = [s for s in slots if s["id"] is None]

    def rates(selected_labelled, selected_unproduced):
        hits = sum(labels[s["id"]].bloom == s["bloom_target"] for s in selected_labelled)
        return {"produced": wilson(hits, len(selected_labelled), alpha),
                "all_topics": wilson(hits, len(selected_labelled) + len(selected_unproduced), alpha)}

    def where(items, key, value):
        return [s for s in items if s[key] == value]

    matrix = {t: {g: 0 for g in [*BLOOM_LEVELS, UNPRODUCED_COLUMN]} for t in BLOOM_LEVELS}
    for s in labelled:
        matrix[s["bloom_target"]][labels[s["id"]].bloom] += 1
    for s in unproduced:
        matrix[s["bloom_target"]][UNPRODUCED_COLUMN] += 1
    return {
        "primary": "all_topics",
        "excluded_missing_label": missing,
        "total": rates(labelled, unproduced),
        "by_condition": {c: rates(where(labelled, "condition", c), where(unproduced, "condition", c)) for c in CONDITIONS},
        "by_level": {lv: rates(where(labelled, "bloom_target", lv), where(unproduced, "bloom_target", lv)) for lv in BLOOM_LEVELS},
        "confusion_matrix": matrix,
    }


def as2_label_sensitivity(pairs: dict, labels: dict[str, Label], a: dict[str, Label], b: dict[str, Label], alpha: float) -> dict:
    """AS2'nin ortak kararlara duyarlılığı (yalnızca iki değerlendiricinin dosyaları verildiğinde).

    Her satır as2() ile, yalnızca etiketin kaynağı değiştirilerek hesaplanır: üretilemeyen konu her satırda
    uyumsuzdur, o satırın etiketi eksik olan soru o satırdan çıkar ve sayılır. "İki etiketten yüksek olan" için
    iki etiket de gerekir.
    """
    recall = BLOOM_LEVELS[0]
    ids = [s["id"] for s in _slots(pairs) if s["id"] is not None]

    def levels(source: dict[str, Label]) -> dict[str, str]:
        return {i: source[i].bloom for i in ids if i in source and source[i].bloom is not None}

    joint, only_a, only_b = levels(labels), levels(a), levels(b)
    both = [i for i in ids if i in only_a and i in only_b]
    highest = {i: higher_level(only_a[i], only_b[i]) for i in both}

    def rates(chosen: dict[str, str], subset: dict = pairs) -> dict:
        r = as2(subset, {i: Label(bloom=level) for i, level in chosen.items()}, alpha)
        return {k: r[k] for k in ("total", "by_condition", "excluded_missing_label")}

    def hits_of(r: dict) -> dict:
        return {"total": r["total"]["produced"]["k"], **{c: r["by_condition"][c]["produced"]["k"] for c in CONDITIONS}}

    # Çiftteki iki koşul aynı konu ve aynı hedef düzeydir; çift hedefe göre bütün olarak seçilir
    beyond = {pid: pair for pid, pair in _complete(pairs).items() if next(iter(pair.values()))["bloom_target"] != recall}
    all_rates, beyond_rates = rates(joint), rates(joint, beyond)
    hits, beyond_hits = hits_of(all_rates), hits_of(beyond_rates)

    split = [i for i in both if only_a[i] != only_b[i]]
    directions = {"lower": 0, "higher": 0, "other": 0, "missing_joint": 0}
    for i in split:
        directions[joint_direction(only_a[i], only_b[i], joint[i]) if i in joint else "missing_joint"] += 1
    return {
        "beyond_recall": beyond_rates,
        "hits": hits, "recall_hits": {k: hits[k] - beyond_hits[k] for k in hits},
        "split": len(split), "directions": directions,
        "missing_rater_label": len(ids) - len(both),
        # Beklenen 0: A ile B aynı düzeyi verdi ama ortak etiket başka
        "joint_differs_from_agreed": sum(1 for i in both if only_a[i] == only_b[i] and joint.get(i, only_a[i]) != only_a[i]),
        "rows": [{"name": name, **r} for name, r in (
            ("Ortak etiket (birincil)", all_rates), ("Yalnız değerlendirici A", rates(only_a)),
            ("Yalnız değerlendirici B", rates(only_b)), ("İki etiketten yüksek olan", rates(highest)))],
    }


def descriptive(pairs: dict, labels: dict[str, Label], alpha: float) -> dict:
    """Video ve koşul bazında kabul edilebilir oranı (üretilemeyen konu paydadadır) ve üretilemeyen sayıları."""
    cells: dict[tuple, list[bool]] = {}
    missing = 0
    for slot in _slots(pairs):
        value = _binary(slot, labels, "acceptable")
        if value is None:
            missing += 1
            continue
        cells.setdefault((slot["video_id"], slot["condition"]), []).append(value)
    unproduced = [s for s in _slots(pairs) if s["id"] is None]
    return {
        "excluded_missing_label": missing,
        "acceptable_by_video": [
            {"video_id": video, "condition": condition, **wilson(sum(values), len(values), alpha)}
            for (video, condition), values in sorted(cells.items())
        ],
        "unproduced_count": len(unproduced),
        "unproduced_by_outcome": dict(sorted(Counter(s["outcome"] for s in unproduced).items())),
        "unproduced_by_condition": dict(sorted(Counter(s["condition"] for s in unproduced).items())),
        "unproduced": [{f: s[f] for f in ("video_id", "topic_index", "condition", "bloom_target", "outcome")} for s in unproduced],
    }


def as1(pairs: dict, labels: dict[str, Label], alpha: float) -> dict:
    return {
        "acceptable": as1_binary(pairs, labels, "acceptable", alpha),  # birincil (anahtar kuralıyla)
        "acceptable_flaws_only": as1_binary(pairs, labels, "acceptable_flaws_only", alpha),  # ek
        "grounded": as1_binary(pairs, labels, "grounded", alpha),
        "answerable": as1_answerable(pairs, labels),
    }


def _complete(pairs: dict) -> dict:
    return {pid: pair for pid, pair in pairs.items() if len(pair) == 2}


def _asr_flag(slot: dict, labels: dict[str, Label]) -> bool | None:
    """Üretilemeyen konunun sorusu yok: işaretli değil. Etiketi ya da işareti eksik soru None."""
    if slot["id"] is None:
        return False
    label = labels.get(slot["id"])
    return None if label is None else label.asr_error


def asr_by_condition(pairs: dict, labels: dict[str, Label]) -> dict:
    flags = [(s["condition"], _asr_flag(s, labels)) for s in _slots(pairs) if s["id"] is not None]
    return {
        "flagged": {c: sum(1 for cond, f in flags if cond == c and f is True) for c in CONDITIONS},
        "missing": sum(1 for _, f in flags if f is None),
        "questions": {c: sum(1 for cond, _ in flags if cond == c) for c in CONDITIONS},
    }


def key_wrong_by_condition(pairs: dict, labels: dict[str, Label]) -> dict:
    """Koşul bazında "anahtar yanlış" (A) işaretli soru sayısı; üretilemeyen konu sayılmaz."""
    flags = []
    for slot in _slots(pairs):
        if slot["id"] is None:
            continue
        label = labels.get(slot["id"])
        flags.append((slot["condition"], None if label is None else label.key_wrong))
    return {
        "flagged": {c: sum(1 for cond, f in flags if cond == c and f is True) for c in CONDITIONS},
        "missing": sum(1 for _, f in flags if f is None),
        "questions": {c: sum(1 for cond, _ in flags if cond == c) for c in CONDITIONS},
    }


def without_asr(pairs: dict, labels: dict[str, Label], alpha: float) -> dict:
    """Duyarlılık: tanıma hatası kaynaklı sorular hariç AS1 ve AS2."""
    kept, flagged_pairs, missing_pairs = {}, 0, 0
    for pid, pair in _complete(pairs).items():
        flags = [_asr_flag(s, labels) for s in pair.values()]
        if any(f is True for f in flags):
            flagged_pairs += 1
        elif any(f is None for f in flags):
            missing_pairs += 1
        else:
            kept[pid] = pair
    flagged = frozenset(s["id"] for s in _slots(pairs) if _asr_flag(s, labels) is True)
    missing = frozenset(s["id"] for s in _slots(pairs) if s["id"] is not None and _asr_flag(s, labels) is None)
    return {
        "excluded_pairs": flagged_pairs, "excluded_pairs_missing_flag": missing_pairs,
        "excluded_questions": len(flagged), "excluded_questions_missing_flag": len(missing),
        "as1": as1(kept, labels, alpha), "as2": as2(pairs, labels, alpha, flagged | missing),
    }


def _video_pairs(pairs: dict, videos: dict, keep) -> dict:
    return {pid: pair for pid, pair in _complete(pairs).items() if keep(videos[next(iter(pair.values()))["video_id"]])}


def without_bilingual(pairs: dict, labels: dict[str, Label], videos: dict, alpha: float) -> dict:
    """Alt grup: iki dilli videolar hariç AS1 ve AS2."""
    kept = _video_pairs(pairs, videos, lambda v: not v["iki_dilli"])
    return {
        "excluded_videos": sorted(v for v, info in videos.items() if info["iki_dilli"]),
        "excluded_pairs": len(_complete(pairs)) - len(kept),
        "as1": as1(kept, labels, alpha), "as2": as2(kept, labels, alpha),
    }


def by_subtitle_type(pairs: dict, labels: dict[str, Label], videos: dict, alpha: float) -> dict:
    """Betimsel: altyazı türüne göre kabul edilebilir oranı (üretilemeyen konu paydada) ve hedef düzeye uyum."""
    result = {}
    for kind in SUBTITLE_TYPES:
        subset = _video_pairs(pairs, videos, lambda v, kind=kind: v["altyazi_turu"] == kind)
        values = [_binary(s, labels, "acceptable") for s in _slots(subset)]
        known = [v for v in values if v is not None]
        result[kind] = {
            "videos": sorted(v for v, info in videos.items() if info["altyazi_turu"] == kind),
            "acceptable": wilson(sum(known), len(known), alpha),
            "acceptable_missing_label": len(values) - len(known),
            "as2": as2(subset, labels, alpha)["total"],
        }
    return result


def analyze(key: dict, labels: dict[str, Label], alpha: float = DEFAULT_ALPHA,
            raters: tuple[dict[str, Label], dict[str, Label]] | None = None) -> dict:
    """`raters`: A ve B'nin etiketleri; verilirse sonuca "as2_label_sensitivity" eklenir."""
    if "videos" not in key:
        raise ValueError("Anahtarda video bilgisi yok; dışa aktarma --video-bilgisi ile yeniden yapılmalı.")
    pairs = build_pairs(key)
    videos = key["videos"]
    return {
        "alpha": alpha,
        "pair_count": sum(1 for p in pairs.values() if len(p) == 2),
        "incomplete_pairs": sorted(p for p, slots in pairs.items() if len(slots) < 2),
        "as1": as1(pairs, labels, alpha),
        "as2": as2(pairs, labels, alpha),
        "descriptive": descriptive(pairs, labels, alpha),
        "asr_by_condition": asr_by_condition(pairs, labels),
        "key_wrong_by_condition": key_wrong_by_condition(pairs, labels),
        "sensitivity": {
            "without_asr": without_asr(pairs, labels, alpha),
            "without_bilingual": without_bilingual(pairs, labels, videos, alpha),
        },
        "by_subtitle_type": by_subtitle_type(pairs, labels, videos, alpha),
        **({} if raters is None else {"as2_label_sensitivity": as2_label_sensitivity(pairs, labels, *raters, alpha)}),
    }


def _rate(w: dict) -> str:
    return f"{w['k']} / {w['n']}"


def _significant(p, alpha) -> str:
    if p is None:
        return "tanımsız"
    return "evet" if p < alpha else "hayır"


def render_report(result: dict, problems: list[dict]) -> str:
    alpha = result["alpha"]
    level = round((1 - alpha) * 100)
    as1, as2_result, desc = result["as1"], result["as2"], result["descriptive"]
    lines = ["# AS1 ve AS2 analizi", "",
             f"Ortak etiketlerle hesaplandı. Anlamlılık düzeyi {num(alpha, 2)}. Tam çift: {result['pair_count']}. "
             f"Bir koşulu eksik, analize girmeyen çift: {len(result['incomplete_pairs'])}. Farklar rag - full yönündedir.", "",
             "## AS1: kabul edilebilirlik ve kaynağa dayalılık", ""]
    rows = []
    for name, r in (("Kabul edilebilir (0-1 hata)", as1["acceptable"]), (FLAWS_ONLY_NAME, as1["acceptable_flaws_only"]),
                    ("Kaynağa dayalı", as1["grounded"])):
        d, m = r["difference"], r["mcnemar"]
        rows.append([name, r["pairs"], r["excluded_missing_label"], _rate(r["rag"]), num(r["rag"]["rate"]), _rate(r["full"]), num(r["full"]["rate"]),
                     r["both"], r["rag_only"], r["full_only"], r["neither"], num(d["difference"]), interval(d["ci_low"], d["ci_high"]),
                     num(m["p_value"], 4), _significant(m["p_value"], alpha)])
    lines += table(["Ölçüt", "Çift", "Çıkarılan", "rag", "rag oranı", "full", "full oranı", "İkisi de evet", "Yalnız rag", "Yalnız full",
                    "İkisi de hayır", "Fark", f"Fark %{level} GA", "McNemar p", f"p < {num(alpha, 2)}"], rows)
    lines += ["", "Kesin McNemar: uyumsuz çiftlerde iki yönlü binom testi. Oran farkı aralığı: Newcombe (1998) 10. yöntem. "
              "Üretilemeyen konu o koşulda \"hayır\" sayıldı.", "",
              "Birincil kabul edilebilirlikte \"anahtar yanlış\" (A) işaretli soru, başka hatası olmasa da kabul edilemez "
              f"sayılır ve A yazım hatası sayısına 1 olarak katılır. {KEY_WRONG_NOTE}", ""]
    kw = result["key_wrong_by_condition"]
    lines += ["### Anahtar yanlış (A) işaretli sorular", ""]
    lines += table(["Koşul", "Soru", "Anahtar yanlış (A)"], [[c, kw["questions"][c], kw["flagged"][c]] for c in CONDITIONS])
    lines += ["", f"\"Hatalı maddeler\" hücresi eksik ya da geçersiz olduğu için bilinmeyen soru: {kw['missing']}.", "",
              "## AS1: cevaplanabilirlik", ""]
    w = as1["answerable"]
    lines += table(["Test edilen çift", "Sıfır fark", "Üretilemeyen konu nedeniyle çıkarılan", "Etiket eksikliği nedeniyle çıkarılan",
                    "W+", "W-", "Z", "p", f"p < {num(alpha, 2)}", "r", "Not"],
                   [[w["n"], w["zero_differences"], w["excluded_unproduced"], w["excluded_missing_label"], num(w["w_plus"], 1), num(w["w_minus"], 1),
                     num(w["z"]), num(w["p_value"], 4), _significant(w["p_value"], alpha), num(w["r"]), w["note"] or ""]])
    lines += ["", "Wilcoxon işaretli sıra testi: sıfır farklar çıkarıldı, bağ düzeltmeli normal yaklaşım, süreklilik düzeltmesi yok. "
              "r = Z / √N; N sıfır olmayan fark sayısı.", "", "## AS2: hedef düzeye uyum", ""]

    def rate_rows(items):
        out = []
        for name, r in items:
            p, a = r["produced"], r["all_topics"]
            out.append([name, _rate(a), num(a["rate"]), interval(a["ci_low"], a["ci_high"]), _rate(p), num(p["rate"]), interval(p["ci_low"], p["ci_high"])])
        return out

    headers = ["", "Bütün konular (birincil)", "Oran", f"%{level} Wilson GA", "Yalnızca üretilen sorular (ikincil)", "Oran", f"%{level} Wilson GA"]
    lines += ["Birincil sonuç \"bütün konular\"dır: üretilemeyen konu hedef düzeye uyumsuz sayılır. "
              "\"Yalnızca üretilen sorular\" ikincil sonuçtur.", ""]
    lines += table(headers, rate_rows([*as2_result["by_condition"].items(), ("Toplam", as2_result["total"])]))
    lines += ["", f"Bloom etiketi eksik olduğu için çıkarılan soru: {as2_result['excluded_missing_label']}.", "",
              "### Düzey bazında (keşfedici; test yok)", ""]
    lines += table(headers, rate_rows(as2_result["by_level"].items()))
    lines += ["", "### Hedef × verilen düzey karışıklık matrisi", "", "Satır hedef düzey, sütun ortak etiket.", ""]
    columns = [*BLOOM_LEVELS, UNPRODUCED_COLUMN]
    lines += table(["Hedef", *columns], [[t, *(as2_result["confusion_matrix"][t][c] for c in columns)] for t in BLOOM_LEVELS])
    if "as2_label_sensitivity" in result:
        lines += render_label_sensitivity(result["as2_label_sensitivity"], level)
    lines += ["", "## Betimsel", "", "Üretilemeyen konu paydaya dahildir.", ""]
    lines += table(["Video", "Koşul", "Kabul edilebilir", "Oran", f"%{level} Wilson GA"],
                   [[v["video_id"], v["condition"], _rate(v), num(v["rate"]), interval(v["ci_low"], v["ci_high"])] for v in desc["acceptable_by_video"]])
    lines += ["", f"Üretilemeyen konu: {desc['unproduced_count']}. Sonuca göre: {desc['unproduced_by_outcome']}. Koşula göre: {desc['unproduced_by_condition']}.", ""]
    if desc["unproduced"]:
        lines += table(["Video", "Konu", "Koşul", "Hedef düzey", "Sonuç"],
                       [[u["video_id"], u["topic_index"], u["condition"], u["bloom_target"], u["outcome"]] for u in desc["unproduced"]])
        lines.append("")
    lines += render_subgroups(result, level)
    lines += ["## Eksik ya da geçersiz hücreler", ""]
    if problems:
        lines += table(["Dosya", "Kimlik", "Sütun", "Değer", "Sorun"], [[p["file"], p["id"], p["column"], p["value"], p["reason"]] for p in problems])
    else:
        lines.append("Yok.")
    return "\n".join(lines) + "\n"


def render_label_sensitivity(s: dict, level: int) -> list[str]:
    """AS2 bölümünün sonundaki duyarlılık satırları."""
    recall, ga, ways = BLOOM_LEVELS[0], f"%{level} Wilson GA", s["directions"]
    rate_headers = ["Bütün konular (birincil)", "Oran", ga, "Yalnızca üretilen sorular (ikincil)", "Oran", ga]
    scopes = [("total", "Toplam"), *((c, c) for c in CONDITIONS)]

    def cells(r: dict, scope: str) -> list[str]:
        rates = r["total"] if scope == "total" else r["by_condition"][scope]
        return [text for w in (rates["all_topics"], rates["produced"])
                for text in (_rate(w), num(w["rate"]), interval(w["ci_low"], w["ci_high"]))]

    lines = ["", f"### {LABEL_SENSITIVITY_TITLE}", "",
             "Ortak etiketlerin yanında iki değerlendiricinin tartışmadan önceki dosyaları da kullanıldı. "
             "Üretilemeyen konu her satırda uyumsuz sayılır.", "",
             f"#### Hedefi {recall} dışında olan konular (ortak etiketle)", ""]
    lines += table(["Koşul", *rate_headers, f"Hedefe uyan sorulardan hedefi {recall} olan"],
                   [[name, *cells(s["beyond_recall"], scope), f"{s['recall_hits'][scope]} / {s['hits'][scope]}"] for scope, name in scopes])
    lines += ["", f"Ortak Bloom etiketi eksik olduğu için çıkarılan soru: {s['beyond_recall']['excluded_missing_label']}.", "",
              "#### Ayrışan sorularda ortak kararın yönü", ""]
    lines += table(["A ile B'nin ayrıştığı sorularda ortak etiket", "Soru"],
                   [["İki etiketten düşük olan", ways["lower"]], ["İki etiketten yüksek olan", ways["higher"]],
                    ["İkisinden farklı bir düzey", ways["other"]], ["Ortak etiket eksik", ways["missing_joint"]],
                    ["Toplam ayrışan soru", s["split"]]])
    lines += ["", f"A'nın ya da B'nin Bloom etiketi eksik olduğu için karşılaştırılamayan soru: {s['missing_rater_label']}. "
              f"A ile B aynı düzeyi verdiği hâlde ortak etiketi farklı olan soru (beklenen 0): {s['joint_differs_from_agreed']}.", "",
              "#### Ayrışan sorularda başka etiket kullanılırsa", ""]
    lines += table(["Kullanılan etiket", "Koşul", *rate_headers, "Etiketi eksik soru (iki koşul)"],
                   [[r["name"], name, *cells(r, scope), r["excluded_missing_label"]] for r in s["rows"] for scope, name in scopes])
    return lines + ["", LABEL_SENSITIVITY_NOTE]


def _brief(block: dict, alpha: float, level: int) -> list[str]:
    """Bir alt kümenin AS1 ve AS2 özeti."""
    rows = []
    for name, field in (("Kabul edilebilir (0-1 hata)", "acceptable"), ("Kaynağa dayalı", "grounded")):
        r = block["as1"][field]
        d, m = r["difference"], r["mcnemar"]
        rows.append([name, r["pairs"], _rate(r["rag"]), num(r["rag"]["rate"]), _rate(r["full"]), num(r["full"]["rate"]),
                     r["rag_only"], r["full_only"], num(d["difference"]), interval(d["ci_low"], d["ci_high"]),
                     num(m["p_value"], 4), _significant(m["p_value"], alpha)])
    lines = table(["AS1", "Çift", "rag", "rag oranı", "full", "full oranı", "Yalnız rag", "Yalnız full", "Fark",
                   f"Fark %{level} GA", "McNemar p", f"p < {num(alpha, 2)}"], rows)
    w = block["as1"]["answerable"]
    lines += ["", f"Cevaplanabilirlik (Wilcoxon): test edilen çift {w['n']}, sıfır fark {w['zero_differences']}, "
              f"Z {num(w['z'])}, p {num(w['p_value'], 4)}, r {num(w['r'])}" + (f" ({w['note']})" if w["note"] else "") + ".", ""]
    total = block["as2"]["total"]
    a, p = total["all_topics"], total["produced"]
    lines += table(["AS2", "Bütün konular (birincil)", "Oran", f"%{level} Wilson GA", "Yalnızca üretilen sorular (ikincil)", "Oran", f"%{level} Wilson GA"],
                   [["Toplam", _rate(a), num(a["rate"]), interval(a["ci_low"], a["ci_high"]), _rate(p), num(p["rate"]), interval(p["ci_low"], p["ci_high"])]])
    return lines + [""]


def render_subgroups(result: dict, level: int) -> list[str]:
    alpha = result["alpha"]
    asr, sens, subtitle = result["asr_by_condition"], result["sensitivity"], result["by_subtitle_type"]
    lines = ["## Tanıma hatası kaynaklı sorular", ""]
    lines += table(["Koşul", "Soru", "Tanıma hatası kaynaklı"], [[c, asr["questions"][c], asr["flagged"][c]] for c in CONDITIONS])
    lines += ["", f"İşareti eksik soru: {asr['missing']}.", "",
              "## Duyarlılık ve alt grup analizleri", "", "Birincil sonuç yukarıdaki bütün videolu ve bütün sorulu sonuçtur. Bu bölümdekiler birincil sonuç değildir.", "",
              "### Tanıma hatası kaynaklı sorular hariç", ""]
    s = sens["without_asr"]
    lines += [f"AS1'den çıkarılan çift: {s['excluded_pairs']} (iki sorudan biri işaretli), işareti eksik olduğu için çıkarılan çift: "
              f"{s['excluded_pairs_missing_flag']}. AS2'den çıkarılan soru: {s['excluded_questions']}, işareti eksik olduğu için çıkarılan soru: "
              f"{s['excluded_questions_missing_flag']}.", ""]
    lines += _brief(s, alpha, level)
    b = sens["without_bilingual"]
    lines += ["### İki dilli videolar hariç", "",
              f"Çıkarılan video: {', '.join(b['excluded_videos']) or 'yok'}; çıkarılan çift: {b['excluded_pairs']}.", ""]
    lines += _brief(b, alpha, level)
    lines += ["### Altyazı türüne göre (betimsel; test yok)", "", "Kabul edilebilir oranında üretilemeyen konu paydadadır.", ""]
    rows = []
    for kind in SUBTITLE_TYPES:
        t = subtitle[kind]
        acc, a2, p2 = t["acceptable"], t["as2"]["all_topics"], t["as2"]["produced"]
        rows.append([kind, len(t["videos"]), _rate(acc), num(acc["rate"]), interval(acc["ci_low"], acc["ci_high"]),
                     _rate(a2), num(a2["rate"]), interval(a2["ci_low"], a2["ci_high"]), _rate(p2), num(p2["rate"])])
    lines += table(["Altyazı türü", "Video", "Kabul edilebilir", "Oran", f"%{level} Wilson GA", "Uyum, bütün konular (birincil)",
                    "Oran", f"%{level} Wilson GA", "Uyum, yalnızca üretilen", "Oran"], rows)
    return lines + [""]


def run(joint_path: Path, key_path: Path, out_dir: Path, alpha: float = DEFAULT_ALPHA,
        a_path: Path | None = None, b_path: Path | None = None) -> dict:
    if (a_path is None) != (b_path is None):
        raise ValueError(ONE_RATER_ERROR)
    key = load_key(key_path)
    ids = sorted(key["questions"])
    labels, label_problems = read_labels(joint_path, ids)
    raters = None
    if a_path is not None:
        (a, a_problems), (b, b_problems) = read_labels(a_path, ids), read_labels(b_path, ids)
        raters = (a, b)
        # Değerlendirici dosyalarından yalnızca Bloom etiketi kullanılır; öbür sütunların sorunları agreement raporundadır
        label_problems = label_problems + [p for p in a_problems + b_problems if p.column in (COL_ID, COL_BLOOM)]
    problems = [p.as_dict() for p in label_problems]
    result = {**analyze(key, labels, alpha, raters), "problems": problems}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "analiz.json", result)
    (out_dir / "analiz-raporu.md").write_text(render_report(result, problems), encoding="utf-8", newline="\n")
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Ortak etiketlerle AS1 ve AS2 analizini yapar.")
    parser.add_argument("--ortak", type=Path, required=True, help="Doldurulmuş ortak etiket dosyası")
    parser.add_argument("--anahtar", type=Path, required=True)
    parser.add_argument("--cikti", type=Path, required=True)
    parser.add_argument("--alfa", type=float, default=DEFAULT_ALPHA, help="Anlamlılık düzeyi; aralıklar 1 - alfa düzeyinde")
    parser.add_argument("--degerlendirici-a", type=Path,
                        help="A'nın tartışmadan önceki dosyası; --degerlendirici-b ile birlikte AS2 duyarlılık satırlarını ekler")
    parser.add_argument("--degerlendirici-b", type=Path, help="B'nin tartışmadan önceki dosyası")
    parser.add_argument("--teslim-kaydi", type=Path,
                        help="Teslim kaydı (evaluation.intake); verilirse okunan her dosyanın kayıtta uyarısız teslim olarak bulunduğu denetlenir")
    args = parser.parse_args(argv)
    raters = [p for p in (args.degerlendirici_a, args.degerlendirici_b) if p is not None]
    if len(raters) == 1:
        print(f"Hata: {ONE_RATER_ERROR}")
        raise SystemExit(1)
    try:
        check_inputs(args.teslim_kaydi, [(args.ortak, "ortak"), *((p, "puanlama") for p in raters)])
    except IntakeError as exc:
        print(f"Hata: {exc}")
        raise SystemExit(1)
    result = run(args.ortak, args.anahtar, args.cikti, args.alfa, args.degerlendirici_a, args.degerlendirici_b)
    print(f"{result['pair_count']} tam çift, {len(result['problems'])} sorunlu hücre.")


if __name__ == "__main__":
    main()
