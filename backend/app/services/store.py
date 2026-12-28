"""Soru setleri ve öğretmen kararları için kalıcı kayıt (SQLite, Aşama 13).

- Python'un kendi sqlite3 modülü; dosya APP_DB ayarında (varsayılan backend/data/uygulama.db, git dışında).
- Her işlem kendi bağlantısını açıp kapatır: FastAPI eşzamanlı işlevleri ayrı iş parçacıklarında çalıştırır.
- `decisions` tablosuna yalnızca satır eklenir (tetikleyiciler güncelleme ve silmeyi engeller). Sorunun durumu
  son karardır; hiç kararı yoksa pending. "Kararı geri al" yeni bir pending satırıdır, geçmiş silinmez.
- Ana deney soruları buraya girmez: experiment/ana_deney.py /api/questions'ı kullanır, o uç nokta saklamaz.
"""

import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from app.config import get_settings
from app.schemas import QuestionsResponse

SCHEMA_VERSION = 1  # PRAGMA user_version

_SCHEMA = (
    """CREATE TABLE question_sets (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE,
        video_id TEXT NOT NULL,
        duration_seconds REAL,
        created_at TEXT NOT NULL,
        context_mode TEXT NOT NULL,
        transcript_mode TEXT NOT NULL,
        prompt_version TEXT NOT NULL,
        support_prompt_version TEXT,
        model TEXT NOT NULL,
        requested_count INTEGER NOT NULL
    )""",
    """CREATE TABLE questions (
        id TEXT PRIMARY KEY,
        set_id TEXT NOT NULL REFERENCES question_sets(id),
        position INTEGER NOT NULL,
        question TEXT NOT NULL,
        options TEXT NOT NULL,
        correct_index INTEGER NOT NULL,
        explanation TEXT NOT NULL,
        source_quote TEXT NOT NULL,
        source_start_seconds REAL,
        verified INTEGER NOT NULL,
        quote_match TEXT,
        topic TEXT,
        bloom_level TEXT,
        support TEXT,
        UNIQUE (set_id, position)
    )""",
    """CREATE TABLE decisions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        question_id TEXT NOT NULL REFERENCES questions(id),
        decision TEXT NOT NULL CHECK (decision IN ('approved', 'rejected', 'pending')),
        reasons TEXT NOT NULL,
        note TEXT,
        created_at TEXT NOT NULL
    )""",
    "CREATE INDEX decisions_question ON decisions (question_id, id)",
    """CREATE TRIGGER decisions_no_update BEFORE UPDATE ON decisions
        BEGIN SELECT RAISE(ABORT, 'kararlar güncellenmez'); END""",
    """CREATE TRIGGER decisions_no_delete BEFORE DELETE ON decisions
        BEGIN SELECT RAISE(ABORT, 'kararlar silinmez'); END""",
)

# Sorunun son kararı (varsa)
_LATEST = "LEFT JOIN decisions d ON d.id = (SELECT MAX(id) FROM decisions WHERE question_id = q.id)"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _migrate(conn: sqlite3.Connection) -> None:
    """Tabloları ilk kullanımda oluşturur; sürüm user_version'da tutulur."""
    if conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
        return
    conn.execute("BEGIN IMMEDIATE")  # aynı anda iki ilk istek gelirse tabloları yalnızca biri oluşturur
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            for statement in _SCHEMA:
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        elif version != SCHEMA_VERSION:
            raise sqlite3.DatabaseError(f"Veritabanı sürümü {version}; bu uygulama sürüm {SCHEMA_VERSION} bekliyor.")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    path = Path(get_settings().app_db)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10, isolation_level=None)  # işlemler (BEGIN/COMMIT) açıkça yazılır
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        _migrate(conn)
        yield conn
    finally:
        conn.close()


def ensure_ready() -> None:
    """Veritabanı açılabiliyor mu; ücretli üretimden önce denenir ki üretilen sorular kaybolmasın."""
    with _connect():
        pass


