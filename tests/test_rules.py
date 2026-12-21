import math
import sqlite3
import unittest
from datetime import date, timedelta

import heroes


class TestLevelCurve(unittest.TestCase):
    def test_level_of(self):
        # level 1 starts at 0
        self.assertEqual(heroes.level_of(0), 1)
        self.assertEqual(heroes.level_of(1), 1)
        # level 2 starts at 50*2*1 = 100
        self.assertEqual(heroes.level_of(99), 1)
        self.assertEqual(heroes.level_of(100), 2)
        # level 5 starts at 50*5*4 = 1000
        self.assertEqual(heroes.level_of(999), 4)
        self.assertEqual(heroes.level_of(1000), 5)
        # level 10 starts at 50*10*9 = 4500
        self.assertEqual(heroes.level_of(4499), 9)
        self.assertEqual(heroes.level_of(4500), 10)

    def test_level_formula(self):
        for L in range(2, 25):
            threshold = 50 * L * (L - 1)
            self.assertEqual(heroes.level_of(threshold), L)
            self.assertEqual(heroes.level_of(threshold - 1), L - 1)


class TestStatScore(unittest.TestCase):
    def test_stat_score_zero(self):
        self.assertEqual(heroes.stat_score(0), 10)

    def test_stat_score_curve(self):
        for xp in range(0, 10000, 13):
            score = heroes.stat_score(xp)
            expected = min(30, 10 + int(math.isqrt(xp // 25)))
            self.assertEqual(score, expected)

    def test_stat_mod(self):
        self.assertEqual(heroes.stat_mod(10), 0)
        self.assertEqual(heroes.stat_mod(12), 1)
        self.assertEqual(heroes.stat_mod(16), 3)
        self.assertEqual(heroes.stat_mod(30), 10)


class TestDiffsAndGoalSizes(unittest.TestCase):
    def test_diffs(self):
        self.assertEqual(heroes.diff_xp_gold("easy"), (10, 2))
        self.assertEqual(heroes.diff_xp_gold("medium"), (25, 5))
        self.assertEqual(heroes.diff_xp_gold("hard"), (50, 10))
        self.assertEqual(heroes.diff_xp_gold("epic"), (100, 20))

    def test_goal_sizes(self):
        self.assertEqual(heroes.goal_xp_gold("small"), (50, 10))
        self.assertEqual(heroes.goal_xp_gold("big"), (150, 30))
        self.assertEqual(heroes.goal_xp_gold("huge"), (300, 60))
        self.assertEqual(heroes.goal_xp_gold("legendary"), (600, 120))

    def test_habit_payouts(self):
        self.assertEqual(heroes.HABIT_KID, (5, 1))
        self.assertEqual(heroes.HABIT_PARENT, (5, 1))
        self.assertEqual((heroes.HABIT_WEEK_BONUS_DAYS, heroes.HABIT_WEEK_BONUS_GOLD), (5, 5))


class TestFitnessRules(unittest.TestCase):
    def test_fitness_xp_per_minutes(self):
        # 1 XP per 3 active minutes, daily cap 60 XP
        minutes = 30
        expected = minutes // heroes.FIT_MINUTES_PER_XP
        self.assertEqual(expected, 10)
        # Cap at 60 XP => 180 minutes
        self.assertEqual(180 // heroes.FIT_MINUTES_PER_XP, heroes.FIT_XP_DAILY_CAP)

    def test_week_start(self):
        monday = date(2026, 12, 14)
        for i in range(7):
            d = monday + timedelta(days=i)
            self.assertEqual(heroes.week_start(d), monday)


class TestBacklog(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        heroes._db_lock.acquire()
        # Monkey-patch module-level DB_PATH functions to use this connection
        self.orig_conn = heroes._conn
        heroes._conn = lambda: self.conn

    def tearDown(self):
        heroes._conn = self.orig_conn
        heroes._db_lock.release()
        self.conn.close()

    def _create_player(self, name, is_kid=True, is_gm=False, party_id=None):
        pin_hash = heroes._hash_secret("1234") if is_kid else None
        pw_hash = None if is_kid else heroes._hash_secret("secret")
        cur = self.conn.execute(
            """INSERT INTO players (name, party_id, is_gm, is_kid, pin_hash, password_hash, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, party_id, 1 if is_gm else 0, 1 if is_kid else 0, pin_hash, pw_hash,
             heroes.now_iso(), heroes.now_iso()),
        )
        return cur.lastrowid

    def test_backlog_window(self):
        today = date.today()
        self.assertEqual(heroes.backlog_window(self.conn), today - timedelta(days=heroes.DEFAULT_BACKLOG_DAYS))
        self.conn.execute(
            "UPDATE settings SET value=?, updated=? WHERE key='backlog_days'",
            ("7", heroes.now_iso()),
        )
        self.assertEqual(heroes.backlog_window(self.conn), today - timedelta(days=7))

    def test_backlog_date_validation(self):
        today = date.today()
        valid = today - timedelta(days=5)
        self.assertEqual(heroes.validate_backlog_date(self.conn, valid), valid)
        too_old = today - timedelta(days=20)
        with self.assertRaises(ValueError):
            heroes.validate_backlog_date(self.conn, too_old)
        future = today + timedelta(days=1)
        with self.assertRaises(ValueError):
            heroes.validate_backlog_date(self.conn, future)

    def test_kid_entry_needs_approval(self):
        gm = {"id": 1, "is_gm": True, "is_kid": False, "name": "gm"}
        kid = {"id": 2, "is_gm": False, "is_kid": True, "name": "kid"}
        pid = self._create_player("Kid", is_kid=True)
        # GM logs for kid -> no approval
        self.assertFalse(heroes.entry_needs_approval(self.conn, gm, pid))
        # Kid logs for self -> needs approval
        self.assertTrue(heroes.entry_needs_approval(self.conn, {"id": pid, "is_gm": False, "is_kid": True, "name": "Kid"}, pid))
        # Non-GM adult logs for kid -> approval
        self.assertTrue(heroes.entry_needs_approval(self.conn, {"id": 3, "is_gm": False, "is_kid": False, "name": "adult"}, pid))


class TestGmScoping(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        heroes._db_lock.acquire()
        self.orig_conn = heroes._conn
        heroes._conn = lambda: self.conn

    def tearDown(self):
        heroes._conn = self.orig_conn
        heroes._db_lock.release()
        self.conn.close()

    def test_gm_party_scope(self):
        cur = self.conn.execute(
            "INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)",
            ("A", heroes.now_iso(), heroes.now_iso()),
        )
        party_a = cur.lastrowid
        cur = self.conn.execute(
            "INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)",
            ("B", heroes.now_iso(), heroes.now_iso()),
        )
        party_b = cur.lastrowid
        cur = self.conn.execute(
            """INSERT INTO players (name, party_id, is_gm, is_kid, created, updated)
               VALUES (?, ?, 1, 0, ?, ?)""",
            ("GM", party_a, heroes.now_iso(), heroes.now_iso()),
        )
        gm_id = cur.lastrowid
        self.conn.execute(
            "INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
            (gm_id, party_a, heroes.now_iso()),
        )
        gm = {"id": gm_id, "is_gm": True, "is_kid": False, "name": "GM"}
        self.assertTrue(heroes.is_gm_for(self.conn, gm_id, party_a))
        self.assertFalse(heroes.is_gm_for(self.conn, gm_id, party_b))
        with self.assertRaises(PermissionError):
            heroes.assert_gm_scope(self.conn, gm, party_b)


class TestUndo(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        heroes._db_lock.acquire()
        self.orig_conn = heroes._conn
        heroes._conn = lambda: self.conn

    def tearDown(self):
        heroes._conn = self.orig_conn
        heroes._db_lock.release()
        self.conn.close()

    def _create_player(self, name, is_kid=True, is_gm=False, party_id=None):
        pin_hash = heroes._hash_secret("1234") if is_kid else None
        pw_hash = None if is_kid else heroes._hash_secret("secret")
        cur = self.conn.execute(
            """INSERT INTO players (name, party_id, is_gm, is_kid, xp, gold, pin_hash, password_hash, created, updated)
               VALUES (?, ?, ?, ?, 0, 0, ?, ?, ?, ?)""",
            (name, party_id, 1 if is_gm else 0, 1 if is_kid else 0, pin_hash, pw_hash,
             heroes.now_iso(), heroes.now_iso()),
        )
        return cur.lastrowid

    def test_undo_refunds_xp_gold(self):
        pid = self._create_player("Hero", is_kid=False)
        heroes._apply_xp_gold(self.conn, pid, 100, 20)
        self.conn.commit()
        row = self.conn.execute("SELECT xp, gold FROM players WHERE id=?", (pid,)).fetchone()
        self.assertEqual((row["xp"], row["gold"]), (100, 20))

        lid = heroes.add_ledger(
            self.conn, "quest", 1, pid, None, 50, 10, date.today(), "test",
            pending=False, note="Quest",
        )
        row = self.conn.execute("SELECT xp, gold FROM players WHERE id=?", (pid,)).fetchone()
        self.assertEqual((row["xp"], row["gold"]), (150, 30))

        heroes.undo_ledger(self.conn, lid, actor_is_gm=True)
        row = self.conn.execute("SELECT xp, gold FROM players WHERE id=?", (pid,)).fetchone()
        self.assertEqual((row["xp"], row["gold"]), (100, 20))
        undone = self.conn.execute("SELECT undone FROM ledger WHERE id=?", (lid,)).fetchone()
        self.assertEqual(undone["undone"], 1)


if __name__ == "__main__":
    unittest.main()
