"""Teslim kaydı ve dosya biçimi denetimi (evaluation/intake.py). Elle kurulmuş küçük dosyalar; ağ yok."""

import json
import re
import shutil
import zipfile

import pytest
from openpyxl import Workbook, load_workbook

from evaluation import agreement, intake
from evaluation import trial_report as tr
from evaluation.common import (
    COL_ANSWERABLE,
    COL_BLOOM,
    DATA_START_ROW,
    DESCRIPTION_LABEL,
    DISAGREEMENT_FILL_COLUMNS,
    FILL_COLUMNS,
    REPO_ROOT,
    SHEET_DISAGREEMENTS,
    SHEET_FLAWS,
    SHEET_GUIDE,
    SHEET_QUESTIONS,
    VISIBLE_COLUMNS,
)
from test_trial_report import IDS as TRIAL_IDS, RATER_A, RATER_B, book

IDS = ["S001", "S002", "S003"]
PUANLAMA = intake.FILL_SPECS["puanlama"]


def make_rater(path):
    """Dağıtılan değerlendirici dosyasının küçük bir benzeri (sayfalar export.py'deki sırayla)."""
    wb = Workbook()
    sheet = wb.active
    sheet.title = SHEET_QUESTIONS
    sheet.append(VISIBLE_COLUMNS + FILL_COLUMNS)
    sheet.append([DESCRIPTION_LABEL])
    for n, item_id in enumerate(IDS, 1):
        sheet.append([item_id, "https://youtu.be/v", "T-v", f"{item_id} sorusu nedir?", "a", "b", "c", "d", "A) a"])
    guide = wb.create_sheet(SHEET_GUIDE)
    guide["A1"] = "Yönerge dosyası: degerlendirme-yonergesi-v1.md"
    guide["A2"] = "Bloom düzeyini seçin."
    flaws = wb.create_sheet(SHEET_FLAWS)
    flaws.append(["Madde", "Ad", "Kısa açıklama"])
    flaws.append([1, "Belirsiz", "Kök belirsiz."])
    transcript = wb.create_sheet("T-v")
    transcript.append(["Zaman", "Metin"])
    transcript.append(["0:05", "merhaba arkadaşlar"])
    wb.save(path)
    return path


def set_application(path, value):
    """docProps/app.xml içindeki Application değerini değiştirir (testte Excel yok)."""
    with zipfile.ZipFile(path) as archive:
        items = [(info, archive.read(info.filename)) for info in archive.infolist()]
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for info, data in items:
            if info.filename == "docProps/app.xml":
                data = re.sub(rb"<Application>.*?</Application>", f"<Application>{value}</Application>".encode(), data)
            archive.writestr(info, data)
    return path


def edited(source, target, change, application="Microsoft Excel"):
    """Kopyayı openpyxl ile değiştirip kaydeder; sonra Application değerini verilen değere çevirir."""
    wb = load_workbook(source)
    change(wb)
    wb.save(target)
    return set_application(target, application) if application is not None else target


def fill_all(wb):
    sheet = wb[SHEET_QUESTIONS]
    header = [c.value for c in sheet[1]]
    for row in range(DATA_START_ROW, sheet.max_row + 1):
        sheet.cell(row, header.index(COL_BLOOM) + 1).value = "Anlama"
        sheet.cell(row, header.index(COL_ANSWERABLE) + 1).value = 4


@pytest.fixture
def dist(tmp_path):
    return make_rater(tmp_path / "dagitilan-A.xlsx")


# --- Biçim denetimi -------------------------------------------------------------------------------


def test_same_file_no_warnings(dist, tmp_path):
    copy = set_application(shutil.copy(dist, tmp_path / "teslim.xlsx"), "Microsoft Excel")
    assert intake.check_format(copy, dist, PUANLAMA) == []


def test_only_fill_columns_changed_no_warning(dist, tmp_path):
    submitted = edited(dist, tmp_path / "teslim.xlsx", fill_all)
    assert intake.check_format(submitted, dist, PUANLAMA) == []


def test_missing_and_renamed_sheet(dist, tmp_path):
    def change(wb):
        del wb[SHEET_GUIDE]
        wb[SHEET_FLAWS].title = "Yazım Hataları"

    warnings = intake.check_format(edited(dist, tmp_path / "teslim.xlsx", change), dist, PUANLAMA)
    assert 'Eksik sayfa: "Yönerge".' in warnings and 'Eksik sayfa: "Yazım maddeleri".' in warnings
    assert any('Fazla sayfa' in w and '"Yazım Hataları"' in w for w in warnings)


