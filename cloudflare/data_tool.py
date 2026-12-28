#!/usr/bin/env python3
"""Copy a Habit Hero database to Cloudflare, back it up, and check a copy. See docs/CLOUDFLARE.md.

    python cloudflare/data_tool.py copy    --url https://... --family home --db data/habithero.db
    python cloudflare/data_tool.py compare --url https://... --family home --db data/habithero.db
    python cloudflare/data_tool.py backup  --url https://... --family home --out backups/home.db
    python cloudflare/data_tool.py rewind  --url https://... --family home --to "2027-01-05 18:30"

It asks for the ADMIN_KEY secret (or reads HABIT_HERO_ADMIN_KEY). The database file is
only ever read. `copy` refuses a family that already has a game in it.
Uses nothing outside Python's standard library.
"""

import argparse
import base64
import getpass
import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit

CHUNK_BYTES = 1_000_000
CHUNK_ROWS = 500
FIRST_ROW = -2**63


class Problem(Exception):
    pass


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _pack(value):
    return {"b64": base64.b64encode(value).decode()} if isinstance(value, bytes) else value


def _unpack(value):
    return base64.b64decode(value["b64"]) if isinstance(value, dict) else value


# ---------------------------------------------------------------------------
# A database file
# ---------------------------------------------------------------------------


def read_sqlite(conn) -> dict:
    """Everything in a SQLite database: how it is laid out, and every row."""
    objects = [dict(zip(("type", "name", "tbl_name", "sql"), r)) for r in conn.execute(
        r"""SELECT type, name, tbl_name, sql FROM sqlite_master WHERE sql IS NOT NULL
            AND name NOT LIKE 'sqlite\_%' ESCAPE '\' ORDER BY type='table' DESC, rowid""")]
    tables = {}
    for name in [o["name"] for o in objects if o["type"] == "table"]:
        cur = conn.execute(f"SELECT rowid AS _rowid, * FROM {_quote(name)} ORDER BY rowid")
        tables[name] = {"columns": [d[0] for d in cur.description][1:], "rows": [[_pack(v) for v in tuple(r)] for r in cur]}
    has_sequence = conn.execute("SELECT 1 FROM sqlite_master WHERE name='sqlite_sequence'").fetchone()
    sequence = [list(r) for r in conn.execute("SELECT name, seq FROM sqlite_sequence")] if has_sequence else []
    return {"objects": objects, "tables": tables, "sequence": sequence}


def read_file(path: str) -> dict:
    if not Path(path).is_file():
        raise Problem(f"There is no file at {path}")
    source = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    memory = sqlite3.connect(":memory:")
    try:
        source.backup(memory)  # one moment in time, even if the app is running
        if memory.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise Problem("That database file is damaged.")
        broken = memory.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise Problem(f"{len(broken)} rows point at something that no longer exists "
                          f"(tables: {', '.join(sorted({r[0] for r in broken}))}). Nothing was copied.")
        return read_sqlite(memory)
    finally:
        source.close()
        memory.close()


def write_file(data: dict, path: str):
    """Make a database file the home server can open as data/habithero.db."""
    out = Path(path)
    if out.exists():
        raise Problem(f"{path} already exists. Pick a new name.")
    out.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(out)
    try:
        with conn:
            for o in data["objects"]:
                if o["type"] == "table":
                    conn.execute(o["sql"])
            for name, table in data["tables"].items():
                names = ", ".join(["rowid"] + [_quote(c) for c in table["columns"]])
                marks = ", ".join("?" * (len(table["columns"]) + 1))
                conn.executemany(f"INSERT INTO {_quote(name)} ({names}) VALUES ({marks})",
                                 [[_unpack(v) for v in row] for row in table["rows"]])
            for o in data["objects"]:
                if o["type"] != "table":
                    conn.execute(o["sql"])
            for name, seq in data["sequence"]:
                conn.execute("DELETE FROM sqlite_sequence WHERE name=?", (name,))
                conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)", (name, seq))
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise Problem("The backup file failed its own check.")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# A family on Cloudflare
# ---------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # never carry the admin key somewhere else


class Remote:
    def __init__(self, url: str, family: str, key: str):
        parts = urlsplit(url)
        if parts.scheme != "https" and parts.hostname not in ("localhost", "127.0.0.1"):
            raise Problem("Use the https:// address, so nobody on the way can read the copy.")
        self.base, self.family, self.key = f"{parts.scheme}://{parts.netloc}/api/admin/", family, key
        self.opener = urllib.request.build_opener(_NoRedirect)

    def call(self, action: str, body=None, query: str = "") -> dict:
        data = None if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(self.base + action + query, data=data, method="GET" if body is None else "POST")
        # Cloudflare turns away Python's usual name for itself.
        for name, value in (("X-Admin-Key", self.key), ("X-Admin-Family", self.family), ("User-Agent", "habit-hero-data-tool")):
            req.add_header(name, value)
        try:
            with self.opener.open(req, timeout=120) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                message = json.loads(e.read())["error"]
            except Exception:
                message = "no reason given"
            raise Problem(f"Cloudflare said no ({e.code}): {message}")
        except urllib.error.URLError as e:
            raise Problem(f"Couldn't reach {self.base}: {e.reason}")

    def download(self) -> dict:
        """Every row, as of one moment. Starts over if someone uses the app meanwhile."""
        for _ in range(5):
            start = self.call("summary")
            tables = {}
            for name in start["counts"]:
                columns, rows, after = [], [], FIRST_ROW
                while after is not None:
                    page = self.call("rows", query=f"?table={quote(name)}&after={after}")
                    columns, after = page["columns"] or columns, page["next"]
                    rows += page["rows"]
                tables[name] = {"columns": columns, "rows": rows}
            end = self.call("summary")
            if end["stamp"] == start["stamp"] and {n: len(t["rows"]) for n, t in tables.items()} == start["counts"]:
                return {"objects": start["objects"], "tables": tables, "sequence": start["sequence"]}
        raise Problem("The game kept changing during the backup. Try again when nobody is using it.")

    def upload(self, data: dict):
        self.call("import/begin", {})
        n = 0
        for name, table in data["tables"].items():
            batch, size = [], 0
            for row in table["rows"]:
                length = len(json.dumps(row))
                if batch and (size + length > CHUNK_BYTES or len(batch) >= CHUNK_ROWS):
                    self._chunk(n, name, table, batch)
                    n, batch, size = n + 1, [], 0
                batch.append(row)
                size += length
            if batch:
                self._chunk(n, name, table, batch)
                n += 1
        self.call("import/finish", {"objects": data["objects"], "sequence": data["sequence"], "chunks": n,
                                    "counts": {name: len(t["rows"]) for name, t in data["tables"].items()}})

    def _chunk(self, n, name, table, rows):
        self.call("import/chunk", {"table": name, "columns": table["columns"], "rows": rows}, f"?n={n}")


