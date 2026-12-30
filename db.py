"""Database backend layer: SQLite (default), PostgreSQL or MySQL/MariaDB.

The rest of the app writes plain SQL with ``?`` placeholders through the small
wrapper this module provides. The backend is chosen by the TLM_DATABASE_URL
environment variable:

    (unset)                                  -> local SQLite file (the default)
    postgresql://user:pass@host:5432/dbname  -> PostgreSQL
    mysql://user:pass@host:3306/dbname       -> MySQL / MariaDB

Nothing else in the app needs to know which backend is in use: this module
translates placeholders, upserts, case-insensitive sorting and the schema to
the right dialect, and exposes one ``IntegrityError`` to catch.
"""
import contextlib
import os
import urllib.parse

_URL = os.environ.get("TLM_DATABASE_URL", "").strip()


def _detect():
    if not _URL:
        return "sqlite"
    scheme = urllib.parse.urlparse(_URL).scheme.lower().split("+", 1)[0]
    if scheme in ("postgres", "postgresql"):
        return "postgres"
    if scheme in ("mysql", "mariadb"):
        return "mysql"
    if scheme == "sqlite":
        return "sqlite"
    raise RuntimeError(
        f"TLM_DATABASE_URL has an unsupported scheme {scheme!r}; "
        "use postgresql://, mysql:// or leave it unset for SQLite.")


BACKEND = _detect()
is_sqlite = BACKEND == "sqlite"


# --- dialect tokens for the schema -------------------------------------------

if BACKEND == "postgres":
    _PK = "BIGSERIAL PRIMARY KEY"
    _TXT, _KEYTXT, _PATHTXT = "TEXT", "TEXT", "TEXT"
    _REAL, _INT = "DOUBLE PRECISION", "INTEGER"
elif BACKEND == "mysql":
    _PK = "BIGINT AUTO_INCREMENT PRIMARY KEY"
    _TXT, _KEYTXT, _PATHTXT = "TEXT", "VARCHAR(255)", "VARCHAR(512)"
    _REAL, _INT = "DOUBLE", "INTEGER"
else:  # sqlite
    _PK = "INTEGER PRIMARY KEY"
    _TXT, _KEYTXT, _PATHTXT = "TEXT", "TEXT", "TEXT"
    _REAL, _INT = "REAL", "INTEGER"


def schema_statements():
    """The CREATE statements for the current backend, run on every start."""
    videos_extra = ", KEY videos_finished (finished_at)" if BACKEND == "mysql" else ""
    stmts = [
        f"CREATE TABLE IF NOT EXISTS users ("
        f"id {_PK}, username {_KEYTXT} UNIQUE NOT NULL, password_hash {_TXT} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS sessions ("
        f"token {_KEYTXT} PRIMARY KEY, user_id {_INT} NOT NULL, created_at {_TXT} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS api_tokens ("
        f"id {_PK}, name {_TXT} NOT NULL, token_hash {_KEYTXT} UNIQUE NOT NULL, "
        f"prefix {_TXT} NOT NULL, created_at {_TXT} NOT NULL, last_used_at {_TXT})",
        f"CREATE TABLE IF NOT EXISTS channels ("
        f"id {_PK}, name {_TXT} NOT NULL, type {_TXT} NOT NULL, "
        f"enabled {_INT} NOT NULL DEFAULT 1, config {_TXT} NOT NULL, "
        f"events {_TXT} NOT NULL, include_video {_INT} NOT NULL DEFAULT 0, "
        f"created_at {_TXT} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS settings (skey {_KEYTXT} PRIMARY KEY, value {_TXT} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS printers ("
        f"id {_PK}, name {_KEYTXT} UNIQUE NOT NULL, ip {_TXT} NOT NULL, "
        f"access_code {_TXT} NOT NULL, serial {_TXT}, model {_TXT})",
        f"CREATE TABLE IF NOT EXISTS videos ("
        f"id {_PK}, path {_PATHTXT} UNIQUE NOT NULL, printer {_TXT} NOT NULL, "
        f"print_name {_TXT} NOT NULL, result {_TXT} NOT NULL, finished_at {_KEYTXT} NOT NULL, "
        f"size {_INT} NOT NULL, duration {_REAL}{videos_extra})",
        f"CREATE TABLE IF NOT EXISTS activity ("
        f"id {_PK}, ts {_TXT} NOT NULL, level {_TXT} NOT NULL, printer {_TXT}, message {_TXT} NOT NULL)",
        f"CREATE TABLE IF NOT EXISTS notifications ("
        f"id {_PK}, ts {_TXT} NOT NULL, kind {_TXT} NOT NULL, printer {_TXT}, "
        f"data {_TXT} NOT NULL, seen {_INT} NOT NULL DEFAULT 0)",
    ]
    if BACKEND != "mysql":  # MySQL declares the index inside the table above
        stmts.append("CREATE INDEX IF NOT EXISTS videos_finished ON videos (finished_at)")
    return stmts


