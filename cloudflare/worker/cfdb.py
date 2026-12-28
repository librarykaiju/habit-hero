"""Makes a Durable Object's database look like Python's sqlite3, for heroes.py.

What differs from sqlite3, all found by testing Cloudflare's runtime:
- Numbers cross into JavaScript as decimals and True/False as text, so whole
  numbers are written into the SQL as literals instead of being bound. That also
  keeps long id lists under the limit of 100 bound values per query.
- BEGIN and SAVEPOINT are refused. A whole request runs inside one transaction
  (see `transaction`), which is undone if any `with _conn()` block fails.
- PRAGMA journal_mode is refused, and foreign keys are always on.
"""

import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from functools import lru_cache

MAX_BOUND = 100
_CHANGES = re.compile(r"\s*(INSERT|REPLACE|UPDATE|DELETE)\b", re.I)
_SCHEMA = re.compile(r"\s*(CREATE|ALTER|DROP)\b", re.I)
_SKIP_PRAGMA = re.compile(r"\s*PRAGMA\s+(journal_mode|foreign_keys\s*=)", re.I)
# Text, quoted names and comments, whose question marks are not placeholders.
_TOKENS = re.compile(r"""'(?:[^']|'')*'|"(?:[^"]|"")*"|`[^`]*`|\[[^\]]*\]|--[^\n]*|/\*.*?\*/|\?""", re.S)


class Row:
    """Like sqlite3.Row: by position or by name (any case), and dict(row) works."""

    __slots__ = ("_names", "_index", "_values")

    def __init__(self, names, index, values):
        self._names, self._index, self._values = names, index, values

    def keys(self):
        return list(self._names)

    def __getitem__(self, key):
        if isinstance(key, str):
            i = self._index.get(key)
            if i is None:
                i = self._index.get(key.lower())
            if i is None:
                raise IndexError("No item with that key")
            return self._values[i]
        return self._values[key]

    def __iter__(self):
        return iter(self._values)

    def __len__(self):
        return len(self._values)

    def __eq__(self, other):
        return isinstance(other, Row) and self._names == other._names and self._values == other._values

    def __hash__(self):
        return hash((self._names, self._values))

    def __repr__(self):
        return f"<Row {', '.join(self._names)}>"  # names only: values may be private


def _index(names) -> dict:
    out = {}
    for i, name in enumerate(names):
        out.setdefault(name.lower(), i)  # the first of two same-named columns wins, as in sqlite3
    for name in names:
        out.setdefault(name, out[name.lower()])
    return out


@lru_cache(maxsize=2000)
def _split(sql: str) -> tuple[str, ...]:
    """The SQL cut at its ? placeholders."""
    parts, start = [], 0
    for m in _TOKENS.finditer(sql):
        if m.group() == "?":
            parts.append(sql[start:m.start()])
            start = m.end()
    parts.append(sql[start:])
    return tuple(parts)


def _to_js_bytes(raw):
    from pyodide.ffi import to_js
    return to_js(bytes(raw))


def prepare(sql: str, params) -> tuple[str, list]:
    """SQL with whole numbers written in, plus the values still to bind."""
    if isinstance(params, dict):
        raise sqlite3.ProgrammingError("Named parameters are not supported here")
    params = tuple(params)
    parts = _split(sql)
    if len(parts) - 1 != len(params):
        raise sqlite3.ProgrammingError(
            f"Incorrect number of bindings supplied. The current statement uses {len(parts) - 1}, "
            f"and there are {len(params)} supplied.")
    out, bound = [parts[0]], []
    for value, part in zip(params, parts[1:]):
        if isinstance(value, int):  # True and False too
            value = int(value)
            if not -2**63 <= value < 2**63:
                raise OverflowError("Python int too large to convert to SQLite INTEGER")
            # The smallest number can't be written as a literal: SQLite reads the digits before the minus.
            out.append("(-9223372036854775807-1)" if value == -2**63 else f"({value})")
        elif value is None:
            out.append("NULL")
        else:
            if isinstance(value, datetime):
                value = value.isoformat(" ")
            elif isinstance(value, date):
                value = value.isoformat()
            elif isinstance(value, (bytes, bytearray, memoryview)):
                value = _to_js_bytes(value)
            elif not isinstance(value, (str, float)):
                raise sqlite3.ProgrammingError(f"Error binding parameter: type '{type(value).__name__}' is not supported")
            out.append("?")
            bound.append(value)
        out.append(part)
    if len(bound) > MAX_BOUND:
        raise sqlite3.OperationalError("too many SQL variables")
    return "".join(out), bound


