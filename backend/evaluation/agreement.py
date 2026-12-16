"""İki değerlendiricinin tartışmadan önceki etiketleriyle uyum hesabı.

Çıktılar: uyum raporu (md ve JSON), anlaşmazlıkların tartışması (toplantı ya da yazılı) için anlaşmazlık listesi
ve ortak etiket şablonu. Anlaşmazlık listesi ve şablon kimlikleri taşır, koşul
ve hedef düzey bilgisi taşımaz: tartışma da kör yapılır.

Çalıştırma (backend klasöründen):
    python -m evaluation.agreement --a <A.xlsx> --b <B.xlsx> --anahtar <anahtar.json> --cikti <klasör> [--teslim-kaydi <json>]

--teslim-kaydi verilirse A ve B dosyaları evaluation.intake.verify_registered ile denetlenir (protokol, kural 6);
verilmezse ekrana tek satırlık uyarı yazılır, çıktılar değişmez.
"""

import argparse
import random
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font

from evaluation.common import (
    BLOOM_LEVELS,
    COL_ANSWERABLE,
    COL_ASR,
    COL_BLOOM,
    COL_ERRORS,
    COL_FLAWS,
    COL_GROUNDED,
    COL_ID,
    COL_QUESTION,
    COL_VIDEO,
    DATA_START_ROW,
    DEFAULT_ALPHA,
    DESCRIPTION_LABEL,
    DISAGREEMENT_FILL_COLUMNS,
    FILL_COLUMNS,
    SHEET_DISAGREEMENTS,
    SHEET_QUESTIONS,
    interval,
    load_key,
    num,
    table,
    write_json,
)
from evaluation.intake import IntakeError, check_inputs
from evaluation.labels import Label, read_labels
from evaluation.stats import bootstrap_ac1, gwet_ac1, kappa

METHOD_NOTE = ("Güven aralığı: Fleiss, Cohen ve Everitt (1969) büyük örneklem varyansı, κ ± z·SE, [-1; 1] içine kırpılır. "
               "Doğrusal ağırlık: 1 - |i-j| / (k-1). Bir alanı eksik ya da geçersiz olan soru o alanın hesabına girmez.")
# (rapor adı, alan, kategoriler, doğrusal ağırlıklı mı)
KAPPAS = [
    ("Bloom düzeyi", "bloom", BLOOM_LEVELS, False),
    ("Bloom düzeyi (doğrusal ağırlıklı)", "bloom", BLOOM_LEVELS, True),
    ("Kabul edilebilirlik (0-1 hata)", "acceptable", [True, False], False),
    ("Kaynağa dayalılık", "grounded", [True, False], False),
    ("Cevaplanabilirlik (doğrusal ağırlıklı)", "answerable", [1, 2, 3, 4, 5], True),
    ("Tanıma hatası kaynaklı", "asr_error", [True, False], False),
    # 2026-11-25: "anahtar yanlış" kuralı (yönerge, Bölüm 4); yalnızca eklendi, önceki satırlar aynı
    ("Anahtar yanlış (A)", "key_wrong", [True, False], False),
]
# 2026-12-02 (danışman önerisi): Gwet (2008) AC1, kappanın yanında ek ölçü. Kappa birincildir;
# var olan hesaplar değişmez, AC1 yalnızca ek sütun olarak gelir. Bootstrap için ayrı üreteç.
AC1_SEED = 20261202
AC1_REPLICATES = 2000
AC1_NOTE = ("AC1: Gwet (2008) katsayısı, ek ölçü (kappa birincildir). Kategoriler dengesiz dağıldığında kappanın beklenen "
            "uyumu yükselir ve kappa ham uyuma göre çok düşük çıkabilir; AC1 bundan daha az etkilenir. Beklenen uyumdaki "
            "kategori sayısı ölçütün olası kategorileridir (gözlenmeyenler dahil). AC1 ağırlıksızdır ve ölçüt başına bir "
            "kez, ağırlıksız kappa satırında verilir (ağırlıksız satırı olmayan ölçütte ağırlıklı satırda; değer yine "
            "ağırlıksız); öbür satırlarda \"—\".")
AC1_BOOTSTRAP_NOTE = ("AC1 güven aralığı yüzdelik bootstrap ile: soru çiftleri yerine koyarak, B = {replicates}, "
                      "tohum {seed}; sınırlar alfa/2 ve 1 - alfa/2 yüzdelikleri.")
# Anlaşmazlık listesindeki alanlar; kabul edilebilirlik hata sayısından türer
DISAGREEMENT_FIELDS = [
    (COL_BLOOM, "bloom"),
    (COL_ERRORS, "errors"),
    ("Kabul edilebilirlik (0-1 hata)", "acceptable"),
    (COL_FLAWS, "flaws"),
    (COL_GROUNDED, "grounded"),
    (COL_ANSWERABLE, "answerable"),
    (COL_ASR, "asr_error"),
    ("Anahtar yanlış (A)", "key_wrong"),
]


