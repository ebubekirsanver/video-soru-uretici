"""Dondurulmuş değerlendirme yönergesi (2. sürüm, 29 Aralık 2026) ve özet değerleri.

Yönerge, ana deney soruları üretilmeden önce donduruldu ve değiştirilmez. İki SHA-256 değeri bunu denetler:

1. Yönerge dosyası (docs/degerlendirme-yonergesi-v2.md): satır sonları LF'ye çevrilmiş içeriğin özeti.
   Yöntem app/frozen.py ile aynıdır; git'in Windows'ta CRLF ile çıkardığı dosya da aynı değeri verir.
2. Değerlendiricinin Excel'de gördüğü iki sayfa ("Yönerge" ve "Yazım maddeleri"): .xlsx dosyasının kendi özeti
   her kayıtta değiştiği için (içinde kayıt zamanı var) hücre içeriği özetlenir. İçinde yalnızca bir yer tutucu
   soru olan (transkriptsiz) bir değerlendirici dosyası export.py'nin gerçek yazma işleviyle geçici klasöre yazılır, yeniden okunur ve dolu
   her hücre için [sayfa adı, hücre adresi, değer] üçlüsü alınır. Sıra: önce "Yönerge", sonra "Yazım maddeleri";
   sayfa içinde satır satır, soldan sağa. Liste boşluksuz JSON olarak (ensure_ascii=False, UTF-8) yazılıp
   özetlenir. Boş hücreler, yazı tipi, renk ve sütun genişliği özete girmez.
   "Yönerge" sayfasının ikinci satırında 1. özetin ilk 12 karakteri yazar; yönerge değişirse iki özet de değişir.

Değerlendirici dosyası üretilirken (export.py, subset.py) varsayılan yönerge kullanılıyorsa iki değer de
denetlenir; biri farklıysa dosya üretilmez.

Çalıştırma (backend klasöründen):
    python -m evaluation.guide_freeze
"""

import hashlib
import json
import tempfile
from pathlib import Path

from openpyxl import load_workbook

from evaluation.common import GUIDE_FILE, SHEET_FLAWS, SHEET_GUIDE
from evaluation.export import ExportError, read_flaws, read_guide, write_rater_workbook

# Yazma işlevi en az bir soru ister; "Sorular" sayfası özete girmez
PLACEHOLDER_QUESTION = {"id": "S000", "video_id": "yok", "question": {"question": "-", "options": ["-"] * 4, "correct_index": 0}}

GUIDE_SHA256 = "4c968c99959fcbf9c61f77dff47e671482bdde38ee8ef4cfb4d460dabc6107e7"
GUIDE_SHEETS_SHA256 = "902ea1c10e9f97f3070372b4ee1e09ad0ab93f0ead6c9a54734ab5ffabf22b33"


def guide_sha256(path: Path = GUIDE_FILE) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def sheet_cells(workbook_path: Path) -> list[list]:
    """İki yönerge sayfasının dolu hücreleri: [sayfa adı, hücre adresi, değer]."""
    wb = load_workbook(workbook_path)
    return [[name, cell.coordinate, cell.value]
            for name in (SHEET_GUIDE, SHEET_FLAWS) for row in wb[name].iter_rows() for cell in row if cell.value is not None]


def cells_sha256(cells: list[list]) -> str:
    return hashlib.sha256(json.dumps(cells, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def guide_sheets_sha256(path: Path = GUIDE_FILE) -> str:
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "yonerge-sayfalari.xlsx"
        write_rater_workbook(target, [PLACEHOLDER_QUESTION], {}, read_flaws(path), read_guide(path))
        return cells_sha256(sheet_cells(target))


def check_guide(path: Path) -> None:
    """Varsayılan yönerge dondurulmuş hâlinden farklıysa ExportError. Başka bir yönerge (ör. deneme için v1) denetlenmez."""
    if Path(path).resolve() != GUIDE_FILE.resolve():
        return
    if guide_sha256(path) != GUIDE_SHA256:
        raise ExportError(f"Yönerge ({GUIDE_FILE.name}) dondurulmuş hâlinden farklı; değerlendirici dosyası üretilmez.")
    if guide_sheets_sha256(path) != GUIDE_SHEETS_SHA256:
        raise ExportError(f'"{SHEET_GUIDE}" ya da "{SHEET_FLAWS}" sayfası dondurulmuş hâlinden farklı; '
                          "değerlendirici dosyası üretilmez.")


def main() -> int:
    ok = True
    print(f"Yönerge: docs/{GUIDE_FILE.name}")
    for name, value, expected in (("Yönerge dosyası (LF)", guide_sha256(), GUIDE_SHA256),
                                  (f'"{SHEET_GUIDE}" ve "{SHEET_FLAWS}" sayfaları', guide_sheets_sha256(), GUIDE_SHEETS_SHA256)):
        ok = ok and value == expected
        print(f"{name}: {value}  " + ("beklenenle aynı" if value == expected else f"FARKLI (beklenen {expected})"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
