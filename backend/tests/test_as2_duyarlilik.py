"""AS2 duyarlılık satırları (2026-12-28): analysis.py, --degerlendirici-a / --degerlendirici-b. Elle kurulmuş veri; ağ yok."""

import hashlib
import json

import pytest

from evaluation import analysis, intake
from evaluation.common import BLOOM_LEVELS, COL_BLOOM, COL_GROUNDED
from evaluation.labels import Label
from test_evaluation_flow import do_export, fill, ids_of, perfect, workspace  # noqa: F401
from test_intake import set_application

H, AN, UY, CO, DE, YA = BLOOM_LEVELS

# Bu satırlar eklenmeden önceki kodla (acc51f9), aynı girdiyle üretilen çıktıların özetleri
OLD_DIGESTS = {
    "analiz.json": "128b762fa980b3ff622ec585435d807e0b4240f51319846984929c44ac5fb5d1",
    "analiz-raporu.md": "1777da980da4ca815086aae2fe3169e9d810cd0d1dca72d1e47a82e4cab37deb",
}


def make_key():
    """Hedefler P1 H, P2 An, P3 Uy, P4 Ç, P5 De; F = full, R = rag. P5'te rag üretilemedi: 10 konu, 9 soru."""
    questions, unproduced = {}, []
    for n, level in enumerate((H, AN, UY, CO, DE), 1):
        for prefix, mode in (("F", "full"), ("R", "rag")):
            info = {"video_id": "v", "topic_index": n, "topic": f"k{n}", "condition": mode, "bloom_target": level, "pair_id": f"P{n}"}
            if n == 5 and mode == "rag":
                unproduced.append({**info, "outcome": "empty"})
            else:
                questions[f"{prefix}{n}"] = info
    return {"questions": questions, "unproduced": unproduced,
            "videos": {"v": {"alan": "biyoloji", "altyazi_turu": "elle", "iki_dilli": False}}}


#        F1 H  R1 H  F2 An  R2 An  F3 Uy  R3 Uy  F4 Ç   R4 Ç   F5 De     (hedefler)
A = dict(F1=H, R1=H, F2=AN, R2=H, F3=AN, R3=UY, F4=UY, R4=CO, F5=AN)
B = dict(F1=H, R1=H, F2=AN, R2=AN, F3=UY, R3=UY, F4=DE, R4=AN, F5=DE)
# Ayrışan: R2 (düşük), F3 (yüksek), F4 (ikisinden farklı), R4 (düşük), F5 (ortak etiket eksik)
JOINT = dict(F1=H, R1=H, F2=AN, R2=H, F3=UY, R3=UY, F4=CO, R4=AN, F5=None)


def labels(levels):
    return {i: Label(bloom=level, errors=0, flaws=(), grounded=True, answerable=4, asr_error=False, key_wrong=False)
            for i, level in levels.items()}


def analyze(joint=JOINT, a=A, b=B):
    return analysis.analyze(make_key(), labels(joint), raters=(labels(a), labels(b)))


def kn(rates, denominator="all_topics"):
    return rates[denominator]["k"], rates[denominator]["n"]


def test_beyond_recall():
    result = analyze()
    s = result["as2_label_sensitivity"]
    beyond = s["beyond_recall"]
    # Uyan: F2, F3, F4 (full) ve R3 (rag). F5'in ortak etiketi eksik, çıkar; P5 rag üretilemedi, yalnızca bütün konularda
    assert kn(beyond["total"], "produced") == (4, 6) and kn(beyond["total"]) == (4, 7)
    assert kn(beyond["by_condition"]["full"]) == (3, 3) and kn(beyond["by_condition"]["rag"]) == (1, 4)
    assert kn(beyond["by_condition"]["rag"], "produced") == (1, 3)
    assert beyond["excluded_missing_label"] == 1
    assert s["hits"] == {"total": 6, "full": 4, "rag": 2} and s["recall_hits"] == {"total": 2, "full": 1, "rag": 1}
    report = analysis.render_report(result, [])
    assert "| Toplam | 4 / 7 | 0,571 | " in report and " | 2 / 6 |" in report


def test_joint_directions_and_missing_joint():
    s = analyze()["as2_label_sensitivity"]
    assert s["directions"] == {"lower": 2, "higher": 1, "other": 1, "missing_joint": 1} and s["split"] == 5
    assert s["missing_rater_label"] == 0 and s["joint_differs_from_agreed"] == 0
    report = analysis.render_report(analyze(), [])
    for row in ("| İki etiketten düşük olan | 2 |", "| İki etiketten yüksek olan | 1 |", "| İkisinden farklı bir düzey | 1 |",
                "| Ortak etiket eksik | 1 |", "| Toplam ayrışan soru | 5 |"):
        assert row in report