def compute_kappas(a: dict[str, Label], b: dict[str, Label], ids: list[str], alpha: float = DEFAULT_ALPHA) -> list[dict]:
    results = []
    for name, field, categories, weighted in KAPPAS:
        pairs = [(getattr(a[i], field), getattr(b[i], field)) for i in ids if i in a and i in b]
        used = [(x, y) for x, y in pairs if x is not None and y is not None]
        result = kappa([x for x, _ in used], [y for _, y in used], categories, weighted, alpha)
        results.append({"name": name, "field": field, "weighted": weighted, "excluded": len(ids) - len(used), **result})
    return results


def _categories(field: str) -> list:
    return next(c for _, f, c, _ in KAPPAS if f == field)


def ac1_rows(rows: list[dict], a: dict[str, Label], b: dict[str, Label], ids: list[str], replicates: int = AC1_REPLICATES,
             alpha: float = DEFAULT_ALPHA, seed: int = AC1_SEED) -> list[dict | None]:
    """`rows`taki her satır ("field", "weighted") için AC1 ya da None (satır sırasıyla).

    AC1 ölçüt başına bir kez verilir: ağırlıksız satırda; ölçütün ağırlıksız satırı yoksa ilk
    satırında. Kategoriler agreement.KAPPAS'tan. Tek üreteç random.Random(seed), AC1 taşıyan
    satırlar sırayla; replicates 0 ise bootstrap yapılmaz ("bootstrap" None).
    """
    plain_fields = {r["field"] for r in rows if not r["weighted"]}
    rng = random.Random(seed)
    seen, out = set(), []
    for row in rows:
        field = row["field"]
        if field in seen or (row["weighted"] and field in plain_fields):
            out.append(None)
            continue
        seen.add(field)
        pairs = [(getattr(a[i], field), getattr(b[i], field)) for i in ids if i in a and i in b]
        used = [(x, y) for x, y in pairs if x is not None and y is not None]
        xs, ys, categories = [x for x, _ in used], [y for _, y in used], _categories(field)
        boot = {**bootstrap_ac1(xs, ys, categories, replicates, rng, alpha), "seed": seed} if replicates > 0 else None
        out.append({"n": len(used), "ac1": gwet_ac1(xs, ys, categories), "bootstrap": boot})
    return out


def ac1_cells(item: dict | None, with_interval: bool = True) -> list[str]:
    """Rapor hücreleri: AC1 ve (istenirse) bootstrap aralığı; AC1 taşımayan satırda "—"."""
    if item is None:
        return ["—", "—"] if with_interval else ["—"]
    cells = [num(item["ac1"])]
    if with_interval:
        boot = item["bootstrap"]
        cells.append(interval(boot["ci_low"], boot["ci_high"]) if boot and boot["ci_low"] is not None
                     else (boot or {}).get("note") or "—")
    return cells


def _show(value) -> str:
    if isinstance(value, bool):
        return "evet" if value else "hayır"
    if isinstance(value, tuple):
        return ", ".join(str(v) for v in value) or "(boş)"
    return str(value)


def disagreements(a: dict[str, Label], b: dict[str, Label], ids: list[str]) -> list[dict]:
    """İki değerlendiricinin de etiketlediği ama farklı değer verdiği sorular ve alanlar."""
    rows = []
    for item_id in ids:
        if item_id not in a or item_id not in b:
            continue
        for column, field in DISAGREEMENT_FIELDS:
            x, y = getattr(a[item_id], field), getattr(b[item_id], field)
            if field == "flaws" and x is not None and y is not None:
                x, y = tuple(sorted(x)), tuple(sorted(y))
            if x is not None and y is not None and x != y:
                rows.append({"id": item_id, "field": column, "a": _show(x), "b": _show(y)})
    return rows


def _questions_by_id(path: Path) -> dict[str, tuple[str, str]]:
    rows = load_workbook(path, data_only=True)[SHEET_QUESTIONS].iter_rows(values_only=True)
    header = list(next(rows))
    i, v, q = header.index(COL_ID), header.index(COL_VIDEO), header.index(COL_QUESTION)
    return {r[i]: (r[v], r[q]) for r in rows if r[i] and r[i] != DESCRIPTION_LABEL}


