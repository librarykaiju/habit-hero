"""Pick a new habit: requests, approval, and the wait that depends on difficulty."""
import json
import sqlite3
import unittest
from datetime import date, timedelta
from unittest import mock

import heroes
import starter_pack

DAY = date(2026, 12, 21)


class PickCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        heroes._init_schema(self.conn)
        self.party, self.other = self.add_party("P"), self.add_party("Q")
        self.gm = self.add_player("GM", self.party, gm=1)
        self.other_gm = self.add_player("Other GM", self.other, gm=1)
        self.kid = self.add_player("Kid", self.party, kid=1)
        self.sib = self.add_player("Sib", self.party, kid=1)
        self.easy, self.medium, self.hard, self.easy2 = (
            self.template("Easy one", "easy"), self.template("Medium one", "medium"),
            self.template("Hard one", "hard"), self.template("Easy two", "easy"))

    def tearDown(self):
        self.conn.close()

    def add_party(self, name):
        n = heroes.now_iso()
        return self.conn.execute("INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)", (name, n, n)).lastrowid

    def add_player(self, name, party, gm=0, kid=0):
        n = heroes.now_iso()
        pid = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            (name, party, gm, kid, n, n)).lastrowid
        if gm:
            self.conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (pid, party, n))
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone()

    def template(self, title, diff, **kw):
        return heroes.save_habit(self.conn, {"title": title, "stat": "CON", "week_aim": 5, "diff": diff,
                                             "template": True, **kw}, self.gm)["id"]

    def pick(self, habit_id, who=None, day=DAY):
        return heroes.pick_habit(self.conn, {"habit_id": habit_id}, who or self.kid, day)

    def answer(self, pick_id, yes=True, day=DAY, gm=None):
        return heroes.resolve_habit_pick(self.conn, {"pick_id": pick_id}, gm or self.gm, yes, day)

    def add(self, habit_id, who=None, day=DAY):
        return self.answer(self.pick(habit_id, who, day)["pick_id"], day=day)

    def assigned(self, title):
        return [json.loads(r["assigned_to"]) for r in self.conn.execute(
            "SELECT assigned_to FROM habits WHERE template=0 AND title=?", (title,))]

    def idea_titles(self, who=None):
        return [h["title"] for h in heroes.habit_ideas(self.conn, who or self.kid)]


class TestPicking(PickCase):
    def test_a_kid_waits_for_a_yes_and_the_template_stays_for_others(self):
        out = self.pick(self.easy)
        self.assertTrue(out["pending"])
        self.assertEqual(self.assigned("Easy one"), [])
        self.answer(out["pick_id"])
        self.assertEqual(self.assigned("Easy one"), [[self.kid["id"]]])
        self.assertNotIn("Easy one", self.idea_titles())
        self.assertIn("Easy one", self.idea_titles(self.sib))

    def test_two_heroes_share_one_habit(self):
        self.add(self.easy)
        self.add(self.easy, self.sib)
        self.assertEqual(self.assigned("Easy one"), [[self.kid["id"], self.sib["id"]]])

    def test_a_grown_up_gets_it_at_once_but_still_waits(self):
        self.assertFalse(self.pick(self.easy, self.gm)["pending"])
        self.assertEqual(self.assigned("Easy one"), [[self.gm["id"]]])
        with self.assertRaisesRegex(ValueError, "another habit on 2026-12-25"):
            self.pick(self.medium, self.gm)

    def test_the_wait_depends_on_difficulty(self):
        for habit, days in ((self.easy, 4), (self.medium, 7), (self.hard, 14)):
            with self.subTest(days=days):
                self.conn.execute("DELETE FROM habit_picks")
                self.add(habit)
                with self.assertRaises(ValueError):
                    self.pick(self.easy2, day=DAY + timedelta(days=days - 1))
                self.pick(self.easy2, day=DAY + timedelta(days=days))

    def test_the_wait_starts_at_the_yes_not_the_ask(self):
        out = self.pick(self.easy)
        self.answer(out["pick_id"], day=DAY + timedelta(days=3))
        self.assertEqual(heroes.habit_pick_status(self.conn, self.kid["id"], DAY)["next_on"],
                         (DAY + timedelta(days=7)).isoformat())

    def test_no_cap_on_the_total(self):
        for i, habit in enumerate((self.easy, self.medium, self.hard, self.easy2)):
            self.add(habit, day=DAY + timedelta(days=14 * i))
        self.assertEqual(self.idea_titles(), [])

    def test_waits_can_be_changed(self):
        heroes.save_settings(self.conn, {"habit_wait_easy": 0, "habit_wait_hard": 999}, self.gm)
        self.add(self.easy)
        self.assertTrue(self.pick(self.hard)["pending"])
        self.assertEqual(heroes.habit_wait_days(self.conn, "hard"), 90)
        with self.assertRaises(ValueError):
            heroes.save_settings(self.conn, {"habit_wait_easy": "soon"}, self.gm)

    def test_one_request_at_a_time_and_never_mind(self):
        self.pick(self.easy)
        with self.assertRaisesRegex(ValueError, "already asked"):
            self.pick(self.medium)
        heroes.cancel_habit_pick(self.conn, self.kid)
        self.assertTrue(self.pick(self.medium)["pending"])

    def test_not_yet_starts_no_wait(self):
        self.answer(self.pick(self.hard)["pick_id"], yes=False)
        self.assertEqual(self.assigned("Hard one"), [])
        self.assertTrue(self.pick(self.easy)["pending"])

    def test_habits_a_game_master_assigns_dont_count(self):
        heroes.save_habit(self.conn, {"title": "Assigned", "stat": "STR", "assigned_to": [self.kid["id"]]}, self.gm)
        self.assertTrue(self.pick(self.easy)["pending"])

    def test_only_this_partys_game_master_answers_and_only_once(self):
        pick_id = self.pick(self.easy)["pick_id"]
        for who in (self.kid, self.other_gm):
            with self.assertRaises(PermissionError):
                self.answer(pick_id, gm=who)
        self.answer(pick_id)
        with self.assertRaises(ValueError):
            self.answer(pick_id)

    def test_only_listed_habits_can_be_picked(self):
        private = heroes.save_habit(self.conn, {"title": "Private", "stat": "WIS", "assigned_to": [self.sib["id"]]}, self.gm)
        theirs = self.template("Theirs", "easy")
        self.conn.execute("UPDATE habits SET party_id=? WHERE id=?", (self.other, theirs))
        for habit_id in (private["id"], theirs, 9999):
            with self.assertRaises(ValueError):
                self.pick(habit_id)
        self.assertNotIn("Theirs", self.idea_titles())

    def test_deleting_a_habit_drops_open_requests_but_keeps_the_wait(self):
        self.pick(self.easy)
        heroes.delete_habit(self.conn, {"habit_id": self.easy}, self.gm)
        self.add(self.hard)
        heroes.delete_habit(self.conn, {"habit_id": self.hard}, self.gm)
        self.assertEqual(heroes.habit_pick_status(self.conn, self.kid["id"], DAY)["next_on"], "2027-01-04")

    def test_payload(self):
        self.pick(self.easy)
        kid = heroes.rpg_payload(self.conn, self.kid)
        self.assertEqual(kid["habit_pick"]["waiting"]["title"], "Easy one")
        self.assertEqual((kid["habits"], kid["habit_requests"]), ([], []))
        self.assertEqual(len(heroes.rpg_payload(self.conn, self.gm)["habit_requests"]), 1)
        self.assertEqual(heroes.rpg_payload(self.conn, self.other_gm)["habit_requests"], [])

    def test_the_approval_alert_covers_requests(self):
        pick_id = self.pick(self.easy)["pick_id"]
        rows = [{"ref_id": -pick_id}]
        alert = heroes.push._approval_alert(self.conn, self.gm["id"], rows)
        self.assertEqual(alert["title"], "Kid has something waiting for approval")
        self.answer(pick_id)
        self.assertIsNone(heroes.push._approval_alert(self.conn, self.gm["id"], rows))


