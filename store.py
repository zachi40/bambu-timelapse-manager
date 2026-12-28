"""SQLite storage of the web app: users, sessions, settings, printers, videos, activity.

Secrets (printer access codes, serial numbers, the Telegram bot token) are
stored encrypted. The key comes from the TLM_SECRET_KEY environment variable,
or from the file secret.key in the data folder, which is created on first run.
"""
import base64
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime

from cryptography.fernet import Fernet, InvalidToken

_HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("TLM_DATA_DIR", os.path.join(_HERE, "data"))
VIDEOS_DIR = os.environ.get("TLM_VIDEOS_DIR", os.path.join(_HERE, "timelapse"))
DB_PATH = os.path.join(DATA_DIR, "app.db")
THUMBS_DIR = os.path.join(DATA_DIR, "thumbs")

ACTIVITY_KEEP = 5000  # older activity rows are removed
NOTIFICATIONS_KEEP = 200

# The options of the watcher. Each one corresponds to a command-line flag of main.py.
DEFAULT_SETTINGS = {
    "save_all_events": False,      # --save-all-events
    "delete_from_printer": False,  # off = --do-not-delete
    "convert": False,              # off = --no-make-streamable
    "use_gpu": False,              # off = --no-gpu
    "upscale": False,              # --upscale
    "speed": 1.0,                  # --speed
    "keep_after_upload": True,     # --keep-after-upload
    "telegram_bot_token": "",
    "telegram_channel_id": "",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, user_id INTEGER NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS api_tokens (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT UNIQUE NOT NULL,
    prefix TEXT NOT NULL, created_at TEXT NOT NULL, last_used_at TEXT);
CREATE TABLE IF NOT EXISTS channels (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, type TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, config TEXT NOT NULL,
    events TEXT NOT NULL, include_video INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS printers (
    id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, ip TEXT NOT NULL,
    access_code TEXT NOT NULL, serial TEXT, model TEXT);
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, printer TEXT NOT NULL,
    print_name TEXT NOT NULL, result TEXT NOT NULL, finished_at TEXT NOT NULL,
    size INTEGER NOT NULL, duration REAL);
CREATE INDEX IF NOT EXISTS videos_finished ON videos (finished_at);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY, ts TEXT NOT NULL, level TEXT NOT NULL,
    printer TEXT, message TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL,
    printer TEXT, data TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0);
