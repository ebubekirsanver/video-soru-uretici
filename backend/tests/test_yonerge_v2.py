"""Yönerge v2 (2026-12-14): Bölüm 4 tablosundan "Yazım maddeleri" sayfası, v1 ile yeniden üretim, teslim denetimi.
2026-12-19: üçüncü puanlayıcı okumasından sonra eklenen 4.5 ve 4.6 alt bölümleri.

Elle kurulmuş girdiler; ağ yok. Transkriptler geçici önbellekten (test_evaluation_flow'daki fixture).
"""

import hashlib
import json
import shutil

import pytest
from openpyxl import load_workbook

from evaluation import export as export_module
from evaluation import guide_freeze, intake, subset
from evaluation import trial_report as tr
from evaluation.common import (
    GUIDE_FILE,
    GUIDE_FILE_V1,
    KEY_WRONG_MARK,
    KEY_WRONG_NAME,
    KEY_WRONG_TEXT,
    SHEET_FLAWS,
    SHEET_GUIDE,
    SHEET_QUESTIONS,
)
from evaluation.export import ExportError, export, read_flaws
from test_evaluation_flow import VIDEOS, info_file, pilot_file, workspace  # noqa: F401
from test_intake import set_application

# Değişiklikten önceki kodla (2026-12-14, export.py'de "Yazım maddeleri" İngilizce adlarla) aynı girdiyle
# --yonerge v1 üretiminden alınan parmak izleri: "Yazım maddeleri" dışındaki sayfalar ve anahtar dosyası.
# Anahtarın önceki değeri (a35d4ff2…) Windows'ta CRLF ile yazılmış dosyanın özetiydi; içerik aynı, yalnızca satır
# sonları farklı. 2026-12-16'dan beri dosyalar LF ile yazılıyor.
OLD_V1_SHEETS_DIGEST = "932c7d13029cf4dd4fab711b434bfde252a750a489255350e9e5436f4a98cb38"
OLD_V1_KEY_DIGEST = "24ea3da16d13382ebbe42ddd8ee5236c4bb0010472a366a64489cb863b47b737"


def sheets_digest(path, skip=(SHEET_FLAWS,)):
    """Sayfa adları ve sırası; atlanmayan sayfalarda hücre değerleri, türleri, sayı biçimleri, açılır listeler,
    dondurulmuş bölme ve sütun genişlikleri."""
    wb = load_workbook(path)
    data = {"sheets": wb.sheetnames}
    for ws in wb:
        if ws.title in skip:
            continue
        data[ws.title] = {
            "cells": [[c.coordinate, c.value, c.data_type, c.number_format] for row in ws.iter_rows() for c in row
                      if c.value is not None or c.number_format != "General"],
            "validations": sorted((dv.formula1, str(dv.sqref)) for dv in ws.data_validations.dataValidation),
            "freeze": ws.freeze_panes,
            "widths": sorted((k, d.width) for k, d in ws.column_dimensions.items()),
        }
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, default=str).encode()).hexdigest()


def run_export(workspace, guide, name):
    paths = [pilot_file(workspace, VIDEOS[0]), pilot_file(workspace, VIDEOS[1])]
    out, key_dir = workspace / name, workspace / f"{name}-anahtar"
    export(paths, 42, out, key_dir, info_file(workspace), "questions-v3", guide)
    return out / "degerlendirici-A.xlsx", key_dir / "anahtar.json"


def rows(path, sheet=SHEET_FLAWS):
    return [list(r) for r in load_workbook(path)[sheet].iter_rows(values_only=True)]


# --- Yönerge tablosu okuyucusu --------------------------------------------------------------------


def test_read_flaws_v1_turkish_three_columns():
    table = read_flaws(GUIDE_FILE_V1)
    assert [i[0] for i in table.items] == list(range(1, 20)) and not table.haladyna
    assert table.items[0][:3] == (1, "Belirsiz ya da anlaşılmaz bilgi", "Soru ya da seçenekler birden çok biçimde anlaşılabiliyor")
    assert table.items[1][1] == "Akılcı olmayan çeldiriciler" and table.items[18][1] == "Olumsuz kök"
    assert all(i[3] is None for i in table.items)
    assert table.key_wrong == (KEY_WRONG_NAME, KEY_WRONG_TEXT, None)  # v1 tablosunda A satırı yok


