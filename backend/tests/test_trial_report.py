"""Deneme etiketlemesi raporu (evaluation/trial_report.py). Elle kurulmuş sahte etiketler; ağ yok."""

import hashlib
import json

import pytest
from openpyxl import Workbook, load_workbook

from evaluation import agreement
from evaluation import trial_report as tr
from evaluation.common import (
    BLOOM_LEVELS,
    COL_ANSWERABLE,
    COL_ASR,
    COL_BLOOM,
    COL_ERRORS,
    COL_FLAWS,
    COL_GROUNDED,
    COL_ID,
    COL_NOTE,
    COL_QUESTION,
    FILL_COLUMNS,
    REPO_ROOT,
    SHEET_QUESTIONS,
    InsideRepoError,
)
from evaluation.labels import read_labels
from evaluation.stats import gwet_ac1, kappa

IDS = [f"S{i:02d}" for i in range(1, 9)]
H, AN, UY, CO, DE, YA = BLOOM_LEVELS
# (Bloom, yazım hatası sayısı, hatalı maddeler, kaynağa dayalı, cevaplanabilirlik, tanıma hatası)
RATER_A = {
    "S01": (H, 0, "", "evet", 4, "hayır"),
    "S02": (AN, 1, "4", "evet", 4, "hayır"),
    "S03": (AN, 1, "A", "hayır", 1, "hayır"),
    "S04": (AN, 1, "11", "evet", 4, "hayır"),
    "S05": (UY, 2, "4, A", "hayır", 1, "hayır"),
    "S06": (CO, 0, "", "evet", 4, "evet"),
    "S07": (DE, 1, "19", "evet", 4, "hayır"),
    "S08": (YA, 0, "", "evet", 4, "hayır"),
}
RATER_B = {
    "S01": (H, 0, "", "evet", 4, "hayır"),
    "S02": (UY, 2, "4, 11", "evet", 4, "hayır"),
    "S03": (UY, 1, "a", "hayır", 1, "hayır"),
    "S04": (AN, 0, "", "evet", 4, "hayır"),
    "S05": (AN, 1, "4", "evet", 4, "hayır"),
    "S06": (DE, 0, "", "evet", 4, "hayır"),
    "S07": (DE, 1, "19", "evet", 4, "hayır"),
    "S08": (YA, 1, "A", "hayır", 1, "hayır"),
}


def book(path, rows):
    wb = Workbook()
    sheet = wb.active
    sheet.title = SHEET_QUESTIONS
    sheet.append([COL_ID, COL_QUESTION, *FILL_COLUMNS])
    for item_id, (bloom, errors, flaws, grounded, answerable, asr) in rows.items():
        values = {COL_BLOOM: bloom, COL_ERRORS: errors, COL_FLAWS: flaws, COL_GROUNDED: grounded,
                  COL_ANSWERABLE: answerable, COL_ASR: asr, COL_NOTE: None}
        sheet.append([item_id, f"{item_id} sorusu nedir?", *[values[c] for c in FILL_COLUMNS]])
    wb.save(path)
    return path


@pytest.fixture
def files(tmp_path):
    # Anahtardaki koşul ve modelin istediği düzey rapora girmemeli
    key = {"questions": {i: {"video_id": "v", "condition": "rag" if n % 2 else "full", "bloom_target": "Yaratma"}
                         for n, i in enumerate(IDS)}}
    key_path = tmp_path / "anahtar.json"
    key_path.write_text(json.dumps(key), encoding="utf-8")
    return tmp_path, book(tmp_path / "A.xlsx", RATER_A), book(tmp_path / "B.xlsx", RATER_B), key_path


def column(rows, index):
    return [rows[i][index] for i in IDS]


def test_criteria_ranking_and_lowest(files):
    tmp_path, a, b, key = files
    result = tr.build(a, b, key)
    by_field = {r["field"]: r for r in result["criteria"]}
    assert by_field["bloom"]["raw"]["k"] == 4 and by_field["bloom"]["n"] == 8
    assert by_field["acceptable"]["raw"]["k"] == 5
    assert by_field["asr_error"]["raw"]["k"] == 7
    # Ham uyuma göre küçükten büyüğe; eşitlikte agreement.KAPPAS sırası
    assert result["ranking"]["order"] == ["bloom", "acceptable", "grounded", "answerable", "key_wrong", "asr_error"]
    assert result["ranking"]["lowest_raw"] == "bloom"
    # Tanıma hatası: ham uyum en yüksek ama kappa en düşük (B hep "hayır")
    assert result["ranking"]["lowest_kappa"] == "asr_error"
    assert by_field["asr_error"]["plain"]["kappa"] == pytest.approx(0.0)
    expected = kappa(column(RATER_A, 0), column(RATER_B, 0), BLOOM_LEVELS)
    assert by_field["bloom"]["plain"]["kappa"] == pytest.approx(expected["kappa"])
    assert by_field["bloom"]["weighted"]["kappa"] == pytest.approx(
        kappa(column(RATER_A, 0), column(RATER_B, 0), BLOOM_LEVELS, weighted=True)["kappa"])
    answer = by_field["answerable"]
    assert answer["plain"]["kappa"] == pytest.approx(kappa(column(RATER_A, 4), column(RATER_B, 4), [1, 2, 3, 4, 5])["kappa"])
    assert answer["weighted"] is not None and by_field["grounded"]["weighted"] is None
    report = tr.render(result)
    assert "En düşük ham uyumlu ölçüt: **Bloom düzeyi**" in report
    assert "En düşük kappalı ölçüt: **Tanıma hatası kaynaklı**" in report and "İkisi farklı" in report


