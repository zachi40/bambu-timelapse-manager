"""Copy the local SQLite database into the PostgreSQL or MySQL server named by
TLM_DATABASE_URL.

    # point at the target server, then:
    export TLM_DATABASE_URL=postgresql://user:pass@dbhost:5432/timelapse
    python migrate_to_server.py            # copy into an empty server database
    python migrate_to_server.py --replace  # wipe the target first, then copy

Secrets are stored encrypted; the blobs are copied as-is, so the target app
must use the same TLM_SECRET_KEY (or the same data/secret.key file) to read
them. Set TLM_SQLITE_PATH to migrate a SQLite file other than the default.
"""
import os
import sqlite3
import sys

import db as dbx
import store

# Tables in an order that is safe to insert and to wipe (no foreign keys).
TABLES = ["users", "sessions", "api_tokens", "channels", "settings",
          "printers", "videos", "activity", "notifications"]
TABLES_WITH_ID = ["users", "api_tokens", "channels", "printers",
                  "videos", "activity", "notifications"]
# Old SQLite column names that the current schema renamed (reserved words in MySQL).
COLUMN_RENAMES = {"key": "skey", "read": "seen"}


def _source_rows(src, table):
    cur = src.execute(f"SELECT * FROM {table}")
    cols = [c[0] for c in cur.description]
    return cols, cur.fetchall()


def main(argv):
    replace = "--replace" in argv

    if dbx.is_sqlite:
        sys.exit("TLM_DATABASE_URL is not set to a server. "
                 "Set it to a postgresql:// or mysql:// URL first.")

    src_path = os.environ.get("TLM_SQLITE_PATH", store.DB_PATH)
    if not os.path.exists(src_path):
        sys.exit(f"No SQLite database found at {src_path}")

    print(f"Source : {src_path}")
    print(f"Target : {dbx.BACKEND}")

    src = sqlite3.connect(src_path)
    src.row_factory = sqlite3.Row

    # 1. Create the schema on the target (no-op if it is already there).
    with dbx.db() as tgt:
        for stmt in dbx.schema_statements():
            tgt.execute(stmt)

    # 2. Refuse to run over existing data unless --replace was given.
    with dbx.db() as tgt:
        existing = {t: tgt.execute(f"SELECT COUNT(*) AS n FROM {t}").fetchone()["n"]
                    for t in TABLES}
    if any(existing.values()) and not replace:
        busy = ", ".join(f"{t} ({n})" for t, n in existing.items() if n)
        sys.exit(f"The target already holds data: {busy}.\n"
                 "Re-run with --replace to wipe the target first, or point at an empty database.")

    # 3. Copy every table, keeping the original ids.
    with dbx.db() as tgt:
        if replace:
            for table in reversed(TABLES):
                tgt.execute(f"DELETE FROM {table}")
        for table in TABLES:
            cols, rows = _source_rows(src, table)
            if not rows:
                print(f"  {table}: 0")
                continue
            target_cols = [COLUMN_RENAMES.get(c, c) for c in cols]
            collist = ", ".join(target_cols)
            placeholders = ", ".join(["?"] * len(cols))
            sql = f"INSERT INTO {table} ({collist}) VALUES ({placeholders})"
            for row in rows:
                tgt.execute(sql, tuple(row[c] for c in cols))
            print(f"  {table}: {len(rows)}")

        # 4. Make each table's auto-increment continue past the copied ids.
        for table in TABLES_WITH_ID:
            dbx.reset_identity(tgt, table)

    src.close()
    print("Done. Start the app with TLM_DATABASE_URL set to use the server.")


if __name__ == "__main__":
    main(sys.argv[1:])