def test_read_flaws_v2_haladyna_and_key_wrong_row():
    table = read_flaws(GUIDE_FILE)
    assert GUIDE_FILE.name == "degerlendirme-yonergesi-v2.md"
    assert [i[0] for i in table.items] == list(range(1, 20)) and table.haladyna
    assert table.items[0] == (1, "Belirsiz ya da anlaşılmaz bilgi",
                              "Bir ifade birden çok biçimde anlaşılabiliyor ya da anlamı soruda açıklanmıyor (ayrıntı: 4.1)", "14, 12")
    assert table.items[1][1] == "Akla yatkın olmayan çeldirici" and table.items[5][3] == "doğrudan karşılığı yok"
    assert table.key_wrong == ("Anahtar yanlış", "Modelin doğru diye işaretlediği seçenek videoya göre yanlış (ayrıntı: 4.4)", "19")
    assert not any("**" in str(cell) or "`" in str(cell) for item in table.items for cell in item)


def guide_with(tmp_path, rows_text, header="| # | Hata | Ne zaman işaretlenir |"):
    path = tmp_path / "yonerge.md"
    path.write_text(f"# Y\n\n## 4. Soru yazım hataları\n\n{header}\n| --- | --- | --- |\n{rows_text}\n\n## 5. Diğer\n\n"
                    "| 20 | Başka | tablo |\n", encoding="utf-8")
    return path


def numbered(numbers):
    return "\n".join(f"| {n} | Ad {n} | Açıklama {n} |" for n in numbers)


@pytest.mark.parametrize("rows_text, message", [
    (numbered([n for n in range(1, 20) if n != 7]), "1-19 arası 19 madde sırasıyla bulunamadı"),
    (numbered([*range(1, 19), 20]), "1-19 arası 19 madde"),
    (numbered([2, 1, *range(3, 20)]), "sırasıyla bulunamadı"),
    (numbered(range(1, 19)) + "\n| 19 | eksik sütun |", "sütun sayısı tutmayan satır"),
    (numbered(range(1, 20)) + "\n| B | Başka | işaret |", "tanınmayan madde numarası: B"),
])
def test_read_flaws_broken_table(tmp_path, rows_text, message):
    with pytest.raises(ExportError, match=message):
        read_flaws(guide_with(tmp_path, rows_text))


def test_read_flaws_missing_table_or_columns(tmp_path):
    path = tmp_path / "bos.md"
    path.write_text("# Y\n\n## 4. Soru yazım hataları\n\nTablo yok.\n\n## 5. Diğer\n", encoding="utf-8")
    with pytest.raises(ExportError, match="madde tablosu"):
        read_flaws(path)
    with pytest.raises(ExportError, match="sütunu yok"):
        read_flaws(guide_with(tmp_path, numbered(range(1, 20)), header="| # | Ad | Açıklama |"))


def test_read_flaws_only_section_4(tmp_path):
    # Bölüm 5'teki "| 20 | ..." satırı okunmaz; Bölüm 4'teki tablo yeter
    assert len(read_flaws(guide_with(tmp_path, numbered(range(1, 20)))).items) == 19


# --- export ---------------------------------------------------------------------------------------


def test_export_v2_guide_and_flaw_sheet(workspace):
    a, key = run_export(workspace, GUIDE_FILE, "v2")
    sha = hashlib.sha256(GUIDE_FILE.read_bytes()).hexdigest()
    guide = rows(a, SHEET_GUIDE)
    assert guide[0][0] == "Yönerge dosyası: degerlendirme-yonergesi-v2.md"
    assert guide[1][0] == f"SHA-256 (ilk 12 karakter): {sha[:12]}"
    assert json.loads(key.read_text(encoding="utf-8"))["guide"] == {"file": GUIDE_FILE.name, "sha256": sha}
    flaws = rows(a)
    assert flaws[0] == ["Madde", "Ad", "Kısa açıklama", "Haladyna vd. (2002)"]
    assert len(flaws) == 21 and all(len(r) == 4 for r in flaws)
    assert flaws[1] == [1, "Belirsiz ya da anlaşılmaz bilgi",
                        "Bir ifade birden çok biçimde anlaşılabiliyor ya da anlamı soruda açıklanmıyor (ayrıntı: 4.1)", "14, 12"]
    assert flaws[20] == [KEY_WRONG_MARK, "Anahtar yanlış",
                         "Modelin doğru diye işaretlediği seçenek videoya göre yanlış (ayrıntı: 4.4)", "19"]
    assert not any("Ambiguous" in str(c) or "distractor" in str(c).lower() for r in flaws for c in r)


