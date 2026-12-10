"""SQLite connection handling and schema creation."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name       TEXT    NOT NULL,
    email           TEXT    NOT NULL COLLATE NOCASE UNIQUE,
    phone           TEXT,
    password_hash   TEXT    NOT NULL,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until    TEXT,
    is_closed       INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    account_number TEXT    NOT NULL UNIQUE,
    balance_minor  INTEGER NOT NULL DEFAULT 0 CHECK (balance_minor >= 0),
    currency       TEXT    NOT NULL DEFAULT 'INR',
    created_at     TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id            INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    reference             TEXT    NOT NULL UNIQUE,
    kind                  TEXT    NOT NULL CHECK (kind IN (
                              'deposit', 'withdrawal', 'transfer_in',
                              'transfer_out', 'bonus', 'adjustment'
                          )),
    type                  TEXT    NOT NULL CHECK (type IN ('credit', 'debit')),
    amount_minor          INTEGER NOT NULL CHECK (amount_minor > 0),
    balance_after_minor   INTEGER NOT NULL CHECK (balance_after_minor >= 0),
    description           TEXT    NOT NULL,
    note                  TEXT,
    category              TEXT,
    status                TEXT    NOT NULL DEFAULT 'completed'
                          CHECK (status IN ('completed', 'failed')),
    counterparty_name     TEXT,
    counterparty_account  TEXT,
    created_at            TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS beneficiaries (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    nickname       TEXT    NOT NULL,
    account_number TEXT    NOT NULL,
    recipient_name TEXT    NOT NULL,
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL,
    UNIQUE (user_id, account_number)
);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind       TEXT    NOT NULL,
    title      TEXT    NOT NULL,
    body       TEXT    NOT NULL,
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS login_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ip_address  TEXT,
    user_agent  TEXT,
    created_at  TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_transactions_account_date
    ON transactions (account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_reference
    ON transactions (reference);
CREATE INDEX IF NOT EXISTS idx_notifications_user
    ON notifications (user_id, is_read, created_at DESC);
"""


def get_db() -> sqlite3.Connection:
    """Return the per-request database connection, creating it if needed."""
    if "db" not in g:
        path = Path(current_app.config["DATABASE_PATH"])
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 15000")
        if str(path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
        g.db = conn
    return g.db


@contextmanager
def transaction():
    """Run a block inside one atomic SQLite transaction."""
    conn = get_db()
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


def close_db(_exception=None):
    """Close the request connection when the app context ends."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    """Create all tables and indexes if they do not exist."""
    conn = get_db()
    conn.executescript(SCHEMA)


def init_app(app):
    """Register database lifecycle hooks on the application."""
    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()