def create_set(response: QuestionsResponse, duration_seconds: float | None) -> str:
    """Seti ve sorularını tek işlemde yazar; set kimliğini döndürür."""
    set_id = secrets.token_urlsafe(16)  # tahmin edilemez
    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            conn.execute(
                "INSERT INTO question_sets (id, video_id, duration_seconds, created_at, context_mode, transcript_mode, "
                "prompt_version, support_prompt_version, model, requested_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (set_id, response.video_id, duration_seconds, _now(), response.context_mode, response.transcript_mode,
                 response.prompt_version, response.support_prompt_version, response.model, response.requested_count),
            )
            conn.executemany(
                "INSERT INTO questions (id, set_id, position, question, options, correct_index, explanation, source_quote, "
                "source_start_seconds, verified, quote_match, topic, bloom_level, support) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (secrets.token_urlsafe(8), set_id, position, q.question, json.dumps(q.options, ensure_ascii=False),
                     q.correct_index, q.explanation, q.source_quote, q.source_start_seconds, int(q.verified), q.quote_match,
                     q.topic, q.bloom_level, json.dumps(q.support.model_dump(), ensure_ascii=False) if q.support else None)
                    for position, q in enumerate(response.questions, 1)
                ],
            )
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    return set_id


def _state(row: sqlite3.Row) -> dict:
    return {
        "status": row["decision"] or "pending",
        "reasons": json.loads(row["reasons"]) if row["reasons"] else [],
        "note": row["note"],
        "decided_at": row["decided_at"],
    }


def _question(row: sqlite3.Row) -> dict:
    fields = ("position", "question", "correct_index", "explanation", "source_quote", "source_start_seconds",
              "quote_match", "topic", "bloom_level")
    data = {name: row[name] for name in fields}
    data |= {"question_id": row["id"], "options": json.loads(row["options"]), "verified": bool(row["verified"]), **_state(row)}
    if row["support"]:
        data["support"] = json.loads(row["support"])
    return data


def get_set(set_id: str) -> dict | None:
    """Set, soruları (sırayla) ve güncel durumları; yoksa None. Biçim: schemas.SetResponse."""
    with _connect() as conn:
        row = conn.execute("SELECT * FROM question_sets WHERE id = ?", (set_id,)).fetchone()
        if row is None:
            return None
        questions = [_question(q) for q in conn.execute(
            f"SELECT q.*, d.decision, d.reasons, d.note, d.created_at AS decided_at FROM questions q {_LATEST} "
            "WHERE q.set_id = ? ORDER BY q.position", (set_id,))]
    data = {name: row[name] for name in ("video_id", "duration_seconds", "created_at", "context_mode", "transcript_mode",
                                         "prompt_version", "model", "requested_count")}
    if row["support_prompt_version"]:
        data["support_prompt_version"] = row["support_prompt_version"]
    return {**data, "set_id": row["id"], "returned_count": len(questions),
            "verified_count": sum(q["verified"] for q in questions), "questions": questions}


def list_sets() -> list[dict]:
    """Bütün setler, yeniden eskiye; karar sayılarıyla. Biçim: schemas.SetSummary."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT s.id AS set_id, s.video_id, s.created_at, s.context_mode, s.prompt_version, COUNT(q.id) AS question_count, "
            "SUM(COALESCE(d.decision, 'pending') = 'pending') AS pending_count, "
            "SUM(COALESCE(d.decision, 'pending') = 'approved') AS approved_count, "
            "SUM(COALESCE(d.decision, 'pending') = 'rejected') AS rejected_count "
            f"FROM question_sets s JOIN questions q ON q.set_id = s.id {_LATEST} GROUP BY s.seq ORDER BY s.seq DESC"
        ).fetchall()
    return [dict(row) for row in rows]


def add_decision(set_id: str, question_id: str, decision: str, reasons: list[str], note: str | None) -> dict | None:
    """Karar satırı ekler ve sorunun yeni durumunu döndürür; soru bu sete ait değilse None."""
    created_at = _now()
    with _connect() as conn:
        added = conn.execute(
            "INSERT INTO decisions (question_id, decision, reasons, note, created_at) "
            "SELECT id, ?, ?, ?, ? FROM questions WHERE id = ? AND set_id = ?",
            (decision, json.dumps(reasons), note, created_at, question_id, set_id),
        ).rowcount
    if not added:
        return None
    return {"question_id": question_id, "status": decision, "reasons": reasons, "note": note, "decided_at": created_at}