def test_question_order_changed(dist, tmp_path):
    def change(wb):
        sheet = wb[SHEET_QUESTIONS]
        first = [c.value for c in sheet[DATA_START_ROW]]
        second = [c.value for c in sheet[DATA_START_ROW + 1]]
        for column, value in enumerate(second, 1):
            sheet.cell(DATA_START_ROW, column).value = value
        for column, value in enumerate(first, 1):
            sheet.cell(DATA_START_ROW + 1, column).value = value

    warnings = intake.check_format(edited(dist, tmp_path / "teslim.xlsx", change), dist, PUANLAMA)
    assert any("soru kimlikleri ya da sırası farklı (aynı kimlikler, başka sıra)" in w for w in warnings)
    assert any('"Sorular" sayfası A3: dağıtılan "S001", teslim edilen "S002"' in w for w in warnings)


def test_question_text_changed(dist, tmp_path):
    def change(wb):
        wb[SHEET_QUESTIONS]["D4"] = "Değiştirilmiş soru metni?"

    warnings = intake.check_format(edited(dist, tmp_path / "teslim.xlsx", change), dist, PUANLAMA)
    assert warnings == ['"Sorular" sayfası D4: dağıtılan "S002 sorusu nedir?", teslim edilen "Değiştirilmiş soru metni?".']


def test_guide_and_transcript_cells_checked(dist, tmp_path):
    def change(wb):
        wb[SHEET_GUIDE]["A2"] = "Başka bir kural."
        wb["T-v"]["B2"] = "merhaba"

    warnings = intake.check_format(edited(dist, tmp_path / "teslim.xlsx", change), dist, PUANLAMA)
    assert len(warnings) == 2 and '"Yönerge" sayfası A2' in warnings[0] and '"T-v" sayfası B2' in warnings[1]


def test_many_differences_are_summarised(dist, tmp_path):
    def change(wb):
        sheet = wb["T-v"]
        for row in range(3, 3 + 14):
            sheet.cell(row, 2).value = f"fazla satır {row}"

    warnings = intake.check_format(edited(dist, tmp_path / "teslim.xlsx", change), dist, PUANLAMA)
    assert len(warnings) == intake.MAX_CELL_REPORTS + 1
    assert warnings[-1] == '"T-v" sayfasında 4 hücre farkı daha var (toplam 14).'


@pytest.mark.parametrize("value, expected", [
    (None, 'Dosya Excel dışında bir programla kaydedilmiş: Application = "Microsoft Excel Compatible / Openpyxl'),
    ("LibreOffice/7.6.4.1$Windows_X86_64", 'Application = "LibreOffice/7.6.4.1$Windows_X86_64"'),
    ("", "Application değeri boş"),
])
def test_non_excel_program_warns(dist, tmp_path, value, expected):
    submitted = edited(dist, tmp_path / "teslim.xlsx", fill_all, application=value)
    warnings = intake.check_format(submitted, dist, PUANLAMA)
    assert len(warnings) == 1 and expected in warnings[0]


def test_excel_values_accepted(dist, tmp_path):
    for value in ("Microsoft Excel", "Microsoft Macintosh Excel"):
        submitted = edited(dist, tmp_path / "teslim.xlsx", fill_all, application=value)
        assert intake.check_format(submitted, dist, PUANLAMA) == []


def test_disagreement_list_fill_columns(dist, tmp_path):
    rows = [{"id": "S001", "field": "Bloom düzeyi", "a": "Anlama", "b": "Uygulama"}]
    listed = tmp_path / "anlasmazliklar.xlsx"
    agreement.write_disagreements(listed, rows, dist)
    header = [c.value for c in load_workbook(listed)[SHEET_DISAGREEMENTS][1]]
    assert header[-4:] == DISAGREEMENT_FILL_COLUMNS == ["Ortak karar", "Gerekçe A", "Gerekçe B", "Yönerge için not"]

    def decide(wb):
        sheet = wb[SHEET_DISAGREEMENTS]
        for offset, value in enumerate(["Anlama", "gerekçe a", "gerekçe b", "not"]):
            sheet.cell(2, 7 + offset).value = value

    fill = intake.FILL_SPECS["tartisma"]
    assert intake.check_format(edited(listed, tmp_path / "karar.xlsx", decide), listed, fill) == []

    def overwrite(wb):
        wb[SHEET_DISAGREEMENTS]["E2"] = "Uygulama"  # önceden dolu A puanı değiştirilemez

    warnings = intake.check_format(edited(listed, tmp_path / "bozuk.xlsx", overwrite), listed, fill)
    assert warnings == ['"Anlaşmazlıklar" sayfası E2: dağıtılan "Anlama", teslim edilen "Uygulama".']


