"""Party messages: sending, privacy, deleting, unread counts, cleanup, rate limit."""
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError

import heroes


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class MessagesCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        n = heroes.now_iso()
        self.party_a = self.conn.execute("INSERT INTO parties (name, created, updated) VALUES ('Family', ?, ?)", (n, n)).lastrowid
        self.party_b = self.conn.execute("INSERT INTO parties (name, created, updated) VALUES ('Cousins', ?, ?)", (n, n)).lastrowid

        def add_player(name, party_id, is_gm=0, is_kid=1):
            pid = self.conn.execute(
                "INSERT INTO players (name, party_id, color, is_gm, is_kid, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, party_id, "#76f9af", is_gm, is_kid, n, n)).lastrowid
            if is_gm and party_id:
                self.conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (pid, party_id, n))
            return pid

        self.gm_id = add_player("GM", self.party_a, is_gm=1, is_kid=0)
        self.kid_a = add_player("Kid A", self.party_a)
        self.kid_b = add_player("Kid B", self.party_a)
        self.kid_d = add_player("Kid D", self.party_a)  # a third player in the same party as Kid A and Kid B
        self.kid_c = add_player("Kid C", self.party_b)
        self.gm_b_id = add_player("GM B", self.party_b, is_gm=1, is_kid=0)
        self.no_party = add_player("Loner", None)
        self.gm = self.player(self.gm_id)
        self.a = self.player(self.kid_a)
        self.b = self.player(self.kid_b)
        self.c = self.player(self.kid_c)
        self.gm_b = self.player(self.gm_b_id)

    def tearDown(self):
        self.conn.close()

    def player(self, pid=None):
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid or self.kid_a,)).fetchone()

    def send(self, sender=None, body="Hello", to="party"):
        return heroes.send_message(self.conn, {"body": body, "to_player": to}, sender or self.a)

    def payload(self, viewer, **kw):
        return heroes.rpg_payload(self.conn, viewer, **kw)

    def message_ids(self, viewer, **kw):
        return [m["id"] for m in self.payload(viewer, **kw)["messages"]]

    def set_created(self, message_id, when):
        self.conn.execute("UPDATE messages SET created=? WHERE id=?", (when.isoformat(), message_id))