def test_ranking_same_criterion():
    def row(field, rate, k):
        return {"field": field, "name": field, "raw": {"rate": rate}, "plain": {"kappa": k}, "weighted": None}

    result = tr.ranking([row("x", 0.9, 0.8), row("y", 0.5, 0.1), row("z", 0.7, None)])
    assert result == {"order": ["y", "z", "x"], "lowest_raw": "y", "lowest_kappa": "y"}


def test_bloom_crosstab_and_confused_pairs(files):
    tmp_path, a, b, key = files
    bloom = tr.build(a, b, key)["bloom"]
    assert bloom["matrix"][AN][UY] == 2 and bloom["matrix"][UY][AN] == 1 and bloom["matrix"][CO][DE] == 1
    assert bloom["matrix"][H][H] == 1 and sum(sum(r.values()) for r in bloom["matrix"].values()) == 8
    assert [(p["levels"], p["count"]) for p in bloom["confused"]] == [((AN, UY), 3), ((CO, DE), 1)]
    report = tr.render(tr.build(a, b, key))
    assert "- Anlama ↔ Uygulama: 3 soru" in report


def test_answerable_crosstab_hand_labels():
    # Elle: köşegende 1-1 (1), 4-4 (2), 5-5 (1); ayrışma 4/5 (A 4 B 5: 1, A 5 B 4: 2), 2/3 (A 2 B 3: 1);
    # q8'de A geçersiz (None), q9 yalnızca A'da: ikisi de sayılmaz
    pairs = {"q1": (1, 1), "q2": (4, 4), "q3": (4, 4), "q4": (5, 5), "q5": (4, 5), "q6": (5, 4), "q7": (5, 4),
             "q8": (None, 3), "q10": (2, 3)}
    a = {i: tr.Label(answerable=x) for i, (x, _) in pairs.items()}
    b = {i: tr.Label(answerable=y) for i, (_, y) in pairs.items()}
    a["q9"] = tr.Label(answerable=2)
    ids = sorted([*pairs, "q9"])
    result = tr.answerable_crosstab(a, b, ids)
    m = result["matrix"]
    assert [m[x][x] for x in tr.ANSWERABLE_SCORES] == [1, 0, 0, 2, 1]
    assert m[4][5] == 1 and m[5][4] == 2 and m[2][3] == 1
    assert sum(sum(r.values()) for r in m.values()) == 8  # q8 ve q9 sayılmadı
    assert sum(m[x][3] for x in tr.ANSWERABLE_SCORES) == 1  # q8'deki B=3 tabloya girmedi
    assert result["disagreements"] == 4
    assert [(p["scores"], p["count"], p["a_b"], p["b_a"]) for p in result["all_pairs"]] == [((4, 5), 3, 1, 2), ((2, 3), 1, 1, 0)]
    assert result["confused"] == result["all_pairs"][:tr.CONFUSED_PAIRS]


def test_answerable_section_in_report(files):
    tmp_path, a, b, key = files
    result = tr.build(a, b, key)
    # Fixture: S05 (A 1 / B 4) ve S08 (A 4 / B 1) ayrışıyor
    assert result["answerable"]["disagreements"] == 2
    assert result["answerable"]["matrix"][4][4] == 5 and result["answerable"]["matrix"][1][1] == 1
    report = tr.render(result)
    assert "### Cevaplanabilirlikte ayrışmanın yönü" in report
    # Bloom bölümünün hemen arkasında, yazım maddeleri bölümünden önce
    assert report.index("### Bloom düzeyinde ayrışmanın yönü") < report.index("### Cevaplanabilirlikte ayrışmanın yönü") \
        < report.index("## Yazım maddeleri bazında ayrışma")
    assert "| A \\ B | 1 | 2 | 3 | 4 | 5 |" in report
    assert "Ayrışan soru: 2." in report and "- 1 ↔ 4: 2 soru (A 1 / B 4: 1; A 4 / B 1: 1)" in report