"""


@contextlib.contextmanager
def db():
    """One short-lived connection per operation; safe to use from any thread."""
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(THUMBS_DIR, exist_ok=True)
    os.makedirs(VIDEOS_DIR, exist_ok=True)
    _cipher()  # creates the key file on first run
    with db() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        rewritten = _encrypt_existing(conn)
        _migrate_telegram_channel(conn)
    if rewritten:
        # SQLite keeps old row contents in unused pages and in the write-ahead
        # log; rebuild the file so the clear text is really gone from the disk.
        conn = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
        try:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            conn.execute("VACUUM")
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            conn.close()


# --- encryption of secrets ---------------------------------------------------

ENCRYPTED = "enc:v1:"
SECRET_SETTINGS = ("telegram_bot_token",)
_cipher_instance = None


def _cipher():
    global _cipher_instance
    if _cipher_instance is None:
        passphrase = os.environ.get("TLM_SECRET_KEY")
        if passphrase:
            key = base64.urlsafe_b64encode(hashlib.sha256(passphrase.encode()).digest())
        else:
            key_path = os.path.join(DATA_DIR, "secret.key")
            if not os.path.exists(key_path):
                with open(key_path, "wb") as f:
                    f.write(Fernet.generate_key())
                try:
                    os.chmod(key_path, 0o600)
                except OSError:
                    pass  # not supported on this file system
            with open(key_path, "rb") as f:
                key = f.read().strip()
        _cipher_instance = Fernet(key)
    return _cipher_instance


def encrypt(text):
    """Encrypt a secret for storage. Empty values stay as they are."""
    if not text or text.startswith(ENCRYPTED):
        return text
    return ENCRYPTED + _cipher().encrypt(text.encode()).decode()


def decrypt(value):
    """The clear text of a stored secret; '' when the key no longer matches."""
    if not value or not value.startswith(ENCRYPTED):
        return value
    try:
        return _cipher().decrypt(value[len(ENCRYPTED):].encode()).decode()
    except InvalidToken:
        return ""


def _encrypt_existing(conn):
    """Encrypt secrets that an older version of the app stored as clear text.

    Returns True when something had to be rewritten.
    """
    rewritten = False
    for row in conn.execute("SELECT id, access_code, serial FROM printers").fetchall():
        code, serial = encrypt(row["access_code"]), encrypt(row["serial"])
        if (code, serial) != (row["access_code"], row["serial"]):
            conn.execute("UPDATE printers SET access_code = ?, serial = ? WHERE id = ?",
                         (code, serial, row["id"]))
            rewritten = True
    for key in SECRET_SETTINGS:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row and encrypt(json.loads(row["value"])) != json.loads(row["value"]):
            conn.execute("UPDATE settings SET value = ? WHERE key = ?",
                         (json.dumps(encrypt(json.loads(row["value"]))), key))
            rewritten = True
    # Older versions wrote the serial number into the activity log.
    deleted = conn.execute("DELETE FROM activity WHERE message LIKE 'detected serial number %'")
    return rewritten or deleted.rowcount > 0


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


# --- users and sessions ------------------------------------------------------

def _hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def has_user():
    with db() as conn:
        return conn.execute("SELECT 1 FROM users LIMIT 1").fetchone() is not None


def create_user(username, password):
    with db() as conn:
        cur = conn.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)",
                           (username, _hash_password(password)))
        return cur.lastrowid


def check_login(username, password):
    """Returns the user id, or None when the name or password is wrong."""
    with db() as conn:
        row = conn.execute("SELECT id, password_hash FROM users WHERE username = ?",
                           (username,)).fetchone()
    if not row:
        return None
    _, salt_hex, _ = row["password_hash"].split("$")
    expected = _hash_password(password, bytes.fromhex(salt_hex))
    return row["id"] if hmac.compare_digest(expected, row["password_hash"]) else None


def set_password(user_id, password):
    with db() as conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                     (_hash_password(password), user_id))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    with db() as conn:
        conn.execute("INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                     (token, user_id, now_iso()))
    return token


def session_user(token):
    if not token:
        return None
    with db() as conn:
        row = conn.execute(
            "SELECT users.id, users.username FROM sessions JOIN users ON users.id = sessions.user_id "
            "WHERE sessions.token = ?", (token,)).fetchone()
    return dict(row) if row else None


def delete_session(token):
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


# --- API tokens --------------------------------------------------------------
# Long-lived keys for other programs to read the library and download videos
# over HTTP, without a browser login. Only the SHA-256 hash is stored, so the
# full token is shown to the user only once, when it is created.

TOKEN_PREFIX = "tlm_"


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_api_token(name):
    """Make a new token. The returned dict holds the full token once; it is never stored."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    created = now_iso()
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO api_tokens (name, token_hash, prefix, created_at) VALUES (?, ?, ?, ?)",
            (name, _token_hash(token), token[:12], created))
    return {"id": cur.lastrowid, "name": name, "token": token, "prefix": token[:12],
            "created_at": created, "last_used_at": None}