def test_export_v1_same_as_before_except_flaw_sheet(workspace):
    a, key = run_export(workspace, GUIDE_FILE_V1, "v1")
    # "Yazım maddeleri" dışındaki her şey değişiklikten önceki çıktıyla aynı
    assert sheets_digest(a) == OLD_V1_SHEETS_DIGEST
    assert hashlib.sha256(key.read_bytes()).hexdigest() == OLD_V1_KEY_DIGEST
    # Tek istisna: "Yazım maddeleri" artık v1 yönergesinden, Türkçe; üç sütun ve A satırı eskisi gibi
    flaws = rows(a)
    assert flaws[0] == ["Madde", "Ad", "Kısa açıklama"] and all(len(r) == 3 for r in flaws) and len(flaws) == 21
    expected = read_flaws(GUIDE_FILE_V1).items
    assert [r[:3] for r in flaws[1:20]] == [list(i[:3]) for i in expected]
    assert flaws[2][1] == "Akılcı olmayan çeldiriciler"
    assert flaws[20] == [KEY_WRONG_MARK, KEY_WRONG_NAME, KEY_WRONG_TEXT]


# Üçüncü puanlayıcı okumasından önceki yönergeyle (2026-12-14 sürümü, değişiklikten önce) üretilen
# "Yazım maddeleri" sayfasının parmak izi. Bölüm 4 tablosu değişmediği için aynı kalmalı.
FLAW_SHEET_DIGEST_2026_12_14 = "07586e7a258f49d7e2773ec3dd104c4676b74c3a4e588a191f61119ab19702d6"


def test_v2_new_subsections_in_guide_and_export(workspace):
    # 2026-12-19: üçüncü puanlayıcı okumasına göre 4.5 ve 4.6 eklendi; Bölüm 4 içinde, 4.4'ten sonra
    text = GUIDE_FILE.read_text(encoding="utf-8")
    headings = ["### 4.4 A: Anahtar yanlış", "### 4.5 Madde 11: Kesin ifadeler", "### 4.6 Madde 8 ve madde 12",
                "## 5. Diğer ölçütler"]
    positions = [text.index(h) for h in headings]
    assert positions == sorted(positions)
    assert "**Kökteki fiil ya da kalıp düzeyi yükseltmez.**" in text
    assert "Sürüm 2 · Dondurulmuş, 29 Aralık 2026" in text and "**Sürüm 2 (dondurulmuş, 29 Aralık 2026).**" in text

    a, _ = run_export(workspace, GUIDE_FILE, "v2-yeni")
    guide = [r[0] for r in rows(a, SHEET_GUIDE)]
    # Sayfada Markdown işaretleri (#, **) atılmış olarak
    assert "4.5 Madde 11: Kesin ifadeler" in guide and "4.6 Madde 8 ve madde 12" in guide
    assert guide.index("4.4 A: Anahtar yanlış") < guide.index("4.5 Madde 11: Kesin ifadeler") \
        < guide.index("4.6 Madde 8 ve madde 12") < guide.index("5. Diğer ölçütler")
    assert any(str(c).startswith("- Kökteki fiil ya da kalıp düzeyi yükseltmez.") for c in guide)

    # Bölüm 4 tablosu değişmedi: "Yazım maddeleri" sayfası önceki sürümle aynı
    skip = tuple(n for n in load_workbook(a).sheetnames if n != SHEET_FLAWS)
    assert sheets_digest(a, skip=skip) == FLAW_SHEET_DIGEST_2026_12_14


# --- Teslim kaydının biçim denetimi ---------------------------------------------------------------


def test_intake_compares_with_distributed_file(workspace):
    a, _ = run_export(workspace, GUIDE_FILE, "dagit")
    filled = workspace / "teslim.xlsx"
    wb = load_workbook(a)
    sheet = wb[SHEET_QUESTIONS]
    header = [c.value for c in sheet[1]]
    sheet.cell(3, header.index("Bloom düzeyi") + 1).value = "Anlama"
    wb.save(filled)
    set_application(filled, "Microsoft Excel")
    assert intake.check_format(filled, a, intake.FILL_SPECS["puanlama"]) == []  # dört sütunlu sayfa da aynen karşılaştırılır

    changed = workspace / "degismis.xlsx"
    wb = load_workbook(filled)
    wb[SHEET_FLAWS]["D2"] = "99"
    wb.save(changed)
    set_application(changed, "Microsoft Excel")
    assert intake.check_format(changed, a, intake.FILL_SPECS["puanlama"]) == \
        ['"Yazım maddeleri" sayfası D2: dağıtılan "14, 12", teslim edilen "99".']

    # v1 ile dağıtılmış dosyaya karşı v2 dosyası: Yönerge ve Yazım maddeleri farkları yakalanır
    old, _ = run_export(workspace, GUIDE_FILE_V1, "eski")
    copy = set_application(shutil.copy(a, workspace / "v2-kopya.xlsx"), "Microsoft Excel")
    warnings = intake.check_format(copy, old, intake.FILL_SPECS["puanlama"])
    assert any('"Yönerge" sayfası' in w for w in warnings) and any('"Yazım maddeleri" sayfası' in w for w in warnings)