def test_flaw_counts_include_key_wrong(files):
    tmp_path, a, b, key = files
    flaws = tr.build(a, b, key)["flaws"]
    items = {r["item"]: r for r in flaws["items"]}
    assert flaws["compared"] == 8
    assert (items["4"]["only_a"], items["4"]["only_b"], items["4"]["both"]) == (0, 0, 2)
    assert (items["11"]["only_a"], items["11"]["only_b"], items["11"]["both"]) == (1, 1, 0)
    assert (items["19"]["only_a"], items["19"]["only_b"], items["19"]["both"]) == (0, 0, 1)
    assert (items["A"]["only_a"], items["A"]["only_b"], items["A"]["both"]) == (1, 1, 1)  # "a" küçük harf de sayıldı
    assert items["A"]["name"] == "Anahtar yanlış" and items["4"]["name"] == "En uzun seçenek doğru"
    assert [r["item"] for r in flaws["items"]][:2] == ["11", "A"]  # ayrışmaya göre çoktan aza; eşitlikte madde sırası
    assert [r["item"] for r in flaws["candidates"]] == ["11", "A"]  # yalnızca ayrışılan maddeler
    assert len(flaws["items"]) == 20


def test_acceptability_primary_and_flaws_only(files):
    tmp_path, a, b, key = files
    primary, extra = tr.build(a, b, key)["acceptability"]
    assert (primary["a"]["k"], primary["a"]["n"], primary["b"]["k"]) == (6, 8, 5)
    assert (primary["agree"], primary["disagree"]) == (5, 3)
    assert (extra["a"]["k"], extra["b"]["k"]) == (8, 7) and (extra["agree"], extra["disagree"]) == (7, 1)
    assert primary["a"]["rate"] == pytest.approx(0.75) and extra["b"]["rate"] == pytest.approx(7 / 8)


def test_parse_sessions_example_and_midnight():
    sessions = tr.parse_sessions("14:00-15:10/35; 20:30-21:25/34")
    assert [(s["minutes"], s["questions"]) for s in sessions] == [(70, 35), (55, 34)]
    t = tr.timing(sessions, 69)
    assert (t["minutes"], t["questions"], t["warning"]) == (125, 69, None)
    assert t["per_question"] == pytest.approx(125 / 69)
    assert tr.parse_sessions("23:40-00:30/20")[0]["minutes"] == 50  # gece yarısını geçen oturum
    assert tr.parse_sessions(" 9:05 - 9:45 / 10 ;")[0]["minutes"] == 40


@pytest.mark.parametrize("text", ["14:00-15:10", "14:00-15:10/35, 16:00-17:00/30", "25:00-26:00/3", "14:00-14:00/5",
                                  "14:00-15:00/0", ""])
def test_parse_sessions_bad_format(text):
    with pytest.raises(tr.TrialReportError) as exc:
        tr.parse_sessions(text)
    assert "SS:DD" in str(exc.value) or "saat" in str(exc.value) or "aynı" in str(exc.value) or "en az 1" in str(exc.value)


def test_timing_warning_and_report(files):
    tmp_path, a, b, key = files
    result = tr.run(a, b, key, tmp_path / "rapor", sure_a="14:00-14:40/8", sure_b="23:50-00:10/5")
    report = (tmp_path / "rapor" / tr.REPORT_FILE).read_text(encoding="utf-8")
    assert result["timing"]["A"]["warning"] is None
    assert "(5) dosyadaki soru sayısını (8) tutmuyor" in result["timing"]["B"]["warning"]
    assert "**Uyarı (B):**" in report and "| A | 1 | 40 | 8 | 5,00 |" in report and "| B | 1 | 20 | 5 | 4,00 |" in report
    assert "İki değerlendiricinin soru başına ortalaması: 4,50 dakika." in report


def test_no_timing_and_bad_timing_cli(files, capsys):
    tmp_path, a, b, key = files
    tr.run(a, b, key, tmp_path / "rapor")
    assert "Süre bilgisi girilmedi." in (tmp_path / "rapor" / tr.REPORT_FILE).read_text(encoding="utf-8")
    code = tr.main(["--a", str(a), "--b", str(b), "--anahtar", str(key), "--cikti", str(tmp_path / "kotu"), "--sure-a", "14:00"])
    assert code == 1 and "Süre biçimi anlaşılamadı" in capsys.readouterr().out
    assert not (tmp_path / "kotu").exists()