class TestMessageRules(MessagesCase):
    def test_clean_body_trims_collapses_blank_lines_and_limits_200(self):
        self.assertEqual(heroes.clean_message_body("  hi  "), "hi")
        self.assertEqual(heroes.clean_message_body("Hi\r\n\r\n\r\n\r\nThere"), "Hi\n\nThere")
        self.assertEqual(heroes.clean_message_body("Hi\n  \n\t\n\nThere"), "Hi\n\nThere")
        self.assertEqual(heroes.clean_message_body("Hi\n\nThere"), "Hi\n\nThere")
        self.assertEqual(heroes.clean_message_body("  " + "a" * 200 + "  "), "a" * 200)
        for bad in ("", "   \n\t ", None, 5, [], {}):
            with self.assertRaisesRegex(ValueError, "Write a message first"):
                heroes.clean_message_body(bad)
        with self.assertRaisesRegex(ValueError, "up to 200"):
            heroes.clean_message_body("a" * 201)
        # HTML is kept as plain text for the client to escape on display.
        raw = '<img src=x onerror="alert(1)"> <a href="https://example.com">hi</a>'
        self.assertEqual(heroes.clean_message_body(raw), raw)

    def test_send_to_party_and_one_person_and_validation(self):
        pm = self.send(self.a, "Hello everyone", "party")
        self.assertEqual((pm["party_id"], pm["from_player"], pm["to_player"], pm["to_name"]),
                         (self.party_a, self.kid_a, None, None))
        self.assertEqual((pm["from_name"], pm["body"], pm["mine"], pm["can_delete"]), ("Kid A", "Hello everyone", True, True))
        private = self.send(self.a, "just for B", self.kid_b)
        self.assertEqual((private["to_player"], private["to_name"], private["mine"], private["can_delete"]),
                         (self.kid_b, "Kid B", True, True))
        # Same result whether the target is an int or a numeric string.
        self.assertEqual(self.send(self.a, "number string", str(self.kid_b))["to_player"], self.kid_b)
        # Bad targets, self, other party and a sender with no party are refused.
        for to in (self.kid_a, self.kid_c, 999999):
            with self.assertRaisesRegex(ValueError, "someone else|not in your party"):
                self.send(self.a, "nope", to)
        for to in ("bob", True, 1.5, [], {}):
            with self.assertRaisesRegex(ValueError, "Pick who"):
                self.send(self.a, "nope", to)
        with self.assertRaisesRegex(ValueError, "Join a party"):
            self.send(self.player(self.no_party), "hello", "party")
        with self.assertRaisesRegex(ValueError, "Write a message first"):
            self.send(self.a, "   ", "party")
        with self.assertRaisesRegex(ValueError, "up to 200"):
            self.send(self.a, "x" * 201, "party")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM messages").fetchone()["c"], 3)

    def test_private_message_never_reaches_third_player_gm_or_screen(self):
        party_msg = self.send(self.a, "Party news", "party")
        secret = "secret only for Kid B"
        priv = self.send(self.a, secret, self.kid_b)
        gm_secret = "GM's own private note to Kid A"
        gm_priv = self.send(self.gm, gm_secret, self.kid_a)

        # Sender and recipient see the private message; recipient cannot delete it.
        b_msgs = self.payload(self.b)["messages"]
        self.assertEqual([m["id"] for m in b_msgs], [party_msg["id"], priv["id"]])
        b_priv = b_msgs[1]
        self.assertEqual((b_priv["from_name"], b_priv["to_name"], b_priv["mine"], b_priv["can_delete"]),
                         ("Kid A", "Kid B", False, False))
        a_ids = self.message_ids(self.a)
        self.assertIn(priv["id"], a_ids)
        self.assertIn(gm_priv["id"], a_ids)  # Kid A is the recipient of GM's private note
        self.assertNotIn(party_msg["id"], [m["id"] for m in self.payload(self.c)["messages"]])  # other party

        # Third player in the same party: sees the party message, but no private message at all
        # and their unread count only counts the party message.
        d_payload = self.payload(self.player(self.kid_d))
        self.assertEqual([m["id"] for m in d_payload["messages"]], [party_msg["id"]])
        self.assertNotIn(secret, json.dumps(d_payload))
        self.assertNotIn(gm_secret, json.dumps(d_payload))
        self.assertNotIn(priv["id"], [m["id"] for m in d_payload["messages"]])
        self.assertEqual(d_payload["messages_unread"], 1)
        # A player in another party sees nothing at all.
        c_payload = self.payload(self.c)
        self.assertEqual(c_payload["messages"], [])
        self.assertNotIn(secret, json.dumps(c_payload))
        self.assertNotIn(gm_secret, json.dumps(c_payload))
        self.assertEqual(c_payload["messages_unread"], 0)

        # GM sees party messages in their party (can delete them) but NOT private messages between others;
        # GM's own sent private message is visible to the GM as sender.
        gm_payload = self.payload(self.gm)
        gm_ids = [m["id"] for m in gm_payload["messages"]]
        self.assertIn(party_msg["id"], gm_ids)
        self.assertNotIn(priv["id"], gm_ids)
        self.assertIn(gm_priv["id"], gm_ids)
        self.assertNotIn(secret, json.dumps(gm_payload))
        gm_party_view = next(m for m in gm_payload["messages"] if m["id"] == party_msg["id"])
        self.assertTrue(gm_party_view["can_delete"])
        self.assertFalse(gm_party_view["mine"])
        # Other GM (not assigned to Party A) doesn't see it either.
        gm_b_payload = self.payload(self.gm_b)
        self.assertNotIn(party_msg["id"], [m["id"] for m in gm_b_payload["messages"]])
        self.assertNotIn(secret, json.dumps(gm_b_payload))

        # Wall-screen payload: only party messages from the last 3 days; never any private message,
        # including private messages sent or received by the GM whose payload is used for the screen.
        screen = self.payload(self.gm, screen=True)
        self.assertEqual([m["id"] for m in screen["messages"]], [party_msg["id"]])
        self.assertEqual(screen["messages_unread"], 0)
        self.assertNotIn(secret, json.dumps(screen))
        self.assertNotIn(gm_secret, json.dumps(screen))
        self.assertFalse(screen["messages"][0]["mine"])
        self.assertFalse(screen["messages"][0]["can_delete"])

    def test_party_messages_reach_everyone_in_party_and_newest_last(self):
        first = self.send(self.a, "first", "party")
        second = self.send(self.b, "second", "party")
        third = self.send(self.gm, "third", "party")
        self.assertEqual([m["id"] for m in self.payload(self.a)["messages"]], [first["id"], second["id"], third["id"]])
        self.assertEqual([m["id"] for m in self.payload(self.b)["messages"]], [first["id"], second["id"], third["id"]])
        self.assertEqual([m["id"] for m in self.payload(self.player(self.kid_d))["messages"]],
                         [first["id"], second["id"], third["id"]])
        self.assertEqual([m["id"] for m in self.payload(self.gm)["messages"]], [first["id"], second["id"], third["id"]])
        self.assertEqual([m["id"] for m in self.payload(self.gm, screen=True)["messages"]],
                         [first["id"], second["id"], third["id"]])
        self.assertEqual(self.message_ids(self.c), [])

    def test_delete_rules_soft_delete_and_disappears_everywhere(self):
        party_msg = self.send(self.a, "party one")
        priv_ab = self.send(self.a, "a to b", self.kid_b)
        # Recipient, third player and a GM who is neither sender nor a GM of this party cannot delete.
        with self.assertRaises(PermissionError):
            heroes.delete_message(self.conn, {"id": priv_ab["id"]}, self.b)
        with self.assertRaises(PermissionError):
            heroes.delete_message(self.conn, {"id": party_msg["id"]}, self.b)
        with self.assertRaises(PermissionError):
            heroes.delete_message(self.conn, {"id": party_msg["id"]}, self.gm_b)
        # GM can delete any party message in their party (soft delete).
        out = heroes.delete_message(self.conn, {"id": party_msg["id"]}, self.gm)
        self.assertEqual(out, {"deleted": party_msg["id"]})
        row = self.conn.execute("SELECT deleted FROM messages WHERE id=?", (party_msg["id"],)).fetchone()
        self.assertEqual(row["deleted"], 1)
        self.assertNotIn(party_msg["id"], self.message_ids(self.b))
        self.assertEqual(self.payload(self.gm, screen=True)["messages"], [])
        with self.assertRaisesRegex(ValueError, "Message not found"):
            heroes.delete_message(self.conn, {"id": party_msg["id"]}, self.gm)
        # GM cannot delete a private message between two other people, even in their own party.
        with self.assertRaises(PermissionError):
            heroes.delete_message(self.conn, {"id": priv_ab["id"]}, self.gm)
        self.assertEqual(self.conn.execute("SELECT deleted FROM messages WHERE id=?", (priv_ab["id"],)).fetchone()["deleted"], 0)
        # Sender can delete their own private message; it vanishes for sender and recipient.
        self.assertEqual(heroes.delete_message(self.conn, {"id": priv_ab["id"]}, self.a), {"deleted": priv_ab["id"]})
        self.assertNotIn(priv_ab["id"], self.message_ids(self.a))
        self.assertNotIn(priv_ab["id"], self.message_ids(self.b))
        # A GM can delete a private message they sent themselves.
        gm_priv = self.send(self.gm, "my own note", self.kid_a)
        self.assertEqual(heroes.delete_message(self.conn, {"id": gm_priv["id"]}, self.gm), {"deleted": gm_priv["id"]})
        # Non-GM cannot delete the GM's party message either.
        gm_party = self.send(self.gm, "gm party")
        with self.assertRaises(PermissionError):
            heroes.delete_message(self.conn, {"id": gm_party["id"]}, self.a)
        # Bad ids.
        for bad in (None, "x", 999999):
            with self.assertRaisesRegex(ValueError, "Message not found"):
                heroes.delete_message(self.conn, {"id": bad}, self.a)

    def test_unread_counts_go_up_and_clear_after_reading_each_player(self):
        self.assertEqual(self.payload(self.b)["messages_unread"], 0)
        first = self.send(self.a, "hello all", "party")
        self.assertEqual(self.payload(self.b)["messages_unread"], 1)
        self.assertEqual(self.payload(self.gm)["messages_unread"], 1)
        self.assertEqual(self.payload(self.a)["messages_unread"], 0)  # own messages are not unread
        self.assertEqual(self.payload(self.c)["messages_unread"], 0)
        self.send(self.a, "psst b", self.kid_b)
        self.assertEqual(self.payload(self.b)["messages_unread"], 2)
        self.assertEqual(self.payload(self.gm)["messages_unread"], 1)  # private between others does not count
        self.assertEqual(self.payload(self.c)["messages_unread"], 0)
        # Opening Messages clears that player's unread count, not anyone else's.
        self.assertEqual(heroes.mark_messages_read(self.conn, self.b), {"read": True, "messages_unread": 0})
        self.assertEqual(self.payload(self.b)["messages_unread"], 0)
        self.assertEqual(self.payload(self.gm)["messages_unread"], 1)
        heroes.mark_messages_read(self.conn, self.gm)
        self.assertEqual(self.payload(self.gm)["messages_unread"], 0)
        # A newer message counts again, and deleting an unread message removes it from the count.
        later = self.send(self.b, "newer one", "party")
        self.assertEqual(self.payload(self.gm)["messages_unread"], 1)
        self.assertEqual(self.payload(self.a)["messages_unread"], 1)  # Kid A did not read first/later
        heroes.mark_messages_read(self.conn, self.a)
        self.assertEqual(self.payload(self.a)["messages_unread"], 0)
        unread_id = self.send(self.b, "delete before reading", "party")["id"]
        self.assertGreaterEqual(self.payload(self.gm)["messages_unread"], 1)
        before = self.payload(self.gm)["messages_unread"]
        heroes.delete_message(self.conn, {"id": unread_id}, self.b)
        self.assertEqual(self.payload(self.gm)["messages_unread"], before - 1)
        # Read state is private internal data, not exposed in public player records.
        self.assertNotIn("read_at", self.payload(self.b)["me"])
        self.assertTrue(all("read_at" not in p for p in self.payload(self.b)["players"]))

    def test_rate_limit_twenty_messages_per_hour(self):
        for i in range(heroes.MESSAGE_RATE_LIMIT):
            self.send(self.a, f"message {i}", "party")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM messages WHERE from_player=?", (self.kid_a,)).fetchone()["c"], 20)
        with self.assertRaisesRegex(ValueError, "lot of messages"):
            self.send(self.a, "one too many", "party")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM messages").fetchone()["c"], 20)
        # Other players are not blocked by Kid A's limit.
        self.send(self.b, "I can still talk", "party")
        # Deleted messages still count toward the hourly limit.
        row = self.conn.execute("SELECT id FROM messages WHERE from_player=? LIMIT 1", (self.kid_a,)).fetchone()
        heroes.delete_message(self.conn, {"id": row["id"]}, self.a)
        with self.assertRaisesRegex(ValueError, "lot of messages"):
            self.send(self.a, "still too many", "party")
        # Once the older messages are more than an hour old, sending works again.
        self.conn.execute("UPDATE messages SET created=? WHERE from_player=?",
                          ((utcnow() - timedelta(minutes=61)).isoformat(), self.kid_a))
        self.send(self.a, "after a break", "party")

    def test_cleanup_removes_messages_older_than_30_days_on_start_and_once_a_day(self):
        now = datetime(2026, 12, 23, 12, 0, 0)
        old = self.send(self.a, "old news", "party")
        fresh = self.send(self.a, "fresh news", "party")
        self.set_created(old["id"], now - timedelta(days=31))
        self.set_created(fresh["id"], now - timedelta(days=2))
        # Server start: purge everything older than 30 days.
        removed = heroes.purge_old_messages(self.conn, now=now)
        self.assertEqual(removed, 1)
        self.assertEqual([r["id"] for r in self.conn.execute("SELECT id FROM messages")], [fresh["id"]])
        # Daily housekeeping runs once a day: the first call removes old rows, the second same-day call does not.
        self.conn.execute("INSERT INTO settings (key, value, updated) VALUES ('messages_cleaned_on', '2026-12-22', ?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (heroes.now_iso(),))
        old2 = self.send(self.b, "old two", "party")
        self.set_created(old2["id"], now - timedelta(days=31))
        self.assertEqual(heroes.daily_message_cleanup(self.conn, now=now), 1)
        self.assertNotIn(old2["id"], [r["id"] for r in self.conn.execute("SELECT id FROM messages")])
        self.assertEqual(heroes.daily_message_cleanup(self.conn, now=now + timedelta(hours=1)), 0)
        old3 = self.send(self.b, "old three", "party")
        self.set_created(old3["id"], now - timedelta(days=31))
        self.assertEqual(heroes.daily_message_cleanup(self.conn, now=now + timedelta(hours=1)), 0)  # already ran today
        self.assertEqual(heroes.daily_message_cleanup(self.conn, now=now + timedelta(days=1)), 1)
        # rpg_payload runs the daily cleanup before returning messages.
        self.conn.execute("UPDATE settings SET value='2026-12-22' WHERE key='messages_cleaned_on'")
        old4 = self.send(self.a, "old four", "party")
        self.set_created(old4["id"], utcnow() - timedelta(days=31))
        self.assertNotIn(old4["id"], [m["id"] for m in self.payload(self.a)["messages"]])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM messages WHERE id=?", (old4["id"],)).fetchone()["c"], 0)

    def test_init_db_removes_messages_older_than_30_days_on_server_start(self):
        tmp = tempfile.mkdtemp(prefix="habithero_msg_start_")
        saved = (heroes.DATA_DIR, heroes.DB_PATH, heroes.PORT)
        try:
            heroes.DATA_DIR = tmp
            heroes.DB_PATH = os.path.join(tmp, "habithero.db")
            conn = sqlite3.connect(heroes.DB_PATH)
            conn.row_factory = sqlite3.Row
            heroes._init_schema(conn)
            n = heroes.now_iso()
            party = conn.execute("INSERT INTO parties (name, created, updated) VALUES ('Family', ?, ?)", (n, n)).lastrowid
            gm = conn.execute("INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES ('GM', ?, 1, 0, ?, ?)",
                              (party, n, n)).lastrowid
            conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (gm, party, n))
            old_created = (utcnow() - timedelta(days=31)).isoformat()
            fresh_created = utcnow().isoformat()
            conn.execute("INSERT INTO messages (party_id, from_player, to_player, body, created, deleted) VALUES (?, ?, NULL, 'old on boot', ?, 0)",
                         (party, gm, old_created))
            conn.execute("INSERT INTO messages (party_id, from_player, to_player, body, created, deleted) VALUES (?, ?, NULL, 'fresh on boot', ?, 0)",
                         (party, gm, fresh_created))
            conn.commit()
            conn.close()
            heroes.init_db()  # what run() calls on server start
            conn = sqlite3.connect(heroes.DB_PATH)
            conn.row_factory = sqlite3.Row
            bodies = [r["body"] for r in conn.execute("SELECT body FROM messages ORDER BY id")]
            self.assertEqual(bodies, ["fresh on boot"])
            conn.close()
        finally:
            heroes.DATA_DIR, heroes.DB_PATH, heroes.PORT = saved
            shutil.rmtree(tmp, ignore_errors=True)

    def test_screen_payload_party_only_last_three_days_and_normal_payload_keeps_older(self):
        now = utcnow()
        old_party = self.send(self.a, "four days ago", "party")
        self.set_created(old_party["id"], now - timedelta(days=4))
        recent_party = self.send(self.a, "two days ago", "party")
        self.set_created(recent_party["id"], now - timedelta(days=2))
        fresh_party = self.send(self.b, "just now", "party")
        private_body = "private to b only"
        priv = self.send(self.a, private_body, self.kid_b)
        gm_private_body = "gm private to b"
        gm_priv = self.send(self.gm, gm_private_body, self.kid_b)
        # Wall screen: no private messages, only party messages from the last 3 days, unread 0.
        screen = self.payload(self.gm, screen=True)
        self.assertEqual([m["id"] for m in screen["messages"]], [recent_party["id"], fresh_party["id"]])
        self.assertEqual(screen["messages_unread"], 0)
        self.assertNotIn(private_body, json.dumps(screen))
        self.assertNotIn(gm_private_body, json.dumps(screen))
        self.assertTrue(all(m["to_player"] is None for m in screen["messages"]))
        # Normal payloads still include the older party message (until the 30-day cleanup), but never
        # someone else's private message.
        self.assertEqual([m["id"] for m in self.payload(self.b)["messages"]],
                         [old_party["id"], recent_party["id"], fresh_party["id"], priv["id"], gm_priv["id"]])
        gm_payload = self.payload(self.gm)
        gm_ids = [m["id"] for m in gm_payload["messages"]]
        self.assertIn(old_party["id"], gm_ids)
        self.assertIn(gm_priv["id"], gm_ids)  # GM is the sender of their own private note
        self.assertNotIn(priv["id"], gm_ids)
        self.assertNotIn(private_body, json.dumps(gm_payload))

    def test_payload_returns_newest_100_newest_last(self):
        base = utcnow() - timedelta(minutes=500)
        for i in range(105):
            self.conn.execute(
                "INSERT INTO messages (party_id, from_player, to_player, body, created, deleted) VALUES (?, ?, NULL, ?, ?, 0)",
                (self.party_a, self.kid_a, f"m{i}", (base + timedelta(minutes=i)).isoformat()))
        msgs = self.payload(self.b)["messages"]
        self.assertEqual(len(msgs), 100)
        self.assertEqual([m["body"] for m in msgs], [f"m{i}" for i in range(5, 105)])
        self.assertEqual(msgs[-1]["body"], "m104")

    def test_old_database_gets_messages_and_message_reads_tables(self):
        old = sqlite3.connect(":memory:")
        old.row_factory = sqlite3.Row
        old.executescript("""
            CREATE TABLE players (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                party_id INTEGER,
                color TEXT,
                avatar TEXT,
                is_gm INTEGER NOT NULL DEFAULT 0,
                is_kid INTEGER NOT NULL DEFAULT 1,
                xp INTEGER NOT NULL DEFAULT 0,
                gold INTEGER NOT NULL DEFAULT 0,
                pin_hash TEXT,
                password_hash TEXT,
                created TEXT NOT NULL,
                updated TEXT NOT NULL
            );
        """)
        heroes._init_schema(old)
        tables = {r["name"] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"messages", "message_reads"} <= tables)
        self.assertIsNotNone(old.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='message_reads'").fetchone())
        old.close()


class MessagesApiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8201
        cls.data_dir = tempfile.mkdtemp(prefix="habithero_messages_")
        cls.saved_port = heroes.PORT
        cls.saved_data_dir = heroes.DATA_DIR
        cls.saved_db_path = heroes.DB_PATH
        os.environ["HABIT_HERO_PORT"] = str(cls.port)
        os.environ["HABIT_HERO_DATA_DIR"] = cls.data_dir
        heroes.PORT = cls.port
        heroes.DATA_DIR = cls.data_dir
        heroes.DB_PATH = os.path.join(cls.data_dir, "habithero.db")
        heroes.init_db()
        cls.server = heroes.ThreadingHTTPServer(("", cls.port), heroes.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{cls.port}/", timeout=0.1)
                break
            except Exception:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        heroes.PORT = cls.saved_port
        heroes.DATA_DIR = cls.saved_data_dir
        heroes.DB_PATH = cls.saved_db_path
        shutil.rmtree(cls.data_dir, ignore_errors=True)

    def setUp(self):
        with heroes._db_lock, heroes._conn() as conn:
            for table in ["message_reads", "messages", "approvals", "fitness_log", "fitness_targets", "ledger", "goals", "habits", "quests",
                          "rewards", "armory", "inventory", "custom_items", "custom_looks", "pet_tricks", "pets",
                          "level_chests", "trophy_weeks", "habit_target_weeks", "habit_week_bonus", "party_bosses",
                          "game_plays", "sessions", "gm_parties", "login_fails", "players", "parties", "settings"]:
                try:
                    conn.execute(f"DELETE FROM {table}")
                except Exception:
                    pass
            heroes._init_schema(conn)

    def request(self, method, path, body=None, token=None, headers=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8") or "{}")

    def family(self):
        status, body = self.request("POST", "/api/players", {
            "name": "Dad", "pin": "pw", "is_kid": False, "party_name": "Family",
        })
        self.assertEqual(status, 200, body)
        gm_token, gm_id = body["token"], body["player_id"]
        status, setup = self.request("GET", "/api/payload", token=gm_token)
        party_id = setup["parties"][0]["id"]
        status, kid = self.request("POST", "/api/players", {
            "name": "Kid", "is_kid": True, "pin": "1234", "party_id": party_id, "color": "#f9c076",
        }, token=gm_token)
        self.assertEqual(status, 200, kid)
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        self.assertEqual(status, 200, login)
        status, sib = self.request("POST", "/api/players", {
            "name": "Sibling", "is_kid": True, "pin": "4321", "party_id": party_id,
        }, token=gm_token)
        self.assertEqual(status, 200, sib)
        status, login_sib = self.request("POST", "/api/login", {"name": "Sibling", "pin": "4321"})
        self.assertEqual(status, 200, login_sib)
        status, other = self.request("POST", "/api/parties", {"name": "Cousins"}, token=gm_token)
        self.assertEqual(status, 200, other)
        status, cousin = self.request("POST", "/api/players", {
            "name": "Cousin", "is_kid": True, "pin": "5678", "party_id": other["id"],
        }, token=gm_token)
        self.assertEqual(status, 200, cousin)
        status, login2 = self.request("POST", "/api/login", {"name": "Cousin", "pin": "5678"})
        self.assertEqual(status, 200, login2)
        return {"gm_token": gm_token, "gm_id": gm_id, "kid_token": login["token"], "kid_id": kid["id"],
                "sibling_token": login_sib["token"], "sibling_id": sib["id"],
                "cousin_token": login2["token"], "cousin_id": cousin["id"], "party_id": party_id}

    def test_message_endpoints_privacy_screen_unread_and_delete(self):
        fam = self.family()
        # Send party and private messages through the API.
        status, party_res = self.request("POST", "/api/message", {"to_player": "party", "body": "Hello family"}, token=fam["gm_token"])
        self.assertEqual(status, 200, party_res)
        status, priv_res = self.request("POST", "/api/message", {"to_player": fam["kid_id"], "body": "secret for kid"},
                                       token=fam["gm_token"])
        self.assertEqual(status, 200, priv_res)
        status, bad = self.request("POST", "/api/message", {"to_player": fam["cousin_id"], "body": "not in party"},
                                  token=fam["kid_token"])
        self.assertEqual(status, 400, bad)
        self.assertIn("not in your party", bad["error"])
        for body in ("", "   ", "x" * 201):
            status, bad = self.request("POST", "/api/message", {"to_player": "party", "body": body}, token=fam["kid_token"])
            self.assertEqual(status, 400, bad)
        # Kid sees both (recipient of private); Cousin sees neither; unread counts.
        status, kid_payload = self.request("GET", "/api/payload", token=fam["kid_token"])
        self.assertEqual([m["body"] for m in kid_payload["messages"]], ["Hello family", "secret for kid"])
        self.assertEqual([m["body"] for m in kid_payload["messages"] if not m["can_delete"]], ["Hello family", "secret for kid"])
        self.assertEqual(kid_payload["messages_unread"], 2)
        status, cousin_payload = self.request("GET", "/api/payload", token=fam["cousin_token"])
        self.assertEqual(cousin_payload["messages"], [])
        self.assertEqual(cousin_payload["messages_unread"], 0)
        self.assertNotIn("secret for kid", json.dumps(cousin_payload))
        # Screen-key payload: only the party message, never the private one even though its sender is the GM.
        status, gm_payload = self.request("GET", "/api/payload", token=fam["gm_token"])
        key = gm_payload["screen_key"]
        status, screen = self.request("GET", "/api/payload", headers={"X-Screen-Key": key})
        self.assertEqual(status, 200, screen)
        self.assertEqual([m["body"] for m in screen["messages"]], ["Hello family"])
        self.assertEqual(screen["messages_unread"], 0)
        self.assertNotIn("secret for kid", json.dumps(screen))
        # A private message between two kids in the same party must never appear in the GM's payload,
        # even though the GM is assigned to that party (or in a logged-in party view).
        status, priv2 = self.request("POST", "/api/message", {"to_player": fam["sibling_id"], "body": "kid to sibling"},
                                    token=fam["kid_token"])
        self.assertEqual(status, 200, priv2)
        status, gm_payload = self.request("GET", "/api/payload", token=fam["gm_token"])
        self.assertNotIn("kid to sibling", json.dumps(gm_payload))
        self.assertNotIn(priv2["id"], [m["id"] for m in gm_payload["messages"]])
        status, sibling_payload = self.request("GET", "/api/payload", token=fam["sibling_token"])
        self.assertEqual([m["body"] for m in sibling_payload["messages"]], ["Hello family", "kid to sibling"])
        # Reading clears the kid's unread count; the GM's own party unread stays until the GM reads.
        status, read = self.request("POST", "/api/messages/read", {}, token=fam["kid_token"])
        self.assertEqual((status, read.get("messages_unread")), (200, 0))
        status, kid_payload = self.request("GET", "/api/payload", token=fam["kid_token"])
        self.assertEqual(kid_payload["messages_unread"], 0)
        # Delete rules over HTTP: GM cannot delete the kid's private message to a sibling (403),
        # GM can delete the party message (200), Cousin cannot delete Kid's party message (403).
        status, no = self.request("POST", "/api/message/delete", {"id": priv2["id"]}, token=fam["gm_token"])
        self.assertEqual(status, 403, no)
        status, no = self.request("POST", "/api/message/delete", {"id": party_res["id"]}, token=fam["cousin_token"])
        self.assertEqual(status, 403, no)
        status, yes = self.request("POST", "/api/message/delete", {"id": party_res["id"]}, token=fam["gm_token"])
        self.assertEqual(status, 200, yes)
        status, screen = self.request("GET", "/api/payload", headers={"X-Screen-Key": key})
        self.assertEqual(screen["messages"], [])
        status, kid_payload = self.request("GET", "/api/payload", token=fam["kid_token"])
        self.assertNotIn(party_res["id"], [m["id"] for m in kid_payload["messages"]])
        # Kid can delete their own private message; it vanishes for the sibling too.
        status, yes = self.request("POST", "/api/message/delete", {"id": priv2["id"]}, token=fam["kid_token"])
        self.assertEqual(status, 200, yes)
        status, sibling_payload = self.request("GET", "/api/payload", token=fam["sibling_token"])
        self.assertEqual(sibling_payload["messages"], [])  # party message was deleted by the GM; private one by Kid

    def test_wall_screen_payload_never_contains_private_messages(self):
        fam = self.family()
        # The GM has private messages in both directions; the screen key still must not expose them.
        self.request("POST", "/api/message", {"to_player": fam["kid_id"], "body": "gm private"}, token=fam["gm_token"])
        self.request("POST", "/api/message", {"to_player": fam["gm_id"], "body": "kid private reply"}, token=fam["kid_token"])
        self.request("POST", "/api/message", {"to_player": "party", "body": "everyone can see this"}, token=fam["kid_token"])
        status, gm_payload = self.request("GET", "/api/payload", token=fam["gm_token"])
        key = gm_payload["screen_key"]
        status, screen = self.request("GET", "/api/payload", headers={"X-Screen-Key": key})
        self.assertEqual(status, 200, screen)
        self.assertEqual([m["body"] for m in screen["messages"]], ["everyone can see this"])
        self.assertNotIn("gm private", json.dumps(screen))
        self.assertNotIn("kid private reply", json.dumps(screen))
        self.assertEqual(screen["messages_unread"], 0)
        # With a normal token the GM sees their own private messages (as sender/recipient), still not others'.
        self.assertEqual({m["body"] for m in gm_payload["messages"]}, {"gm private", "kid private reply", "everyone can see this"})


if __name__ == "__main__":
    unittest.main()
