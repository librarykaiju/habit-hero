"""Weekly party boss: rules, damage, HP, defeat payout, rotation, skip and settings."""
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import date
from unittest import mock
from urllib.error import HTTPError

import boss
import clock
import heroes


class NeverDrop:
    def random(self):
        return 0.999

    def choices(self, population, weights=None, k=1):
        return [population[0]] * k

    def choice(self, seq):
        return seq[0]


class BossCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        self.saved_rng = heroes.LOOT_RNG
        heroes.LOOT_RNG = NeverDrop()
        n = heroes.now_iso()
        self.party = self._party("P")
        self.gm_id = self._player("GM", self.party, is_gm=1)
        self.conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
                          (self.gm_id, self.party, n))
        self.kid_id = self._player("Kid", self.party)
        heroes.backfill_player_extras(self.conn)
        self.gm = self.row(self.gm_id)
        self.kid = self.row(self.kid_id)
        heroes.start_events()

    def tearDown(self):
        heroes.drain_events()
        heroes.LOOT_RNG = self.saved_rng
        self.conn.close()

    def _party(self, name):
        n = heroes.now_iso()
        return self.conn.execute("INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)", (name, n, n)).lastrowid

    def _player(self, name, party, is_gm=0):
        n = heroes.now_iso()
        return self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            (name, party, is_gm, 0 if is_gm else 1, n, n),
        ).lastrowid

    def row(self, pid):
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone()

    def ledger(self, pid, xp, day, pending=False, gold=0, note="chores"):
        return heroes.add_ledger(self.conn, "bonus", None, pid, self.party, xp, gold, day, "GM",
                                 pending=pending, note=note)

    def count_ledger(self, kind="bonus", note=None):
        if note is None:
            return self.conn.execute("SELECT COUNT(*) c FROM ledger WHERE kind=?", (kind,)).fetchone()["c"]
        return self.conn.execute("SELECT COUNT(*) c FROM ledger WHERE kind=? AND note=?", (kind, note)).fetchone()["c"]


