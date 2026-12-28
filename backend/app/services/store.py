"""Videolar, soru setleri ve öğretmen kararları için kalıcı kayıt (SQLite, Aşama 13).

- Python'un kendi sqlite3 modülü; dosya APP_DB ayarında (varsayılan backend/data/uygulama.db, git dışında).
- Her işlem kendi bağlantısını açıp kapatır: FastAPI eşzamanlı işlevleri ayrı iş parçacıklarında çalıştırır.
- `decisions` tablosuna yalnızca satır eklenir (tetikleyiciler güncelleme ve silmeyi engeller). Sorunun durumu
  son karardır; hiç kararı yoksa pending. "Kararı geri al" yeni bir pending satırıdır, geçmiş silinmez.
- Şema sürümleri sırayla uygulanır (_MIGRATIONS); geçiş tek işlemdir, hata olursa hiçbir şey değişmez.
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
from app.schemas import DetailedSummary, QuestionsResponse

# Sürüm 1: setler, sorular, kararlar
_V1 = (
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

# Sürüm 2: video kaydı (özet boş olabilir) ve öğrenci alıştırmasının kodu
_V2 = (
    """CREATE TABLE videos (
        video_id TEXT PRIMARY KEY,
        title TEXT,
        duration_seconds REAL,
        summary TEXT,
        topics TEXT,
        summary_model TEXT,
        summary_at TEXT,
        created_at TEXT NOT NULL
    )""",
    """INSERT INTO videos (video_id, duration_seconds, created_at)
        SELECT video_id, MAX(duration_seconds), MIN(created_at) FROM question_sets GROUP BY video_id""",
    "ALTER TABLE question_sets ADD COLUMN practice_token TEXT",
    "CREATE UNIQUE INDEX question_sets_practice ON question_sets (practice_token)",
)

# Sürüm 3: ayrıntılı özet (JSON) ve istem sürümü. Eski biçimli özet (summary, topics) olduğu gibi kalır
_V3 = (
    "ALTER TABLE videos ADD COLUMN detailed_summary TEXT",
    "ALTER TABLE videos ADD COLUMN detailed_summary_version TEXT",
    "ALTER TABLE videos ADD COLUMN detailed_summary_at TEXT",
)

# Sürüm 4: paylaşım modunun günlük üretim sayıları (app/routers_jobs.py)
_V4 = ("CREATE TABLE daily_usage (day TEXT NOT NULL, kind TEXT NOT NULL, used INTEGER NOT NULL, PRIMARY KEY (day, kind))",)

_MIGRATIONS = (_V1, _V2, _V3, _V4)  # sıra: sürüm 0 -> 1, 1 -> 2, 2 -> 3, 3 -> 4
SCHEMA_VERSION = len(_MIGRATIONS)  # PRAGMA user_version

# Sorunun son kararı (varsa)
_LATEST = "LEFT JOIN decisions d ON d.id = (SELECT MAX(id) FROM decisions WHERE question_id = q.id)"
_COUNTS = (
    "COUNT(q.id) AS question_count, "
    "SUM(COALESCE(d.decision, 'pending') = 'pending') AS pending_count, "
    "SUM(COALESCE(d.decision, 'pending') = 'approved') AS approved_count, "
    "SUM(COALESCE(d.decision, 'pending') = 'rejected') AS rejected_count"
)
# Videodaki sıra; kaynağı bulunamayanlar sonda. Saklanan position değişmez
_BY_SOURCE = "ORDER BY q.source_start_seconds IS NULL, q.source_start_seconds, q.position"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _migrate(conn: sqlite3.Connection) -> None:
    """Eksik şema sürümlerini tek işlemde uygular; sürüm user_version'da tutulur."""
    if conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
        return
    conn.execute("BEGIN IMMEDIATE")  # aynı anda iki ilk istek gelirse tabloları yalnızca biri oluşturur
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise sqlite3.DatabaseError(f"Veritabanı sürümü {version}; bu uygulama sürüm {SCHEMA_VERSION} bekliyor.")
        for statements in _MIGRATIONS[version:]:
            for statement in statements:
                conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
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


@contextmanager
def _transaction() -> Iterator[sqlite3.Connection]:
    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise


def ensure_ready() -> None:
    """Veritabanı açılabiliyor mu; ücretli üretimden önce denenir ki üretilen sorular kaybolmasın."""
    with _connect():
        pass


