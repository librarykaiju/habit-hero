"""Copying a family's whole database in and out. Used by cloudflare/data_tool.py.

Every function here runs inside one transaction, so a copy either lands
completely or not at all.
"""

import base64
import json

PAGE_BYTES = 2_000_000
PAGE_ROWS = 25
STAGING = "_hh_import"
# What a brand-new game already has in it. Anything else means someone is using it.
FRESH_TABLES = {"settings", "custom_furniture", "login_fails", "push_keys"}


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def objects(conn) -> list[dict]:
    return [dict(r) for r in conn.execute(
        r"""SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL
            AND name NOT LIKE 'sqlite\_%' ESCAPE '\' AND name NOT LIKE '\_cf\_%' ESCAPE '\'
            AND name NOT LIKE '\_hh\_%' ESCAPE '\' ORDER BY type='table' DESC, rowid""")]


def tables(conn) -> list[str]:
    return [o["name"] for o in objects(conn) if o["type"] == "table"]


def _count(conn, table: str) -> int:
    return conn.execute(f"SELECT COUNT(*) c FROM {_quote(table)}").fetchone()["c"]


def in_use(conn) -> list[str]:
    return [t for t in tables(conn) if t not in FRESH_TABLES and _count(conn, t)]


def summary(conn) -> dict:
    return {"objects": objects(conn), "counts": {t: _count(conn, t) for t in tables(conn)},
            "sequence": [[r["name"], r["seq"]] for r in conn.execute("SELECT name, seq FROM sqlite_sequence")]}


def pack(value):
    return {"b64": base64.b64encode(bytes(value)).decode()} if isinstance(value, (bytes, memoryview)) else value


def unpack(value):
    return base64.b64decode(value["b64"]) if isinstance(value, dict) else value


def rows(conn, table: str, after: int) -> dict:
    """Some rows after a row id, stopping at about PAGE_BYTES (drawings can be large)."""
    if table not in tables(conn):
        raise ValueError("No such table")
    out, size, columns, more = [], 0, [], True
    while more and size < PAGE_BYTES:
        batch = conn.execute(f"SELECT rowid AS _rowid, * FROM {_quote(table)} WHERE rowid>? ORDER BY rowid LIMIT ?",
                             (after, PAGE_ROWS)).fetchall()
        more = len(batch) == PAGE_ROWS
        for r in batch:
            columns = r.keys()[1:]
            values = [pack(v) for v in tuple(r)]
            out.append(values)
            size += sum(len(v) if isinstance(v, str) else 8 for v in values)
            after = r[0]
    return {"columns": columns, "rows": out, "next": after if more else None}


def _refuse_if_used(conn):
    used = in_use(conn)
    if used:
        raise ValueError(f"This family already has a game in it ({', '.join(used[:4])}). Nothing was changed.")


def import_begin(conn):
    _refuse_if_used(conn)
    conn.execute(f"DROP TABLE IF EXISTS {STAGING}")
    conn.execute(f"CREATE TABLE {STAGING} (n INTEGER PRIMARY KEY, data TEXT NOT NULL)")


def import_chunk(conn, n: int, data: str):
    conn.execute(f"INSERT OR REPLACE INTO {STAGING} (n, data) VALUES (?, ?)", (n, data))


def import_finish(conn, plan: dict) -> dict:
    """Replace the empty game with the copied one."""
    _refuse_if_used(conn)
    parts = conn.execute(f"SELECT n FROM {STAGING} ORDER BY n").fetchall()
    if [r["n"] for r in parts] != list(range(plan["chunks"])):
        raise ValueError("Part of the copy is missing. Nothing was changed.")
    conn.execute("PRAGMA defer_foreign_keys=ON")
    for name in reversed(tables(conn)):
        conn.execute(f"DROP TABLE {_quote(name)}")
    for o in plan["objects"]:
        if o["type"] == "table":
            conn.execute(o["sql"])
    for n in range(plan["chunks"]):
        part = json.loads(conn.execute(f"SELECT data FROM {STAGING} WHERE n=?", (n,)).fetchone()["data"])
        names = ", ".join(["rowid"] + [_quote(c) for c in part["columns"]])
        marks = ", ".join("?" * (len(part["columns"]) + 1))
        sql = f"INSERT INTO {_quote(part['table'])} ({names}) VALUES ({marks})"
        for row in part["rows"]:
            conn.execute(sql, [unpack(v) for v in row])
    for o in plan["objects"]:
        if o["type"] != "table":
            conn.execute(o["sql"])
    for name, seq in plan["sequence"]:
        conn.execute("DELETE FROM sqlite_sequence WHERE name=?", (name,))
        conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (name, seq))
    counts = {t: _count(conn, t) for t in tables(conn)}
    if counts != plan["counts"]:
        raise ValueError("The copy doesn't match the original. Nothing was changed.")
    conn.execute(f"DROP TABLE {STAGING}")
    return {"counts": counts}


def run(conn, action: str, query: dict, body: bytes):
    if action == "summary":
        return summary(conn)
    if action == "rows":
        return rows(conn, query.get("table", ""), int(query.get("after", "-9223372036854775808")))
    if action == "import/begin":
        import_begin(conn)
        return {}
    if action == "import/chunk":
        import_chunk(conn, int(query["n"]), body.decode())
        return {}
    if action == "import/finish":
        return import_finish(conn, json.loads(body))
    raise ValueError("Unknown action")
