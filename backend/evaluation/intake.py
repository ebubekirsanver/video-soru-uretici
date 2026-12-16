"""Teslim kaydı ve dosya biçimi denetimi (ana deney protokolü, "Puanlama ve ham veri kuralları").

Değerlendirici dosyaları ana deneyin ham verisidir. Bu modül:

- dağıtılan dosyanın SHA-256 özetini teslim kaydına yazar (dagit, kural 1),
- teslim alınan dosyanın özetini ve biçim denetiminin sonucunu yazar (teslim, kural 3 ve 5),
- analiz betiklerinin okuduğu dosyanın kayıtta uyarısız bir teslim olarak bulunduğunu denetler
  (verify_registered, kural 6).

Teslim kaydı depo dışında bir JSON dosyasıdır (puanlama bitene kadar; kural 8). Kayda yalnızca satır
eklenir: var olan satırlar değiştirilmez, aynı değerlendiricinin yeniden teslimi yeni satırdır (kural 4).
Kayıt bozuksa ya da okunamıyorsa hata verilir, üzerine yazılmaz. Dosyalar yalnızca okunur; teslim
alınan ya da dağıtılan hiçbir dosya kaydedilmez ya da değiştirilmez.

Biçim denetimi (check_format) teslim alınan dosyayı dağıtılan dosyayla karşılaştırır: sayfa adları ve
sırası; değerlendiricinin dolduracağı sütunlar dışındaki her hücre (başlık satırı, soru kimlikleri ve
sırası, soru metni, seçenekler, Yönerge, Yazım maddeleri ve transkript sayfaları); dosyayı kaydeden
program (docProps/app.xml içindeki Application). Doldurulan alan: başlık satırının altındaki satırlarda
o sütunlar. Application değerinde "openpyxl" ya da "LibreOffice" geçiyorsa ya da değer boşsa uyarı
verilir; her uyarı dosyayı analiz dışında bırakır (kural 2 ve 5).

Türler: puanlama (değerlendirici dosyası, common.FILL_COLUMNS), ortak (tartışmadan sonraki ortak etiket
dosyası; değerlendirici AB, aynı sütunlar), tartisma (agreement.py'nin anlasmazliklar.xlsx dosyası,
common.DISAGREEMENT_FILL_COLUMNS).

Çalıştırma (backend klasöründen):
    python -m evaluation.intake dagit  --dosya <dağıtılan.xlsx> --degerlendirici <A|B|C|AB> --tur <puanlama|tartisma|ortak> --kayit <teslim-kaydi.json>
    python -m evaluation.intake teslim --dosya <teslim.xlsx> --dagitilan <dağıtılan.xlsx> --degerlendirici <A|B|C|AB> \\
        --tur <puanlama|tartisma|ortak> --kayit <teslim-kaydi.json>
    python -m evaluation.intake goster --kayit <teslim-kaydi.json>
"""

import argparse
import hashlib
import json
import os
import zipfile
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

from openpyxl import load_workbook

from evaluation.common import (
    COL_ID,
    DESCRIPTION_LABEL,
    DISAGREEMENT_FILL_COLUMNS,
    FILL_COLUMNS,
    SHEET_DISAGREEMENTS,
    SHEET_QUESTIONS,
    InsideRepoError,
    check_outside_repo,
    table,
)

KINDS = ("puanlama", "tartisma", "ortak")
RATERS = ("A", "B", "C", "AB")
# Tür -> {sayfa adı: değerlendiricinin doldurduğu sütunlar}
FILL_SPECS = {
    "puanlama": {SHEET_QUESTIONS: FILL_COLUMNS},
    "ortak": {SHEET_QUESTIONS: FILL_COLUMNS},
    "tartisma": {SHEET_DISAGREEMENTS: DISAGREEMENT_FILL_COLUMNS},
}
REGISTRY_VERSION = 1
MAX_CELL_REPORTS = 10  # sayfa başına ayrıntılı yazılan hücre farkı; kalanı sayıyla
VALUE_WIDTH = 40  # uyarıda gösterilen değerin en çok uzunluğu
NON_EXCEL_MARKS = ("openpyxl", "libreoffice")
NOT_FOR_ANALYSIS = "dosya analize alınmaz; değerlendiriciden dağıtılan dosyayı doldurmasını isteyin"
NO_REGISTRY_WARNING = "Uyarı: teslim kaydı verilmedi; dosyaların teslim edilen dosyalar olduğu denetlenmedi."
REGISTRY_REASON = "teslim kaydı puanlama bitene kadar depo dışında tutulur (protokol, kural 8). Depo dışında bir dosya verin"