def _ensure_video(conn: sqlite3.Connection, video_id: str, duration_seconds: float | None) -> None:
    """Video satırı yoksa özeti boş olarak ekler; bilinen süreyi yazar, bilinmeyen süre eskisini silmez."""
    conn.execute(
        "INSERT INTO videos (video_id, duration_seconds, created_at) VALUES (?, ?, ?) ON CONFLICT (video_id) "
        "DO UPDATE SET duration_seconds = COALESCE(excluded.duration_seconds, duration_seconds)",
        (video_id, duration_seconds, _now()),
    )


def create_set(response: QuestionsResponse, duration_seconds: float | None) -> str:
    """Seti ve sorularını tek işlemde yazar; set kimliğini döndürür."""
    set_id = secrets.token_urlsafe(16)  # tahmin edilemez
    with _transaction() as conn:
        _ensure_video(conn, response.video_id, duration_seconds)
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
    """Set, soruları (videodaki sıraya göre) ve güncel durumları; yoksa None. Biçim: schemas.SetResponse."""
    with _connect() as conn:
        row = conn.execute("SELECT s.*, v.title FROM question_sets s JOIN videos v ON v.video_id = s.video_id "
                           "WHERE s.id = ?", (set_id,)).fetchone()
        if row is None:
            return None
        questions = [_question(q) for q in conn.execute(
            f"SELECT q.*, d.decision, d.reasons, d.note, d.created_at AS decided_at FROM questions q {_LATEST} "
            f"WHERE q.set_id = ? {_BY_SOURCE}", (set_id,))]
    data = {name: row[name] for name in ("video_id", "title", "practice_token", "duration_seconds", "created_at", "context_mode", "transcript_mode",
                                         "prompt_version", "model", "requested_count")}
    if row["support_prompt_version"]:
        data["support_prompt_version"] = row["support_prompt_version"]
    return {**data, "set_id": row["id"], "returned_count": len(questions),
            "verified_count": sum(q["verified"] for q in questions), "questions": questions}


def _set_rows(conn: sqlite3.Connection, video_id: str | None = None) -> list[dict]:
    where, params = ("WHERE s.video_id = ? ", (video_id,)) if video_id else ("", ())
    return [dict(row) for row in conn.execute(
        "SELECT s.id AS set_id, s.video_id, v.title, s.created_at, s.context_mode, s.prompt_version, s.practice_token, "
        f"{_COUNTS} FROM question_sets s JOIN videos v ON v.video_id = s.video_id JOIN questions q ON q.set_id = s.id "
        f"{_LATEST} {where}GROUP BY s.seq ORDER BY s.seq DESC", params)]


def list_sets() -> list[dict]:
    """Bütün setler, yeniden eskiye; karar sayılarıyla. Biçim: schemas.SetSummary."""
    with _connect() as conn:
        return _set_rows(conn)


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


# --- Videolar ---------------------------------------------------------------------------


def save_detailed_summary(video_id: str, summary: DetailedSummary, version: str, duration_seconds: float | None) -> None:
    """Ayrıntılı özeti yazar; varsa eski biçimli özete dokunmaz."""
    with _transaction() as conn:
        _ensure_video(conn, video_id, duration_seconds)
        conn.execute("UPDATE videos SET detailed_summary = ?, detailed_summary_version = ?, detailed_summary_at = ? "
                     "WHERE video_id = ?", (summary.model_dump_json(), version, _now(), video_id))