def list_api_tokens():
    """Every token without its secret: id, name, prefix, created and last-used times."""
    with db() as conn:
        rows = conn.execute("SELECT id, name, prefix, created_at, last_used_at "
                            "FROM api_tokens ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def delete_api_token(token_id):
    with db() as conn:
        conn.execute("DELETE FROM api_tokens WHERE id = ?", (token_id,))


def api_token_user(token):
    """A synthetic user for a valid API token, or None. Records when it was last used."""
    if not token or not token.startswith(TOKEN_PREFIX):
        return None
    with db() as conn:
        row = conn.execute("SELECT id, name FROM api_tokens WHERE token_hash = ?",
                           (_token_hash(token),)).fetchone()
        if not row:
            return None
        conn.execute("UPDATE api_tokens SET last_used_at = ? WHERE id = ?", (now_iso(), row["id"]))
    return {"id": None, "username": f"token:{row['name']}", "token_id": row["id"]}


# --- notification channels ---------------------------------------------------
# Where events are delivered: email (SMTP), Telegram, WhatsApp (Meta Cloud API)
# and webhooks. Each channel's config is stored as one encrypted JSON blob,
# because it holds secrets (passwords, tokens, webhook header values).

CHANNEL_TYPES = ("email", "telegram", "whatsapp", "webhook")
EVENT_TYPES = ("completed", "failed", "alert", "import")

# Secret fields per channel type, hidden from the browser and kept on update
# when sent back empty. "headers" is the webhook's list of {name, value}.
CHANNEL_SECRETS = {
    "email": ("password",),
    "telegram": ("bot_token",),
    "whatsapp": ("access_token",),
    "webhook": ("headers",),
}


def _mask_channel_config(ctype, config):
    """Config as the browser may see it: secret values removed, only a flag that one is set."""
    out = dict(config)
    for field in CHANNEL_SECRETS.get(ctype, ()):
        if field == "headers":
            out["headers"] = [{"name": h.get("name", ""), "value": "",
                               "value_set": bool(h.get("value"))}
                              for h in config.get("headers", [])]
        else:
            out[field + "_set"] = bool(config.get(field))
            out[field] = ""
    return out


def _merge_channel_secrets(ctype, new_config, old_config):
    """On update, a blank secret means 'keep the stored one'."""
    out = dict(new_config)
    old_config = old_config or {}
    for field in CHANNEL_SECRETS.get(ctype, ()):
        if field == "headers":
            old_by_name = {h.get("name"): h.get("value", "") for h in old_config.get("headers", [])}
            merged = []
            for h in new_config.get("headers", []):
                name = (h.get("name") or "").strip()
                if not name:
                    continue
                value = h.get("value") or ""
                if not value and name in old_by_name:
                    value = old_by_name[name]
                merged.append({"name": name, "value": value})
            out["headers"] = merged
        elif not new_config.get(field) and old_config.get(field):
            out[field] = old_config[field]
    return out


def _channel_public(row):
    config = json.loads(decrypt(row["config"]))
    return {"id": row["id"], "name": row["name"], "type": row["type"],
            "enabled": bool(row["enabled"]), "events": json.loads(row["events"]),
            "include_video": bool(row["include_video"]), "created_at": row["created_at"],
            "config": _mask_channel_config(row["type"], config)}


def _channel_internal(row):
    """A channel with its secrets in clear text, for the code that sends to it."""
    return {"id": row["id"], "name": row["name"], "type": row["type"],
            "enabled": bool(row["enabled"]), "events": set(json.loads(row["events"])),
            "include_video": bool(row["include_video"]),
            "config": json.loads(decrypt(row["config"]))}


def add_channel(name, ctype, config, events, include_video, enabled=True):
    blob = encrypt(json.dumps(config))
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO channels (name, type, enabled, config, events, include_video, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, ctype, int(enabled), blob, json.dumps(sorted(events)),
             int(include_video), now_iso()))
        return cur.lastrowid


def update_channel(channel_id, name, config, events, include_video, enabled):
    """Replace a channel's fields. config must already have its secrets merged and be clear text."""
    with db() as conn:
        conn.execute(
            "UPDATE channels SET name = ?, enabled = ?, config = ?, events = ?, include_video = ? "
            "WHERE id = ?",
            (name, int(enabled), encrypt(json.dumps(config)), json.dumps(sorted(events)),
             int(include_video), channel_id))


def delete_channel(channel_id):
    with db() as conn:
        conn.execute("DELETE FROM channels WHERE id = ?", (channel_id,))


def list_channels():
    with db() as conn:
        rows = conn.execute("SELECT * FROM channels ORDER BY id").fetchall()
    return [_channel_public(r) for r in rows]