def test_check_format_does_not_modify_files(dist, tmp_path):
    submitted = edited(dist, tmp_path / "teslim.xlsx", fill_all, application=None)
    before = (intake.sha256(submitted), intake.sha256(dist))
    intake.check_format(submitted, dist, PUANLAMA)
    assert (intake.sha256(submitted), intake.sha256(dist)) == before


# --- Teslim kaydı ---------------------------------------------------------------------------------


def rows_of(registry):
    return json.loads(registry.read_text(encoding="utf-8"))["satirlar"]


def test_distribute_submit_resubmit_only_append(dist, tmp_path):
    registry = tmp_path / "kayit" / "teslim-kaydi.json"
    intake.distribute(dist, "A", "puanlama", registry)
    assert intake.distribute(dist, "A", "puanlama", registry)["zaten_kayitli"]  # aynı dağıtım yeniden eklenmez
    first = edited(dist, tmp_path / "teslim-1.xlsx", fill_all, application=None)
    row = intake.submit(first, dist, "A", "puanlama", registry)
    assert row["dagitilan_sha256"] == intake.sha256(dist) and row["sha256"] == intake.sha256(first)
    assert row["dosya"] == "teslim-1.xlsx" and len(row["uyarilar"]) == 1 and row["tarih"]
    before = rows_of(registry)
    second = edited(dist, tmp_path / "teslim-2.xlsx", fill_all)
    intake.submit(second, dist, "A", "puanlama", registry)
    after = rows_of(registry)
    assert len(before) == 2 and len(after) == 3 and after[:2] == before  # eski satırlar aynen
    assert [r["islem"] for r in after] == ["dagit", "teslim", "teslim"] and after[2]["uyarilar"] == []


def test_submit_without_distribution_fails(dist, tmp_path):
    registry = tmp_path / "teslim-kaydi.json"
    with pytest.raises(intake.IntakeError, match="dağıtılmış olarak yok"):
        intake.submit(dist, dist, "A", "puanlama", registry)
    assert not registry.exists()
    intake.distribute(dist, "A", "puanlama", registry)
    with pytest.raises(intake.IntakeError, match="puanlama / B için dağıtılmış olarak yok"):
        intake.submit(dist, dist, "B", "puanlama", registry)
    with pytest.raises(intake.IntakeError, match="tartisma / A için"):
        intake.submit(dist, dist, "A", "tartisma", registry)
    assert len(rows_of(registry)) == 1


def test_registry_inside_repo_refused(dist):
    registry = REPO_ROOT / "teslim-kaydi-test.json"
    for call in (lambda: intake.distribute(dist, "A", "puanlama", registry),
                 lambda: intake.submit(dist, dist, "A", "puanlama", registry),
                 lambda: intake.verify_registered(dist, registry, "puanlama")):
        with pytest.raises(intake.IntakeError, match="depo içinde olamaz"):
            call()
    assert not registry.exists()


@pytest.mark.parametrize("content", ["{bozuk", json.dumps({"satirlar": "liste değil"}), json.dumps([1, 2])])
def test_corrupt_registry_not_overwritten(dist, tmp_path, content):
    registry = tmp_path / "teslim-kaydi.json"
    registry.write_text(content, encoding="utf-8")
    with pytest.raises(intake.IntakeError, match="bozuk"):
        intake.distribute(dist, "A", "puanlama", registry)
    with pytest.raises(intake.IntakeError, match="bozuk"):
        intake.submit(dist, dist, "A", "puanlama", registry)
    assert registry.read_text(encoding="utf-8") == content
    assert intake.main(["goster", "--kayit", str(registry)]) == 1


def test_verify_registered(dist, tmp_path):
    registry = tmp_path / "teslim-kaydi.json"
    intake.distribute(dist, "A", "puanlama", registry)
    clean = edited(dist, tmp_path / "temiz.xlsx", fill_all)
    warned = edited(dist, tmp_path / "uyarili.xlsx", fill_all, application=None)
    intake.submit(clean, dist, "A", "puanlama", registry)
    intake.submit(warned, dist, "A", "puanlama", registry)
    intake.verify_registered(clean, registry, "puanlama")  # geçer
    with pytest.raises(intake.IntakeError, match="biçim denetiminde 1 uyarı var; dosya analize alınmaz"):
        intake.verify_registered(warned, registry, "puanlama")
    with pytest.raises(intake.IntakeError, match="teslim edilmiş bir dosya olarak yok"):
        intake.verify_registered(dist, registry, "puanlama")  # yalnızca dağıtıldı, teslim değil
    with pytest.raises(intake.IntakeError, match="ortak türünde"):
        intake.verify_registered(clean, registry, "ortak")
    with pytest.raises(intake.IntakeError, match="bulunamadı"):
        intake.verify_registered(clean, tmp_path / "yok.json", "puanlama")