def test_invalid_cells_listed_first_and_analysis_continues(files, capsys):
    tmp_path, a, _, key = files
    rows = dict(RATER_B)
    rows["S04"] = ("Bilgi", 0, "", "evet", 4, "hayır")  # geçersiz Bloom
    rows["S06"] = (DE, 2, "4", "evet", 4, "hayır")  # madde sayısı tutmuyor
    b = book(tmp_path / "B-hatali.xlsx", rows)
    assert tr.main(["--a", str(a), "--b", str(b), "--anahtar", str(key), "--cikti", str(tmp_path / "rapor")]) == 0
    assert "Geçersiz ya da eksik hücre: A dosyasında 0, B dosyasında 2." in capsys.readouterr().out
    report = (tmp_path / "rapor" / tr.REPORT_FILE).read_text(encoding="utf-8")
    sections = report.split("\n## ")
    assert sections[1].startswith(tr.CORRECTIONS_TITLE)
    assert "| B | 5 | Bloom düzeyi | Bilgi | geçerli Bloom düzeyi değil |" in report  # S04 satır 5
    assert "| B | 7 | Hatalı maddeler | 4 | madde sayısı (1) yazım hatası sayısıyla (2) uyuşmuyor |" in report
    assert report.index(tr.CORRECTIONS_TITLE) < report.index("Yöntem notu")
    result = tr.build(a, b, key)
    by_field = {r["field"]: r for r in result["criteria"]}
    assert by_field["bloom"]["n"] == 7  # geçersiz hücre hesaptan çıktı, kalanlarla devam
    assert not any(i in report for i in IDS)  # özet raporda kimlik yok
    corrections = [[c.value for c in r] for r in load_workbook(tmp_path / "rapor" / tr.APPENDIX_FILE)[tr.CORRECTIONS_TITLE].iter_rows()]
    assert ["B", 5, "S04", "Bloom düzeyi", "Bilgi", "geçerli Bloom düzeyi değil"] in corrections


def test_output_inside_repo_refused(files):
    tmp_path, a, b, key = files
    target = REPO_ROOT / "docs" / "bulgular" / "deneme-raporu-deneme"
    with pytest.raises(InsideRepoError, match="depo içinde olamaz"):
        tr.run(a, b, key, target)
    assert tr.main(["--a", str(a), "--b", str(b), "--anahtar", str(key), "--cikti", str(target)]) == 1
    assert not target.exists()


def test_report_and_appendix_hide_condition_and_target(files):
    tmp_path, a, b, key = files
    tr.run(a, b, key, tmp_path / "rapor", sure_a="14:00-15:00/8")
    report = (tmp_path / "rapor" / tr.REPORT_FILE).read_text(encoding="utf-8")
    wb = load_workbook(tmp_path / "rapor" / tr.APPENDIX_FILE)
    cells = [str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None]
    for text in [report, *cells]:
        assert "rag" not in text and "full" not in text
        assert "hedef" not in text.lower() and "bloom_target" not in text
    assert wb.sheetnames == ["Madde bazında ayrışma", "Bloom çapraz tablosu", "Cevaplanabilirlik çapraz tablo",
                             "Anlaşmazlıklar", tr.CORRECTIONS_TITLE]
    disagreement_rows = list(wb["Anlaşmazlıklar"].iter_rows(values_only=True))
    assert disagreement_rows[0] == (COL_ID, COL_QUESTION, "Alan", "Değerlendirici A", "Değerlendirici B")
    assert ("S02", "S02 sorusu nedir?", "Bloom düzeyi", AN, UY) in disagreement_rows  # ekte kimlik ve soru metni var
    assert report.startswith("# Deneme etiketlemesi raporu") and tr.NOTE in report


def test_flaw_names_turkish_in_report(files):
    tmp_path, a, b, key = files
    names = tr.flaw_names()
    assert len(names) == 19 and names[1] == "Belirsiz ya da anlaşılmaz bilgi" and names[19] == "Olumsuz kök"
    tr.run(a, b, key, tmp_path / "rapor")
    report = (tmp_path / "rapor" / tr.REPORT_FILE).read_text(encoding="utf-8")
    assert "| 11 | Kesin ifadeler | 1 | 1 | 0 | 2 |" in report and "| A | Anahtar yanlış | 1 | 1 | 1 | 2 |" in report
    assert "1. Madde 11 (Kesin ifadeler): 2 soruda ayrışma" in report
    assert "Longest option correct" not in report and "Absolute terms" not in report
    sheet = load_workbook(tmp_path / "rapor" / tr.APPENDIX_FILE)["Madde bazında ayrışma"]
    assert ("4", "En uzun seçenek doğru", 0, 0, 2, 0) in list(sheet.iter_rows(values_only=True))


def test_flaw_names_missing_section(tmp_path):
    guide = tmp_path / "yonerge.md"
    guide.write_text("# Yönerge\n\n## 4. Soru yazım hataları\n\n| 1 | Tek | x |\n\n## 5. Diğer\n", encoding="utf-8")
    with pytest.raises(tr.TrialReportError, match="Bölüm 4"):
        tr.flaw_names(guide)


# --- Gwet AC1 (2026-12-02) ---------------------------------------------------------------------