def save_title(video_id: str, title: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE videos SET title = ? WHERE video_id = ?", (title, video_id))


def get_video(video_id: str) -> dict | None:
    """Kayıtlı video, özetleri (yoksa null) ve setleri; yoksa None. Biçim: schemas.VideoResponse."""
    with _connect() as conn:
        row = conn.execute("SELECT * FROM videos WHERE video_id = ?", (video_id,)).fetchone()
        if row is None:
            return None
        sets = _set_rows(conn, video_id)
    data = {name: row[name] for name in ("video_id", "title", "duration_seconds", "summary", "summary_model",
                                         "detailed_summary_version", "created_at")}
    detailed = json.loads(row["detailed_summary"]) if row["detailed_summary"] else None
    return {**data, "topics": json.loads(row["topics"] or "[]"), "detailed_summary": detailed, "sets": sets}


def list_videos() -> list[dict]:
    """Bütün videolar, son işleme göre (özet, set ya da karar) yeniden eskiye. Biçim: schemas.VideoSummary."""
    with _connect() as conn:
        latest: dict[str, dict] = {}
        for row in _set_rows(conn):  # yeniden eskiye: her videonun ilk satırı en son setidir
            latest.setdefault(row["video_id"], row)
        videos = conn.execute(
            "SELECT v.*, MAX(v.created_at, COALESCE(v.summary_at, ''), COALESCE(v.detailed_summary_at, ''), "
            "COALESCE((SELECT MAX(created_at) FROM question_sets WHERE video_id = v.video_id), ''), "
            "COALESCE((SELECT MAX(d.created_at) FROM decisions d JOIN questions q ON q.id = d.question_id "
            "JOIN question_sets s ON s.id = q.set_id WHERE s.video_id = v.video_id), '')) AS last_activity "
            "FROM videos v ORDER BY last_activity DESC, v.rowid DESC").fetchall()
    return [{"video_id": v["video_id"], "title": v["title"], "duration_seconds": v["duration_seconds"],
             "has_summary": v["summary"] is not None or v["detailed_summary"] is not None, "last_set": latest.get(v["video_id"])} for v in videos]


# --- Paylaşım modunun günlük sınırı -----------------------------------------------------


def daily_usage(day: str, kind: str) -> int:
    with _connect() as conn:
        row = conn.execute("SELECT used FROM daily_usage WHERE day = ? AND kind = ?", (day, kind)).fetchone()
    return row["used"] if row else 0


def use_daily(day: str, kind: str, limit: int) -> bool:
    """Günlük haktan bir tane düşer; hak kalmadıysa düşmez ve False döner."""
    with _transaction() as conn:
        conn.execute("INSERT INTO daily_usage VALUES (?, ?, 0) ON CONFLICT DO NOTHING", (day, kind))
        return conn.execute("UPDATE daily_usage SET used = used + 1 WHERE day = ? AND kind = ? AND used < ?",
                            (day, kind, limit)).rowcount == 1


# --- Öğrenci alıştırması ----------------------------------------------------------------


class NoApprovedQuestion(Exception):
    """Sette onaylı soru yok; alıştırma kodu üretilmez."""


def practice_token(set_id: str) -> str | None:
    """Setin alıştırma kodu; yoksa üretir. Set yoksa None, onaylı soru yoksa NoApprovedQuestion."""
    with _transaction() as conn:
        row = conn.execute("SELECT practice_token FROM question_sets WHERE id = ?", (set_id,)).fetchone()
        if row is None:
            return None
        if row["practice_token"]:
            return row["practice_token"]
        if not conn.execute(f"SELECT 1 FROM questions q {_LATEST} WHERE q.set_id = ? AND d.decision = 'approved'",
                            (set_id,)).fetchone():
            raise NoApprovedQuestion
        token = secrets.token_urlsafe(16)
        conn.execute("UPDATE question_sets SET practice_token = ? WHERE id = ?", (token, set_id))
    return token


def get_practice(token: str) -> dict | None:
    """Öğrencinin göreceği veri: yalnızca o anda onaylı sorular. Set kimliği ve karar bilgisi bilerek yok."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT s.id, s.video_id, v.title, COALESCE(s.duration_seconds, v.duration_seconds) AS duration_seconds "
            "FROM question_sets s JOIN videos v ON v.video_id = s.video_id WHERE s.practice_token = ?", (token,)).fetchone()
        if row is None:
            return None
        questions = conn.execute(
            f"SELECT q.* FROM questions q {_LATEST} WHERE q.set_id = ? AND d.decision = 'approved' {_BY_SOURCE}",
            (row["id"],)).fetchall()
    return {
        **{name: row[name] for name in ("video_id", "title", "duration_seconds")},
        "questions": [
            {**{name: q[name] for name in ("question", "correct_index", "explanation", "source_start_seconds")},
             "options": json.loads(q["options"]),
             # Kaynağı bulunamayan sorudaki alıntıyı model yazmıştır, videodan değildir
             "source_quote": q["source_quote"] if q["source_start_seconds"] is not None else None}
            for q in questions
        ],
    }