class TestDifficulty(PickCase):
    def test_same_xp_at_every_level(self):
        earned = set()
        for habit in (self.easy, self.medium, self.hard):
            self.conn.execute("DELETE FROM habit_picks")
            self.add(habit)
            live = self.conn.execute("SELECT id FROM habits WHERE template=0 ORDER BY id DESC").fetchone()["id"]
            out = heroes.tick_habit(self.conn, {"habit_id": live, "player_id": self.kid["id"]}, self.kid)
            earned.add((out["xp"], out["gold"]))
        self.assertEqual(earned, {(5, 1)})

    def test_saving_without_a_difficulty_keeps_it(self):
        out = heroes.save_habit(self.conn, {"id": self.hard, "title": "Hard one", "template": True}, self.gm)
        self.assertEqual(out["diff"], "hard")
        with self.assertRaises(ValueError):
            heroes.save_habit(self.conn, {"title": "X", "diff": "epic"}, self.gm)

    def test_an_older_database_gets_the_column_and_starter_levels(self):
        old = sqlite3.connect(":memory:")
        old.row_factory = sqlite3.Row
        with mock.patch.object(heroes, "_ensure_column", lambda *a: False):
            heroes._init_schema(old)
        old.execute("ALTER TABLE habits DROP COLUMN diff")
        old.execute("DROP TABLE habit_picks")
        for title in ("in bed on time", "Our own habit"):
            old.execute("INSERT INTO habits (title, stat, assigned_to, created, updated) VALUES (?, 'CON', '[]', '', '')", (title,))
        heroes._init_schema(old)
        self.assertEqual({r["title"]: r["diff"] for r in old.execute("SELECT title, diff FROM habits")},
                         {"in bed on time": "hard", "Our own habit": "easy"})
        old.close()


class TestStarterLists(unittest.TestCase):
    def test_lists_are_valid_and_have_no_repeats(self):
        titles = [row[0].lower() for rows in (starter_pack.STARTER_HABITS, starter_pack.STARTER_QUESTS,
                                              starter_pack.STARTER_BOUNTIES, starter_pack.STARTER_GOALS) for row in rows]
        self.assertEqual(len(titles), len(set(titles)))
        for row in starter_pack.STARTER_HABITS:
            self.assertIn(row[1], heroes.STATS)
            self.assertIn(row[-1], heroes.HABIT_DIFFS)
        for _, stat, size in starter_pack.STARTER_GOALS:
            self.assertIn(stat, heroes.STATS)
            self.assertIn(size, heroes.GOAL_SIZES)


if __name__ == "__main__":
    unittest.main()