# --- Deneme raporu: madde adları anahtardaki yönergeden ----------------------------------------------


def test_trial_report_uses_guide_recorded_in_key():
    assert tr.guide_for_key({"guide": {"file": GUIDE_FILE_V1.name}}) == GUIDE_FILE_V1
    assert tr.guide_for_key({}) == GUIDE_FILE
    assert tr.guide_for_key({"guide": {"file": "olmayan.md"}}) == GUIDE_FILE
    assert tr.flaw_names(GUIDE_FILE_V1)[2] == "Akılcı olmayan çeldiriciler"
    assert tr.flaw_names(GUIDE_FILE)[2] == "Akla yatkın olmayan çeldirici"


# --- Dondurma (2026-12-29) ------------------------------------------------------------------------


def test_guide_v2_is_frozen():
    message = "Yönerge v2 donduruldu (git etiketi yonerge-v2) ve değiştirilmez."
    assert guide_freeze.guide_sha256() == guide_freeze.GUIDE_SHA256, message
    assert guide_freeze.guide_sheets_sha256() == guide_freeze.GUIDE_SHEETS_SHA256, message


def test_frozen_sheets_are_the_ones_raters_get(workspace):
    a, key = run_export(workspace, GUIDE_FILE, "dondurma")
    assert guide_freeze.cells_sha256(guide_freeze.sheet_cells(a)) == guide_freeze.GUIDE_SHEETS_SHA256
    assert json.loads(key.read_text(encoding="utf-8"))["guide"]["sha256"] == guide_freeze.GUIDE_SHA256


def test_hashes_do_not_depend_on_line_endings(tmp_path):
    copy = tmp_path / GUIDE_FILE.name
    copy.write_bytes(GUIDE_FILE.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    assert guide_freeze.guide_sha256(copy) == guide_freeze.GUIDE_SHA256
    assert guide_freeze.guide_sheets_sha256(copy) == guide_freeze.GUIDE_SHEETS_SHA256


@pytest.fixture
def changed_default(tmp_path, monkeypatch):
    """Varsayılan yönergenin Bölüm 4 tablosu değiştirilmiş kopyası varsayılan yerine geçer; asıl dosyaya dokunulmaz."""
    copy = tmp_path / GUIDE_FILE.name
    text = GUIDE_FILE.read_text(encoding="utf-8")
    assert text.count("| 19 | Olumsuz kök |") == 1
    copy.write_text(text.replace("| 19 | Olumsuz kök |", "| 19 | Olumsuz soru |"), encoding="utf-8")
    monkeypatch.setattr(guide_freeze, "GUIDE_FILE", copy)
    return copy


def test_changed_default_guide_stops_export_and_teacher_file(workspace, changed_default):
    assert guide_freeze.guide_sheets_sha256(changed_default) != guide_freeze.GUIDE_SHEETS_SHA256
    with pytest.raises(ExportError, match="dondurulmuş hâlinden farklı"):
        run_export(workspace, changed_default, "yok")
    with pytest.raises(ExportError, match="dondurulmuş hâlinden farklı"):
        subset.teacher_guide({}, changed_default)
    assert not (workspace / "yok").exists() and not (workspace / "yok-anahtar").exists()


def test_changed_sheet_code_stops_export(workspace, monkeypatch):
    # Yönerge aynı, sayfayı üreten kod değişmiş
    monkeypatch.setattr(export_module, "HALADYNA_HEADER", "Başka başlık")
    with pytest.raises(ExportError, match="sayfası dondurulmuş hâlinden farklı"):
        run_export(workspace, GUIDE_FILE, "yok")
    assert not (workspace / "yok").exists()


def test_freeze_command(capsys, monkeypatch):
    assert guide_freeze.main() == 0
    out = capsys.readouterr().out
    assert guide_freeze.GUIDE_SHA256 in out and guide_freeze.GUIDE_SHEETS_SHA256 in out and "FARKLI" not in out
    monkeypatch.setattr(guide_freeze, "GUIDE_SHA256", "0" * 64)
    assert guide_freeze.main() == 1 and "FARKLI" in capsys.readouterr().out
