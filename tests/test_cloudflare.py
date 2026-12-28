"""The Cloudflare version's own parts: database adapter, clock, passcode, alerts and copying.

These run in normal Python against a stand-in that has the same quirks as Cloudflare's
database. cloudflare/tests has the checks that need the real thing.
"""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import clock
import heroes
import pets
import push

FOLDER = Path(__file__).resolve().parents[1] / "cloudflare"
if not FOLDER.is_dir():
    raise unittest.SkipTest("the Cloudflare folder isn't part of the Docker image")
sys.path[:0] = [str(FOLDER / "worker"), str(FOLDER)]

import cfadmin  # noqa: E402
import cfdb  # noqa: E402
import cfpush  # noqa: E402
import data_tool  # noqa: E402
import gate  # noqa: E402

try:
    import http_ece
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:
    http_ece = None

CHICAGO = timezone(timedelta(hours=-6))


class JsException(Exception):
    pass


class FakeSql:
    """Behaves like a Durable Object's storage.sql, including the parts that surprise."""

    def __init__(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.execute("PRAGMA foreign_keys=ON")

    def exec(self, sql, *values):
        first = sql.strip().split()[0].upper()
        if first in ("BEGIN", "SAVEPOINT", "COMMIT", "ROLLBACK") or "journal_mode" in sql:
            raise JsException("Error: not authorized: SQLITE_AUTH")
        if len(values) > 100:
            raise JsException("Error: too many SQL variables at offset 207: SQLITE_ERROR")
        for v in values:
            if v is None or isinstance(v, int):
                raise AssertionError("whole numbers, True/False and None must not be bound")
        try:
            if ";" in sql and not values:
                for part in sql.split(";"):
                    self.db.execute(part)
                return FakeResult([], [])
            cur = self.db.execute(sql, values)
            return FakeResult([d[0] for d in cur.description or ()], [list(r) for r in cur.fetchall()])
        except sqlite3.IntegrityError as e:
            raise JsException(f"Error: {e}: SQLITE_CONSTRAINT (extended: SQLITE_CONSTRAINT_UNIQUE)")
        except sqlite3.Error as e:
            raise JsException(f"Error: {e}: SQLITE_ERROR")


class FakeResult:
    def __init__(self, names, rows):
        self.columnNames, self.rows = names, rows

    def raw(self):
        return self

    def toArray(self):
        return self.rows


class FakeStorage:
    def __init__(self):
        self.sql = FakeSql()

    def transactionSync(self, work):
        self.sql.db.execute("BEGIN")
        try:
            out = work()
            self.sql.db.execute("COMMIT")
        except BaseException:
            self.sql.db.execute("ROLLBACK")
            raise
        return out


class AdapterCase(unittest.TestCase):
    def setUp(self):
        self.storage = FakeStorage()
        self.addCleanup(self.storage.sql.db.close)
        self.conn = cfdb.Connection(self.storage.sql)

    def run_in(self, work):
        return cfdb.transaction(self.storage, self.conn, work)


class TestAdapter(AdapterCase):
    def setUp(self):
        super().setUp()
        self.conn.executescript("""CREATE TABLE a (id INTEGER PRIMARY KEY, n INTEGER, t TEXT UNIQUE);
                                   CREATE TABLE b (id INTEGER, a INTEGER REFERENCES a(id) ON DELETE CASCADE)""")

    def test_values_are_stored_as_sqlite3_would(self):
        plain = sqlite3.connect(":memory:")
        self.addCleanup(plain.close)
        for value in (5, -5, 0, True, False, None, 1.5, "5", "it's ?", 2**62, -2**63, 2**63 - 1):
            q = "SELECT typeof(?), ?"
            self.assertEqual(tuple(self.conn.execute(q, (value, value)).fetchone()),
                             plain.execute(q, (value, value)).fetchone(), value)
        with self.assertRaises(OverflowError):
            self.conn.execute("SELECT ?", (2**63,))
        with self.assertRaises(sqlite3.ProgrammingError):
            self.conn.execute("SELECT ?", ([],))
        with self.assertRaises(sqlite3.ProgrammingError):
            self.conn.execute("SELECT ?, ?", (1,))
        self.assertEqual(self.conn.execute("SELECT ?", (date(2026, 12, 27),)).fetchone()[0], "2026-12-27")

    def test_question_marks_in_text_and_comments_are_left_alone(self):
        sql = "SELECT 'why? it''s', \"id\" /* ? */, ? AS x -- ?\nFROM a WHERE t=?"
        self.conn.execute("INSERT INTO a (id, t) VALUES (1, 'k')")
        self.assertEqual(tuple(self.conn.execute(sql, (7, "k")).fetchone()), ("why? it's", 1, 7))

    def test_long_id_lists_fit(self):
        ids = list(range(300))
        sql = f"SELECT COUNT(*) c FROM a WHERE id IN ({','.join('?' for _ in ids)})"
        self.assertEqual(self.conn.execute(sql, ids).fetchone()["c"], 0)

    def test_rows(self):
        self.conn.execute("INSERT INTO a VALUES (?, ?, ?)", (3, 4, "x"))
        row = self.conn.execute("SELECT a.*, 9 AS id, n AS Mixed FROM a").fetchone()
        self.assertEqual((row["id"], row["ID"], row["Mixed"], row["mixed"], row[1], row[-1]), (3, 3, 4, 4, 4, 4))
        self.assertEqual(row.keys(), ["id", "n", "t", "id", "Mixed"])
        self.assertEqual(dict(row), {"id": 3, "n": 4, "t": "x", "Mixed": 4})
        self.assertEqual(list(row), [3, 4, "x", 9, 4])
        with self.assertRaises(IndexError):
            row["nope"]
        with mock.patch.object(sqlite3, "Row", cfdb.Row):
            self.assertIn('"t": "x"', json.dumps(row, cls=heroes.JSONEncoder))

    def test_lastrowid_rowcount_and_cursors(self):
        cur = self.conn.execute("INSERT INTO a (n) VALUES (1)")
        self.assertEqual((cur.lastrowid, cur.rowcount), (1, 1))
        cur = self.conn.executemany("INSERT INTO a (n) VALUES (?)", [(2,), (3,)])
        self.assertEqual(cur.rowcount, 2)
        self.assertEqual(self.conn.execute("DELETE FROM a WHERE n>1").rowcount, 2)
        self.assertIsNone(self.conn.execute("SELECT * FROM a WHERE n=77").fetchone())
        for r in self.conn.execute("SELECT id FROM a"):
            self.conn.execute("UPDATE a SET n=9 WHERE id=?", (r["id"],))
        self.assertEqual([r["n"] for r in self.conn.execute("SELECT n FROM a").fetchall()], [9])

    def test_new_columns_show_up(self):
        self.conn.execute("INSERT INTO a (n) VALUES (1)")
        self.assertNotIn("extra", self.conn.execute("SELECT * FROM a").fetchone().keys())
        self.conn.execute("ALTER TABLE a ADD COLUMN extra TEXT")
        self.assertIn("extra", self.conn.execute("SELECT * FROM a").fetchone().keys())

    def test_errors_are_sqlite3_errors(self):
        self.conn.execute("INSERT INTO a (t) VALUES ('x')")
        with self.assertRaisesRegex(sqlite3.IntegrityError, r"^UNIQUE constraint failed: a\.t$"):
            self.conn.execute("INSERT INTO a (t) VALUES ('x')")
        with self.assertRaises(sqlite3.OperationalError):
            self.conn.execute("SELEC")

    def test_a_failed_block_undoes_the_whole_request(self):
        def work():
            with cfdb.connect() as conn:
                conn.execute("INSERT INTO a (n) VALUES (1)")
            try:
                with cfdb.connect() as conn:
                    conn.execute("INSERT INTO a (n) VALUES (2)")
                    raise ValueError("no")
            except ValueError:
                return "answered"
        self.assertEqual(self.run_in(work), "answered")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM a").fetchone()["c"], 0)

        def fine():
            with cfdb.connect() as conn:
                conn.execute("INSERT INTO a (n) VALUES (1)")
        self.run_in(fine)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM a").fetchone()["c"], 1)

    def test_a_crash_undoes_everything_and_closes_the_family(self):
        def work():
            cfdb.connect().execute("INSERT INTO a (n) VALUES (1)")
            raise KeyError("boom")
        with self.assertRaises(KeyError):
            self.run_in(work)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM a").fetchone()["c"], 0)
        with self.assertRaises(RuntimeError):
            cfdb.connect()

    def test_families_never_mix(self):
        elsewhere = FakeStorage()
        self.addCleanup(elsewhere.sql.db.close)
        other = cfdb.Connection(elsewhere.sql)

        def work():
            self.assertIs(cfdb.connect(), self.conn)
            with self.assertRaises(RuntimeError):
                cfdb.transaction(elsewhere, other, lambda: None)
            self.assertIs(cfdb.connect(), self.conn)
        self.run_in(work)


class TestClock(unittest.TestCase):
    def test_home_server_uses_its_own_clock(self):
        self.assertIsNone(clock.ZONE)
        self.assertEqual(clock.today(), date.today())
        when = datetime(2026, 12, 28, 3, tzinfo=timezone.utc)
        self.assertEqual(clock.local(when), when.astimezone())

    def test_evening_in_chicago_is_still_today(self):
        class Evening(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 12, 28, 3, tzinfo=timezone.utc).astimezone(tz)  # 9 pm on the 27th
        with mock.patch.object(clock, "ZONE", CHICAGO), mock.patch.object(clock, "datetime", Evening):
            self.assertEqual(clock.today(), date(2026, 12, 27))
            self.assertTrue(pets.did_today("2026-12-28T03:00:00", date(2026, 12, 27)))
            self.assertFalse(pets.did_today("2026-12-28T07:00:00", date(2026, 12, 27)))

    def test_no_other_way_to_ask_for_today(self):
        for name in ("heroes", "boss", "campaign", "games", "pets", "rooms", "dashboard_compat", "push", "starter_pack", "official_art"):
            text = (FOLDER.parent / f"{name}.py").read_text(encoding="utf-8")
            self.assertNotIn("date.today()", text, name)
            self.assertNotIn(".astimezone()", text, name)


class TestGate(unittest.TestCase):
    SECRET = "s" * 32

    def setUp(self):
        self.families = gate.load_families(json.dumps({
            "home": {"passcode": "dragon-lamp", "shared_key": "k" * 24}, "other": "another-one"}))

    def test_unsafe_setups_are_refused(self):
        for bad in (None, "", "{}", "[]", "nope", '{"home": "short"}', '{"home": 12345678}', '{"Home!": "long enough"}',
                    '{"a": "same-code", "b": "same-code "}', '{"a": {"passcode": "long enough", "shared_key": "short"}}',
                    json.dumps({n: {"passcode": f"passcode-{n}", "shared_key": "k" * 24} for n in "ab"})):
            with self.assertRaises(gate.SetupError, msg=bad):
                gate.load_families(bad)
        with self.assertRaises(gate.SetupError):
            gate.check_secret("short", "GATE_SECRET")

    def test_passcodes(self):
        self.assertEqual(gate.family_from_passcode(self.families, " dragon-lamp "), "home")
        self.assertEqual(gate.family_from_passcode(self.families, "another-one"), "other")
        for bad in ("Dragon-lamp", "", None, 5, ["dragon-lamp"], "dragon-lam\u00e9"):
            self.assertIsNone(gate.family_from_passcode(self.families, bad))

    def test_cookie(self):
        value = gate.cookie_value(self.families, self.SECRET, "home")
        self.assertNotIn("dragon", value)
        header = f"a=b; {gate.COOKIE}={value}; c=d"
        self.assertEqual(gate.family_from_cookie(self.families, self.SECRET, header), "home")
        for bad in (None, "", f"{gate.COOKIE}=home", f"{gate.COOKIE}=home.", f"{gate.COOKIE}={value[:-1]}0x",
                    f"{gate.COOKIE}=other.{value.split('.')[1]}", f"{gate.COOKIE}=nobody.{value.split('.')[1]}"):
            self.assertIsNone(gate.family_from_cookie(self.families, self.SECRET, bad), bad)
        changed = gate.load_families('{"home": "new-passcode"}')
        self.assertIsNone(gate.family_from_cookie(changed, self.SECRET, header))
        for flag in ("HttpOnly", "Secure", "SameSite=Lax", "Max-Age="):
            self.assertIn(flag, gate.set_cookie(value))

    def test_dashboard_key(self):
        for headers in ({"Authorization": "Bearer " + "k" * 24}, {"X-Habit-Hero-Key": "k" * 24}, {"X-Dashboard-Key": "k" * 24}):
            self.assertEqual(gate.family_from_shared_key(self.families, headers.get), "home")
        for headers in ({}, {"Authorization": "Bearer "}, {"X-Habit-Hero-Key": "k" * 23}):
            self.assertIsNone(gate.family_from_shared_key(self.families, headers.get))

    def test_guess_limit(self):
        sql = FakeSql()
        self.addCleanup(sql.db.close)
        conn = cfdb.Connection(sql)
        conn.execute(gate.SCHEMA)
        for _ in range(gate.MAX_WRONG):
            self.assertTrue(gate.attempt(conn, "a", False, 1000.0))
        self.assertFalse(gate.attempt(conn, "a", False, 1001.0))
        self.assertFalse(gate.attempt(conn, "a", True, 1001.0))  # even the right one has to wait
        self.assertTrue(gate.attempt(conn, "b", True, 1001.0))
        self.assertTrue(gate.attempt(conn, "a", True, 1000.0 + gate.WINDOW + 1))

    def test_visitors(self):
        def who(ip):
            return gate.visitor(ip, self.SECRET)
        self.assertEqual(who("2001:db8:1:2::1"), who("2001:db8:1:2:ffff::9"))
        self.assertNotEqual(who("2001:db8:1:2::1"), who("2001:db8:1:3::1"))
        self.assertNotEqual(who("192.0.2.1"), who("192.0.2.2"))
        self.assertNotIn("192.0.2.1", who("192.0.2.1"))
        self.assertEqual(who(None), who("junk"))


class TestAlertTimes(unittest.TestCase):
    """push.next_due has to agree with push.due_jobs, or an alert would be late or checked for all night."""

    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        for p in (mock.patch.object(push, "ZONE", CHICAGO), mock.patch.object(push, "available", lambda: True)):
            p.start()
            self.addCleanup(p.stop)
        self.conn.execute("INSERT INTO players (id, name, created, updated) VALUES (1, 'A', 'x', 'x')")

    def queue(self, category, not_before=None):
        self.conn.execute("INSERT INTO push_queue (player_id, category, not_before, created) VALUES (1, ?, ?, 'x')",
                          (category, not_before))

    def held(self, now):
        # With no phone signed up, due_jobs drops what is due and leaves what has to wait.
        self.conn.execute("SAVEPOINT s")
        push.due_jobs(self.conn, now)
        left = self.conn.execute("SELECT COUNT(*) c FROM push_queue").fetchone()["c"]
        self.conn.execute("ROLLBACK TO s")
        return bool(left)

    def check(self, now, expected):
        due = push.next_due(self.conn, now)
        self.assertEqual(due, expected)
        self.assertFalse(self.held(due))
        if due > now:
            self.assertTrue(self.held(now))
            self.assertTrue(self.held(due - timedelta(minutes=1)))

    def test_nothing_waiting(self):
        self.assertIsNone(push.next_due(self.conn, datetime(2026, 12, 27, 18)))

    def test_now_and_quiet_hours(self):
        self.queue("messages")
        self.check(datetime(2026, 12, 27, 18), datetime(2026, 12, 27, 18))
        self.check(datetime(2026, 12, 28, 4, 30, 20), datetime(2026, 12, 28, 13))  # 10:30 pm: wait for 7 am
        self.check(datetime(2026, 12, 28, 9), datetime(2026, 12, 28, 13))
        self.queue("test")
        self.assertEqual(push.next_due(self.conn, datetime(2026, 12, 28, 9)), datetime(2026, 12, 28, 9))

    def test_retries_and_approval_batches(self):
        now = datetime(2026, 12, 27, 18)
        self.queue("approvals", (now + timedelta(minutes=4)).isoformat())
        self.check(now, now + timedelta(minutes=4))
        self.conn.execute("INSERT INTO push_prefs (player_id, category, last_sent) VALUES (1, 'approvals', ?)",
                          ((now - timedelta(minutes=10)).isoformat(),))
        self.check(now, now + timedelta(minutes=50))


@unittest.skipIf(http_ece is None, "needs the packages in requirements.txt")
class TestEncryption(unittest.TestCase):
    def test_a_phone_can_open_it(self):
        def raw(key):
            return key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        phone, ours = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
        auth, salt = os.urandom(16), os.urandom(16)
        shared = ours.exchange(ec.ECDH(), phone.public_key())
        key, nonce = cfpush.content_keys(shared, auth, raw(phone), raw(ours), salt)
        body = cfpush.body_header(salt, raw(ours)) + AESGCM(key).encrypt(nonce, b"hello\x02", None)
        self.assertEqual(http_ece.decrypt(body, private_key=phone, auth_secret=auth, version="aes128gcm"), b"hello")

    def test_answers_mean_the_same_as_on_the_home_server(self):
        self.assertEqual([cfpush.outcome(s) for s in (201, 404, 410, 429, 503, 302, 400)],
                         ["ok", "gone", "gone", "retry", "retry", "failed", "failed"])


class FakeRemote(data_tool.Remote):
    """The copying routes without a network."""

    def __init__(self, storage, conn):
        self.storage, self.conn = storage, conn

    def call(self, action, body=None, query=""):
        from urllib.parse import parse_qsl
        try:
            out = cfdb.transaction(self.storage, self.conn, lambda: cfadmin.run(
                self.conn, action, dict(parse_qsl(query[1:])), json.dumps(body).encode()))
        except ValueError as e:
            raise data_tool.Problem(str(e))
        return {**out, "stamp": self.storage.sql.db.total_changes}


class TestCopy(AdapterCase):
    def setUp(self):
        super().setUp()
        with mock.patch.object(sqlite3, "Row", cfdb.Row), mock.patch.object(heroes, "_conn", cfdb.connect), \
                mock.patch.object(heroes, "DATA_DIR", tempfile.gettempdir()):
            self.run_in(heroes.init_db)
        self.remote = FakeRemote(self.storage, self.conn)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file = str(self.folder / "home.db")
        conn = sqlite3.connect(self.file)
        conn.row_factory = sqlite3.Row
        heroes._init_schema(conn)
        n = heroes.now_iso()
        party = conn.execute("INSERT INTO parties (name, created, updated) VALUES ('P', ?, ?)", (n, n)).lastrowid
        for i, name in enumerate(("Ada", "Bo \u2728", "Gone")):
            conn.execute("INSERT INTO players (name, party_id, xp, gold, is_gm, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (name, party, 100 * i, i, int(i == 0), n, n))
        for i in range(60):
            conn.execute("""INSERT INTO ledger (kind, player_id, xp, gold, log_date, note, created, updated)
                            VALUES ('bonus', 2, 5, 1, '2026-12-27', ?, ?, ?)""", ("x" * 50_000 if i % 3 == 0 else None, n, n))
        conn.execute("DELETE FROM ledger WHERE id IN (5, 60)")
        conn.execute("DELETE FROM players WHERE name='Gone'")
        conn.commit()
        conn.close()

    def test_there_and_back(self):
        local = data_tool.read_file(self.file)
        with mock.patch.object(data_tool, "CHUNK_BYTES", 200_000):
            self.remote.upload(local)
        remote = self.remote.download()
        self.assertEqual(data_tool.compare(local, remote), [])
        self.assertEqual(sorted(local["sequence"]), sorted(remote["sequence"]))
        # New rows don't reuse the numbers of deleted ones.
        self.assertEqual(self.conn.execute("INSERT INTO players (name, created, updated) VALUES ('New', 'x', 'x')").lastrowid, 4)
        back = str(self.folder / "back.db")
        data_tool.write_file(remote, back)
        self.assertEqual(data_tool.compare(local, data_tool.read_file(back)), [])
        with self.assertRaises(data_tool.Problem):
            data_tool.write_file(remote, back)

    def test_a_game_in_use_is_never_replaced(self):
        local = data_tool.read_file(self.file)
        self.remote.upload(local)
        with self.assertRaisesRegex(data_tool.Problem, "already has a game"):
            self.remote.upload(local)
        self.assertEqual(data_tool.compare(local, self.remote.download()), [])

    def test_someone_starts_playing_during_the_copy(self):
        local = data_tool.read_file(self.file)
        self.remote.call("import/begin", {})
        self.conn.execute("INSERT INTO players (name, created, updated) VALUES ('Real', 'x', 'x')")
        with self.assertRaisesRegex(data_tool.Problem, "already has a game"):
            self.remote.call("import/finish", {"objects": local["objects"], "sequence": [], "chunks": 0, "counts": {}})
        self.assertEqual(self.conn.execute("SELECT name FROM players").fetchone()["name"], "Real")

    def test_a_copy_that_goes_wrong_changes_nothing(self):
        before = self.remote.download()
        local = data_tool.read_file(self.file)
        real, calls = self.remote.call, []

        def flaky(action, body=None, query=""):
            calls.append(action)
            if action == "import/chunk" and calls.count(action) == 2:
                return {}
            return real(action, body, query)
        with mock.patch.object(self.remote, "call", flaky), self.assertRaisesRegex(data_tool.Problem, "missing"):
            self.remote.upload(local)
        self.assertEqual(data_tool.compare(before, self.remote.download()), [])

    def test_compare_names_what_differs_but_not_the_values(self):
        local = data_tool.read_file(self.file)
        self.remote.upload(local)
        self.conn.execute("UPDATE players SET gold=777, pin_hash='private' WHERE id=2")
        self.conn.execute("DELETE FROM ledger WHERE id=1")
        found = data_tool.compare(local, self.remote.download())
        self.assertEqual(found, ["ledger row 1: only in the file", "players row 2: gold, pin_hash"])

    def test_only_safe_addresses(self):
        with self.assertRaises(data_tool.Problem):
            data_tool.Remote("http://example.com", "home", "k")
        data_tool.Remote("http://localhost:8787", "home", "k")


class TestWorkerFiles(unittest.TestCase):
    def test_every_game_file_is_included(self):
        import build
        files = {p.stem for p in FOLDER.parent.glob("*.py")} - {"import_dashboard"}
        self.assertEqual(files, set(build.GAME))


if __name__ == "__main__":
    unittest.main()
