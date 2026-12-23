"""Pet care: Brush (+2 Bond once a day) and Teach a trick (treats, stars, order)."""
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
import pets as petrules


class NeverDrop:
    def random(self):
        return 0.999

    def choices(self, population, weights=None, k=1):
        return [population[0]] * k

    def choice(self, seq):
        return seq[0]


class PetCareCase(unittest.TestCase):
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
        self.gm = self.player(self.gm_id)
        self.pet_id = self.conn.execute("SELECT id FROM pets WHERE player_id=? AND active=1", (self.kid_id,)).fetchone()["id"]
        self.conn.execute(
            "UPDATE pets SET line='sproutle', stage='baby', name='Sproutle', bond=10, full=70, happy=70, last_tick=? WHERE id=?",
            (heroes.now_iso(), self.pet_id),
        )
        self.conn.execute("UPDATE players SET treats=20 WHERE id=?", (self.kid_id,))
        heroes.start_events()

    def tearDown(self):
        heroes.drain_events()
        heroes.LOOT_RNG = self.saved_rng
        self.conn.close()

    def player(self, pid=None):
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid or self.kid_id,)).fetchone()

    def pet(self, pid=None):
        return self.conn.execute("SELECT * FROM pets WHERE id=?", (pid or self.pet_id,)).fetchone()

    def previous_day(self):
        # Two days back in UTC is always a previous local day, whatever the server's timezone.
        return (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)).isoformat()

    def next_day(self, column):
        self.conn.execute(f"UPDATE pets SET {column}=? WHERE id=?", (self.previous_day(), self.pet_id))

    def brush(self, pet_id=None, actor=None):
        return heroes.brush_pet(self.conn, {"pet_id": pet_id or self.pet_id}, actor or self.player())

    def practice(self, trick="highfive", pet_id=None, actor=None):
        return heroes.practice_pet(self.conn, {"pet_id": pet_id or self.pet_id, "trick": trick}, actor or self.player())

    def egg_pet(self):
        n = heroes.now_iso()
        pid = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES ('EggKid', ?, 0, 1, ?, ?)",
            (self.party, n, n)).lastrowid
        pet_id = heroes.add_pet(self.conn, pid, None)
        return pet_id, self.player(pid)


class TestBrushRules(PetCareCase):
    def test_brush_gives_plus_two_bond_once_a_day(self):
        before = heroes.pet_dict(self.conn, self.pet_id)
        self.assertEqual(petrules.BRUSH_BOND, 2)
        self.assertFalse(before["brushed_today"])
        xp_gold_treats = (self.player()["xp"], self.player()["gold"], self.player()["treats"])
        out = self.brush()
        self.assertEqual(out["bond"], before["bond"] + 2)
        self.assertEqual((out["full"], out["happy"]), (before["full"], before["happy"]))
        self.assertTrue(out["brushed_today"])
        self.assertIsNotNone(self.pet()["last_brush"])
        after = self.player()
        self.assertEqual((after["xp"], after["gold"], after["treats"]), xp_gold_treats)
        # A second brush the same day is refused and changes nothing.
        with self.assertRaisesRegex(ValueError, "Already brushed today"):
            self.brush()
        self.assertEqual(self.pet()["bond"], before["bond"] + 2)
        # A previous local day's brush resets it.
        self.next_day("last_brush")
        self.assertFalse(heroes.pet_dict(self.conn, self.pet_id)["brushed_today"])
        out = self.brush()
        self.assertEqual(out["bond"], before["bond"] + 4)
        self.assertTrue(out["brushed_today"])

    def test_brush_refuses_eggs_and_stable_pets(self):
        egg_id, _ = self.egg_pet()
        with self.assertRaisesRegex(ValueError, "Eggs don't need brushing"):
            self.brush(egg_id, self.gm)
        self.assertEqual(self.conn.execute("SELECT bond FROM pets WHERE id=?", (egg_id,)).fetchone()["bond"], 0)
        self.assertIsNone(self.conn.execute("SELECT last_brush FROM pets WHERE id=?", (egg_id,)).fetchone()["last_brush"])
        slime_id = heroes.add_pet(self.conn, self.kid_id, "slime", rare=True)
        self.assertEqual(self.pet(slime_id)["active"], 0)
        with self.assertRaisesRegex(ValueError, "stable"):
            self.brush(slime_id)
        self.assertEqual(self.pet(slime_id)["bond"], 0)
        self.assertIsNone(self.pet(slime_id)["last_brush"])
        # A kid cannot brush another hero's pet.
        with self.assertRaises(PermissionError):
            self.brush(egg_id, self.player(self.kid_id))

    def test_brush_can_grow_a_pet_and_gives_a_new_egg(self):
        self.conn.execute("UPDATE pets SET bond=59 WHERE id=?", (self.pet_id,))
        out = self.brush()
        self.assertEqual((out["bond"], out["stage"]), (61, "grown"))
        self.assertIsNotNone(self.conn.execute(
            "SELECT 1 FROM pets WHERE player_id=? AND stage='egg'", (self.kid_id,)).fetchone())