# Değişiklikten önceki kodla alınan değerler (kappa, aralık, ham uyum); AC1 eklenince aynı kalmalı
OLD_TRIAL = {  # alan: (ham uyum, kappa, alt, üst, ağırlıklı kappa, alt, üst)
    "bloom": (0.5, 0.3846153846, -0.0505583887, 0.819789158, 0.7288135593, 0.4736697258, 0.9839573929),
    "acceptable": (0.625, 0.1428571429, -0.5377183323, 0.823432618, None, None, None),
    "grounded": (0.75, 0.3333333333, -0.4051734721, 1.0, None, None, None),
    "answerable": (0.75, 0.3333333333, -0.4051734721, 1.0, 0.3333333333, -0.4051734721, 1.0),
    "asr_error": (0.875, 0.0, 0.0, 0.0, None, None, None),
    "key_wrong": (0.75, 0.3333333333, -0.4051734721, 1.0, None, None, None),
}
OLD_AGREEMENT = [  # (ad, oransal uyum, kappa, SE, alt, üst)
    ("Bloom düzeyi", 0.5, 0.3846153846, 0.2220315153, -0.0505583887, 0.819789158),
    ("Bloom düzeyi (doğrusal ağırlıklı)", 0.5, 0.7288135593, 0.1301778173, 0.4736697258, 0.9839573929),
    ("Kabul edilebilirlik (0-1 hata)", 0.625, 0.1428571429, 0.3472387659, -0.5377183323, 0.823432618),
    ("Kaynağa dayalılık", 0.75, 0.3333333333, 0.3767961102, -0.4051734721, 1.0),
    ("Cevaplanabilirlik (doğrusal ağırlıklı)", 0.75, 0.3333333333, 0.3767961102, -0.4051734721, 1.0),
    ("Tanıma hatası kaynaklı", 0.875, 0.0, 0.0, 0.0, 0.0),
    ("Anahtar yanlış (A)", 0.75, 0.3333333333, 0.3767961102, -0.4051734721, 1.0),
]


def _same(actual, expected):
    return (actual is None and expected is None) or actual == pytest.approx(expected, abs=1e-9)


def test_trial_report_ac1_columns_and_old_values_unchanged(files):
    tmp_path, a, b, key = files
    result = tr.build(a, b, key)
    for row in result["criteria"]:
        raw, k, lo, hi, wk, wlo, whi = OLD_TRIAL[row["field"]]
        assert _same(row["raw"]["rate"], raw)
        assert all(_same(row["plain"][f], v) for f, v in (("kappa", k), ("ci_low", lo), ("ci_high", hi)))
        if wk is None:
            assert row["weighted"] is None
        else:
            assert all(_same(row["weighted"][f], v) for f, v in (("kappa", wk), ("ci_low", wlo), ("ci_high", whi)))
        boot = row["ac1"]["bootstrap"]
        assert boot["seed"] == 20261202 and boot["replicates"] == 2000
        assert boot["ci_low"] <= row["ac1"]["ac1"] <= boot["ci_high"]
    by_field = {r["field"]: r for r in result["criteria"]}
    # Tanıma hatası: A 1 "evet", B hep "hayır" -> kappa 0, AC1 yüksek
    # pa = 7/8 ; π_evet = (1/8 + 0) / 2 = 1/16 ; pe = 2 · (1/16) · (15/16) = 30/256
    assert by_field["asr_error"]["ac1"]["ac1"] == pytest.approx((7 / 8 - 30 / 256) / (1 - 30 / 256))
    assert by_field["bloom"]["ac1"]["ac1"] == pytest.approx(gwet_ac1(column(RATER_A, 0), column(RATER_B, 0), BLOOM_LEVELS))
    # Sıralı ölçütte yalnızca ağırlıksız AC1 (cevaplanabilirlik 1-5)
    assert by_field["answerable"]["ac1"]["ac1"] == pytest.approx(
        gwet_ac1(column(RATER_A, 4), column(RATER_B, 4), [1, 2, 3, 4, 5]))
    assert tr.build(a, b, key)["criteria"] == result["criteria"]  # aynı tohum, aynı aralık
    report = tr.render(result)
    assert ("| Ölçüt | n | Ham uyum | %95 GA (Wilson) | Kappa | %95 GA | Ağırlıklı kappa | %95 GA (ağırlıklı) | Not "
            "| AC1 | AC1 %95 GA (bootstrap) |") in report
    assert "| Sıra | Ölçüt | n | Ham uyum | Kappa | AC1 |" in report
    section = report.split("## En çok ayrışılan ölçüt")[1].split("###")[0]
    assert tr.AC1_SENTENCE in section and "tohum 20261202" in report