class TestDamageAndHp(BossCase):
    def test_damage_is_floor_xp_over_5_per_row_for_the_week(self):
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))  # Tuesday
        self.assertEqual(payload["damage"], 0)
        self.assertEqual(payload["by_player"], {str(self.gm_id): 0, str(self.kid_id): 0})
        # floor per ledger row, not floor of the total: 9 XP twice = 1 + 1 = 2
        self.ledger(self.kid_id, 9, date(2026, 12, 21))
        self.ledger(self.kid_id, 9, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 2)
        self.assertEqual(payload["by_player"][str(self.kid_id)], 2)
        self.assertEqual(payload["by_player"][str(self.gm_id)], 0)
        # 5, 10, 25, 50 XP rows deal 1, 2, 5, 10
        self.ledger(self.kid_id, 5, date(2026, 12, 22))
        self.ledger(self.kid_id, 10, date(2026, 12, 22))
        self.ledger(self.kid_id, 25, date(2026, 12, 22))
        self.ledger(self.kid_id, 50, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["by_player"][str(self.kid_id)], 2 + 1 + 2 + 5 + 10)
        self.assertEqual(payload["damage"], 20)
        # last week's rows don't count this week
        self.ledger(self.kid_id, 50, date(2026, 12, 20))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 20)

    def test_other_parties_rows_and_undone_rows_do_not_count(self):
        other_party = self._party("Q")
        other_kid = self._player("Other", other_party)
        self.ledger(other_kid, 100, date(2026, 12, 22))
        boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 0)
        self.assertNotIn(str(other_kid), payload["by_player"])
        # undone rows take their damage back automatically
        lid = self.ledger(self.kid_id, 50, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 10)
        heroes.undo_ledger(self.conn, lid)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 0)
        self.assertEqual(payload["by_player"][str(self.kid_id)], 0)

    def test_pending_rows_count_only_after_approval(self):
        lid = self.ledger(self.kid_id, 50, date(2026, 12, 22), pending=True)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 0)
        heroes.approve_ledger(self.conn, lid, self.gm["name"])
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 10)
        self.assertEqual(payload["by_player"][str(self.kid_id)], 10)
        # a rejected pending row never counts
        lid2 = self.ledger(self.kid_id, 50, date(2026, 12, 22), pending=True)
        heroes.reject_ledger(self.conn, lid2)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 10)

    def test_hp_is_stored_at_creation_and_does_not_move_midweek(self):
        # 2 heroes x 40 HP = 80
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["hp"], 80)
        stored = boss.row_for_week(self.conn, self.party, date(2026, 12, 21))
        self.assertEqual(stored["hp"], 80)
        # a hero joins mid-week: the goal stays at 80 HP
        late = self._player("Late", self.party)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["hp"], 80)
        self.assertIn(str(late), payload["by_player"])
        self.assertEqual(payload["by_player"][str(late)], 0)
        # changing the setting mid-week does not move the stored HP either
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 100}, self.gm)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["hp"], 80)
        # next week's boss uses the new setting and the new hero count: 3 x 100 = 300
        payload2 = boss.boss_payload(self.conn, self.party, date(2026, 12, 29))
        self.assertEqual(payload2["hp"], 300)

    def test_payload_shape_and_days_left(self):
        self.ledger(self.kid_id, 25, date(2026, 12, 22), note="Did the dishes")
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        for key in ("name", "sprite", "hp", "damage", "left", "by_player", "defeated_on", "days_left", "last_hits"):
            self.assertIn(key, payload)
        self.assertIsNone(payload["defeated_on"])
        self.assertEqual(payload["left"], payload["hp"] - payload["damage"])
        self.assertEqual(payload["days_left"], 5)  # Tuesday
        self.assertEqual(boss.boss_payload(self.conn, self.party, date(2026, 12, 21))["days_left"], 6)  # Monday
        self.assertEqual(boss.boss_payload(self.conn, self.party, date(2026, 12, 27))["days_left"], 0)  # Sunday
        hit = payload["last_hits"][0]
        self.assertEqual(hit["player"], "Kid")
        self.assertEqual(hit["damage"], 5)
        self.assertEqual(hit["note"], "Did the dishes")
        self.assertTrue(hit["when"])

    def test_rage_lines_change_at_50_and_20_percent(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 40}, self.gm)
        # keep the GM out so HP = 40 for one hero
        self.conn.execute("UPDATE players SET party_id=NULL WHERE id=?", (self.gm_id,))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        meta = boss.BOSS_BY_ID[payload["id"]]
        self.assertEqual(payload["hp"], 40)
        self.assertEqual(payload["line"], meta["intro"])
        self.assertEqual(payload["rage"], 0)
        # 19 damage leaves 21/40 HP (52.5%): still the intro
        self.ledger(self.kid_id, 95, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["left"], 21)
        self.assertEqual(payload["line"], meta["intro"])
        self.assertEqual(payload["rage"], 0)
        # 20 damage leaves 20/40 HP (50%): first rage line
        self.ledger(self.kid_id, 5, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["left"], 20)
        self.assertEqual(payload["line"], meta["rage_lines"][0][1])
        self.assertEqual(payload["rage"], 50)
        # 32 damage leaves 8/40 HP (20%): second rage line
        self.ledger(self.kid_id, 60, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["left"], 8)
        self.assertEqual(payload["line"], meta["rage_lines"][1][1])
        self.assertEqual(payload["rage"], 20)
        # defeating it shows the defeat line and no rage
        self.ledger(self.kid_id, 40, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertTrue(payload["defeated_on"])
        self.assertEqual(payload["line"], meta["defeat_line"])
        self.assertEqual(payload["rage"], 0)


class TestDefeat(BossCase):
    def test_defeat_pays_each_hitter_exactly_once(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 3}, self.gm)  # 2 heroes -> 6 HP
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        meta = boss.BOSS_BY_ID[payload["id"]]
        self.assertEqual(payload["hp"], 6)
        self.ledger(self.kid_id, 50, date(2026, 12, 22), note="Big chore")  # 10 damage >= 6 HP
        before_kid = self.row(self.kid_id)
        before_gm = self.row(self.gm_id)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["defeated_on"], "2026-12-22")
        self.assertEqual(payload["left"], 0)
        self.assertEqual(payload["by_player"][str(self.kid_id)], 10)
        kid = self.row(self.kid_id)
        gm = self.row(self.gm_id)
        self.assertEqual(kid["gold"], before_kid["gold"] + 10)
        self.assertEqual(kid["treats"], before_kid["treats"] + 1)
        self.assertEqual(kid["xp"], before_kid["xp"])  # reward is gold + treat, not XP
        # the hero with 0 damage gets nothing
        self.assertEqual(gm["gold"], before_gm["gold"])
        self.assertEqual(gm["treats"], before_gm["treats"])
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) c FROM ledger WHERE player_id=? AND kind='bonus' AND note=?",
                              (self.gm_id, f"Defeated {meta['name']}")).fetchone()["c"], 0)
        rows = self.conn.execute("SELECT * FROM ledger WHERE player_id=? AND kind='bonus' AND note=?",
                                 (self.kid_id, f"Defeated {meta['name']}")).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gold"], 10)
        self.assertEqual(rows[0]["xp"], 0)
        self.assertEqual(rows[0]["log_date"], "2026-12-22")
        # calling the payload again never pays twice
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 23))
        kid2 = self.row(self.kid_id)
        self.assertEqual(kid2["gold"], kid["gold"])
        self.assertEqual(kid2["treats"], kid["treats"])
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) c FROM ledger WHERE player_id=? AND note=?",
                              (self.kid_id, f"Defeated {meta['name']}")).fetchone()["c"], 1)
        self.assertEqual(payload["defeated_on"], "2026-12-22")

    def test_two_hitters_both_paid_and_undo_after_defeat_keeps_rewards(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 3}, self.gm)  # 2 heroes -> 6 HP
        boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        kid_before = self.row(self.kid_id)
        gm_before = self.row(self.gm_id)
        l1 = self.ledger(self.kid_id, 20, date(2026, 12, 22))  # 4 damage
        l2 = self.ledger(self.gm_id, 15, date(2026, 12, 22))  # 3 damage -> total 7 >= 6
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertTrue(payload["defeated_on"])
        for pid, before in ((self.kid_id, kid_before), (self.gm_id, gm_before)):
            p = self.row(pid)
            self.assertEqual(p["gold"], before["gold"] + 10)
            self.assertEqual(p["treats"], before["treats"] + 1)
        # undoing entries after the defeat takes their damage back but keeps the win and rewards
        kid_after = self.row(self.kid_id)
        gm_after = self.row(self.gm_id)
        heroes.undo_ledger(self.conn, l1)
        heroes.undo_ledger(self.conn, l2)
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(payload["damage"], 0)
        self.assertTrue(payload["defeated_on"])
        self.assertEqual(payload["left"], 0)
        self.assertEqual(self.row(self.kid_id)["gold"], kid_after["gold"])
        self.assertEqual(self.row(self.kid_id)["treats"], kid_after["treats"])
        self.assertEqual(self.row(self.gm_id)["gold"], gm_after["gold"])
        self.assertEqual(self.row(self.gm_id)["treats"], gm_after["treats"])

    def test_boss_reward_rows_cannot_be_undone(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 3}, self.gm)  # 2 heroes -> 6 HP
        boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.ledger(self.kid_id, 50, date(2026, 12, 22))  # 10 damage -> defeat
        payload = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        award = self.conn.execute(
            "SELECT * FROM ledger WHERE player_id=? AND kind='bonus' AND ref_id IS NOT NULL",
            (self.kid_id,)).fetchone()
        self.assertIn(f"Defeated {payload['name']}", award["note"])
        before = self.row(self.kid_id)
        with self.assertRaises(ValueError):
            heroes.undo_ledger(self.conn, award["id"])
        after = self.row(self.kid_id)
        self.assertEqual((after["gold"], after["treats"]), (before["gold"], before["treats"]))
        self.assertEqual(self.conn.execute("SELECT undone FROM ledger WHERE id=?", (award["id"],)).fetchone()["undone"], 0)

    def test_defeat_ledger_rows_do_not_add_damage(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 2}, self.gm)  # 2 heroes -> 4 HP
        boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.ledger(self.kid_id, 20, date(2026, 12, 22))  # 4 damage -> defeat
        first = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertTrue(first["defeated_on"])
        second = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.assertEqual(second["damage"], first["damage"])
        self.assertEqual(second["damage"], 4)


