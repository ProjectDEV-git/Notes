"""Session storage for NoteTaker.

A SQLite table indexes sessions; the bulky artifacts live on disk beside it:

    ~/.local/share/notetaker/
        notetaker.db
        sessions/<id>/
            audio.wav          full recording (enables --hq re-runs)
            chunks/            transient; kept only if ASR was cut short,
                               which marks the transcript as partial
            transcript.jsonl   appended live, crash-safe
            notes.md           key-idea summary

Session ids are timestamp-prefixed so they sort chronologically.
See docs/BUILD_PLAN.md phase 5.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterable, Iterator

from . import config
from .artifacts import write_text_atomic
from .asr import Segment, read_transcript

# Each entry upgrades the database by one version; PRAGMA user_version records
# how many have run. Append new steps, never edit old ones, so every existing
# library of classes upgrades in place.
_MIGRATIONS: list[str] = [
    """
CREATE TABLE IF NOT EXISTS sessions (
    id           TEXT PRIMARY KEY,
    title        TEXT NOT NULL,
    started_at   TEXT NOT NULL,
    ended_at     TEXT,
    source_kind  TEXT NOT NULL,
    source_name  TEXT,
    language     TEXT,
    duration     REAL DEFAULT 0,
    has_notes    INTEGER DEFAULT 0
);
""",
]
SCHEMA_VERSION = len(_MIGRATIONS)

# A recording touches this file in its class folder every few seconds, so other
# NoteTaker processes know to keep their hands off. A file rather than a
# process id: it works the same on every platform, and a crash or a flat
# battery simply lets it go stale.
RECORDING_MARKER = "recording"
RECORDING_STALE_SECONDS = 60.0

# A deleted class waits here, with its database row beside it, so that one
# wrong click never costs a class.
TRASH_RECORD = "session.json"
TRASH_DAYS = 30

TITLE_MAX = 200


class BusyError(RuntimeError):
    """The class is in use, so it cannot be changed right now."""


def _migrate(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        raise RuntimeError(
            "this class library was written by a newer NoteTaker; run 'notes update'"
        )
    for step in range(version, SCHEMA_VERSION):
        with conn:
            conn.executescript(_MIGRATIONS[step])
            conn.execute(f"PRAGMA user_version = {step + 1}")


def trash_dir(db_path: Path | None = None) -> Path:
    return sessions_dir(db_path).parent / "deleted"


def sessions_dir(db_path: Path | None = None) -> Path:
    """Directory holding session artifacts for a given database.

    Derived from the db location so that passing a temporary db_path keeps
    tests fully isolated from the user's real recordings.
    """
    if db_path is None:
        return config.SESSIONS_DIR
    return Path(db_path).parent / "sessions"


@dataclass
class Session:
    id: str
    title: str
    started_at: str
    ended_at: str | None
    source_kind: str
    source_name: str | None
    language: str | None
    duration: float
    has_notes: bool
    base_dir: Path | None = None  # set when using a non-default database

    @property
    def directory(self) -> Path:
        return (self.base_dir or config.SESSIONS_DIR) / self.id

    @property
    def audio_path(self) -> Path:
        return self.directory / "audio.wav"

    @property
    def transcript_path(self) -> Path:
        return self.directory / "transcript.jsonl"

    @property
    def notes_path(self) -> Path:
        return self.directory / "notes.md"

    @property
    def previous_notes_path(self) -> Path:
        """The notes as they were before they were last replaced."""
        return self.directory / "notes.previous.md"

    @property
    def chunks_dir(self) -> Path:
        return self.directory / "chunks"

    @property
    def transcript_is_partial(self) -> bool:
        """True when transcription was cut short and audio is still unread.

        Leftover chunks are the marker: they are deleted on a clean finish, so
        their presence means the ASR worker never caught up. The transcript on
        disk therefore covers only part of the class, and summarizing it as-is
        would quietly drop the rest.
        """
        if not self.chunks_dir.is_dir():
            return False
        return any(self.chunks_dir.glob("chunk_*.wav"))

    @property
    def is_recording(self) -> bool:
        """True while some NoteTaker process is still recording this class."""
        try:
            touched = (self.directory / RECORDING_MARKER).stat().st_mtime
        except OSError:
            return False
        return time.time() - touched < RECORDING_STALE_SECONDS

    @property
    def is_complete(self) -> bool:
        """False for a session interrupted by a crash or power loss."""
        return self.ended_at is not None


def slugify(text: str, max_length: int = 40) -> str:
    """Filesystem-safe slug that keeps Thai characters intact."""
    text = unicodedata.normalize("NFC", text).strip().lower()
    text = re.sub(r"[\s/\\]+", "-", text)
    text = re.sub(r"[^\w\-\u0E00-\u0E7F]", "", text, flags=re.UNICODE)
    return text.strip("-")[:max_length] or "lecture"


def new_session_id(title: str, when: datetime | None = None) -> str:
    stamp = (when or datetime.now()).strftime("%Y-%m-%d_%H%M")
    return f"{stamp}_{slugify(title)}"


# --------------------------------------------------------------------------
# Database access
# --------------------------------------------------------------------------
@contextmanager
def connect(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    """Open the session database, creating the schema on first use.

    `with conn:` only commits/rolls back, it does NOT close, so the connection
    is closed explicitly in the finally block.
    """
    path = Path(db_path) if db_path else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        # WAL lets a catch-up run read while a recording writes, without
        # "database is locked" errors.
        conn.execute("PRAGMA journal_mode=WAL")
        _migrate(conn)
        yield conn
    finally:
        conn.close()


def _row_to_session(row: sqlite3.Row, base_dir: Path | None = None) -> Session:
    return Session(
        id=row["id"],
        title=row["title"],
        started_at=row["started_at"],
        ended_at=row["ended_at"],
        source_kind=row["source_kind"],
        source_name=row["source_name"],
        language=row["language"],
        duration=row["duration"] or 0.0,
        has_notes=bool(row["has_notes"]),
        base_dir=base_dir,
    )


def create_session(
    title: str,
    source_kind: str,
    source_name: str | None = None,
    db_path: Path | None = None,
) -> Session:
    """Register a new session and create its directory."""
    started = datetime.now()
    session_id = new_session_id(title, started)

    with connect(db_path) as conn:
        # Collision only happens if two recordings start in the same minute
        # with the same title; suffix rather than overwrite.
        existing = {r["id"] for r in conn.execute("SELECT id FROM sessions")}
        # A deleted class may still come back, so its id is taken too.
        if trash_dir(db_path).is_dir():
            existing |= {p.name for p in trash_dir(db_path).iterdir()}
        unique_id, suffix = session_id, 2
        while unique_id in existing:
            unique_id = f"{session_id}-{suffix}"
            suffix += 1
        session_id = unique_id

        conn.execute(
            "INSERT INTO sessions (id, title, started_at, source_kind, source_name) "
            "VALUES (?, ?, ?, ?, ?)",
            (session_id, title, started.isoformat(timespec="seconds"), source_kind, source_name),
        )
        conn.commit()

    (sessions_dir(db_path) / session_id).mkdir(parents=True, exist_ok=True)
    return get_session(session_id, db_path=db_path)  # type: ignore[return-value]


def finish_session(
    session_id: str,
    duration: float,
    language: str | None = None,
    db_path: Path | None = None,
) -> None:
    with connect(db_path) as conn:
        conn.execute(
            "UPDATE sessions SET ended_at = ?, duration = ?, language = COALESCE(?, language) "
            "WHERE id = ?",
            (datetime.now().isoformat(timespec="seconds"), duration, language, session_id),
        )
        conn.commit()


def mark_notes(session_id: str, has_notes: bool = True, db_path: Path | None = None) -> None:
    with connect(db_path) as conn:
        conn.execute("UPDATE sessions SET has_notes = ? WHERE id = ?", (int(has_notes), session_id))
        conn.commit()


def get_session(session_id: str, db_path: Path | None = None) -> Session | None:
    with connect(db_path) as conn:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return _row_to_session(row, sessions_dir(db_path)) if row else None


def list_sessions(limit: int | None = None, db_path: Path | None = None) -> list[Session]:
    """Most recent first."""
    query = "SELECT * FROM sessions ORDER BY started_at DESC"
    if limit:
        query += f" LIMIT {int(limit)}"
    base = sessions_dir(db_path)
    with connect(db_path) as conn:
        return [_row_to_session(r, base) for r in conn.execute(query)]


def resolve_session(selector: str, db_path: Path | None = None) -> Session:
    """Look up by exact id, then by unique id/title substring."""
    exact = get_session(selector, db_path=db_path)
    if exact:
        return exact

    # SQLite's LIKE only folds ASCII case, so fold here too for Thai titles;
    # the query narrows on the raw text and Python does the final check.
    needle = selector.lower()
    pattern = "%" + selector.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    base = sessions_dir(db_path)
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM sessions WHERE id LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' "
            "ORDER BY started_at DESC",
            (pattern, pattern),
        ).fetchall()
    matches = [
        s for s in (_row_to_session(r, base) for r in rows)
        if needle in s.id.lower() or needle in s.title.lower()
    ]
    if not matches:
        raise KeyError(f"no session matching {selector!r}")
    if len(matches) > 1:
        ids = ", ".join(m.id for m in matches[:5])
        raise KeyError(f"{selector!r} is ambiguous, matches: {ids}")
    return matches[0]


def rename_session(session_id: str, title: str, db_path: Path | None = None) -> Session:
    """Give a class another name. Its id, and so its folder, never changes."""
    title = " ".join(str(title or "").split())
    if not title:
        raise ValueError("a class needs a name")
    if len(title) > TITLE_MAX:
        raise ValueError(f"that name is too long (at most {TITLE_MAX} characters)")
    session = _free_session(session_id, db_path)
    if title == session.title:
        return session
    with connect(db_path) as conn:
        conn.execute("UPDATE sessions SET title = ? WHERE id = ?", (title, session_id))
        conn.commit()
    # The notes start with the class name. Change it there too, unless the
    # student has already written a heading of their own.
    if session.notes_path.exists():
        first, newline, rest = session.notes_path.read_text(encoding="utf-8").partition("\n")
        if first.strip() == f"# {session.title}":
            write_text_atomic(session.notes_path, f"# {title}{newline}{rest}")
    return get_session(session_id, db_path=db_path)  # type: ignore[return-value]


def _free_session(session_id: str, db_path: Path | None = None) -> Session:
    session = get_session(session_id, db_path=db_path)
    if session is None:
        raise KeyError("that class no longer exists")
    if session.is_recording:
        raise BusyError("this class is still being recorded")
    return session


@dataclass
class Trashed:
    """A deleted class that can still come back."""

    id: str
    title: str
    deleted_at: str
    row: dict


def _read_trash_record(folder: Path) -> Trashed | None:
    try:
        data = json.loads((folder / TRASH_RECORD).read_text(encoding="utf-8"))
        datetime.fromisoformat(data["deleted_at"])
        row = data["row"]
        if row["id"] != folder.name:
            return None
        return Trashed(row["id"], row["title"], data["deleted_at"], row)
    except (OSError, ValueError, KeyError, TypeError):
        return None  # not something NoteTaker put here: leave it alone


def list_trash(db_path: Path | None = None) -> list[Trashed]:
    """Deleted classes that can be brought back, the latest first."""
    folder = trash_dir(db_path)
    if not folder.is_dir():
        return []
    found = [t for t in map(_read_trash_record, folder.iterdir()) if t]
    return sorted(found, key=lambda t: (t.deleted_at, t.id), reverse=True)


def trash_session(session_id: str, db_path: Path | None = None) -> None:
    """Delete a class in a way that can be undone for TRASH_DAYS days."""
    session = _free_session(session_id, db_path)
    with connect(db_path) as conn:
        row = dict(conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone())
    destination = trash_dir(db_path) / session_id
    destination.parent.mkdir(parents=True, exist_ok=True)
    record = session.directory / TRASH_RECORD
    write_text_atomic(record, json.dumps(
        {"deleted_at": datetime.now().isoformat(timespec="seconds"), "row": row},
        ensure_ascii=False, indent=1))
    try:
        os.replace(session.directory, destination)
    except OSError:
        record.unlink(missing_ok=True)
        raise
    # The row goes last. If that fails, the folder goes back where it was.
    try:
        with connect(db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
    except sqlite3.Error:
        os.replace(destination, session.directory)
        record.unlink(missing_ok=True)
        raise


def restore_session(session_id: str, db_path: Path | None = None) -> Session:
    """Bring a deleted class back exactly as it was."""
    # Looked up in the list rather than used as a path, because the id may
    # come from outside.
    trashed = next((t for t in list_trash(db_path) if t.id == session_id), None)
    if trashed is None:
        raise KeyError("that class cannot be brought back any more")
    source = trash_dir(db_path) / trashed.id
    destination = sessions_dir(db_path) / trashed.id
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source, destination)
    try:
        with connect(db_path) as conn:
            known = {r["name"] for r in conn.execute("PRAGMA table_info(sessions)")}
            row = {k: v for k, v in trashed.row.items() if k in known}
            conn.execute(
                f"INSERT INTO sessions ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
                tuple(row.values()),
            )
            conn.commit()
    except sqlite3.Error:
        os.replace(destination, source)
        raise
    (destination / TRASH_RECORD).unlink(missing_ok=True)
    return get_session(trashed.id, db_path=db_path)  # type: ignore[return-value]


def purge_trash(days: float = TRASH_DAYS, db_path: Path | None = None,
                now: datetime | None = None) -> int:
    """Remove for good what was deleted more than `days` ago. Returns how many."""
    cutoff = (now or datetime.now()) - timedelta(days=days)
    old = [t for t in list_trash(db_path) if datetime.fromisoformat(t.deleted_at) < cutoff]
    for trashed in old:
        shutil.rmtree(trash_dir(db_path) / trashed.id, ignore_errors=True)
    return len(old)


def delete_session(session_id: str, db_path: Path | None = None) -> None:
    """Remove a class at once, for one that never really started."""
    with connect(db_path) as conn:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()
    shutil.rmtree(sessions_dir(db_path) / session_id, ignore_errors=True)


# --------------------------------------------------------------------------
# Artifact helpers
# --------------------------------------------------------------------------
def load_transcript(session: Session) -> list[Segment]:
    """Read a session's transcript, tolerating a torn final line."""
    return read_transcript(session.transcript_path)


