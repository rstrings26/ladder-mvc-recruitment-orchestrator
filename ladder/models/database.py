"""Database access point.

DESIGN PATTERN (Creational): SINGLETON
--------------------------------------
Every model talks to exactly one ``Database`` object. The instance owns the
single SQLite connection and a re-entrant lock, so no two parts of the program
can open competing connections to the same file.  Use ``Database.configure``
once at start-up and ``Database.instance()`` everywhere else.
"""
import sqlite3
import threading

from .profile_fields import NEW_COLUMNS

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('student','employer','admin')),
    name          TEXT NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS student_profiles (
    user_id     INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    university  TEXT NOT NULL DEFAULT '',
    degree      TEXT NOT NULL DEFAULT '',
    semester    INTEGER,
    gpa         REAL,
    skills      TEXT NOT NULL DEFAULT '',
    bio         TEXT NOT NULL DEFAULT '',
    phone       TEXT NOT NULL DEFAULT '',
    resume_file TEXT
);

CREATE TABLE IF NOT EXISTS employer_profiles (
    user_id  INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    company  TEXT NOT NULL,
    industry TEXT NOT NULL DEFAULT '',
    city     TEXT NOT NULL DEFAULT '',
    website  TEXT NOT NULL DEFAULT '',
    about    TEXT NOT NULL DEFAULT '',
    approved INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS internships (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    employer_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title          TEXT NOT NULL,
    category       TEXT NOT NULL,
    description    TEXT NOT NULL,
    skills         TEXT NOT NULL DEFAULT '',
    location       TEXT NOT NULL,
    mode           TEXT NOT NULL CHECK (mode IN ('onsite','hybrid','remote')),
    stipend        INTEGER NOT NULL DEFAULT 0,
    duration_weeks INTEGER NOT NULL DEFAULT 8,
    openings       INTEGER NOT NULL DEFAULT 1,
    deadline       TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','closed','removed')),
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS applications (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    internship_id INTEGER NOT NULL REFERENCES internships(id) ON DELETE CASCADE,
    student_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    cover_letter  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'submitted',
    employer_note TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (internship_id, student_id)
);

CREATE TABLE IF NOT EXISTS application_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    from_status    TEXT,
    to_status      TEXT NOT NULL,
    actor_role     TEXT NOT NULL,
    note           TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS interviews (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL UNIQUE REFERENCES applications(id) ON DELETE CASCADE,
    starts_at_utc  TEXT NOT NULL,
    ends_at_utc    TEXT NOT NULL,
    timezone       TEXT NOT NULL,
    location       TEXT NOT NULL DEFAULT '',
    notes          TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS saved_internships (
    student_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    internship_id INTEGER NOT NULL REFERENCES internships(id) ON DELETE CASCADE,
    PRIMARY KEY (student_id, internship_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message    TEXT NOT NULL,
    link       TEXT NOT NULL DEFAULT '',
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id   INTEGER,
    event      TEXT NOT NULL,
    detail     TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


class Database:
    """Thread-safe singleton wrapper around one SQLite connection."""

    _instance = None
    _guard = threading.Lock()

    def __init__(self, path):
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._add_missing_columns()
        self._conn.commit()

    def _add_missing_columns(self):
        """Upgrade an existing database file in place (names come from our own list)."""
        for table, column in NEW_COLUMNS:
            have = {r["name"] for r in self._conn.execute(f"PRAGMA table_info({table})")}
            if column not in have:
                self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

    # -- singleton access -------------------------------------------------
    @classmethod
    def configure(cls, path):
        """(Re)create the one shared instance for ``path``."""
        with cls._guard:
            if cls._instance is not None:
                cls._instance.close()
            cls._instance = cls(path)
            return cls._instance

    @classmethod
    def instance(cls):
        if cls._instance is None:
            raise RuntimeError("Database.configure(path) must be called first")
        return cls._instance

    # -- query helpers ----------------------------------------------------
    def execute(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur.lastrowid

    def one(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def all(self, sql, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    def close(self):
        with self._lock:
            self._conn.close()