def test_cli_commands(dist, tmp_path, capsys):
    registry = tmp_path / "teslim-kaydi.json"
    assert intake.main(["dagit", "--dosya", str(dist), "--degerlendirici", "A", "--tur", "puanlama", "--kayit", str(registry)]) == 0
    warned = edited(dist, tmp_path / "teslim.xlsx", fill_all, application=None)
    assert intake.main(["teslim", "--dosya", str(warned), "--dagitilan", str(dist), "--degerlendirici", "A",
                        "--tur", "puanlama", "--kayit", str(registry)]) == 0
    out = capsys.readouterr().out
    assert "UYARI: biçim denetiminde 1 fark bulundu" in out and intake.NOT_FOR_ANALYSIS in out
    assert len(rows_of(registry)) == 2  # uyarı olsa da kayıt yazıldı
    assert intake.main(["goster", "--kayit", str(registry)]) == 0
    shown = capsys.readouterr().out
    assert "| 1 | dagit |" in shown and "| 2 | teslim |" in shown and "2. satırın uyarıları:" in shown


# --- Analiz betikleri -----------------------------------------------------------------------------


@pytest.fixture
def trial_files(tmp_path):
    key = {"questions": {i: {"video_id": "v", "condition": "rag", "bloom_target": "Yaratma"} for i in TRIAL_IDS}}
    key_path = tmp_path / "anahtar.json"
    key_path.write_text(json.dumps(key), encoding="utf-8")
    return book(tmp_path / "A.xlsx", RATER_A), book(tmp_path / "B.xlsx", RATER_B), key_path


def test_scripts_without_registry_unchanged(trial_files, tmp_path, capsys):
    a, b, key = trial_files
    tr.run(a, b, key, tmp_path / "eski")
    assert tr.main(["--a", str(a), "--b", str(b), "--anahtar", str(key), "--cikti", str(tmp_path / "yeni")]) == 0
    assert intake.NO_REGISTRY_WARNING in capsys.readouterr().out  # uyarı yalnızca ekranda
    old = (tmp_path / "eski" / tr.REPORT_FILE).read_text(encoding="utf-8")
    assert (tmp_path / "yeni" / tr.REPORT_FILE).read_text(encoding="utf-8") == old
    assert "teslim kaydı" not in old


def test_scripts_with_registry(trial_files, tmp_path, capsys):
    a, b, key = trial_files
    registry = tmp_path / "teslim-kaydi.json"
    base = ["--a", str(a), "--b", str(b), "--anahtar", str(key)]
    # Kayıtta olmayan dosyalar: hiçbir çıktı yazılmadan durur
    registry.write_text(json.dumps({"surum": 1, "satirlar": []}), encoding="utf-8")
    assert tr.main([*base, "--cikti", str(tmp_path / "r1"), "--teslim-kaydi", str(registry)]) == 1
    assert "teslim edilmiş bir dosya olarak yok" in capsys.readouterr().out and not (tmp_path / "r1").exists()
    with pytest.raises(SystemExit):
        agreement.main([*base, "--cikti", str(tmp_path / "u1"), "--teslim-kaydi", str(registry)])
    assert not (tmp_path / "u1").exists()
    # Uyarısız teslim satırı: rapor kayıtsız çalıştırmayla aynı
    for path, rater in ((a, "A"), (b, "B")):
        set_application(path, "Microsoft Excel")
        intake.distribute(path, rater, "puanlama", registry)
        intake.submit(path, path, rater, "puanlama", registry)
    assert tr.main([*base, "--cikti", str(tmp_path / "r2"), "--teslim-kaydi", str(registry)]) == 0
    assert intake.NO_REGISTRY_WARNING not in capsys.readouterr().out
    tr.run(a, b, key, tmp_path / "r3")
    assert (tmp_path / "r2" / tr.REPORT_FILE).read_text(encoding="utf-8") == (tmp_path / "r3" / tr.REPORT_FILE).read_text(encoding="utf-8")


def test_check_inputs_without_registry_prints_one_line(capsys):
    intake.check_inputs(None, [])
    assert capsys.readouterr().out == intake.NO_REGISTRY_WARNING + "\n"