def transcript_text(session: Session) -> str:
    return " ".join(s.text for s in load_transcript(session))


def write_transcript(session: Session, segments: Iterable[Segment]) -> Path:
    """Atomically replace a transcript; live recording still uses append writes."""
    text = "".join(segment.to_json() + "\n" for segment in segments)
    write_text_atomic(session.transcript_path, text)
    return session.transcript_path


def write_notes(session: Session, markdown: str, db_path: Path | None = None) -> Path:
    """Replace the notes, keeping the version before: it may hold corrections
    the student made by hand, which writing the notes again would lose."""
    try:
        old = session.notes_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        old = ""
    if old.strip() and old != markdown:
        write_text_atomic(session.previous_notes_path, old)
    write_text_atomic(session.notes_path, markdown)
    mark_notes(session.id, True, db_path=db_path)
    return session.notes_path


def recover_incomplete(db_path: Path | None = None) -> list[Session]:
    """Sessions that never got an ended_at, i.e. interrupted recordings.

    Their transcripts are still on disk and can be summarized normally.
    """
    return [s for s in list_sessions(db_path=db_path) if not s.is_complete]


def pending_sessions(db_path: Path | None = None) -> list[Session]:
    """Classes that were recorded but do not have notes yet, oldest first.

    Two ways a class ends up here:
      * recorded with --later, so it has audio but no transcript
      * transcribed, but summarizing never ran or failed

    Either way the work can still be finished, which is what `catchup` does.
    Oldest first so a school day is written up in the order it happened.
    """
    pending = []
    for session in list_sessions(db_path=db_path):
        # Still being recorded, perhaps in another terminal: catching up on it
        # now would delete the sound it is waiting to transcribe.
        if session.is_recording:
            continue
        # A class whose transcription was cut short still needs finishing even
        # if notes exist: those notes only cover the part that was transcribed.
        if session.has_notes and session.notes_path.exists() and not session.transcript_is_partial:
            continue
        # Needs something to work from: either audio to transcribe, or a
        # transcript to summarize. A session with neither is not recoverable.
        if session.audio_path.exists() or session.transcript_path.exists():
            pending.append(session)
    # started_at has minute resolution, so two back-to-back periods can tie.
    # The id carries the collision suffix, which breaks the tie in real order.
    pending.sort(key=lambda s: (s.started_at, s.id))
    return pending


def audio_to_free(older_than_days: float, db_path: Path | None = None,
                  now: datetime | None = None) -> list[Session]:
    """Classes whose recording can be deleted without losing anything.

    Only classes that are finished: notes written from a complete
    transcript. A class still waiting for `catchup`, or whose transcript was
    cut short, keeps its audio, because that audio is the only way to
    finish it. Oldest first.
    """
    cutoff = (now or datetime.now()).timestamp() - older_than_days * 86400
    pending = {s.id for s in pending_sessions(db_path=db_path)}
    found = []
    for session in list_sessions(db_path=db_path):
        try:
            started = datetime.fromisoformat(session.started_at).timestamp()
        except ValueError:
            continue
        if (
            started <= cutoff
            and session.id not in pending
            and not session.is_recording
            and session.audio_path.exists()
            and session.has_notes
            and session.notes_path.exists()
            and session.transcript_path.exists()
            and not session.transcript_is_partial
        ):
            found.append(session)
    found.sort(key=lambda s: (s.started_at, s.id))
    return found