def test_four_rows_total_and_by_condition():
    result = analyze()
    rows = result["as2_label_sensitivity"]["rows"]
    assert [r["name"] for r in rows] == ["Ortak etiket (birincil)", "Yalnız değerlendirici A", "Yalnız değerlendirici B",
                                         "İki etiketten yüksek olan"]
    # A'da uyan: F1 F2 | R1 R3 R4; B'de: F1 F2 F3 F5 | R1 R2 R3; yüksek olanda (F4 De, F5 De): F1 F2 F3 F5 | R1 R2 R3 R4
    assert [kn(r["total"]) for r in rows] == [(6, 9), (5, 10), (7, 10), (8, 10)]
    assert [kn(r["total"], "produced") for r in rows] == [(6, 8), (5, 9), (7, 9), (8, 9)]
    assert [kn(r["by_condition"]["full"]) for r in rows] == [(4, 4), (2, 5), (4, 5), (4, 5)]
    assert [kn(r["by_condition"]["rag"]) for r in rows] == [(2, 5), (3, 5), (3, 5), (4, 5)]
    assert [r["excluded_missing_label"] for r in rows] == [1, 0, 0, 0]
    # Birincil satır AS2'nin birincil sonucuyla aynı
    assert rows[0]["total"] == result["as2"]["total"] and rows[0]["by_condition"] == result["as2"]["by_condition"]
    report = analysis.render_report(result, [])
    assert "| Yalnız değerlendirici B | Toplam | 7 / 10 | 0,700 | [0,397; 0,892] | 7 / 9 |" in report
    assert "| Yalnız değerlendirici B | rag | 3 / 5 |" in report
    assert ("Bu satırlar, AS2 sonucunun ayrışan sorulardaki ortak kararlara ne kadar bağlı olduğunu gösterir; birincil sonuç "
            "ortak etiketle hesaplanan satırdır.") in report
    # Yer: AS2 bölümünün içinde
    assert report.index("## AS2") < report.index(analysis.LABEL_SENSITIVITY_TITLE) < report.index("## Betimsel")


def test_unproduced_topic_is_miss_in_every_row():
    # Bütün etiketler hedefle aynı: tek uyumsuz, üretilemeyen P5 rag
    targets = {i: q["bloom_target"] for i, q in make_key()["questions"].items()}
    for r in analyze(targets, targets, targets)["as2_label_sensitivity"]["rows"]:
        assert kn(r["total"]) == (9, 10) and kn(r["total"], "produced") == (9, 9)
        assert kn(r["by_condition"]["rag"]) == (4, 5) and kn(r["by_condition"]["full"]) == (5, 5)


def test_missing_rater_label_and_joint_against_agreement():
    s = analyze(joint={**JOINT, "F1": AN}, a={**A, "F5": None})["as2_label_sensitivity"]
    assert s["missing_rater_label"] == 1 and s["split"] == 4 and s["directions"]["missing_joint"] == 0
    assert s["joint_differs_from_agreed"] == 1  # F1: A ve B Hatırlama, ortak Anlama
    assert [r["excluded_missing_label"] for r in s["rows"]] == [1, 1, 0, 1]


# --- Dosyalarla ----------------------------------------------------------------------------------


@pytest.fixture
def files(workspace):  # noqa: F811
    a, b, key = do_export(workspace, outcomes={"rag": {6: "empty"}})
    joint = fill(a, workspace / "ortak.xlsx", perfect)
    first = ids_of(a)[0]
    rater_a = fill(a, workspace / "A.xlsx", perfect, skip={(first, COL_GROUNDED)})
    rater_b = fill(b, workspace / "B.xlsx", lambda i: {**perfect(i), **({COL_BLOOM: UY} if i == first else {})})
    base = ["--ortak", str(joint), "--anahtar", str(key), "--cikti", str(workspace / "analiz")]
    return workspace, base, joint, rater_a, rater_b


def test_output_unchanged_without_rater_files(files):
    tmp_path, base, *_ = files
    analysis.main(base)
    assert {n: hashlib.sha256((tmp_path / "analiz" / n).read_bytes()).hexdigest() for n in OLD_DIGESTS} == OLD_DIGESTS


def test_rater_files_only_add_section(files):
    tmp_path, base, _, a, b = files
    analysis.main(base)
    plain = json.loads((tmp_path / "analiz" / "analiz.json").read_text(encoding="utf-8"))
    analysis.main([*base, "--degerlendirici-a", str(a), "--degerlendirici-b", str(b)])
    full = json.loads((tmp_path / "analiz" / "analiz.json").read_text(encoding="utf-8"))
    s = full.pop("as2_label_sensitivity")
    # A'nın Bloom dışındaki boş hücresi bu analizin sorunu değildir; öbür sonuçlar değişmez
    assert full == plain
    assert s["split"] == 1 and s["directions"]["lower"] == 1


@pytest.mark.parametrize("option", ["--degerlendirici-a", "--degerlendirici-b"])
def test_single_rater_file_is_error(files, option, capsys):
    tmp_path, base, joint, a, _ = files
    with pytest.raises(SystemExit) as error:
        analysis.main([*base, option, str(a)])
    assert error.value.code == 1 and "birlikte verilmeli" in capsys.readouterr().out
    assert not (tmp_path / "analiz").exists()
    with pytest.raises(ValueError, match="birlikte verilmeli"):
        analysis.run(joint, tmp_path / "yok.json", tmp_path / "analiz", a_path=a)


def test_rater_files_checked_against_registry(files, capsys):
    tmp_path, base, joint, a, b = files
    registry = tmp_path / "teslim-kaydi.json"
    dist = tmp_path / "cikti"
    args = [*base, "--degerlendirici-a", str(a), "--degerlendirici-b", str(b), "--teslim-kaydi", str(registry)]

    def submit(path, source, rater, kind):
        set_application(path, "Microsoft Excel")
        intake.distribute(source, rater, kind, registry)
        assert intake.submit(path, source, rater, kind, registry)["uyarilar"] == []

    submit(joint, dist / "degerlendirici-A.xlsx", "AB", "ortak")
    submit(a, dist / "degerlendirici-A.xlsx", "A", "puanlama")
    with pytest.raises(SystemExit):
        analysis.main(args)
    out = capsys.readouterr().out
    assert "B.xlsx" in out and "puanlama türünde" in out and not (tmp_path / "analiz").exists()
    submit(b, dist / "degerlendirici-B.xlsx", "B", "puanlama")
    analysis.main(args)
    assert (tmp_path / "analiz" / "analiz-raporu.md").exists()
