"""Betiklerin yazdığı metin dosyalarında satır sonu her işletim sisteminde LF olmalı (2026-12-16).

Path.write_text, newline verilmezse Windows'ta "\\n" yerine "\\r\\n" yazar; aynı içeriğin SHA-256 özeti
işletim sistemine göre değişir. Bu testler asıl anlamını Windows'ta taşır: düzeltme olmasaydı
orada başarısız olurlardı (Linux'ta zaten LF yazılır).
"""

import json

from evaluation import intake
from evaluation import trial_report as tr
from evaluation.common import write_json
from test_intake import dist, trial_files  # noqa: F401  (fixture'lar)


def assert_lf(path):
    data = path.read_bytes()
    assert b"\n" in data  # dosya gerçekten çok satırlı; yoksa denetimin anlamı olmaz
    assert b"\r\n" not in data


def test_write_json_lf(tmp_path):
    path = tmp_path / "anahtar.json"
    content = {"soru": "Işık nedir?", "liste": [1, 2]}
    write_json(path, content)
    assert_lf(path)
    assert json.loads(path.read_text(encoding="utf-8")) == content


def test_registry_lf_after_append(dist, tmp_path):  # noqa: F811
    registry = tmp_path / "teslim-kaydi.json"
    intake.distribute(dist, "A", "puanlama", registry)
    assert_lf(registry)
    intake.distribute(dist, "B", "puanlama", registry)  # var olan kayda ekleme
    assert_lf(registry)
    assert len(json.loads(registry.read_text(encoding="utf-8"))["satirlar"]) == 2


def test_trial_report_lf(trial_files, tmp_path):  # noqa: F811
    a, b, key = trial_files
    tr.run(a, b, key, tmp_path / "rapor")
    assert_lf(tmp_path / "rapor" / tr.REPORT_FILE)