def _translate(e: Exception) -> Exception:
    """A JavaScript database error as the sqlite3 error heroes.py expects."""
    if type(e).__name__ not in ("JsException", "JsError"):
        return e
    text = str(e)
    text = text[7:] if text.startswith("Error: ") else text
    if "constraint failed" in text or "SQLITE_CONSTRAINT" in text:
        return sqlite3.IntegrityError(text.split(": SQLITE_CONSTRAINT")[0])
    return sqlite3.OperationalError(text)


class Cursor:
    def __init__(self, conn):
        self.connection = conn
        self.lastrowid = None
        self.rowcount = -1
        self.description = None
        self._rows = iter(())

    def execute(self, sql, params=()):
        self.connection._run(self, sql, params)
        return self

    def executemany(self, sql, many):
        total = 0
        for params in many:
            self.connection._run(self, sql, params)
            total += max(0, self.rowcount)
        self.rowcount = total
        return self

    def fetchone(self):
        return next(self._rows, None)

    def fetchmany(self, size=1):
        return [r for _, r in zip(range(size), self._rows)]

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return self._rows

    def close(self):
        self._rows = iter(())


class Connection:
    def __init__(self, sql):
        self._sql = sql
        self._names: dict = {}
        self.failed = False
        self.row_factory = Row

    def _run(self, cur: Cursor, sql: str, params):
        cur.lastrowid, cur.rowcount, cur.description, cur._rows = None, -1, None, iter(())
        if _SKIP_PRAGMA.match(sql):
            return
        text, bound = prepare(sql, params)
        try:
            result = self._sql.exec(text, *bound)
            rows = result.raw().toArray()
            if rows:
                known = self._names.get(sql)
                if known is None:
                    names = tuple(result.columnNames)
                    known = self._names[sql] = (names, _index(names))
                names, index = known
                cur.description = tuple((n, None, None, None, None, None, None) for n in names)
                cur._rows = iter([Row(names, index, tuple(r)) for r in rows])
            if _CHANGES.match(sql):
                row = self._sql.exec("SELECT last_insert_rowid(), changes()").raw().toArray()[0]
                cur.lastrowid, cur.rowcount = row[0], row[1]
            elif _SCHEMA.match(sql):
                self._names.clear()
        except Exception as e:
            better = _translate(e)
            if better is e:
                raise
            raise better from None

    def cursor(self):
        return Cursor(self)

    def execute(self, sql, params=()):
        return Cursor(self).execute(sql, params)

    def executemany(self, sql, many):
        return Cursor(self).executemany(sql, many)

    def executescript(self, sql):
        try:
            self._sql.exec(sql).raw().toArray()
        except Exception as e:
            better = _translate(e)
            if better is e:
                raise
            raise better from None
        finally:
            self._names.clear()
        return Cursor(self)

    # `with conn:` blocks. The real commit or undo happens once, at the end of the request.
    def __enter__(self):
        return self

    def __exit__(self, kind, exc, tb):
        if kind is not None:
            self.failed = True
        return False

    def commit(self):
        pass

    def rollback(self):
        self.failed = True

    def close(self):
        pass


class _Undo(Exception):
    pass


_current: Connection | None = None


def connect() -> Connection:
    """Stands in for heroes._conn: the database of the family whose request is running."""
    if _current is None:
        raise RuntimeError("No family database is open")
    return _current


@contextmanager
def _using(conn: Connection):
    # Several families' objects can share one Python, so the open database is set only
    # while one request runs start to finish. Nothing in between may wait (no `await`).
    global _current
    if _current is not None:
        raise RuntimeError("Another family's request is still running")
    _current = conn
    try:
        yield
    finally:
        _current = None


def transaction(storage, conn: Connection, work):
    """Run work() against this family's database, undoing everything it wrote if it (or any `with` block) failed."""
    box = {}

    def body():
        conn.failed = False
        with _using(conn):
            box["result"] = work()
        if conn.failed:
            raise _Undo()

    try:
        storage.transactionSync(body)
    except _Undo:
        conn._names.clear()
    except Exception:
        conn._names.clear()
        raise
    return box["result"]


def install():
    """Point heroes.py's sqlite3 checks and errors at this module. Call before importing heroes."""
    sqlite3.Row = Row