def write_disagreements(path: Path, rows: list[dict], source: Path) -> None:
    wb = Workbook()
    wb.properties.creator = ""
    sheet = wb.active
    sheet.title = SHEET_DISAGREEMENTS
    # Son dört sütunu değerlendiriciler doldurur (common.DISAGREEMENT_FILL_COLUMNS; biçim denetimi bunları atlar)
    sheet.append([COL_ID, COL_VIDEO, COL_QUESTION, "Alan", "Değerlendirici A", "Değerlendirici B", *DISAGREEMENT_FILL_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    texts = _questions_by_id(source)
    for row in rows:
        video, question = texts.get(row["id"], ("", ""))
        sheet.append([row["id"], video, None, row["field"], None, None, *(None for _ in DISAGREEMENT_FILL_COLUMNS)])
        last = sheet.max_row
        for column, value in ((3, question), (5, row["a"]), (6, row["b"])):
            sheet.cell(last, column).value = value
            sheet.cell(last, column).data_type = "s"
            sheet.cell(last, column).alignment = Alignment(wrap_text=True, vertical="top")
    sheet.column_dimensions["B"].width = 28
    sheet.column_dimensions["C"].width = 60
    sheet.column_dimensions["D"].width = 28
    for letter in "HIJ":  # gerekçe ve yönerge notu
        sheet.column_dimensions[letter].width = 40
    sheet.freeze_panes = "A2"
    wb.save(path)


def write_joint_template(path: Path, source: Path) -> None:
    """Değerlendirici dosyasının kopyası; doldurulan sütunlar boşaltılır, açılır listeler ve açıklama satırı korunur."""
    wb = load_workbook(source)
    sheet = wb[SHEET_QUESTIONS]
    header = [c.value for c in sheet[1]]
    for column in FILL_COLUMNS:
        index = header.index(column) + 1
        for row in range(DATA_START_ROW, sheet.max_row + 1):
            sheet.cell(row, index).value = None
    wb.save(path)


def render_report(kappas: list[dict], problems: list[dict], rows: list[dict], alpha: float) -> str:
    level = round((1 - alpha) * 100)
    with_ac1 = any("ac1" in k for k in kappas)  # 2026-12-02: AC1 sütunları en sonda; önceki sütunlar aynı
    lines = ["# Değerlendiriciler arası uyum", "", "Tartışmadan önceki etiketlerle hesaplandı.", ""]
    lines += table(["Alan", "n", "Çıkarılan", "Oransal uyum", "Kappa", "SE", f"%{level} GA", "Not",
                    *(["AC1", f"AC1 %{level} GA (bootstrap)"] if with_ac1 else [])],
                   [[k["name"], k["n"], k["excluded"], num(k["agreement"]), num(k["kappa"]), num(k["se"]),
                     interval(k["ci_low"], k["ci_high"]), k["note"] or "", *(ac1_cells(k.get("ac1")) if with_ac1 else [])]
                    for k in kappas])
    lines += ["", METHOD_NOTE]
    if with_ac1:
        lines += ["", AC1_NOTE + " " + AC1_BOOTSTRAP_NOTE.format(replicates=AC1_REPLICATES, seed=AC1_SEED)]
    lines += ["", f"Anlaşmazlık satırı: {len(rows)}.", "", "## Eksik ya da geçersiz hücreler", ""]
    if problems:
        lines += table(["Dosya", "Kimlik", "Sütun", "Değer", "Sorun"],
                       [[p["file"], p["id"], p["column"], p["value"], p["reason"]] for p in problems])
    else:
        lines.append("Yok.")
    return "\n".join(lines) + "\n"


def run(a_path: Path, b_path: Path, key_path: Path, out_dir: Path, alpha: float = DEFAULT_ALPHA) -> dict:
    ids = sorted(load_key(key_path)["questions"])
    a, problems_a = read_labels(a_path, ids)
    b, problems_b = read_labels(b_path, ids)
    problems = [p.as_dict() for p in problems_a + problems_b]
    kappas = compute_kappas(a, b, ids, alpha)
    kappas = [{**k, "ac1": item} for k, item in zip(kappas, ac1_rows(kappas, a, b, ids, alpha=alpha))]
    rows = disagreements(a, b, ids)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {"alpha": alpha, "method": METHOD_NOTE, "ac1_method": AC1_NOTE, "kappas": kappas, "problems": problems, "disagreements": rows}
    write_json(out_dir / "uyum.json", result)
    (out_dir / "uyum-raporu.md").write_text(render_report(kappas, problems, rows, alpha), encoding="utf-8", newline="\n")
    write_disagreements(out_dir / "anlasmazliklar.xlsx", rows, a_path)
    write_joint_template(out_dir / "ortak-etiket-sablonu.xlsx", a_path)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Değerlendiriciler arası uyumu hesaplar.")
    parser.add_argument("--a", type=Path, required=True, help="Değerlendirici A dosyası")
    parser.add_argument("--b", type=Path, required=True, help="Değerlendirici B dosyası")
    parser.add_argument("--anahtar", type=Path, required=True)
    parser.add_argument("--cikti", type=Path, required=True)
    parser.add_argument("--alfa", type=float, default=DEFAULT_ALPHA, help="Anlamlılık düzeyi; aralıklar 1 - alfa düzeyinde")
    parser.add_argument("--teslim-kaydi", type=Path,
                        help="Teslim kaydı (evaluation.intake); verilirse okunan her dosyanın kayıtta uyarısız teslim olarak bulunduğu denetlenir")
    args = parser.parse_args(argv)
    try:
        check_inputs(args.teslim_kaydi, [(args.a, "puanlama"), (args.b, "puanlama")])
    except IntakeError as exc:
        print(f"Hata: {exc}")
        raise SystemExit(1)
    result = run(args.a, args.b, args.anahtar, args.cikti, args.alfa)
    print(f"{len(result['disagreements'])} anlaşmazlık satırı, {len(result['problems'])} sorunlu hücre.")


if __name__ == "__main__":
    main()