class TestTrickRules(PetCareCase):
    def test_three_stars_learns_in_order_and_only_finished_practice_spends_a_treat(self):
        self.assertEqual(petrules.TRICK_ORDER, ("highfive", "spin", "bow"))
        self.assertEqual(petrules.TRICK_STARS, 3)
        self.assertEqual(self.player()["treats"], 20)
        xp_gold_bond = (self.player()["xp"], self.player()["gold"], self.pet()["bond"])
        # Refused attempts cost nothing and write nothing.
        for bad, pattern in (("moonwalk", "Unknown trick"), ("spin", "Practice High-five first"),
                             ("bow", "Practice High-five first")):
            with self.assertRaisesRegex(ValueError, pattern):
                self.practice(bad)
            self.assertEqual(self.player()["treats"], 20)
            self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM pet_tricks").fetchone()["c"], 0)
            self.assertIsNone(self.pet()["last_practice"])
        # First practice: treat spent, one star, not learned yet.
        out = self.practice("highfive")
        self.assertEqual(self.player()["treats"], 19)
        self.assertEqual(out["tricks"][0], {
            "id": "highfive", "name": "High-five", "pattern": ["up", "up", "right"], "bubble": "High-five!",
            "practices": 1, "learned": False,
        })
        self.assertEqual([t["practices"] for t in out["tricks"]], [1, 0, 0])
        self.assertTrue(out["practiced_today"])
        row = self.conn.execute("SELECT * FROM pet_tricks WHERE pet_id=?", (self.pet_id,)).fetchone()
        self.assertEqual((row["trick"], row["practices"], row["learned"]), ("highfive", 1, 0))
        # Second practice the same day is refused: no extra treat, star or row.
        with self.assertRaisesRegex(ValueError, "Already practiced today"):
            self.practice("highfive")
        self.assertEqual(self.player()["treats"], 19)
        self.assertEqual(self.conn.execute("SELECT practices FROM pet_tricks").fetchone()["practices"], 1)
        # Next day the order still applies: High-five must be finished before Spin.
        self.next_day("last_practice")
        self.assertFalse(heroes.pet_dict(self.conn, self.pet_id)["practiced_today"])
        with self.assertRaisesRegex(ValueError, "Practice High-five first"):
            self.practice("spin")
        self.assertEqual(self.player()["treats"], 19)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM pet_tricks").fetchone()["c"], 1)
        # Two more days of High-five: third star learns it.
        self.practice("highfive")
        self.assertEqual(self.player()["treats"], 18)
        self.next_day("last_practice")
        learned = self.practice("highfive")
        self.assertEqual(self.player()["treats"], 17)
        self.assertEqual(learned["tricks"][0]["practices"], 3)
        self.assertTrue(learned["tricks"][0]["learned"])
        row = self.conn.execute("SELECT * FROM pet_tricks WHERE pet_id=? AND trick='highfive'", (self.pet_id,)).fetchone()
        self.assertEqual((row["practices"], row["learned"]), (3, 1))
        # High-five is done; Spin is now the current trick.
        self.next_day("last_practice")
        with self.assertRaisesRegex(ValueError, "High-five is already learned"):
            self.practice("highfive")
        self.assertEqual(self.player()["treats"], 17)
        spin = self.practice("spin")
        self.assertEqual(spin["tricks"][1]["practices"], 1)
        self.assertFalse(spin["tricks"][1]["learned"])
        self.assertEqual(self.player()["treats"], 16)
        # Finish Spin with two more days, then learn Bow across three days.
        for trick, index, remaining in (("spin", 1, 2), ("bow", 2, 3)):
            for _ in range(remaining):
                self.next_day("last_practice")
                last = self.practice(trick)
            self.assertEqual(last["tricks"][index]["practices"], 3)
            self.assertTrue(last["tricks"][index]["learned"])
        self.assertEqual(self.player()["treats"], 20 - 9)
        self.assertEqual([t["learned"] for t in last["tricks"]], [True, True, True])
        # All three learned: nothing more to practice, and no treat is spent.
        self.next_day("last_practice")
        for trick in ("highfive", "spin", "bow"):
            with self.assertRaisesRegex(ValueError, "All tricks are already learned"):
                self.practice(trick)
            self.assertEqual(self.player()["treats"], 11)
        # Tricks never change XP, gold or Bond.
        self.assertEqual((self.player()["xp"], self.player()["gold"], self.pet()["bond"]), xp_gold_bond)

    def test_practice_refuses_eggs_stable_pets_and_no_treats_without_spending(self):
        egg_id, _ = self.egg_pet()
        with self.assertRaisesRegex(ValueError, "Eggs can't practice"):
            self.practice("highfive", egg_id, self.gm)
        self.assertEqual(self.player()["treats"], 20)
        self.assertIsNone(self.conn.execute("SELECT last_practice FROM pets WHERE id=?", (egg_id,)).fetchone()["last_practice"])
        slime_id = heroes.add_pet(self.conn, self.kid_id, "slime", rare=True)
        with self.assertRaisesRegex(ValueError, "stable"):
            self.practice("highfive", slime_id)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM pet_tricks").fetchone()["c"], 0)
        # No treat: refused before anything is recorded.
        self.conn.execute("UPDATE players SET treats=0 WHERE id=?", (self.kid_id,))
        with self.assertRaisesRegex(ValueError, "No treats left"):
            self.practice("highfive")
        self.assertEqual(self.player()["treats"], 0)
        self.assertIsNone(self.pet()["last_practice"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM pet_tricks").fetchone()["c"], 0)
        # Bad payloads too.
        for trick in (None, "", 7, [], "HIGHFIVE"):
            with self.assertRaisesRegex(ValueError, "Unknown trick"):
                self.practice(trick)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM pet_tricks").fetchone()["c"], 0)

    def test_stars_belong_to_the_pet_and_a_new_pet_starts_fresh(self):
        self.practice("highfive")
        other = heroes.add_pet(self.conn, self.kid_id, "moonmoth", rare=True)
        self.assertEqual(heroes.pet_dict(self.conn, self.pet_id)["tricks"][0]["practices"], 1)
        self.assertEqual(heroes.pet_dict(self.conn, other)["tricks"][0]["practices"], 0)


class TestPetCarePayload(PetCareCase):
    def test_pet_dict_includes_care_fields_and_payload_has_rules(self):
        pet = heroes.pet_dict(self.conn, self.pet_id)
        self.assertTrue({"brushed_today", "practiced_today", "tricks"} <= set(pet))
        self.assertEqual([t["id"] for t in pet["tricks"]], ["highfive", "spin", "bow"])
        self.assertEqual([t["pattern"] for t in pet["tricks"]],
                         [["up", "up", "right"], ["left", "right", "left"], ["down", "down", "up"]])
        self.assertEqual([t["practices"] for t in pet["tricks"]], [0, 0, 0])
        self.assertFalse(any(t["learned"] for t in pet["tricks"]))
        self.brush()
        self.practice("highfive")
        payload = heroes.rpg_payload(self.conn, self.player())
        self.assertEqual(payload["pet_rules"], {"brush_bond": 2, "trick_stars": 3})
        p = next(x for x in payload["pets"] if x["id"] == self.pet_id)
        self.assertTrue(p["brushed_today"])
        self.assertTrue(p["practiced_today"])
        self.assertEqual(p["tricks"][0]["practices"], 1)

    def test_old_pets_table_migrates(self):
        old = sqlite3.connect(":memory:")
        old.row_factory = sqlite3.Row
        old.executescript("""
            CREATE TABLE pets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id INTEGER,
                line TEXT,
                name TEXT NOT NULL,
                stage TEXT NOT NULL DEFAULT 'egg',
                bond INTEGER NOT NULL DEFAULT 0,
                full INTEGER NOT NULL DEFAULT 70,
                happy INTEGER NOT NULL DEFAULT 70,
                last_tick TEXT,
                last_play TEXT,
                active INTEGER NOT NULL DEFAULT 0,
                rare INTEGER NOT NULL DEFAULT 0,
                drawing TEXT,
                ledger_id INTEGER,
                created TEXT NOT NULL,
                updated TEXT NOT NULL
            );
        """)
        heroes._init_schema(old)
        cols = {r["name"] for r in old.execute("PRAGMA table_info(pets)")}
        self.assertTrue({"color", "last_brush", "last_practice"} <= cols)
        self.assertIsNotNone(old.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='pet_tricks'").fetchone())
        old.close()


class PetCareApiCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8200
        cls.data_dir = tempfile.mkdtemp(prefix="habithero_petcare_")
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
                          "rewards", "armory", "inventory", "custom_items", "custom_looks", "message_reads", "messages", "pet_tricks", "pets",
                          "level_chests", "trophy_weeks", "habit_target_weeks", "habit_week_bonus", "party_bosses",
                          "game_plays", "sessions", "gm_parties", "login_fails", "players", "parties", "settings"]:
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
        with heroes._db_lock, heroes._conn() as conn:
            conn.execute("UPDATE pets SET line='sproutle', stage='grown', name='Sproutle', bond=10, last_tick=? WHERE player_id=?",
                         (heroes.now_iso(), body["player_id"]))
            conn.execute("UPDATE players SET treats=2 WHERE id=?", (body["player_id"],))
        return body["token"], body["player_id"]

    def test_brush_and_practice_endpoints(self):
        token, pid = self.bootstrap()
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(payload["pet_rules"], {"brush_bond": 2, "trick_stars": 3})
        pet = next(p for p in payload["pets"] if p["player_id"] == pid)
        self.assertEqual((pet["brushed_today"], pet["practiced_today"], pet["bond"]), (False, False, 10))
        # Brush: +2 Bond once, second try 400 and nothing more.
        status, res = self.request("POST", "/api/pet/brush", {"pet_id": pet["id"]}, token=token)
        self.assertEqual(status, 200, res)
        self.assertEqual((res["bond"], res["brushed_today"]), (12, True))
        status, res2 = self.request("POST", "/api/pet/brush", {"pet_id": pet["id"]}, token=token)
        self.assertEqual(status, 400, res2)
        self.assertIn("Already brushed today", res2["error"])
        # Practice: wrong trick 400 with no treat spent; valid High-five spends one.
        status, bad = self.request("POST", "/api/pet/practice", {"pet_id": pet["id"], "trick": "spin"}, token=token)
        self.assertEqual(status, 400, bad)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["me"]["treats"], 2)
        self.assertEqual(payload["pets"][0]["tricks"][0]["practices"], 0)
        status, res = self.request("POST", "/api/pet/practice", {"pet_id": pet["id"], "trick": "highfive"}, token=token)
        self.assertEqual(status, 200, res)
        self.assertEqual(res["tricks"][0]["practices"], 1)
        self.assertFalse(res["tricks"][0]["learned"])
        self.assertTrue(res["practiced_today"])
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["me"]["treats"], 1)
        pet2 = payload["pets"][0]
        self.assertEqual((pet2["bond"], pet2["brushed_today"], pet2["practiced_today"]), (12, True, True))
        self.assertEqual(pet2["tricks"][0]["practices"], 1)
        # Second practice the same day is 400 and leaves the last treat alone.
        for body in ({"pet_id": pet["id"], "trick": "highfive"}, {"pet_id": pet["id"], "trick": "spin"},
                     {"pet_id": pet["id"], "trick": "nope"}):
            status, bad = self.request("POST", "/api/pet/practice", body, token=token)
            self.assertEqual(status, 400, bad)
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(payload["me"]["treats"], 1)
        self.assertEqual(payload["pets"][0]["tricks"][0]["practices"], 1)


if __name__ == "__main__":
    unittest.main()