def test_agreement_old_values_unchanged_and_ac1_rows(files):
    tmp_path, a, b, key = files
    la, _ = read_labels(a, IDS)
    lb, _ = read_labels(b, IDS)
    kappas = agreement.compute_kappas(la, lb, IDS)
    for row, (name, agree, k, se, lo, hi) in zip(kappas, OLD_AGREEMENT, strict=True):
        assert row["name"] == name
        assert all(_same(row[f], v) for f, v in (("agreement", agree), ("kappa", k), ("se", se), ("ci_low", lo), ("ci_high", hi)))
    ac1 = agreement.ac1_rows(kappas, la, lb, IDS)
    # Bloom: ağırlıksız satırda; ağırlıklı Bloom satırında yok. Cevaplanabilirlik: tek (ağırlıklı) satırında, ağırlıksız AC1
    assert [x is not None for x in ac1] == [True, False, True, True, True, True, True]
    assert ac1[4]["ac1"] == pytest.approx(gwet_ac1(column(RATER_A, 4), column(RATER_B, 4), [1, 2, 3, 4, 5]))
    report = agreement.render_report([{**k, "ac1": x} for k, x in zip(kappas, ac1)], [], [], 0.05)
    assert "| Alan | n | Çıkarılan | Oransal uyum | Kappa | SE | %95 GA | Not | AC1 | AC1 %95 GA (bootstrap) |" in report
    assert "| — | — |" in report and "Gwet (2008)" in report
    # AC1 yoksa rapor eskisi gibi
    assert "AC1" not in agreement.render_report(kappas, [], [], 0.05)


# --- Hedef düzey ile uzlaşılan düzey (--ortak-bloom, 2026-12-12) ---------------------------------
# Fixture'da Bloom'da ayrışan sorular: S02 (An/Uy), S03 (An/Uy), S05 (Uy/An), S06 (Co/De).
JOINT = {"S02": AN, "S03": H, "S05": UY, "S06": CO}
TARGETS = {"S01": UY, "S02": AN, "S03": CO, "S04": H, "S05": UY, "S06": DE, "S07": DE, "S08": YA}


@pytest.fixture
def target_files(files):
    tmp_path, a, b, _ = files
    key = {"questions": {i: {"video_id": "v", "condition": "rag" if n % 2 else "full", "bloom_target": TARGETS[i]}
                         for n, i in enumerate(IDS)},
           "unproduced": [{"video_id": "v", "condition": "rag", "bloom_target": H, "outcome": "invalid"},
                          {"video_id": "v", "condition": "full", "bloom_target": YA, "outcome": "invalid"}]}
    key_path = tmp_path / "anahtar-hedef.json"
    key_path.write_text(json.dumps(key), encoding="utf-8")
    return tmp_path, a, b, key_path


def joint_file(tmp_path, decisions, name="ortak-bloom.json"):
    path = tmp_path / name
    path.write_text(json.dumps({"kaynak": "deneme", "bloom": decisions}, ensure_ascii=False), encoding="utf-8")
    return path


def test_agreed_level_and_target_summary(target_files):
    tmp_path, a, b, key = target_files
    joint = joint_file(tmp_path, JOINT)
    labels_a, _ = read_labels(a, IDS)
    labels_b, _ = read_labels(b, IDS)
    agreed = tr.agreed_bloom(labels_a, labels_b, IDS, JOINT)
    # Aynıysa değerlendiricilerin düzeyi, ayrıştıysa ortak karar
    assert agreed == {"S01": H, "S02": AN, "S03": H, "S04": AN, "S05": UY, "S06": CO, "S07": DE, "S08": YA}
    target = tr.build(a, b, key, joint_bloom=joint)["target"]
    m = target["matrix"]
    assert m[UY][H] == 1 and m[AN][AN] == 1 and m[CO][H] == 1 and m[H][AN] == 1
    assert m[UY][UY] == 1 and m[DE][CO] == 1 and m[DE][DE] == 1 and m[YA][YA] == 1
    assert m[H][tr.UNPRODUCED_COLUMN] == 1 and m[YA][tr.UNPRODUCED_COLUMN] == 1
    assert sum(sum(r.values()) for r in m.values()) == 10
    # İki payda: üretilen 8 soru, bütün 10 konu (üretilemeyen uyumsuz)
    assert (target["produced"]["k"], target["produced"]["n"]) == (4, 8)
    assert (target["all_topics"]["k"], target["all_topics"]["n"]) == (4, 10)
    # Üst düzey hedef (Uy, Ç, De, Ya): S01, S03, S05, S06, S07, S08 -> Hatırlama/Anlama: S01, S03
    assert (target["upper_total"], target["upper_to_lower"]) == (6, 2)
    assert (target["lower"], target["same"], target["higher"]) == (3, 4, 1)
    assert target["decided"] == 4 and len(target["sha256"]) == 64


@pytest.mark.parametrize("decisions, message", [
    ({k: v for k, v in JOINT.items() if k != "S06"}, "ortak kararı olmayan ayrışan soru: S06"),
    ({**JOINT, "S01": H}, "ayrışmayan ya da anahtarda olmayan kimlik: S01"),
    ({**JOINT, "S99": H}, "ayrışmayan ya da anahtarda olmayan kimlik: S99"),
    ({**JOINT, "S02": "Hatirlama"}, "geçersiz düzey adı: S02"),
])
def test_joint_bloom_ids_must_match(target_files, decisions, message):
    tmp_path, a, b, key = target_files
    with pytest.raises(tr.TrialReportError, match=message):
        tr.build(a, b, key, joint_bloom=joint_file(tmp_path, decisions))


