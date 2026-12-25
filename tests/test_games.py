"""Pet mini games (Snack trail): caps, gold, goal, daily play, undo, validation and payload."""
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import date, timedelta
from unittest import mock
from urllib.error import HTTPError

import games
import heroes


class NeverDrop:
    def random(self):
        return 0.999

    def choices(self, population, weights=None, k=1):
        return [population[0]] * k

    def choice(self, seq):
        return seq[0]


class GamesCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        self.saved_rng = heroes.LOOT_RNG
        heroes.LOOT_RNG = NeverDrop()
        n = heroes.now_iso()
        self.party = self.conn.execute("INSERT INTO parties (name, created, updated) VALUES ('P', ?, ?)", (n, n)).lastrowid
        self.gm_id = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES ('GM', ?, 1, 0, ?, ?)",
            (self.party, n, n)).lastrowid
        self.conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (self.gm_id, self.party, n))
        self.kid_id = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES ('Kid', ?, 0, 1, ?, ?)",
            (self.party, n, n)).lastrowid
        heroes.backfill_player_extras(self.conn)
        self.gm = self.row(self.gm_id)
        self.kid = self.row(self.kid_id)
        self.pet_id = self.conn.execute("SELECT id FROM pets WHERE player_id=? AND active=1", (self.kid_id,)).fetchone()["id"]
        self.conn.execute("UPDATE pets SET line='sproutle', stage='grown', name='Sproutle' WHERE id=?", (self.pet_id,))
        heroes.start_events()

    def tearDown(self):
        heroes.drain_events()
        heroes.LOOT_RNG = self.saved_rng
        self.conn.close()

    def row(self, pid):
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone()

    def pet(self, pid=None):
        return self.conn.execute("SELECT * FROM pets WHERE id=?", (pid or self.pet_id,)).fetchone()

    def play(self, score, game="snack_trail", today=None, player=None):
        return games.record_play(self.conn, player or self.kid, game, score, today=today)

    def ledger_rows(self, kind="game"):
        return self.conn.execute("SELECT * FROM ledger WHERE kind=? ORDER BY id", (kind,)).fetchall()