def get_channel_public(channel_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM channels WHERE id = ?", (channel_id,)).fetchone()
    return _channel_public(row) if row else None


def get_channel_raw(channel_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM channels WHERE id = ?", (channel_id,)).fetchone()
    return _channel_internal(row) if row else None


def channels_for_event(event_type):
    """Enabled channels that asked for this event type, with clear-text config."""
    with db() as conn:
        rows = conn.execute("SELECT * FROM channels WHERE enabled = 1").fetchall()
    out = []
    for row in rows:
        if event_type in json.loads(row["events"]):
            out.append(_channel_internal(row))
    return out


def _migrate_telegram_channel(conn):
    """One-time: turn an existing Telegram setting into a Telegram channel."""
    if conn.execute("SELECT 1 FROM channels LIMIT 1").fetchone():
        return
    token_row = conn.execute("SELECT value FROM settings WHERE key = 'telegram_bot_token'").fetchone()
    chat_row = conn.execute("SELECT value FROM settings WHERE key = 'telegram_channel_id'").fetchone()
    token = decrypt(json.loads(token_row["value"])) if token_row else ""
    chat_id = json.loads(chat_row["value"]) if chat_row else ""
    if not token or not chat_id:
        return
    config = {"bot_token": token, "chat_id": chat_id}
    conn.execute(
        "INSERT INTO channels (name, type, enabled, config, events, include_video, created_at) "
        "VALUES (?, 'telegram', 1, ?, ?, 1, ?)",
        ("Telegram", encrypt(json.dumps(config)),
         json.dumps(["completed", "failed"]), now_iso()))


# --- settings ----------------------------------------------------------------

def get_settings():
    settings = dict(DEFAULT_SETTINGS)
    with db() as conn:
        for row in conn.execute("SELECT key, value FROM settings"):
            if row["key"] in settings:
                settings[row["key"]] = json.loads(row["value"])
    for key in SECRET_SETTINGS:
        settings[key] = decrypt(settings[key])
    return settings


def update_settings(changes):
    with db() as conn:
        for key, value in changes.items():
            if key in SECRET_SETTINGS:
                value = encrypt(value)
            if key in DEFAULT_SETTINGS:
                conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                             (key, json.dumps(value)))


# --- printers ----------------------------------------------------------------

PRINTER_SECRETS = ("access_code", "serial")


def _printer(row):
    """A printer row with its secrets in clear text, for the code that connects to it."""
    printer = dict(row)
    for key in PRINTER_SECRETS:
        printer[key] = decrypt(printer[key])
    return printer


def list_printers():
    with db() as conn:
        return [_printer(r) for r in conn.execute("SELECT * FROM printers ORDER BY name COLLATE NOCASE")]


def get_printer(printer_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM printers WHERE id = ?", (printer_id,)).fetchone()
    return _printer(row) if row else None


def add_printer(name, ip, access_code, serial=None, model=None):
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO printers (name, ip, access_code, serial, model) VALUES (?, ?, ?, ?, ?)",
            (name, ip, encrypt(access_code), encrypt(serial or None), model or None))
        return cur.lastrowid


def update_printer(printer_id, **fields):
    allowed = {k: v for k, v in fields.items() if k in ("name", "ip", "access_code", "serial", "model")}
    if not allowed:
        return
    for key in PRINTER_SECRETS:
        if key in allowed:
            allowed[key] = encrypt(allowed[key])
    with db() as conn:
        old = conn.execute("SELECT name FROM printers WHERE id = ?", (printer_id,)).fetchone()
        sets = ", ".join(f"{k} = ?" for k in allowed)
        conn.execute(f"UPDATE printers SET {sets} WHERE id = ?", (*allowed.values(), printer_id))
        if old and "name" in allowed and allowed["name"] != old["name"]:
            conn.execute("UPDATE videos SET printer = ? WHERE printer = ?", (allowed["name"], old["name"]))


def delete_printer(printer_id):
    with db() as conn:
        conn.execute("DELETE FROM printers WHERE id = ?", (printer_id,))


# --- videos ------------------------------------------------------------------

def upsert_video(path, printer, print_name, result, finished_at, size, duration):
    with db() as conn:
        conn.execute(
            "INSERT INTO videos (path, printer, print_name, result, finished_at, size, duration) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(path) DO UPDATE SET printer = excluded.printer, "
            "print_name = excluded.print_name, result = excluded.result, "
            "finished_at = excluded.finished_at, size = excluded.size, duration = excluded.duration",
            (path, printer, print_name, result, finished_at, size, duration))


def video_paths():
    with db() as conn:
        return {r["path"]: r["id"] for r in conn.execute("SELECT id, path FROM videos")}


def get_video(video_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
    return dict(row) if row else None


def delete_video(video_id):
    with db() as conn:
        conn.execute("DELETE FROM videos WHERE id = ?", (video_id,))


SORTS = {
    "newest": "finished_at DESC, id DESC",
    "oldest": "finished_at ASC, id ASC",
    "largest": "size DESC",
    "name": "print_name COLLATE NOCASE ASC, finished_at DESC",
}


def _video_filter(q=None, printer=None, result=None, date_from=None, date_to=None, ids=None):
    where, params = [], []
    if ids is not None:
        where.append(f"id IN ({','.join('?' * len(ids))})")
        params += ids
    if q:
        where.append("print_name LIKE ? ESCAPE '\\'")
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        params.append(f"%{escaped}%")
    if printer:
        where.append("printer = ?")
        params.append(printer)
    if result:
        where.append("result = ?")
        params.append(result)
    if date_from:
        where.append("finished_at >= ?")
        params.append(date_from)
    if date_to:
        where.append("finished_at <= ?")
        params.append(date_to + "T23:59:59")
    return (" WHERE " + " AND ".join(where)) if where else "", params


def query_videos(sort="newest", limit=60, offset=0, **filters):
    where, params = _video_filter(**filters)
    order = SORTS.get(sort, SORTS["newest"])
    with db() as conn:
        rows = conn.execute(f"SELECT * FROM videos{where} ORDER BY {order} LIMIT ? OFFSET ?",
                            (*params, limit, offset)).fetchall()
        totals = conn.execute(f"SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) AS bytes FROM videos{where}",
                              params).fetchone()
        all_count = conn.execute("SELECT COUNT(*) FROM videos").fetchone()[0]
    return {"videos": [dict(r) for r in rows], "matching": totals["n"],
            "matching_bytes": totals["bytes"], "total": all_count}


def video_counts_by_printer():
    with db() as conn:
        return {r["printer"]: r["n"] for r in
                conn.execute("SELECT printer, COUNT(*) AS n FROM videos GROUP BY printer")}


# --- activity ----------------------------------------------------------------

def add_activity(level, printer, message):
    with db() as conn:
        cur = conn.execute("INSERT INTO activity (ts, level, printer, message) VALUES (?, ?, ?, ?)",
                           (now_iso(), level, printer, message))
        if cur.lastrowid % 200 == 0:
            conn.execute("DELETE FROM activity WHERE id <= ?", (cur.lastrowid - ACTIVITY_KEEP,))


def query_activity(printer=None, problems_only=False, q=None, limit=200):
    where, params = [], []
    if printer:
        where.append("printer = ?")
        params.append(printer)
    if problems_only:
        where.append("level IN ('warning', 'error')")
    if q:
        where.append("message LIKE ?")
        params.append(f"%{q}%")
    clause = (" WHERE " + " AND ".join(where)) if where else ""
    with db() as conn:
        rows = conn.execute(f"SELECT * FROM activity{clause} ORDER BY id DESC LIMIT ?",
                            (*params, limit)).fetchall()
    return [dict(r) for r in rows]


# --- notifications -----------------------------------------------------------
# Important events for the user. The UI builds the text from kind + data, so it
# can show it in the user's language.

def add_notification(kind, printer=None, **data):
    with db() as conn:
        cur = conn.execute("INSERT INTO notifications (ts, kind, printer, data) VALUES (?, ?, ?, ?)",
                           (now_iso(), kind, printer, json.dumps(data)))
        conn.execute("DELETE FROM notifications WHERE id <= ?", (cur.lastrowid - NOTIFICATIONS_KEEP,))


def list_notifications(limit=50):
    with db() as conn:
        rows = conn.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        unread = conn.execute("SELECT COUNT(*) FROM notifications WHERE read = 0").fetchone()[0]
    items = [{**dict(r), "data": json.loads(r["data"]), "read": bool(r["read"])} for r in rows]
    return {"items": items, "unread": unread}


def mark_notifications_read():
    with db() as conn:
        conn.execute("UPDATE notifications SET read = 1 WHERE read = 0")


def clear_notifications():
    with db() as conn:
        conn.execute("DELETE FROM notifications")


def name_imported_video(printer, file_stem, print_name, finished_at):
    """Give an imported video its real print name (it was indexed under its file name)."""
    with db() as conn:
        conn.execute(
            "UPDATE videos SET print_name = ?, finished_at = ? WHERE printer = ? AND result = 'imported' "
            "AND print_name IN (?, ?)",
            (print_name, finished_at, printer, file_stem, file_stem + "_streamable"))