def test_joint_bloom_inside_repo_refused(target_files, capsys):
    tmp_path, a, b, key = target_files
    with pytest.raises(InsideRepoError):
        tr.load_joint_bloom(REPO_ROOT / "ortak-bloom.json")
    code = tr.main(["--a", str(a), "--b", str(b), "--anahtar", str(key), "--cikti", str(tmp_path / "kotu"),
                    "--ortak-bloom", str(REPO_ROOT / "ortak-bloom.json")])
    assert code == 1 and "depo içinde olamaz" in capsys.readouterr().out
    assert not (tmp_path / "kotu").exists()


def test_report_without_joint_bloom_unchanged(target_files):
    tmp_path, a, b, key = target_files
    without = tr.build(a, b, key)
    assert without["target"] is None
    plain = tr.render(without)
    assert tr.TARGET_TITLE not in plain
    with_target = tr.build(a, b, key, joint_bloom=joint_file(tmp_path, JOINT))
    full = tr.render(with_target)
    section = "\n".join(tr._target_section(with_target["target"], 95))
    # Yeni bölüm çıkarılınca rapor argümansız raporla birebir aynı
    assert full.count(section) == 1 and full.replace("\n" + section, "") == plain
    # Yer: cevaplanabilirlik bölümünün arkasında, yazım maddelerinden önce
    assert full.index("### Cevaplanabilirlikte ayrışmanın yönü") < full.index(f"## {tr.TARGET_TITLE}") \
        < full.index("## Yazım maddeleri bazında ayrışma")
    assert "- Hedefe uyan soru, üretilen sorular içinde: 4 / 8" in full
    assert "- Hedefe uyan soru, bütün konular içinde (üretilemeyen konu uyumsuz sayılır; AS2'deki birincil kural): 4 / 10" in full
    assert "olan soru: 6; bunlardan uzlaşılan düzeyi Hatırlama ya da Anlama olan: 2." in full
    assert "- Uzlaşılan düzey hedeften düşük: 3, aynı: 4, yüksek: 1" in full


def test_target_section_and_sheet_have_no_condition(target_files):
    tmp_path, a, b, key = target_files
    tr.run(a, b, key, tmp_path / "rapor", joint_bloom=joint_file(tmp_path, JOINT))
    report = (tmp_path / "rapor" / tr.REPORT_FILE).read_text(encoding="utf-8")
    section = report[report.index(f"## {tr.TARGET_TITLE}"):report.index("## Yazım maddeleri bazında ayrışma")]
    wb = load_workbook(tmp_path / "rapor" / tr.APPENDIX_FILE)
    assert tr.TARGET_SHEET in wb.sheetnames and len(tr.TARGET_SHEET) <= 31
    sheet = [str(c.value) for row in wb[tr.TARGET_SHEET].iter_rows() for c in row if c.value is not None]
    for text in [section, *sheet]:
        lowered = text.lower()
        assert "rag" not in lowered and "full" not in lowered and "transkript" not in lowered and "koşul" not in lowered
    # Rapor hâlâ koşulsuz (yalnızca yeni bölüm hedef düzey içerir)
    assert "rag" not in report and "full" not in report
    rows = list(wb[tr.TARGET_SHEET].iter_rows(values_only=True))
    assert rows[0] == ("Hedef \\ Uzlaşılan", *BLOOM_LEVELS, tr.UNPRODUCED_COLUMN)
    assert rows[3] == (UY, 1, 0, 1, 0, 0, 0, 0)


# --- Hatırlama dışı hedef, ortak kararların yönü, duyarlılık (2026-12-16) ------------------------


def test_beyond_recall_summary(target_files):
    tmp_path, a, b, key = target_files
    result = tr.build(a, b, key, joint_bloom=joint_file(tmp_path, JOINT))
    target = result["target"]
    # Hedefi Hatırlama olan tek üretilen soru S04 (uzlaşılan An, uymuyor). Kalan 7 sorudan uyanlar: S02, S05, S07, S08
    assert (target["beyond_recall"]["k"], target["beyond_recall"]["n"]) == (4, 7)
    assert target["recall_hits"] == 0
    # S04'ün hedefi Anlama olursa hedefi Hatırlama olan soru kalmaz; S01'inki Hatırlama olursa o da uyar
    data = json.loads(key.read_text(encoding="utf-8"))
    data["questions"]["S04"]["bloom_target"] = AN
    data["questions"]["S01"]["bloom_target"] = H
    key.write_text(json.dumps(data), encoding="utf-8")
    changed = tr.build(a, b, key, joint_bloom=joint_file(tmp_path, JOINT))
    assert (changed["target"]["beyond_recall"]["k"], changed["target"]["beyond_recall"]["n"]) == (5, 7)
    assert (changed["target"]["recall_hits"], changed["target"]["same"]) == (1, 6)
    report = tr.render(changed)
    assert "- Hedefi Hatırlama dışında olan üretilen soru: 7." in report
    assert "uzlaşılan düzeyi hedefle aynı olan: 5 / 7 (0,714; %95 GA (Wilson) [" in report
    assert "- Hedefe uyan sorulardan hedefi Hatırlama olan: 1 / 6." in report