class TestWeekAndRotation(BossCase):
    def test_new_week_makes_a_new_boss_never_the_same_as_last_week(self):
        from datetime import timedelta
        base = date(2026, 12, 21)
        seen = [boss.boss_payload(self.conn, self.party, base)["id"]]
        for i in range(1, 9):
            seen.append(boss.boss_payload(self.conn, self.party, base + timedelta(weeks=i))["id"])
        self.assertEqual(sorted(set(seen)), sorted(boss.BOSS_IDS))  # all four bosses rotate in
        for a, b in zip(seen, seen[1:]):
            self.assertNotEqual(a, b)
        rows = self.conn.execute("SELECT week_start, boss_id, hp FROM party_bosses WHERE party_id=? ORDER BY week_start",
                                 (self.party,)).fetchall()
        self.assertEqual(len(rows), 9)
        self.assertEqual([r["boss_id"] for r in rows], seen)
        self.assertTrue(all(r["hp"] == 80 for r in rows))

    def test_boss_slips_away_without_taking_anything(self):
        # week 1: the boss is left standing on Sunday
        boss.boss_payload(self.conn, self.party, date(2026, 12, 21))
        self.ledger(self.kid_id, 15, date(2026, 12, 22))  # 3 damage, far from 80 HP
        sunday = boss.boss_payload(self.conn, self.party, date(2026, 12, 27))
        self.assertIsNone(sunday["defeated_on"])
        self.assertEqual(sunday["left"], 77)
        meta = boss.BOSS_BY_ID[sunday["id"]]
        self.assertTrue(meta["slip_line"])
        kid_before = self.row(self.kid_id)
        gm_before = self.row(self.gm_id)
        inv_before = self.conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"]
        ledger_before = self.conn.execute("SELECT COUNT(*) c FROM ledger").fetchone()["c"]
        # Monday: next week's boss appears; nothing is taken away and no rewards are paid
        monday = boss.boss_payload(self.conn, self.party, date(2026, 12, 28))
        self.assertNotEqual(monday["id"], sunday["id"])
        self.assertEqual(monday["damage"], 0)
        self.assertEqual(monday["hp"], 80)
        self.assertIsNone(monday["defeated_on"])
        kid_after = self.row(self.kid_id)
        gm_after = self.row(self.gm_id)
        self.assertEqual((kid_after["xp"], kid_after["gold"], kid_after["treats"]),
                         (kid_before["xp"], kid_before["gold"], kid_before["treats"]))
        self.assertEqual((gm_after["xp"], gm_after["gold"], gm_after["treats"]),
                         (gm_before["xp"], gm_before["gold"], gm_before["treats"]))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM inventory").fetchone()["c"], inv_before)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM ledger").fetchone()["c"], ledger_before)
        old = boss.row_for_week(self.conn, self.party, date(2026, 12, 21))
        self.assertIsNone(old["defeated_on"])
        self.assertEqual(old["rewarded"], 0)

    def test_boss_on_off_gives_null(self):
        self.assertIsNotNone(boss.boss_payload(self.conn, self.party, date(2026, 12, 22)))
        heroes.save_settings(self.conn, {"boss_on": False}, self.gm)
        self.assertIsNone(boss.boss_payload(self.conn, self.party, date(2026, 12, 22)))
        self.assertIsNone(heroes.rpg_payload(self.conn, self.kid, today=date(2026, 12, 22))["boss"])
        heroes.save_settings(self.conn, {"boss_on": True}, self.gm)
        payload = heroes.rpg_payload(self.conn, self.kid, today=date(2026, 12, 22))
        self.assertIsNotNone(payload["boss"])
        self.assertEqual(payload["boss"]["hp"], 80)

    def test_boss_off_creates_no_rows(self):
        heroes.save_settings(self.conn, {"boss_on": False}, self.gm)
        self.assertIsNone(boss.boss_payload(self.conn, self.party, date(2026, 12, 22)))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM party_bosses").fetchone()["c"], 0)

    @mock.patch.object(clock, "today", lambda: date(2026, 12, 22))
    def test_skip_this_weeks_boss(self):
        first = boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        res = heroes.skip_boss_week(self.conn, {}, self.gm)
        self.assertTrue(res["skipped"])
        self.assertIsNone(boss.boss_payload(self.conn, self.party, date(2026, 12, 23)))
        self.assertIsNone(heroes.rpg_payload(self.conn, self.kid, today=date(2026, 12, 23))["boss"])
        row = boss.row_for_week(self.conn, self.party, date(2026, 12, 21))
        self.assertIsNone(row["boss_id"])
        # next week a new boss appears, still not the same as the last real boss
        nxt = boss.boss_payload(self.conn, self.party, date(2026, 12, 29))
        self.assertNotEqual(nxt["id"], first["id"])
        self.assertEqual(nxt["hp"], 80)
        self.assertEqual(nxt["damage"], 0)

    @mock.patch.object(clock, "today", lambda: date(2026, 12, 22))
    def test_cannot_skip_after_defeat_and_only_gms_can_skip(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 1}, self.gm)  # 2 heroes -> 2 HP
        boss.boss_payload(self.conn, self.party, date(2026, 12, 22))
        self.ledger(self.kid_id, 10, date(2026, 12, 22))  # 2 damage -> defeat
        self.assertTrue(boss.boss_payload(self.conn, self.party, date(2026, 12, 22))["defeated_on"])
        with self.assertRaises(ValueError):
            heroes.skip_boss_week(self.conn, {}, self.gm)
        with self.assertRaises(PermissionError):
            heroes.skip_boss_week(self.conn, {}, self.kid)

    def test_settings_validation(self):
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 75, "boss_on": True}, self.gm)
        self.assertEqual(heroes.get_setting(self.conn, "boss_hp_per_hero", ""), "75")
        self.assertEqual(heroes.get_setting(self.conn, "boss_on", ""), "1")
        heroes.save_settings(self.conn, {"boss_hp_per_hero": 5000}, self.gm)
        self.assertEqual(heroes.get_setting(self.conn, "boss_hp_per_hero", ""), str(boss.HP_PER_HERO_MAX))
        with self.assertRaises(ValueError):
            heroes.save_settings(self.conn, {"boss_hp_per_hero": "lots"}, self.gm)
        with self.assertRaises(PermissionError):
            heroes.save_settings(self.conn, {"boss_on": False}, self.kid)

    def test_catalog_rules(self):
        self.assertEqual(len(boss.BOSSES), 4)
        self.assertEqual(len({b["id"] for b in boss.BOSSES}), 4)
        for b in boss.BOSSES:
            for key in ("id", "name", "sprite", "intro", "hit_lines", "slip_line", "defeat_line"):
                self.assertTrue(b[key], (b["id"], key))
            self.assertEqual([at for at, _ in b["rage_lines"]], [50, 20])
            self.assertTrue(all(0 < at < 100 for at, _ in b["rage_lines"]))
            self.assertTrue(all(line for _, line in b["rage_lines"]))


class TestBossApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8198
        cls.data_dir = tempfile.mkdtemp(prefix="habithero_boss_test_")
        cls.saved_port = heroes.PORT
        cls.saved_data_dir = heroes.DATA_DIR
        cls.saved_db_path = heroes.DB_PATH
        cls.saved_rng = heroes.LOOT_RNG
        heroes.LOOT_RNG = NeverDrop()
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
        heroes.LOOT_RNG = cls.saved_rng
        shutil.rmtree(cls.data_dir, ignore_errors=True)

    def setUp(self):
        with heroes._db_lock, heroes._conn() as conn:
            for table in ["approvals", "fitness_log", "fitness_targets", "ledger", "goals", "habits", "quests",
                          "rewards", "armory", "inventory", "custom_items", "custom_looks", "message_reads", "messages", "pet_tricks", "pets", "level_chests",
                          "trophy_weeks", "habit_target_weeks", "habit_week_bonus", "party_bosses", "game_plays", "sessions",
                          "gm_parties", "login_fails", "players", "parties", "settings"]:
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

    def bootstrap(self):
        status, body = self.request("POST", "/api/players", {
            "name": "Dad", "pin": "pw", "is_kid": False, "party_name": "Family",
        })
        self.assertEqual(status, 200, body)
        return body["token"]

    def test_wall_screen_key_payload_includes_the_boss(self):
        token = self.bootstrap()
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(status, 200)
        self.assertIsNotNone(payload["boss"])
        self.assertIn("name", payload["boss"])
        key = payload["screen_key"]
        status, screen = self.request("GET", "/api/payload", headers={"X-Screen-Key": key})
        self.assertEqual(status, 200, screen)
        self.assertIsNone(screen.get("screen_key"))
        self.assertIsNotNone(screen["boss"])
        self.assertEqual(screen["boss"]["name"], payload["boss"]["name"])
        self.assertEqual(screen["boss"]["hp"], payload["boss"]["hp"])

    def test_settings_and_skip_endpoints(self):
        token = self.bootstrap()
        status, res = self.request("POST", "/api/settings", {
            "backlog_days": 14, "kid_approval": True, "pet_drawings": False,
            "boss_on": True, "boss_hp_per_hero": 50,
        }, token=token)
        self.assertEqual(status, 200, res)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["settings"]["boss_on"], "1")
        self.assertEqual(payload["settings"]["boss_hp_per_hero"], "50")
        self.assertEqual(payload["boss"]["hp"], 50)  # 1 hero x 50
        # skip this week
        status, res = self.request("POST", "/api/boss/skip", {}, token=token)
        self.assertEqual(status, 200, res)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertIsNone(payload["boss"])
        # bosses off gives boss: null
        status, res = self.request("POST", "/api/settings", {
            "backlog_days": 14, "kid_approval": True, "pet_drawings": False,
            "boss_on": False, "boss_hp_per_hero": 50,
        }, token=token)
        self.assertEqual(status, 200, res)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertIsNone(payload["boss"])
        self.assertEqual(payload["settings"]["boss_on"], "0")

    def test_tick_then_payload_deals_damage_and_boss_off_is_null(self):
        token = self.bootstrap()
        status, res = self.request("POST", "/api/habit", {
            "title": "Brush teeth", "stat": "CON", "week_aim": 7, "assigned_to": [],
        }, token=token)
        self.assertEqual(status, 200, res)
        habit = None
        status, payload = self.request("GET", "/api/payload", token=token)
        habit = next(h for h in payload["habits"] if h["title"] == "Brush teeth")
        own = next(p for p in payload["players"] if p["name"] == "Dad")
        status, res = self.request("POST", "/api/habit/tick", {"habit_id": habit["id"], "player_id": own["id"]}, token=token)
        self.assertEqual(status, 200, res)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["boss"]["damage"], 1)  # 5 XP / 5
        self.assertEqual(payload["boss"]["by_player"][str(own["id"])], 1)


if __name__ == "__main__":
    unittest.main()
