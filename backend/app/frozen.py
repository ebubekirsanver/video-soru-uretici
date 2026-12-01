"""Ana deney istemi ve ayarlarının dondurulmuş değerleri (git etiketi istem-v3-ana-deney).

Tek yerde tutulur: tests/test_ana_deney_dondurma.py ve experiment/ana_deney.py aynı
sabitleri kullanır. Bu değerler değiştirilmez; istem değişecekse yeni bir sürümle yapılır
ve önce danışmanla konuşulur (CLAUDE.md, kural 9).

Özetler satır sonları LF'ye çevrilerek hesaplanır: Windows'ta git dosyaları CRLF ile
çıkarabiliyor; istem dosyaları da Python'da satır sonları çevrilerek okunuyor. Böylece
özet, depodaki içerikle (c0c68cd) aynıdır ve bilgisayardan bilgisayara değişmez.
"""

import hashlib
from pathlib import Path

from app.services.prompts import PROMPT_DIR

FROZEN_PROMPT_SHA256 = {
    "questions_v3_system.txt": "26d2b278157b624ded86e876770cdbe717f28e13f5e1edf94550563eb2b2f200",
    "questions_v3_user.txt": "fb3afd1e683db116fdd39b05eccb9568fa84871eab8ff593ee8f8c2c37dab2f0",
    "bloom_levels.json": "29c6df32b4541d8f3dd0ff59749e1646a539bc9e7f8598588962b6441adbdd95",
    "topics_v1_system.txt": "943ab874bdf9a8786991fff1283797c1438b7efa491fda4dba9a0991ca526660",
    "topics_v1_user.txt": "68969432197ff661ec6a4957b243fc36be24501c7785f9c418a0b0c4962f0f4d",
}

# Ana deney ayarları (protokol, "Kapsam")
FROZEN_SETTINGS = {
    "prompt_version": "questions-v3",
    "topics_prompt_version": "topics-v1",
    "openai_model": "gpt-4o-mini",
    "temperature": 0.2,
    "k": 5,
    "chunking": "fixed-150-30",
    "embedding_model": "BAAI/bge-m3",
    "question_max_tokens": 1000,
    "similarity_threshold": 0.80,
}


def normalized_sha256(name: str, prompt_dir: Path = PROMPT_DIR) -> str:
    """İstem dosyasının satır sonları LF'ye çevrilmiş içeriğinin SHA-256 değeri."""
    data = (Path(prompt_dir) / name).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def prompt_hashes(prompt_dir: Path = PROMPT_DIR) -> dict[str, str]:
    """Dondurulmuş istem dosyalarının bugünkü (normalleştirilmiş) özetleri."""
    return {name: normalized_sha256(name, prompt_dir) for name in sorted(FROZEN_PROMPT_SHA256)}