class IntakeError(Exception):
    """Teslim kaydı ya da dosya denetimi hatası."""


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --- Biçim denetimi -------------------------------------------------------------------------------


def _short(value) -> str:
    text = "(boş)" if value is None else repr(value) if not isinstance(value, str) else f'"{value}"'
    return text if len(text) <= VALUE_WIDTH else text[:VALUE_WIDTH - 1] + "…"


def _norm(value):
    """Boş metin ile boş hücre aynı sayılır."""
    return None if value == "" else value


def application(path: Path) -> str | None:
    """docProps/app.xml içindeki Application değeri; dosya ya da alan yoksa None."""
    try:
        with zipfile.ZipFile(path) as archive:
            if "docProps/app.xml" not in archive.namelist():
                return None
            root = ElementTree.fromstring(archive.read("docProps/app.xml"))
    except (zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise IntakeError(f"{Path(path).name}: Excel dosyası okunamadı ({exc}).") from exc
    for element in root.iter():
        if element.tag == "Application" or element.tag.endswith("}Application"):
            return element.text or ""
    return None


def _program_warning(path: Path) -> str | None:
    value = application(path)
    if value is None:
        return "dosya Excel dışında bir programla kaydedilmiş olabilir: docProps/app.xml içinde Application değeri yok"
    if not value.strip():
        return "dosya Excel dışında bir programla kaydedilmiş olabilir: Application değeri boş"
    if any(mark in value.lower() for mark in NON_EXCEL_MARKS):
        return f'dosya Excel dışında bir programla kaydedilmiş: Application = "{value}"'
    return None


def _ids(sheet) -> list:
    """Kimlik sütunundaki değerler (açıklama satırı hariç); sütun yoksa None."""
    header = [c.value for c in sheet[1]]
    if COL_ID not in header:
        return None
    column = header.index(COL_ID) + 1
    return [sheet.cell(r, column).value for r in range(2, sheet.max_row + 1)
            if sheet.cell(r, column).value not in (None, DESCRIPTION_LABEL)]


def _compare_sheet(name: str, submitted, distributed, fill: list[str]) -> list[str]:
    warnings = []
    header = [c.value for c in distributed[1]]
    skip = {i + 1 for i, value in enumerate(header) if value in fill}  # doldurulan sütun numaraları
    ids_d, ids_s = _ids(distributed), _ids(submitted)
    if ids_d is not None and ids_d != ids_s:
        if ids_s is None:
            warnings.append(f"\"{name}\" sayfasında \"{COL_ID}\" sütunu yok.")
        else:
            missing, extra = [i for i in ids_d if i not in ids_s], [i for i in ids_s if i not in ids_d]
            detail = ([f"eksik: {', '.join(map(str, missing[:5]))}" + (" …" if len(missing) > 5 else "")] if missing else []) + \
                     ([f"fazla: {', '.join(map(str, extra[:5]))}" + (" …" if len(extra) > 5 else "")] if extra else [])
            warnings.append(f"\"{name}\" sayfasında soru kimlikleri ya da sırası farklı"
                            + (f" ({'; '.join(detail)})." if detail else " (aynı kimlikler, başka sıra)."))
    rows = max(submitted.max_row, distributed.max_row)
    columns = max(submitted.max_column, distributed.max_column)
    differences = []
    for row in range(1, rows + 1):
        for column in range(1, columns + 1):
            if row > 1 and column in skip:
                continue  # değerlendiricinin doldurduğu hücre
            expected = _norm(distributed.cell(row, column).value)
            found = _norm(submitted.cell(row, column).value)
            if expected != found:
                differences.append((submitted.cell(row, column).coordinate, expected, found))
    for coordinate, expected, found in differences[:MAX_CELL_REPORTS]:
        warnings.append(f"\"{name}\" sayfası {coordinate}: dağıtılan {_short(expected)}, teslim edilen {_short(found)}.")
    if len(differences) > MAX_CELL_REPORTS:
        warnings.append(f"\"{name}\" sayfasında {len(differences) - MAX_CELL_REPORTS} hücre farkı daha var "
                        f"(toplam {len(differences)}).")
    return warnings


def check_format(submitted: Path, distributed: Path, fill_columns: dict[str, list[str]]) -> list[str]:
    """Teslim alınan dosyanın dağıtılan dosyadan farkları (Türkçe uyarı satırları); fark yoksa boş liste.

    `fill_columns`: sayfa adı -> değerlendiricinin doldurduğu sütun başlıkları (ör. FILL_SPECS["puanlama"]).
    Dosyalar yalnızca okunur.
    """
    try:
        wb_s, wb_d = load_workbook(submitted), load_workbook(distributed)
    except Exception as exc:  # bozuk ya da Excel olmayan dosya
        raise IntakeError(f"Excel dosyası okunamadı: {exc}") from exc
    names_s, names_d = wb_s.sheetnames, wb_d.sheetnames
    warnings = []
    missing = [n for n in names_d if n not in names_s]
    extra = [n for n in names_s if n not in names_d]
    for name in missing:
        warnings.append(f"Eksik sayfa: \"{name}\".")
    for name in extra:
        warnings.append(f"Fazla sayfa (dağıtılan dosyada yok; adı değişmiş olabilir): \"{name}\".")
    common = [n for n in names_d if n in names_s]
    if [n for n in names_s if n in names_d] != common:
        warnings.append("Sayfaların sırası dağıtılan dosyadakinden farklı.")
    for name in common:
        warnings += _compare_sheet(name, wb_s[name], wb_d[name], fill_columns.get(name, []))
    program = _program_warning(submitted)
    if program:
        warnings.append(program[0].upper() + program[1:] + ".")
    return warnings


# --- Teslim kaydı ---------------------------------------------------------------------------------


def _check_registry_path(path: Path) -> None:
    try:
        check_outside_repo(path, "Teslim kaydı (--kayit)", REGISTRY_REASON)
    except InsideRepoError as exc:
        raise IntakeError(str(exc)) from exc


def load_registry(path: Path, must_exist: bool = False) -> dict:
    """Kayıt; yoksa boş kayıt (must_exist ise hata). Bozuksa IntakeError (dosyaya dokunulmaz)."""
    path = Path(path)
    if not path.exists():
        if must_exist:
            raise IntakeError(f"Teslim kaydı bulunamadı: {path.name}.")
        return {"surum": REGISTRY_VERSION, "satirlar": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise IntakeError(f"Teslim kaydı bozuk ya da okunamıyor ({path.name}: {exc}); dosyaya yazılmadı.") from exc
    rows = data.get("satirlar") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not all(isinstance(r, dict) and r.get("islem") in ("dagit", "teslim")
                                             and isinstance(r.get("sha256"), str) for r in rows):
        raise IntakeError(f"Teslim kaydı bozuk ({path.name}: \"satirlar\" listesi beklenen biçimde değil); dosyaya yazılmadı.")
    return data


def _append(path: Path, row: dict) -> None:
    """Kayda bir satır ekler; var olan satırlar aynen kalır. Önce geçici dosyaya yazılır."""
    path = Path(path)
    data = load_registry(path)
    before = json.dumps(data["satirlar"], ensure_ascii=False)
    data["satirlar"].append(row)
    assert json.dumps(data["satirlar"][:-1], ensure_ascii=False) == before  # yalnızca ekleme
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".gecici")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _check_kind(kind: str, rater: str) -> None:
    if kind not in KINDS:
        raise IntakeError(f"Tür {', '.join(KINDS)} olmalı: {kind}.")
    if rater not in RATERS:
        raise IntakeError(f"Değerlendirici {', '.join(RATERS)} olmalı: {rater}.")


def distribute(path: Path, rater: str, kind: str, registry: Path) -> dict:
    """Dağıtılan dosyanın özetini kayda ekler (kural 1). Aynı satır zaten varsa yeniden eklenmez."""
    _check_registry_path(registry)
    _check_kind(kind, rater)
    data = load_registry(registry)
    row = {"islem": "dagit", "tarih": _now(), "tur": kind, "degerlendirici": rater,
           "dosya": Path(path).name, "sha256": sha256(path)}
    for old in data["satirlar"]:
        if old["islem"] == "dagit" and (old.get("tur"), old.get("degerlendirici"), old["sha256"]) == (kind, rater, row["sha256"]):
            return {**old, "zaten_kayitli": True}
    _append(registry, row)
    return row


def submit(path: Path, distributed: Path, rater: str, kind: str, registry: Path) -> dict:
    """Teslim alınan dosyanın özetini ve biçim denetimini kayda ekler (kural 3 ve 5).

    Dağıtılan dosya kayıtta bu tür ve değerlendirici için "dagit" olarak yoksa hata. Uyarı olsa da
    satır yazılır; yeniden teslim yeni satırdır.
    """
    _check_registry_path(registry)
    _check_kind(kind, rater)
    data = load_registry(registry)
    distributed_sha = sha256(distributed)
    if not any(r["islem"] == "dagit" and r["sha256"] == distributed_sha and r.get("tur") == kind
               and r.get("degerlendirici") == rater for r in data["satirlar"]):
        raise IntakeError(f"Dağıtılan dosya ({Path(distributed).name}, SHA-256 {distributed_sha[:12]}…) teslim kaydında "
                          f"{kind} / {rater} için dağıtılmış olarak yok; önce dagit komutuyla kaydedin.")
    warnings = check_format(path, distributed, FILL_SPECS[kind])
    row = {"islem": "teslim", "tarih": _now(), "tur": kind, "degerlendirici": rater, "dosya": Path(path).name,
           "sha256": sha256(path), "dagitilan_sha256": distributed_sha, "uyarilar": warnings}
    _append(registry, row)
    return row


def verify_registered(path: Path, registry: Path, kind: str) -> None:
    """Dosya kayıtta bu tür için uyarısız bir teslim satırında yoksa IntakeError (kural 6)."""
    _check_registry_path(registry)
    data = load_registry(registry, must_exist=True)
    digest = sha256(path)
    rows = [r for r in data["satirlar"] if r["islem"] == "teslim" and r.get("tur") == kind and r["sha256"] == digest]
    name = Path(path).name
    if not rows:
        raise IntakeError(f"{name}: teslim kaydında {kind} türünde teslim edilmiş bir dosya olarak yok "
                          f"(SHA-256 {digest[:12]}…). Analiz yalnızca teslim kaydındaki dosyalarla yapılır (protokol, kural 6).")
    if all(r.get("uyarilar") for r in rows):
        raise IntakeError(f"{name}: teslim kaydında var ama biçim denetiminde {len(rows[-1]['uyarilar'])} uyarı var; "
                          f"dosya analize alınmaz (protokol, kural 5).")


def check_inputs(registry: Path | None, files: list[tuple[Path, str]]) -> None:
    """Analiz betikleri için: kayıt verildiyse her dosyayı denetler, verilmediyse tek satırlık uyarı yazar."""
    if registry is None:
        print(NO_REGISTRY_WARNING)
        return
    for path, kind in files:
        verify_registered(path, registry, kind)


def render(data: dict) -> str:
    rows = data["satirlar"]
    if not rows:
        return "Teslim kaydı boş.\n"
    lines = table(["#", "İşlem", "Tarih", "Tür", "Değerlendirici", "Dosya", "SHA-256", "Dağıtılan SHA-256", "Uyarı"],
                  [[n, r["islem"], r.get("tarih", ""), r.get("tur", ""), r.get("degerlendirici", ""), r.get("dosya", ""),
                    r["sha256"][:12] + "…", (r["dagitilan_sha256"][:12] + "…") if r.get("dagitilan_sha256") else "—",
                    len(r["uyarilar"]) if r["islem"] == "teslim" else "—"]
                   for n, r in enumerate(rows, 1)])
    for n, r in enumerate(rows, 1):
        if r.get("uyarilar"):
            lines += ["", f"{n}. satırın uyarıları:", *[f"- {w}" for w in r["uyarilar"]]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Teslim kaydı ve dosya biçimi denetimi.")
    commands = parser.add_subparsers(dest="komut", required=True)
    for name in ("dagit", "teslim"):
        command = commands.add_parser(name)
        command.add_argument("--dosya", type=Path, required=True,
                             help="Dağıtılan dosya" if name == "dagit" else "Teslim alınan dosya")
        if name == "teslim":
            command.add_argument("--dagitilan", type=Path, required=True, help="Bu değerlendiriciye dağıtılan dosya")
        command.add_argument("--degerlendirici", choices=RATERS, required=True)
        command.add_argument("--tur", choices=KINDS, required=True)
        command.add_argument("--kayit", type=Path, required=True, help="Teslim kaydı (JSON, depo dışında)")
    show = commands.add_parser("goster")
    show.add_argument("--kayit", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.komut == "dagit":
            row = distribute(args.dosya, args.degerlendirici, args.tur, args.kayit)
            state = "zaten kayıtlıydı" if row.get("zaten_kayitli") else "kayda eklendi"
            print(f"Dağıtılan dosya {state}: {row['dosya']} ({row['tur']} / {row['degerlendirici']}), SHA-256 {row['sha256']}.")
        elif args.komut == "teslim":
            row = submit(args.dosya, args.dagitilan, args.degerlendirici, args.tur, args.kayit)
            print(f"Teslim kayda eklendi: {row['dosya']} ({row['tur']} / {row['degerlendirici']}), SHA-256 {row['sha256']}.")
            if row["uyarilar"]:
                print(f"UYARI: biçim denetiminde {len(row['uyarilar'])} fark bulundu:")
                for warning in row["uyarilar"]:
                    print(f"- {warning}")
                print(f"Bu nedenle {NOT_FOR_ANALYSIS}.")
            else:
                print("Biçim denetimi: fark yok.")
        else:
            _check_registry_path(args.kayit)
            print(render(load_registry(args.kayit, must_exist=True)), end="")
    except IntakeError as exc:
        print(f"Hata: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