# ---------------------------------------------------------------------------
# Checking
# ---------------------------------------------------------------------------


def by_id(table: dict) -> dict:
    return {row[0]: dict(zip(table["columns"], row[1:])) for row in table["rows"]}


def compare(a: dict, b: dict) -> list[str]:
    """What differs, by table, row and column. Never the values, which may be private."""
    out = []
    for name in sorted(set(a["tables"]) | set(b["tables"])):
        if name not in a["tables"] or name not in b["tables"]:
            out.append(f"{name}: only in {'the file' if name in a['tables'] else 'Cloudflare'}")
            continue
        x, y = by_id(a["tables"][name]), by_id(b["tables"][name])
        for rowid in sorted(set(x) | set(y)):
            if rowid not in x or rowid not in y:
                out.append(f"{name} row {rowid}: only in {'the file' if rowid in x else 'Cloudflare'}")
            elif x[rowid] != y[rowid]:
                columns = [c for c in sorted(set(x[rowid]) | set(y[rowid])) if x[rowid].get(c) != y[rowid].get(c)]
                out.append(f"{name} row {rowid}: {', '.join(columns)}")
    return out


def heroes(data: dict) -> dict:
    owned: dict = {}
    for row in by_id(data["tables"].get("inventory", {"columns": [], "rows": []})).values():
        owned[row["player_id"]] = owned.get(row["player_id"], 0) + 1
    return {p["id"]: (p["name"], p["xp"], p["gold"], owned.get(p["id"], 0)) for p in by_id(data["tables"]["players"]).values()}


def report(a: dict, b: dict) -> bool:
    print(f"{'Hero':<20}{'XP':>16}{'Gold':>16}{'Items':>14}   (file / Cloudflare)")
    x, y = heroes(a), heroes(b)
    same = True
    for pid in sorted(set(x) | set(y)):
        one, two = x.get(pid, ("missing", "-", "-", "-")), y.get(pid, ("missing", "-", "-", "-"))
        same = same and one == two
        cells = [f"{p} / {q}" for p, q in zip(one[1:], two[1:])]
        print(f"{(one if pid in x else two)[0]:<20}{cells[0]:>16}{cells[1]:>16}{cells[2]:>14}   {'ok' if one == two else 'DIFFERENT'}")
    found = compare(a, b)
    total = sum(len(t["rows"]) for t in a["tables"].values())
    if not found and same:
        print(f"\nAll {len(a['tables'])} tables and {total} rows match.")
        return True
    print(f"\n{len(found)} differences:")
    for line in found[:40]:
        print("  " + line)
    if len(found) > 40:
        print(f"  ... and {len(found) - 40} more")
    return False


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=("copy", "compare", "backup", "rewind"))
    p.add_argument("--url", required=True, help="the address of the app on Cloudflare")
    p.add_argument("--family", required=True, help="the family's name in the FAMILIES secret")
    p.add_argument("--db", help="copy, compare: the home server's database file")
    p.add_argument("--out", help="backup: the file to make")
    p.add_argument("--to", help="rewind: a time in the last 30 days, or the undo code from an earlier rewind")
    a = p.parse_args()
    for out in (sys.stdout, sys.stderr):
        if hasattr(out, "reconfigure"):
            out.reconfigure(errors="replace")  # an emoji in a name must not stop a Windows terminal
    needs = {"copy": "db", "compare": "db", "backup": "out", "rewind": "to"}[a.action]
    if not getattr(a, needs):
        p.error(f"{a.action} needs --{needs}")
    try:
        remote = Remote(a.url, a.family, os.environ.get("HABIT_HERO_ADMIN_KEY") or getpass.getpass("ADMIN_KEY: "))
        if a.action == "rewind":
            if input(f"Put {a.family}'s whole game back to {a.to}? Everything after that is undone. Type yes: ").strip() != "yes":
                print("Nothing was changed.")
                return 1
            body = {"bookmark": a.to} if a.to.count("-") >= 3 and len(a.to) > 40 else {"to": a.to}
            print("Rewinding now. To undo this, run it again with --to", remote.call("rewind", body)["undo"])
            return 0
        if a.action == "backup":
            data = remote.download()
            write_file(data, a.out)
            print(f"Saved {len(data['tables'])} tables and {sum(len(t['rows']) for t in data['tables'].values())} rows to {a.out}")
            return 0 if report(read_file(a.out), data) else 1
        local = read_file(a.db)
        if a.action == "copy":
            remote.upload(local)
            print("Copied. Checking every row...\n")
        return 0 if report(local, remote.download()) else 1
    except Problem as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