def test_joint_directions_three_cases(target_files):
    tmp_path, a, b, key = target_files
    # S02 (An/Uy) -> An düşük; S03 (An/Uy) -> H ikisinden farklı; S05 (Uy/An) -> Uy yüksek; S06 (Ç/De) -> Ç düşük
    target = tr.build(a, b, key, joint_bloom=joint_file(tmp_path, JOINT))["target"]
    assert target["directions"] == {"lower": 2, "higher": 1, "other": 1}
    report = tr.render(tr.build(a, b, key, joint_bloom=joint_file(tmp_path, JOINT)))
    assert "- Ayrışan soru: 4." in report
    assert "düşük olanı seçtiği soru: 2." in report and "yüksek olanı seçtiği soru: 1." in report
    assert "farklı bir düzeyi seçtiği soru: 1." in report


def test_target_sensitivity_rows(target_files):
    tmp_path, a, b, key = target_files
    result = tr.build(a, b, key, joint_bloom=joint_file(tmp_path, JOINT))
    joint, only_a, only_b, highest = result["target"]["sensitivity"]
    assert [r["name"] for r in result["target"]["sensitivity"]] == \
        ["Ortak karar", "Yalnız değerlendirici A", "Yalnız değerlendirici B", "İki etiketten yüksek olan"]
    # Hedefler: S02 An, S03 Ç, S05 Uy, S06 De. Aynı düzey verilenlerden S07 ve S08 her satırda uyar.
    # Ortak: S02, S05; A (An, An, Uy, Ç): S02, S05; B (Uy, Uy, An, De): S06; yüksek (Uy, Uy, Uy, De): S05, S06
    assert [r["produced"]["k"] for r in (joint, only_a, only_b, highest)] == [4, 4, 3, 4]
    split = ("S02", "S03", "S05", "S06")
    assert [only_a["levels"][i] for i in split] == [AN, AN, UY, CO]
    assert [only_b["levels"][i] for i in split] == [UY, UY, AN, DE]
    assert [highest["levels"][i] for i in split] == [UY, UY, UY, DE]
    assert all(r["produced"]["n"] == 8 and r["all_topics"]["n"] == 10 and r["all_topics"]["k"] == r["produced"]["k"]
               for r in result["target"]["sensitivity"])
    # İki değerlendiricinin aynı düzeyi verdiği sorularda dört satır aynı etiketi kullanır
    for item_id, level in {"S01": H, "S04": AN, "S07": DE, "S08": YA}.items():
        assert {r["levels"][item_id] for r in result["target"]["sensitivity"]} == {level}
    report = tr.render(result)
    assert f"### {tr.SENSITIVITY_TITLE}" in report and tr.SENSITIVITY_NOTE in report
    assert "| Yalnız değerlendirici B | 3 / 8 (0,375; " in report


def test_target_sheet_has_new_rows(target_files):
    tmp_path, a, b, key = target_files
    result = tr.run(a, b, key, tmp_path / "rapor", joint_bloom=joint_file(tmp_path, JOINT))
    wb = load_workbook(tmp_path / "rapor" / tr.APPENDIX_FILE)
    rows = [tuple(v for v in row if v is not None) for row in wb[tr.TARGET_SHEET].iter_rows(values_only=True)]
    for row in [*tr._target_extra(result["target"], 95), tr.SENSITIVITY_HEADERS, *tr._sensitivity_rows(result["target"], 95)]:
        assert tuple(row) in rows
    assert (tr.SENSITIVITY_NOTE,) in rows


# 2026-12-16 eklerinden önceki kodla, aynı girdiyle (--ortak-bloom yok, v1 yönergesi) üretilen raporun özeti
OLD_PLAIN_REPORT_DIGEST = "0c90fc9f1052dfc6240a4880df0ed46b650f16c85ce22b54f8fc39cb91fb1991"


def test_report_without_joint_bloom_same_as_before(target_files):
    tmp_path, a, b, key = target_files
    data = json.loads(key.read_text(encoding="utf-8"))
    data["guide"] = {"file": "degerlendirme-yonergesi-v1.md"}
    key.write_text(json.dumps(data), encoding="utf-8")
    report = tr.render(tr.build(a, b, key))
    assert hashlib.sha256(report.encode("utf-8")).hexdigest() == OLD_PLAIN_REPORT_DIGEST