class TestSnackTrailRules(GamesCase):
    def test_catalog_and_goal_thresholds(self):
        self.assertEqual([g["id"] for g in games.GAMES], ["snack_trail", "road_crossing", "paddle_play"])
        snack = games.GAME_BY_ID["snack_trail"]
        self.assertTrue(snack["built"])
        self.assertEqual(snack["goal"], 10)
        self.assertEqual(games.GAME_BY_ID["road_crossing"]["goal"], 3)
        self.assertEqual(games.GAME_BY_ID["paddle_play"]["goal"], 1)
        self.assertTrue(games.GAME_BY_ID["road_crossing"]["built"])
        self.assertTrue(games.GAME_BY_ID["paddle_play"]["built"])
        # 9 treats: no gold. 10 treats: +2 gold.
        res = self.play(9, today=date(2026, 12, 22))
        self.assertFalse(res["goal_met"])
        self.assertEqual(res["gold"], 0)
        self.assertEqual(self.row(self.kid_id)["gold"], 0)
        res = self.play(10, today=date(2026, 12, 22))
        self.assertTrue(res["goal_met"])
        self.assertEqual(res["gold"], 2)
        self.assertEqual(self.row(self.kid_id)["gold"], 2)
        notes = [r["note"] for r in self.ledger_rows()]
        self.assertEqual(notes, ["Snack trail: 9 treats", "Snack trail: 10 treats"])
        self.assertEqual([r["gold"] for r in self.ledger_rows()], [0, 2])
        self.assertEqual([r["xp"] for r in self.ledger_rows()], [0, 0])

    def test_gold_once_per_day(self):
        day = date(2026, 12, 22)
        self.play(12, today=day)
        self.play(25, today=day)
        self.assertEqual(self.row(self.kid_id)["gold"], 2)  # only once today
        self.assertEqual([r["gold"] for r in self.ledger_rows()], [2, 0])
        res = self.play(11, today=day + timedelta(days=1))
        self.assertEqual(res["gold"], 2)  # a new day pays again
        self.assertEqual(self.row(self.kid_id)["gold"], 4)
        # game_gold off: reaching the goal earns nothing
        heroes.save_settings(self.conn, {"game_gold": False}, self.gm)
        res = self.play(15, today=day + timedelta(days=2))
        self.assertEqual(res["gold"], 0)
        self.assertEqual(self.row(self.kid_id)["gold"], 4)
        self.assertEqual(self.ledger_rows()[-1]["note"], "Snack trail: 15 treats")

    def test_daily_cap_default_five(self):
        day = date(2026, 12, 22)
        for i in range(5):
            res = self.play(i, today=day)
            self.assertEqual(res["plays_left"], 4 - i)
        self.assertEqual(games.player_games(self.conn, self.kid, day)["list"][0]["plays_left"], 0)
        with self.assertRaises(ValueError) as ctx:
            self.play(3, today=day)
        self.assertIn("Sproutle is tired of Snack trail today. Try Castle crossing!", str(ctx.exception))
        # a rejected extra play writes nothing
        self.assertEqual(len(self.ledger_rows()), 5)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM game_plays").fetchone()["c"], 5)
        # next day resets
        self.assertEqual(games.player_games(self.conn, self.kid, day + timedelta(days=1))["list"][0]["plays_left"], 5)
        self.play(1, today=day + timedelta(days=1))

    def test_two_games_share_gold_but_not_rounds(self):
        day = date(2026, 12, 22)
        heroes.save_settings(self.conn, {"game_plays_per_day": 2}, self.gm)
        # gold is paid once a day, whichever game reaches its goal first
        self.assertEqual(self.play(12, today=day)["gold"], 2)
        res = self.play(3, game="road_crossing", today=day)
        self.assertTrue(res["goal_met"])
        self.assertEqual(res["gold"], 0)
        self.assertEqual(self.row(self.kid_id)["gold"], 2)
        pg = games.player_games(self.conn, self.kid, day)
        self.assertTrue(pg["gold_today"])
        self.assertEqual([g["gold_today"] for g in pg["list"]], [True, True, True])
        # rounds are counted per game, and a tired pet points to the other game
        res = self.play(4, today=day)
        self.assertEqual(res["plays_left"], 0)
        self.assertEqual(res["tired"], "Sproutle is tired of Snack trail today. Try Castle crossing!")
        with self.assertRaises(ValueError) as ctx:
            self.play(4, today=day)
        self.assertEqual(str(ctx.exception), res["tired"])
        pg = games.player_games(self.conn, self.kid, day)
        self.assertEqual([g["plays_left"] for g in pg["list"]], [0, 1, 2])
        self.assertEqual([bool(g["tired"]) for g in pg["list"]], [True, False, False])
        self.assertEqual((pg["plays_left"], pg["played_today"]), (3, 3))
        # one game after another runs out
        res = self.play(1, game="road_crossing", today=day)
        self.assertEqual(res["tired"], "Sproutle is tired of Castle crossing today. Try Paddle play!")
        self.play(0, game="paddle_play", today=day)
        res = self.play(1, game="paddle_play", today=day)
        self.assertEqual((res["goal_met"], res["gold"]), (True, 0))
        self.assertEqual(res["tired"], "Sproutle is tired of games today. Play again tomorrow.")
        # a new day pays again, and the other game can be the one that earns it
        res = self.play(3, game="road_crossing", today=day + timedelta(days=1))
        self.assertEqual(res["gold"], 2)
        self.assertEqual(res["tired"], "")

    def test_games_per_day_setting_and_off(self):
        heroes.save_settings(self.conn, {"game_plays_per_day": 2}, self.gm)
        day = date(2026, 12, 22)
        self.play(1, today=day)
        self.play(2, today=day)
        with self.assertRaises(ValueError):
            self.play(3, today=day)
        # 0 turns games off and hides them
        heroes.save_settings(self.conn, {"game_plays_per_day": 0}, self.gm)
        pg = games.player_games(self.conn, self.kid, day + timedelta(days=1))
        self.assertFalse(pg["enabled"])
        self.assertEqual(pg["plays_left"], 0)
        self.assertEqual(pg["plays_per_day"], 0)
        with self.assertRaises(ValueError) as ctx:
            self.play(1, today=day + timedelta(days=1))
        self.assertIn("turned off", str(ctx.exception))
        # the setting clamps and rejects junk
        heroes.save_settings(self.conn, {"game_plays_per_day": 500}, self.gm)
        self.assertEqual(heroes.get_setting(self.conn, "game_plays_per_day", ""), str(games.MAX_PLAYS_PER_DAY))
        with self.assertRaises(ValueError):
            heroes.save_settings(self.conn, {"game_plays_per_day": "lots"}, self.gm)

    def test_round_counts_as_pet_daily_play_only_once(self):
        today = date.today()
        pet_before = self.pet()
        res = self.play(4, today=today)
        self.assertTrue(res["played_daily"])
        pet_after = self.pet()
        self.assertEqual(pet_after["bond"], pet_before["bond"] + heroes.petrules.PLAY_BOND)
        self.assertIsNotNone(pet_after["last_play"])
        self.assertTrue(heroes.pet_dict(self.conn, self.pet_id)["played_today"])
        # a second round the same day does not add Happy/Bond again
        res2 = self.play(6, today=today)
        self.assertFalse(res2["played_daily"])
        self.assertEqual(self.pet()["bond"], pet_after["bond"])
        # the one-tap Pat button now says already played today
        with self.assertRaises(ValueError) as ctx:
            heroes.play_pet(self.conn, {"pet_id": self.pet_id}, self.kid)
        self.assertIn("Already played today", str(ctx.exception))

    def test_pat_first_then_game_round_keeps_daily_play_once(self):
        today = date.today()
        heroes.play_pet(self.conn, {"pet_id": self.pet_id}, self.kid)
        bond_after_pat = self.pet()["bond"]
        res = self.play(12, today=today)
        self.assertFalse(res["played_daily"])
        self.assertEqual(self.pet()["bond"], bond_after_pat)
        self.assertEqual(res["gold"], 2)
        # undo of a game ledger row: the GM can undo it and the gold is taken back
        lid = res["ledger_id"]
        heroes.undo_ledger(self.conn, lid, actor_is_gm=True)
        self.assertEqual(self.row(self.kid_id)["gold"], 0)
        row = self.conn.execute("SELECT undone FROM ledger WHERE id=?", (lid,)).fetchone()
        self.assertEqual(row["undone"], 1)
        with self.assertRaises(ValueError):
            heroes.undo_ledger(self.conn, lid, actor_is_gm=True)

    def test_egg_cannot_play_and_missing_pet_rejected(self):
        self.conn.execute("UPDATE pets SET stage='egg', line=NULL WHERE id=?", (self.pet_id,))
        with self.assertRaises(ValueError) as ctx:
            self.play(1)
        self.assertIn("Eggs can't play yet", str(ctx.exception))
        self.conn.execute("DELETE FROM pets")
        with self.assertRaises(ValueError):
            self.play(1)

    def test_bad_input_rejected(self):
        for bad in ("nope", "", None, 123, ["snack_trail"]):
            with self.assertRaises(ValueError):
                games.record_play(self.conn, self.kid, bad, 5)
        with mock.patch.dict(games.GAME_BY_ID["paddle_play"], {"built": False}):
            with self.assertRaises(ValueError):
                self.play(5, game="paddle_play")  # a game that isn't built yet
        for bad_score in (-1, -50, 201, 999999, 1.5, "1.5", "abc", "", None, True, False, [], {}):
            with self.assertRaises(ValueError, msg=f"score {bad_score!r}"):
                self.play(bad_score)
        self.assertEqual(len(self.ledger_rows()), 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM game_plays").fetchone()["c"], 0)
        # whole numbers as numeric strings or integral floats are fine
        self.assertEqual(self.play("12")["score"], 12)
        self.assertEqual(self.play(3.0)["score"], 3)

    def test_best_scores_and_kid_sees_only_own_plays(self):
        day = date(2026, 12, 22)
        self.play(7, today=day)
        self.play(14, today=day)
        self.play(3, today=day)
        pg = games.player_games(self.conn, self.kid, day)
        snack = next(g for g in pg["list"] if g["id"] == "snack_trail")
        self.assertEqual(snack["best"], 14)
        self.assertEqual(snack["goal"], 10)
        self.assertTrue(snack["built"])
        self.assertEqual([g["built"] for g in pg["list"]], [True, True, True])
        self.assertEqual(pg["gold_reward"], 2)
        self.assertTrue(snack["gold_today"])
        self.assertEqual(pg["plays_per_day"], 5)
        self.assertEqual(snack["plays_left"], 2)
        self.assertEqual(pg["plays_left"], 12)  # all the games together
        # another kid sees none of those plays
        n = heroes.now_iso()
        other = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES ('Other', ?, 0, 1, ?, ?)",
            (self.party, n, n)).lastrowid
        heroes.backfill_player_extras(self.conn)
        other_row = self.row(other)
        og = games.player_games(self.conn, other_row, day)
        self.assertEqual([g["plays_left"] for g in og["list"]], [5, 5, 5])
        self.assertEqual(og["played_today"], 0)
        self.assertEqual(next(g for g in og["list"] if g["id"] == "snack_trail")["best"], 0)
        # the payload includes games for the signed-in player
        payload = heroes.rpg_payload(self.conn, self.kid, today=day)
        self.assertIn("games", payload)
        self.assertEqual(next(g for g in payload["games"]["list"] if g["id"] == "snack_trail")["best"], 14)

    def test_round_does_not_need_approval(self):
        heroes.save_settings(self.conn, {"kid_approval": True}, self.gm)
        day = date(2026, 12, 22)
        res = self.play(12, today=day)
        row = self.conn.execute("SELECT * FROM ledger WHERE id=?", (res["ledger_id"],)).fetchone()
        self.assertEqual(row["kind"], "game")
        self.assertEqual(row["pending"], 0)
        self.assertEqual(row["note"], "Snack trail: 12 treats")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM approvals").fetchone()["c"], 0)
        self.assertEqual(self.row(self.kid_id)["gold"], 2)  # paid right away, no approval wait


class TestGamesApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8199
        cls.data_dir = tempfile.mkdtemp(prefix="habithero_games_test_")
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
                          "trophy_weeks", "habit_target_weeks", "habit_week_bonus", "party_bosses", "game_plays",
                          "sessions", "gm_parties", "login_fails", "players", "parties", "settings"]:
                try:
                    conn.execute(f"DELETE FROM {table}")
                except Exception:
                    pass
            heroes._init_schema(conn)

    def request(self, method, path, body=None, token=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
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
        return body["token"], body["player_id"]

    def test_play_endpoint_records_round_and_pays_goal_gold(self):
        token, pid = self.bootstrap()
        with heroes._db_lock, heroes._conn() as conn:
            conn.execute("UPDATE pets SET line='sproutle', stage='grown', name='Sproutle' WHERE player_id=?", (pid,))
        status, res = self.request("POST", "/api/game/play", {"game": "snack_trail", "score": 12}, token=token)
        self.assertEqual(status, 200, res)
        self.assertEqual(res["score"], 12)
        self.assertEqual(res["gold"], 2)
        self.assertEqual(res["goal_met"], True)
        self.assertEqual(res["plays_left"], 4)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(payload["me"]["gold"], 2)
        snack = next(g for g in payload["games"]["list"] if g["id"] == "snack_trail")
        self.assertEqual(snack["best"], 12)
        self.assertEqual(snack["plays_left"], 4)
        self.assertTrue(payload["games"]["enabled"])
        game_rows = [l for l in payload["ledger"] if l["kind"] == "game"]
        self.assertEqual(len(game_rows), 1)
        self.assertEqual(game_rows[0]["note"], "Snack trail: 12 treats")
        self.assertFalse(game_rows[0]["pending"])
        pet = next(p for p in payload["pets"] if p["player_id"] == pid)
        self.assertTrue(pet["played_today"])
        # second goal round same day pays no gold again
        status, res2 = self.request("POST", "/api/game/play", {"game": "snack_trail", "score": 15}, token=token)
        self.assertEqual(status, 200, res2)
        self.assertEqual(res2["gold"], 0)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["me"]["gold"], 2)
        snack = next(g for g in payload["games"]["list"] if g["id"] == "snack_trail")
        self.assertEqual(snack["best"], 15)
        self.assertEqual(snack["plays_left"], 3)

    def test_play_endpoint_rejects_bad_input_and_respects_caps_and_settings(self):
        token, pid = self.bootstrap()
        with heroes._db_lock, heroes._conn() as conn:
            conn.execute("UPDATE pets SET line='sproutle', stage='grown', name='Sproutle' WHERE player_id=?", (pid,))
        for body in ({"game": "nope", "score": 1}, {"game": "paddle_play", "score": 100},
                     {"game": "snack_trail", "score": -1}, {"game": "snack_trail", "score": 100000},
                     {"game": "snack_trail", "score": 1.5}, {"game": "snack_trail", "score": "abc"},
                     {"game": "snack_trail"}):
            status, res = self.request("POST", "/api/game/play", body, token=token)
            self.assertEqual(status, 400, (body, res))
            self.assertIn("error", res)
        # settings: plays per day 2, then 0 hides games
        base = {"backlog_days": 14, "kid_approval": True, "pet_drawings": False, "boss_on": True, "boss_hp_per_hero": 40}
        status, res = self.request("POST", "/api/settings", {**base, "game_plays_per_day": 2, "game_gold": True}, token=token)
        self.assertEqual(status, 200, res)
        self.assertEqual(res.get("game_plays_per_day"), "2")
        self.assertEqual(res.get("game_gold"), "1")
        for score in (1, 2):
            status, res = self.request("POST", "/api/game/play", {"game": "snack_trail", "score": score}, token=token)
            self.assertEqual(status, 200, res)
        status, res = self.request("POST", "/api/game/play", {"game": "snack_trail", "score": 3}, token=token)
        self.assertEqual(status, 400, res)
        self.assertIn("tired", res["error"])
        status, res = self.request("POST", "/api/settings", {**base, "game_plays_per_day": 0, "game_gold": False}, token=token)
        self.assertEqual(status, 200, res)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertFalse(payload["games"]["enabled"])
        self.assertFalse(payload["games"]["gold_on"])
        self.assertEqual(payload["settings"]["game_plays_per_day"], "0")
        status, res = self.request("POST", "/api/game/play", {"game": "snack_trail", "score": 1}, token=token)
        self.assertEqual(status, 400, res)

    def test_undo_game_ledger_row_via_api(self):
        token, pid = self.bootstrap()
        with heroes._db_lock, heroes._conn() as conn:
            conn.execute("UPDATE pets SET line='sproutle', stage='grown', name='Sproutle' WHERE player_id=?", (pid,))
        status, res = self.request("POST", "/api/game/play", {"game": "snack_trail", "score": 11}, token=token)
        self.assertEqual(status, 200, res)
        status, und = self.request("POST", "/api/undo", {"ledger_id": res["ledger_id"]}, token=token)
        self.assertEqual(status, 200, und)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["me"]["gold"], 0)
        row = next(l for l in payload["ledger"] if l["id"] == res["ledger_id"])
        self.assertEqual(row["undone"], 1)


if __name__ == "__main__":
    unittest.main()