# --- SQL translation ---------------------------------------------------------

def translate(sql):
    """Adjust a ``?``-placeholder statement to the current backend's paramstyle."""
    if BACKEND == "sqlite":
        return sql
    # psycopg and PyMySQL both use %s and read a literal % as the start of a
    # placeholder, so double every literal % before turning ? into %s.
    return sql.replace("%", "%%").replace("?", "%s")


def ci(col):
    """A case-insensitive ORDER BY expression for the given column."""
    return f"{col} COLLATE NOCASE" if BACKEND == "sqlite" else f"LOWER({col})"


# The tail for a LIKE that uses backslash as its escape character. MySQL reads a
# backslash inside a string literal as an escape, so it needs a doubled one;
# SQLite and PostgreSQL take the backslash literally.
LIKE_ESCAPE = " ESCAPE '\\\\'" if BACKEND == "mysql" else " ESCAPE '\\'"


def upsert(conflict_col, update_cols):
    """The 'insert or update' tail for an INSERT, by the conflicting column."""
    if BACKEND == "mysql":
        sets = ", ".join(f"{c} = VALUES({c})" for c in update_cols)
        return f" ON DUPLICATE KEY UPDATE {sets}"
    sets = ", ".join(f"{c} = excluded.{c}" for c in update_cols)
    return f" ON CONFLICT({conflict_col}) DO UPDATE SET {sets}"


def reset_identity(conn, table):
    """After rows with explicit ids were inserted, make the next auto id follow them."""
    if BACKEND == "postgres":
        conn.execute(
            f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
            f"(SELECT COALESCE(MAX(id), 0) FROM {table}) + 1, false)")
    elif BACKEND == "mysql":
        row = conn.execute(f"SELECT COALESCE(MAX(id), 0) + 1 AS n FROM {table}").fetchone()
        conn.execute(f"ALTER TABLE {table} AUTO_INCREMENT = {int(row['n'])}")
    # SQLite needs nothing: INTEGER PRIMARY KEY tracks the highest id itself.


# --- connections and the query wrapper ---------------------------------------

def _mysql_params(url):
    parts = urllib.parse.urlparse(url)
    return {
        "host": parts.hostname or "localhost",
        "port": parts.port or 3306,
        "user": urllib.parse.unquote(parts.username) if parts.username else None,
        "password": urllib.parse.unquote(parts.password) if parts.password else "",
        "database": parts.path.lstrip("/") or None,
    }


def _connect(sqlite_path):
    if BACKEND == "sqlite":
        import sqlite3
        conn = sqlite3.connect(sqlite_path, timeout=15)
        conn.row_factory = sqlite3.Row
        return conn
    if BACKEND == "postgres":
        import psycopg
        from psycopg.rows import dict_row
        return psycopg.connect(_URL, row_factory=dict_row)
    import pymysql
    from pymysql.cursors import DictCursor
    return pymysql.connect(cursorclass=DictCursor, autocommit=False,
                           charset="utf8mb4", **_mysql_params(_URL))


def _integrity_errors():
    errors = []
    import sqlite3
    errors.append(sqlite3.IntegrityError)
    try:
        import psycopg
        errors.append(psycopg.errors.IntegrityError)
    except ImportError:
        pass
    try:
        import pymysql
        errors.append(pymysql.err.IntegrityError)
    except ImportError:
        pass
    return tuple(errors)


# A unique-constraint (or other integrity) violation, for any backend.
IntegrityError = _integrity_errors()


class _Result:
    """A thin, uniform view over a DB-API cursor; rows come back as plain dicts."""

    def __init__(self, cursor):
        self._cur = cursor

    def fetchone(self):
        row = self._cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(r) for r in self._cur.fetchall()]

    def __iter__(self):
        for row in self._cur:
            yield dict(row)

    @property
    def rowcount(self):
        return self._cur.rowcount


class Connection:
    """Wraps a raw connection so callers write ``?`` placeholders everywhere."""

    def __init__(self, raw):
        self.raw = raw

    def execute(self, sql, params=()):
        cur = self.raw.cursor()
        cur.execute(translate(sql), tuple(params))
        return _Result(cur)

    def insert(self, sql, params=()):
        """Run an INSERT and return the new auto-increment id."""
        cur = self.raw.cursor()
        if BACKEND == "postgres":
            cur.execute(translate(sql) + " RETURNING id", tuple(params))
            return cur.fetchone()["id"]
        cur.execute(translate(sql), tuple(params))
        return cur.lastrowid


@contextlib.contextmanager
def db(sqlite_path=None):
    """One short-lived connection per operation; commits on success."""
    raw = _connect(sqlite_path)
    try:
        yield Connection(raw)
        raw.commit()
    except Exception:
        raw.rollback()
        raise
    finally:
        raw.close()
