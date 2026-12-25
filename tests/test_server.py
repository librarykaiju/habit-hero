import glob
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.request
from urllib.error import HTTPError

import heroes


class TestServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8197
        cls.data_dir = tempfile.mkdtemp(prefix="habithero_test_")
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

    def setUp(self):
        # reset DB for each test so lockouts/sessions don't leak
        with heroes._db_lock, heroes._conn() as conn:
            for table in ["approvals", "fitness_log", "fitness_targets", "ledger", "goals", "habits", "quests", "rewards", "armory", "inventory", "custom_items", "custom_looks", "message_reads", "messages", "pet_tricks", "pets", "level_chests", "trophy_weeks", "habit_target_weeks", "habit_week_bonus", "party_bosses", "game_plays", "sessions", "gm_parties", "login_fails", "players", "parties", "settings"]:
                try:
                    conn.execute(f"DELETE FROM {table}")
                except Exception:
                    pass
            heroes._init_schema(conn)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        heroes.PORT = cls.saved_port
        heroes.DATA_DIR = cls.saved_data_dir
        heroes.DB_PATH = cls.saved_db_path
        shutil.rmtree(cls.data_dir, ignore_errors=True)

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, method, path, body=None, token=None, expect_json=True):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.url(path), data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read()
                if not expect_json:
                    return resp.status, raw.decode("utf-8")
                return resp.status, json.loads(raw.decode("utf-8"))
        except HTTPError as e:
            body = e.read().decode("utf-8")
            try:
                return e.code, json.loads(body)
            except Exception:
                return e.code, {"raw": body}

    def bootstrap(self, name="Mom", pin="secret"):
        status, body = self.request("POST", "/api/players", {
            "name": name, "is_kid": False, "pin": pin, "party_id": None,
        })
        self.assertEqual(status, 200, body)
        self.assertEqual(body["is_gm"], 1)
        self.assertIn("token", body)
        # The bootstrap endpoint now returns a token directly.
        return body["token"]

    def test_first_run_starter_pack(self):
        # A new family can start with the whole pack in one step.
        status, body = self.request("POST", "/api/players", {
            "name": "Dad", "pin": "pw", "is_kid": False, "party_name": "Family", "starter_pack": True,
        })
        self.assertEqual(status, 200, body)
        pack = body["starter_pack"]
        self.assertEqual(pack["added"], {
            "habits": 21, "quests": 14, "bounties": 17, "rewards": 12, "armory": 10,
            "gear": 20, "hair": 11, "beards": 8, "races": 2, "furniture": 0,
        })
        self.assertEqual(pack["added_total"], 115)
        self.assertEqual(pack["skipped_total"], 0)
        gm_token = body["token"]
        status, payload = self.request("GET", "/api/payload", token=gm_token)
        self.assertEqual(status, 200)
        party_id = payload["parties"][0]["id"]
        status, kid = self.request("POST", "/api/players", {
            "name": "Kid", "is_kid": True, "pin": "1234", "party_id": party_id,
        }, token=gm_token)
        self.assertEqual(status, 200, kid)
        kid_id = kid["id"]

        # Templates are unassigned and only game masters see them.
        self.assertEqual(len(payload["habits"]), 21)
        self.assertTrue(all(h["template"] == 1 and h["assigned_to"] == "[]" for h in payload["habits"]))
        active_minutes = next(h for h in payload["habits"] if h["title"] == "Active minutes")
        self.assertEqual((active_minutes["count_mode"], active_minutes["unit"], active_minutes["target"]), ("amount", "minutes", 150))
        self.assertEqual([h["title"] for h in payload["habits"] if "Brush teeth" in h["title"]], ["Brush teeth morning and night"])
        weekly = [q for q in payload["quests"] if q["template"]]
        bounties = [q for q in payload["quests"] if q["bounty"]]
        self.assertEqual((len(weekly), len(bounties)), (14, 17))
        self.assertTrue(all(q["assigned_to"] == "[]" and q["bounty"] == 0 for q in weekly))
        self.assertTrue(all(q["assigned_to"] == "[]" for q in bounties))
        self.assertEqual(sorted(q["title"] for q in bounties if q["hidden"]), [
            "Put up or take down holiday decorations", "Rake the leaves", "Shovel the walk", "Weed a garden bed",
        ])
        self.assertEqual(len(payload["rewards"]), 12)
        self.assertEqual(len(payload["armory"]), 10)
        self.assertEqual(len(payload["custom_items"]), 20)
        looks = payload["custom_looks"]
        self.assertEqual({k: sum(1 for c in looks if c["kind"] == k) for k in ("hair", "beard", "race")},
                         {"hair": 11, "beard": 8, "race": 2})
        self.assertEqual({c["name"] for c in looks if c["kind"] == "race"}, {"Dwarf", "Fairy"})
        self.assertEqual({i["name"] for i in payload["custom_items"]},
                         {"Party Hat", "Chef Hat", "Wizard Hat", "Headphones", "Backpack",
                          "Dumbbell", "Paintbrush", "Soccer Ball", "Fairy Wings", "Mystery Mask",
                          "Battle Axe", "Longbow", "Spear", "Knight Helm", "Shadow Hat",
                          "Breastplate", "Traveler's Cloak", "Round Shield", "Winged Boots", "Gauntlets"})
        # Starter designs are official, credited and protected.
        self.assertTrue(all(i["official"] == 1 and i["artist"] == "Habit Hero" and i["license"] == "CC-BY-4.0"
                            for i in payload["custom_items"]))
        self.assertTrue(all(c["official"] == 1 and c["license"] == "CC-BY-4.0" for c in looks))
        status, err = self.request("POST", "/api/items/delete", {"id": payload["custom_items"][0]["id"]}, token=gm_token)
        self.assertEqual(status, 400, err)
        # Armory stock is real catalog gear at the catalog prices.
        catalog = {c["key"]: c for c in payload["catalog"]}
        for a in payload["armory"]:
            self.assertIn(a["item_key"], catalog, a)
            self.assertEqual(a["price"], catalog[a["item_key"]]["price"], a)
        self.assertEqual({a["title"]: a["price"] for a in payload["armory"]}["Crystal Sword"], 250)

        # Heroes don't get templates on their sheets, and templates can't be logged.
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        kid_token = login["token"]
        status, kid_payload = self.request("GET", "/api/payload", token=kid_token)
        self.assertEqual(kid_payload["habits"], [])
        self.assertFalse(any(q["template"] for q in kid_payload["quests"]))
        self.assertEqual(sum(1 for q in kid_payload["quests"] if q["bounty"] and not q["hidden"]), 13)
        h0 = next(h for h in payload["habits"] if h["title"] == "Brush teeth morning and night")
        q0 = weekly[0]
        status, err = self.request("POST", "/api/habit/tick", {"habit_id": h0["id"], "player_id": kid_id}, token=kid_token)
        self.assertEqual(status, 400, err)
        status, err = self.request("POST", "/api/quest/done", {"quest_id": q0["id"], "player_id": kid_id}, token=kid_token)
        self.assertEqual(status, 400, err)

        # Assigning a template to a hero turns it into a normal habit / quest.
        status, h = self.request("POST", "/api/habit", {
            "id": h0["id"], "title": h0["title"], "stat": h0["stat"], "week_aim": h0["week_aim"],
            "assigned_to": [kid_id], "trophy_item": h0["trophy_item"], "template": True,
        }, token=gm_token)
        self.assertEqual((status, h["template"], h["assigned_to"]), (200, 0, f"[{kid_id}]"))
        status, q = self.request("POST", "/api/quest", {
            "id": q0["id"], "title": q0["title"], "diff": q0["diff"], "stat": q0["stat"],
            "repeats": q0["repeats"], "assigned_to": [kid_id], "template": True,
        }, token=gm_token)
        self.assertEqual((status, q["template"], q["bounty"]), (200, 0, 0))
        status, res = self.request("POST", "/api/habit/tick", {"habit_id": h0["id"], "player_id": kid_id}, token=gm_token)
        self.assertEqual(status, 200, res)
        status, res = self.request("POST", "/api/quest/done", {"quest_id": q0["id"], "player_id": kid_id}, token=gm_token)
        self.assertEqual(status, 200, res)

        # The dashboard never sees templates.
        import dashboard_compat
        with heroes._db_lock, heroes._conn() as conn:
            gm = conn.execute("SELECT * FROM players WHERE is_gm=1").fetchone()
            dash = dashboard_compat.dashboard_rpg_payload(conn, gm)
        # The assigned q0/h0 now show up; the other weekly and habit templates stay hidden.
        self.assertEqual([h["title"] for h in dash["habits"]], [h0["title"]])
        self.assertEqual(len(dash["quests"]), 18)  # 17 bounties + 1 assigned weekly quest
        self.assertIn(q0["title"], {q["title"] for q in dash["quests"]})
        self.assertNotIn("Tidy your room", {q["title"] for q in dash["quests"]})

    def test_starter_pack_button_and_idempotency(self):
        token = self.bootstrap()
        # Without the starter_pack flag, first run starts empty (the API default).
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual((payload["habits"], payload["quests"], payload["rewards"]), ([], [], []))
        # A game master can add it from Game master settings.
        status, pack = self.request("POST", "/api/starter-pack", {}, token=token)
        self.assertEqual(status, 200, pack)
        self.assertEqual(pack["added_total"], 115)
        status, again = self.request("POST", "/api/starter-pack", {}, token=token)
        self.assertEqual((again["added_total"], again["skipped_total"]), (0, 115))
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual(len(payload["habits"]), 21)
        self.assertEqual(len(payload["rewards"]), 12)
        self.assertEqual(len(payload["armory"]), 10)
        self.assertEqual(len(payload["custom_items"]), 20)
        self.assertEqual(len(payload["custom_looks"]), 21)

        # Kids can't add it; anything with the same name is skipped.
        status, party = self.request("POST", "/api/parties", {"name": "Family"}, token=token)
        status, kid = self.request("POST", "/api/players", {
            "name": "Kid", "is_kid": True, "pin": "1234", "party_id": party["id"],
        }, token=token)
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        status, err = self.request("POST", "/api/starter-pack", {}, token=login["token"])
        self.assertEqual(status, 403, err)

        # Remove one reward and replace it with a same-name custom one, then add again.
        status, payload = self.request("GET", "/api/payload", token=token)
        sleepover = next(r for r in payload["rewards"] if r["title"] == "Sleepover")
        status, _ = self.request("POST", "/api/reward/delete", {"id": sleepover["id"]}, token=token)
        self.assertEqual(status, 200)
        status, custom = self.request("POST", "/api/reward", {"title": "sleepover", "price": 999}, token=token)
        self.assertEqual(status, 200)
        status, pack = self.request("POST", "/api/starter-pack", {}, token=token)
        self.assertEqual((pack["added_total"], pack["skipped_total"]), (0, 115))
        status, payload = self.request("GET", "/api/payload", token=token)
        self.assertEqual([r["price"] for r in payload["rewards"] if r["title"] == "sleepover"], [999])

    def test_amount_habit_logging(self):
        self.make_family()
        status, h = self.request("POST", "/api/habit", {
            "title": "Read pages", "stat": "INT", "count_mode": "amount", "unit": "pages", "target": 20,
            "party_id": self.party_id, "assigned_to": [self.kid_id],
        }, token=self.gm_token)
        self.assertEqual(status, 200, h)
        self.assertEqual((h["count_mode"], h["unit"], h["target"]), ("amount", "pages", 20))
        status, err = self.request("POST", "/api/habit/tick", {"habit_id": h["id"], "player_id": self.kid_id}, token=self.gm_token)
        self.assertEqual(status, 400, err)
        status, r1 = self.request("POST", "/api/habit/log", {"habit_id": h["id"], "player_id": self.kid_id, "amount": 12}, token=self.gm_token)
        self.assertEqual(status, 200, r1)
        self.assertEqual((r1["credited"], r1["xp"], r1["bonus"]), (12, 4, False))
        status, r2 = self.request("POST", "/api/habit/log", {"habit_id": h["id"], "player_id": self.kid_id, "amount": 12}, token=self.gm_token)
        self.assertEqual(status, 200, r2)
        self.assertEqual((r2["credited"], r2["xp"], r2["bonus"]), (12, 4, True))
        status, payload = self.request("GET", "/api/payload", token=self.gm_token)
        kid = next(p for p in payload["players"] if p["id"] == self.kid_id)
        self.assertEqual(kid["week"]["habit_amounts"][str(h["id"])], 24)
        self.assertEqual((kid["xp"], kid["gold"]), (8 + 50 + 25, 10 + 5))
        self.assertTrue(any(t["habit_id"] == h["id"] for t in payload["trophies"]))
        # invalid amounts and unknown habits are refused
        for bad in ({"habit_id": h["id"], "player_id": self.kid_id, "amount": 0},
                    {"habit_id": h["id"], "player_id": self.kid_id, "amount": "lots"},
                    {"habit_id": 9999, "player_id": self.kid_id, "amount": 5}):
            status, err = self.request("POST", "/api/habit/log", bad, token=self.gm_token)
            self.assertEqual(status, 400, (bad, err))

    def test_minutes_log_takes_an_optional_activity(self):
        self.make_family()
        status, h = self.request("POST", "/api/habit", {
            "title": "Active minutes", "stat": "STR", "count_mode": "amount", "unit": "minutes", "target": 150,
            "party_id": self.party_id, "assigned_to": [self.kid_id],
        }, token=self.gm_token)
        status, r = self.request("POST", "/api/habit/log", {"habit_id": h["id"], "player_id": self.kid_id, "amount": 30, "what": "Bike"}, token=self.gm_token)
        self.assertEqual(status, 200, r)
        status, r = self.request("POST", "/api/habit/log", {"habit_id": h["id"], "player_id": self.kid_id, "amount": 10, "what": ""}, token=self.gm_token)
        self.assertEqual(status, 200, r)
        status, err = self.request("POST", "/api/habit/log", {"habit_id": h["id"], "player_id": self.kid_id, "amount": 10, "what": "Nap"}, token=self.gm_token)
        self.assertEqual(status, 400, err)
        status, payload = self.request("GET", "/api/payload", token=self.gm_token)
        notes = [l["note"] for l in payload["ledger"] if l["player_id"] == self.kid_id]
        self.assertIn("Active minutes: Bike", notes)
        self.assertIn("Active minutes", notes)

    def test_gm_bookshelf_quotes(self):
        self.make_family()
        status, q = self.request("POST", "/api/quote", {"text": "A short passage.", "source": "A Book", "author": "Someone"}, token=self.gm_token)
        self.assertEqual(status, 200, q)
        status, payload = self.request("GET", "/api/payload", token=self.gm_token)
        self.assertEqual([x["text"] for x in payload["quotes"]], ["A short passage."])
        status, err = self.request("POST", "/api/quote", {"text": "x" * 601}, token=self.gm_token)
        self.assertEqual(status, 400, err)
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        status, err = self.request("POST", "/api/quote", {"text": "Kid quote"}, token=login["token"])
        self.assertNotEqual(status, 200, err)
        status, r = self.request("POST", "/api/quote/delete", {"id": q["id"]}, token=self.gm_token)
        self.assertEqual(status, 200, r)

    def test_wall_screen_key_reads_party_only(self):
        self.make_family()
        status, payload = self.request("GET", "/api/payload", token=self.gm_token)
        key = payload["screen_key"]
        self.assertTrue(key)
        self.assertNotIn("screen_key", payload["settings"])
        def call(method, path, k, body=None):
            req = urllib.request.Request(self.url(path), data=json.dumps(body).encode() if body else None, method=method)
            req.add_header("X-Screen-Key", k); req.add_header("Content-Type", "application/json")
            try:
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.status
            except HTTPError as e:
                return e.code
        self.assertEqual(call("GET", "/api/payload", key), 200)
        self.assertEqual(call("GET", "/api/payload", "wrong"), 401)
        self.assertEqual(call("POST", "/api/quote", key, {"text": "x"}), 401)

    def test_static_index(self):
        status, body = self.request("GET", "/", expect_json=False)
        self.assertEqual(status, 200)
        self.assertIn("Habit Hero", body)

    def test_static_favicon(self):
        status, body = self.request("GET", "/favicon.svg", expect_json=False)
        self.assertEqual(status, 200)
        self.assertIn("<svg", body)

    def test_bootstrap_and_login(self):
        token = self.bootstrap()
        status, me = self.request("GET", "/api/me", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(me["name"], "Mom")
        self.assertTrue(me["is_gm"])

    def test_bootstrap_returns_token_no_lockout(self):
        # First-run endpoint must create the GM and immediately return a usable token,
        # even if prior failed login attempts left rows in login_fails for that name.
        for i in range(5):
            status, _ = self.request("POST", "/api/login", {"name": "Mom", "pin": "wrong"})
            self.assertEqual(status, 401, f"attempt {i}")
        token = self.bootstrap("Mom", "secret")
        status, me = self.request("GET", "/api/me", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(me["name"], "Mom")

    def test_login_failure_lockout(self):
        self.bootstrap()
        for i in range(5):
            status, _ = self.request("POST", "/api/login", {"name": "Mom", "pin": "wrong"})
            self.assertEqual(status, 401, f"attempt {i}")
        status, body = self.request("POST", "/api/login", {"name": "Mom", "pin": "secret"})
        self.assertEqual(status, 429, body)

    def test_setup_status_and_401(self):
        status, body = self.request("GET", "/api/setup")
        self.assertEqual(status, 200)
        self.assertTrue(body["needs_setup"])
        status, _ = self.request("GET", "/api/me")
        self.assertEqual(status, 401)
        self.bootstrap()
        status, body = self.request("GET", "/api/setup")
        self.assertFalse(body["needs_setup"])

    def test_first_run_creates_party(self):
        status, body = self.request("POST", "/api/players", {
            "name": "Dad", "pin": "pw", "is_kid": False, "party_name": "Family",
        })
        self.assertEqual(status, 200, body)
        self.assertNotIn("pin_hash", body["player"])
        status, payload = self.request("GET", "/api/payload", token=body["token"])
        self.assertEqual([p["name"] for p in payload["parties"]], ["Family"])
        self.assertEqual(payload["me"]["party_id"], payload["parties"][0]["id"])
        self.assertNotIn("pin_hash", payload["me"])
        self.assertIn("week", payload["me"])

    def test_stats_follow_quest_stat(self):
        self.make_family()
        status, q = self.request("POST", "/api/quest", {
            "title": "Read", "diff": "hard", "stat": "INT", "assigned_to": [self.kid_id],
        }, token=self.gm_token)
        self.assertEqual(status, 200, q)
        status, _ = self.request("POST", "/api/quest/done", {"quest_id": q["id"], "player_id": self.kid_id}, token=self.gm_token)
        self.assertEqual(status, 200)
        status, payload = self.request("GET", "/api/payload", token=self.gm_token)
        kid = [p for p in payload["players"] if p["id"] == self.kid_id][0]
        self.assertEqual(kid["stats"]["INT"], 50)
        self.assertEqual(kid["week"]["quests"][str(q["id"])], 1)

    def test_kid_approval_setting(self):
        self.make_family()
        status, _ = self.request("POST", "/api/settings", {"kid_approval": False}, token=self.gm_token)
        self.assertEqual(status, 200)
        status, kid_login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        status, h = self.request("POST", "/api/habit", {"title": "Teeth", "stat": "CON", "assigned_to": [self.kid_id]}, token=self.gm_token)
        status, res = self.request("POST", "/api/habit/tick", {"habit_id": h["id"], "player_id": self.kid_id}, token=kid_login["token"])
        self.assertEqual(status, 200, res)
        self.assertFalse(res["pending"])
        # and kids can undo their own entry from today
        status, res = self.request("POST", "/api/undo", {"ledger_id": res["ledger_id"]}, token=kid_login["token"])
        self.assertEqual(status, 200, res)

    def test_new_player_not_locked_by_old_failures(self):
        # Someone mistyped "Linc" five times before the GM made the account.
        gm = self.bootstrap()
        for i in range(5):
            self.request("POST", "/api/login", {"name": "linc", "pin": "0000"})
        status, body = self.request("POST", "/api/login", {"name": "Linc", "pin": "0000"})
        self.assertEqual(status, 429, "lockout is case-insensitive")
        status, kid = self.request("POST", "/api/players", {
            "name": "Linc", "is_kid": True, "pin": "0818",
        }, token=gm)
        self.assertEqual(status, 200, kid)
        status, body = self.request("POST", "/api/login", {"name": "Linc", "pin": "0818"})
        self.assertEqual(status, 200, body)
        self.assertIn("token", body)

    def test_gm_pin_reset_lifts_lockout(self):
        gm = self.bootstrap()
        status, kid = self.request("POST", "/api/players", {"name": "Bay", "is_kid": True, "pin": "1129"}, token=gm)
        for i in range(5):
            self.request("POST", "/api/login", {"name": "Bay", "pin": "9999"})
        status, _ = self.request("POST", "/api/login", {"name": "Bay", "pin": "1129"})
        self.assertEqual(status, 429)
        status, _ = self.request("POST", "/api/players", {"id": kid["id"], "name": "Bay", "pin": "2222"}, token=gm)
        self.assertEqual(status, 200)
        status, body = self.request("POST", "/api/login", {"name": "Bay", "pin": "2222"})
        self.assertEqual(status, 200, body)

    def make_family(self):
        gm_token = self.bootstrap()
        status, party = self.request("POST", "/api/parties", {"name": "Family"}, token=gm_token)
        self.assertEqual(status, 200, party)
        party_id = party["id"]
        status, kid = self.request("POST", "/api/players", {
            "name": "Kid", "is_kid": True, "pin": "1234", "party_id": party_id,
        }, token=gm_token)
        self.assertEqual(status, 200, kid)
        status, body = self.request("GET", "/api/players", token=gm_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(body["players"]), 2)
        self.gm_token = gm_token
        self.party_id = party_id
        self.kid_id = kid["id"]

    def test_bonus_can_award_a_stat_point(self):
        self.make_family()
        def kid():
            _, body = self.request("GET", "/api/players", token=self.gm_token)
            return next(p for p in body["players"] if p["id"] == self.kid_id)
        def score(p):
            return heroes.stat_score(p["stats"]["CHA"], p["stat_points"]["CHA"])
        bonus = {"player_id": self.kid_id, "xp": 0, "gold": 0, "stat_point": "CHA", "reason": "Kind to a friend"}
        self.assertEqual(score(kid()), 10)
        status, res = self.request("POST", "/api/bonus", bonus, token=self.gm_token)
        self.assertEqual((status, res["stat_point"]), (200, "CHA"), res)
        self.assertEqual((score(kid()), kid()["xp"], kid()["stat_points"]["STR"]), (11, 0, 0))
        _, payload = self.request("GET", "/api/payload", token=self.gm_token)
        self.assertEqual(next(l for l in payload["ledger"] if l["id"] == res["ledger_id"])["stat_point"], "CHA")
        # A bonus without a stat point adds none, and undo takes the point back.
        status, _ = self.request("POST", "/api/bonus", {"player_id": self.kid_id, "xp": 5, "reason": "Hi"}, token=self.gm_token)
        self.assertEqual((status, score(kid())), (200, 11))
        status, _ = self.request("POST", "/api/undo", {"done_id": res["ledger_id"]}, token=self.gm_token)
        self.assertEqual((status, score(kid())), (200, 10))
        # Bad stats, players without game master rights and scores of 30 are refused.
        status, _ = self.request("POST", "/api/bonus", dict(bonus, stat_point="LUCK"), token=self.gm_token)
        self.assertEqual(status, 400)
        _, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        status, _ = self.request("POST", "/api/bonus", bonus, token=login["token"])
        self.assertEqual(status, 403)
        for _ in range(20):
            status, _ = self.request("POST", "/api/bonus", bonus, token=self.gm_token)
            self.assertEqual(status, 200)
        status, err = self.request("POST", "/api/bonus", bonus, token=self.gm_token)
        self.assertEqual((status, score(kid())), (400, 30), err)

    def test_party_and_player_crud(self):
        self.make_family()

    def test_remix_credits_the_official_design(self):
        self.make_family()
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        kid_token = login["token"]
        self.request("POST", "/api/starter-pack", {}, token=self.gm_token)
        status, payload = self.request("GET", "/api/payload", token=kid_token)
        for path, key in (("/api/items", "custom_items"), ("/api/looks", "custom_looks"), ("/api/furniture", "furniture")):
            src = next(d for d in payload[key] if d["official"])
            data = {k: src.get(k) for k in ("slot", "rarity", "color", "accent", "pixels", "kind", "data")}
            credit = f"{src['name']} by {src['artist']}"
            status, one = self.request("POST", path, {**data, "name": "Remix one", "remix_id": src["id"]}, token=kid_token)
            self.assertEqual((status, one.get("remix_of"), one["official"]), (200, credit, 0), one)
            # A remix of a remix still credits the original; editing keeps the credit.
            status, two = self.request("POST", path, {**data, "name": "Remix two", "remix_id": one["id"]}, token=kid_token)
            self.assertEqual((status, two["remix_of"]), (200, credit), two)
            status, two = self.request("POST", path, {**data, "id": two["id"], "name": "Remix 2"}, token=kid_token)
            self.assertEqual((status, two["name"], two["remix_of"]), (200, "Remix 2", credit), two)
            # New drawings have no credit, and a made-up credit or source is ignored.
            for extra in ({}, {"remix_of": "Someone"}, {"remix_id": 99999}, {"remix_id": "abc"}):
                status, own = self.request("POST", path, {**data, "name": "My own", **extra}, token=kid_token)
                self.assertEqual((status, own["remix_of"]), (200, None), own)

    def test_character_modeler_hair_beard_and_race(self):
        self.make_family()
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        kid_token = login["token"]
        pigtails = {"front": [[x, 6, "h"] for x in range(10, 24)], "back": [[6, 14, "h"], [27, 14, "d"]]}

        # Any player can model (and delete their own); drawings must stay on the grid.
        status, body = self.request("POST", "/api/looks", {"kind": "hair", "name": "Pigtails", "data": pigtails}, token=kid_token)
        self.assertEqual(status, 200, body)
        status, body = self.request("POST", "/api/looks/delete", {"id": body["id"]}, token=kid_token)
        self.assertEqual(status, 200, body)
        for bad in ({"front": [[50, 1, "h"]]}, {"front": [[1, 1, "s"]]}, {"front": []}):
            status, body = self.request("POST", "/api/looks", {"kind": "hair", "name": "X", "data": bad}, token=self.gm_token)
            self.assertEqual(status, 400, (bad, body))
        status, hair = self.request("POST", "/api/looks", {"kind": "hair", "name": "Pigtails", "data": pigtails}, token=self.gm_token)
        self.assertEqual(status, 200, hair)
        self.assertEqual(hair["key"], f"custom:{hair['id']}")
        status, beard = self.request("POST", "/api/looks", {"kind": "beard", "name": "Braid", "data": {"front": [[16, 22, "h"]], "back": [[1, 1, "h"]]}}, token=self.gm_token)
        self.assertEqual((status, beard["data"]["back"]), (200, []))

        # A race needs skin colors; it can be short and hide human ears.
        status, body = self.request("POST", "/api/looks", {"kind": "race", "name": "Lizardfolk", "data": {"front": [], "skins": []}}, token=self.gm_token)
        self.assertEqual(status, 400, body)
        status, race = self.request("POST", "/api/looks", {"kind": "race", "name": "Lizardfolk", "data": {
            "front": [[16, 3, "s"], [17, 3, "a"]], "back": [[22, 33, "d"]], "skins": ["#6AA882", "#4f8a66"], "short": True, "noEars": True,
        }}, token=self.gm_token)
        self.assertEqual(status, 200, race)
        self.assertEqual((race["data"]["skins"][0], race["data"]["short"]), ("#6aa882", True))

        # Heroes can wear them; unknown or wrong-kind keys are refused.
        status, saved = self.request("POST", "/api/character", {"look": {"race": race["key"], "hairStyle": hair["key"], "beardStyle": beard["key"]}}, token=kid_token)
        self.assertEqual(status, 200, saved)
        for bad in ({"race": hair["key"]}, {"hairStyle": "custom:999"}, {"hairStyle": "custom:abc"}):
            status, err = self.request("POST", "/api/character", {"look": bad}, token=kid_token)
            self.assertEqual(status, 400, (bad, err))
        status, ok = self.request("POST", "/api/character", {"look": {"hairStyle": "bald"}}, token=self.gm_token)
        self.assertEqual(status, 200, ok)
        status, payload = self.request("GET", "/api/payload", token=kid_token)
        self.assertEqual(len(payload["custom_looks"]), 3)
        self.assertEqual(payload["me"]["look"]["race"], race["key"])

        # Editing keeps the kind; a look in use can't be deleted.
        status, body = self.request("POST", "/api/looks", {"id": hair["id"], "kind": "beard", "name": "P", "data": pigtails}, token=self.gm_token)
        self.assertEqual(status, 400, body)
        status, body = self.request("POST", "/api/looks/delete", {"id": race["id"]}, token=self.gm_token)
        self.assertEqual(status, 400, body)
        self.assertIn("Kid", body["error"])
        self.request("POST", "/api/character", {"look": {"race": "elf", "hairStyle": "short", "beardStyle": "none"}}, token=kid_token)
        status, body = self.request("POST", "/api/looks/delete", {"id": race["id"]}, token=self.gm_token)
        self.assertEqual(status, 200, body)

    def test_gear_forge_trophy_armory_and_gift(self):
        self.make_family()
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        kid_token = login["token"]
        bell = [[x, 30, "m"] for x in range(5, 12)] + [[5, 29, "d"], [11, 29, "a"], [6, 29, "b"], [10, 29, "e"]]

        # Any player can forge (and delete their own); pixels must stay on the grid.
        status, body = self.request("POST", "/api/items", {"name": "Dumbbell", "slot": "weapon", "pixels": bell}, token=kid_token)
        self.assertEqual(status, 200, body)
        status, body = self.request("POST", "/api/items/delete", {"id": body["id"]}, token=kid_token)
        self.assertEqual(status, 200, body)
        for bad in ([[40, 1, "m"]], [[1, 1, "z"]], [], "nope"):
            status, body = self.request("POST", "/api/items", {"name": "Dumbbell", "slot": "weapon", "pixels": bad}, token=self.gm_token)
            self.assertEqual(status, 400, (bad, body))
        status, body = self.request("POST", "/api/items", {"name": "Dumbbell", "slot": "shelf", "pixels": bell}, token=self.gm_token)
        self.assertEqual(status, 400, body)
        status, item = self.request("POST", "/api/items", {
            "name": "Dumbbell", "slot": "weapon", "rarity": "rare", "color": "#555566", "accent": "#e9b82f", "pixels": bell,
        }, token=self.gm_token)
        self.assertEqual(status, 200, item)
        self.assertEqual(item["key"], f"custom:{item['id']}")
        self.assertEqual(len(item["pixels"]), len(bell))

        # A habit can use it as its trophy: the drawing carries over, the material sets the color.
        status, habit = self.request("POST", "/api/habit", {
            "title": "Lift", "stat": "STR", "week_aim": 1, "party_id": self.party_id,
            "assigned_to": [self.kid_id], "trophy_item": item["key"],
        }, token=self.gm_token)
        self.assertEqual(status, 200, habit)
        status, body = self.request("POST", "/api/habit/tick", {"habit_id": habit["id"], "player_id": self.kid_id}, token=self.gm_token)
        self.assertEqual(status, 200, body)
        status, payload = self.request("GET", "/api/payload", token=kid_token)
        trophy = next(i for i in payload["inventory"] if i["source"] == "trophy")
        self.assertEqual((trophy["name"], trophy["slot"], trophy["material"]), ("Leather Dumbbell", "weapon", "leather"))
        self.assertEqual(len(trophy["pixels"]), len(bell))
        self.assertNotEqual(trophy["color"], "#555566")

        # Built-in pictures can be picked too; unknown ones are refused.
        status, h2 = self.request("POST", "/api/habit", {"title": "Read", "stat": "INT", "trophy_item": "cape"}, token=self.gm_token)
        self.assertEqual(status, 200, h2)
        status, bad = self.request("POST", "/api/habit", {"title": "Read", "stat": "INT", "trophy_item": "custom:999"}, token=self.gm_token)
        self.assertEqual(status, 400, bad)

        # Forged gear can be stocked in the armory and given directly, and keeps its own colors.
        status, hat = self.request("POST", "/api/items", {"name": "Party Hat", "slot": "head", "color": "#f976e4", "pixels": [[16, 3, "m"], [17, 3, "a"]]}, token=self.gm_token)
        status, stocked = self.request("POST", "/api/armory", {"item_key": hat["key"], "price": 0}, token=self.gm_token)
        self.assertEqual(status, 200, stocked)
        status, bought = self.request("POST", "/api/armory/buy", {"armory_id": stocked["id"]}, token=kid_token)
        self.assertEqual(status, 200, bought)
        status, gift = self.request("POST", "/api/items/give", {"item_key": hat["key"], "player_id": self.kid_id}, token=self.gm_token)
        self.assertEqual(status, 200, gift)
        status, payload = self.request("GET", "/api/payload", token=kid_token)
        hats = [i for i in payload["inventory"] if i["item_key"] == hat["key"]]
        self.assertEqual(len(hats), 2)
        self.assertEqual(hats[0]["color"], "#f976e4")

        # Items in use can't be deleted.
        status, body = self.request("POST", "/api/items/delete", {"id": hat["id"]}, token=self.gm_token)
        self.assertEqual(status, 400, body)

    def test_bounty_is_claimed_by_the_first_to_finish(self):
        self.make_family()
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        kid_token = login["token"]
        status, q = self.request("POST", "/api/quest", {
            "title": "Wash the car", "diff": "medium", "party_id": self.party_id,
            "assigned_to": [], "repeats": 3,
        }, token=self.gm_token)
        self.assertEqual(status, 200, q)
        # A quest with no one assigned is a bounty: one-off and open to anyone.
        self.assertEqual((q["bounty"], q["repeats"], q["assigned_to"], q["claimed_by"]), (1, 1, "[]", None))

        status, body = self.request("POST", "/api/quest/done", {"quest_id": q["id"], "player_id": self.kid_id}, token=kid_token)
        self.assertEqual(status, 200, body)
        if body["pending"]:  # a kid's own entry may wait for a game master
            self.request("POST", "/api/approve", {"ledger_id": body["ledger_id"]}, token=self.gm_token)
        status, payload = self.request("GET", "/api/payload", token=self.gm_token)
        row = next(x for x in payload["quests"] if x["id"] == q["id"])
        self.assertEqual(row["claimed_by"], "Kid")

        # Nobody can claim it again, not even next week.
        gm_id = next(p["id"] for p in payload["players"] if p["is_gm"])
        status, body2 = self.request("POST", "/api/quest/done", {"quest_id": q["id"], "player_id": gm_id}, token=self.gm_token)
        self.assertEqual(status, 400, body2)
        self.assertIn("already claimed", body2["error"])

        # Undoing the claim reopens it.
        status, undo = self.request("POST", "/api/quest/undo", {"done_id": body["ledger_id"]}, token=self.gm_token)
        self.assertEqual(status, 200, undo)
        status, body3 = self.request("POST", "/api/quest/done", {"quest_id": q["id"], "player_id": gm_id}, token=self.gm_token)
        self.assertEqual(status, 200, body3)

        # Assigning it to someone takes it off the board.
        status, q2 = self.request("POST", "/api/quest", {
            "id": q["id"], "title": "Wash both cars", "diff": "medium", "party_id": self.party_id, "assigned_to": [self.kid_id],
        }, token=self.gm_token)
        self.assertEqual(q2["bounty"], 0)

        # A recurring chore that turns into a bounty starts unclaimed despite its history.
        status, chore = self.request("POST", "/api/quest", {
            "title": "Take out trash", "party_id": self.party_id, "assigned_to": [self.kid_id], "repeats": 7,
        }, token=self.gm_token)
        self.request("POST", "/api/quest/done", {"quest_id": chore["id"], "player_id": self.kid_id}, token=self.gm_token)
        status, chore = self.request("POST", "/api/quest", {
            "id": chore["id"], "title": "Take out trash", "party_id": self.party_id, "assigned_to": [], "repeats": 7,
        }, token=self.gm_token)
        self.assertEqual((chore["bounty"], chore["claimed_by"]), (1, None))

    def test_quest_can_be_put_away_and_brought_back(self):
        self.make_family()
        status, quest = self.request("POST", "/api/quest", {
            "title": "Get out Christmas decorations", "diff": "hard", "party_id": self.party_id,
            "assigned_to": [], "repeats": 1,
        }, token=self.gm_token)
        self.assertEqual(status, 200, quest)
        self.assertEqual(quest["hidden"], 0)
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        self.kid_token = login["token"]

        status, body = self.request("POST", "/api/quest/hide", {"quest_id": quest["id"], "hidden": True}, token=self.kid_token)
        self.assertEqual(status, 403, body)
        status, body = self.request("POST", "/api/quest/hide", {"quest_id": quest["id"], "hidden": True}, token=self.gm_token)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["hidden"], 1)

        # Editing keeps it put away; finishing it is refused.
        status, body = self.request("POST", "/api/quest", {
            "id": quest["id"], "title": "Get out the Christmas tree", "diff": "hard",
            "party_id": self.party_id, "assigned_to": [], "repeats": 1,
        }, token=self.gm_token)
        self.assertEqual(body["hidden"], 1)
        status, body = self.request("POST", "/api/quest/done", {"quest_id": quest["id"], "player_id": self.kid_id}, token=self.kid_token)
        self.assertEqual(status, 400, body)

        # The family dashboard sees it as inactive.
        import dashboard_compat
        with heroes._db_lock, heroes._conn() as conn:
            gm = conn.execute("SELECT * FROM players WHERE is_gm=1").fetchone()
            payload = dashboard_compat.dashboard_rpg_payload(conn, gm)
        row = next(q for q in payload["quests"] if q["id"] == quest["id"])
        self.assertEqual(row["active"], 0)

        status, body = self.request("POST", "/api/quest/hide", {"quest_id": quest["id"], "hidden": False}, token=self.gm_token)
        self.assertEqual(body["hidden"], 0)
        status, body = self.request("POST", "/api/quest/done", {"quest_id": quest["id"], "player_id": self.kid_id}, token=self.kid_token)
        self.assertEqual(status, 200, body)

    def test_quest_done_and_undo(self):
        self.make_family()
        gm_token, party_id, kid_id = self.gm_token, self.party_id, self.kid_id
        status, quest = self.request("POST", "/api/quest", {
            "title": "Wash dishes", "diff": "medium", "party_id": party_id,
            "assigned_to": [kid_id], "repeats": 1,
        }, token=gm_token)
        self.assertEqual(status, 200, quest)
        quest_id = quest["id"]

        status, body = self.request("POST", "/api/quest/done", {
            "quest_id": quest_id, "player_id": kid_id,
        }, token=gm_token)
        self.assertEqual(status, 200, body)
        self.assertFalse(body["pending"])
        self.assertEqual((body["xp"], body["gold"]), (25, 5))

        status, kid = self.request("GET", "/api/players", token=gm_token)
        target = next(p for p in kid["players"] if p["id"] == kid_id)
        self.assertEqual(target["xp"], 25)
        self.assertEqual(target["gold"], 5)

        status, undo = self.request("POST", "/api/quest/undo", {"done_id": body["ledger_id"]}, token=gm_token)
        self.assertEqual(status, 200, undo)
        status, kid = self.request("GET", "/api/players", token=gm_token)
        target = next(p for p in kid["players"] if p["id"] == kid_id)
        self.assertEqual(target["xp"], 0)
        self.assertEqual(target["gold"], 0)

    def test_kid_backlog_approval(self):
        self.make_family()
        gm_token, party_id, kid_id = self.gm_token, self.party_id, self.kid_id
        status, login = self.request("POST", "/api/login", {"name": "Kid", "pin": "1234"})
        self.assertEqual(status, 200, login)
        kid_token = login["token"]

        status, habit = self.request("POST", "/api/habit", {
            "title": "Brush teeth", "stat": "CON", "week_aim": 7,
            "party_id": party_id, "assigned_to": [kid_id],
        }, token=gm_token)
        self.assertEqual(status, 200, habit)
        habit_id = habit["id"]

        from datetime import date, timedelta
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        status, body = self.request("POST", "/api/habit/tick", {
            "habit_id": habit_id, "player_id": kid_id, "date": yesterday,
        }, token=kid_token)
        self.assertEqual(status, 200, body)
        self.assertTrue(body["pending"])

        status, payload = self.request("GET", "/api/payload", token=gm_token)
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["pending"]), 1)

        status, _ = self.request("POST", "/api/approve", {"ledger_id": body["ledger_id"]}, token=gm_token)
        self.assertEqual(status, 200)

        status, kid = self.request("GET", "/api/players", token=gm_token)
        target = next(p for p in kid["players"] if p["id"] == kid_id)
        self.assertEqual(target["xp"], 5)

    def test_fitness_cap_and_bonus(self):
        self.make_family()
        gm_token, party_id, kid_id = self.gm_token, self.party_id, self.kid_id
        # 300 minutes should be capped at 180 credited and trigger weekly bonus
        status, body = self.request("POST", "/api/fit/log", {
            "player_id": kid_id, "minutes": 300,
        }, token=gm_token)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["credited_minutes"], 180)
        self.assertTrue(body["bonus"])

        status, kid = self.request("GET", "/api/players", token=gm_token)
        target = next(p for p in kid["players"] if p["id"] == kid_id)
        self.assertEqual(target["xp"], 135)  # 60 daily + 50 target bonus + 25 trophy bonus
        self.assertEqual(target["gold"], 15)  # 10 target bonus + 5 trophy bonus

        # Active minutes is now an amount habit for the hero.
        status, payload = self.request("GET", "/api/payload", token=gm_token)
        active = next(h for h in payload["habits"] if h["title"] == "Active minutes")
        self.assertEqual((active["count_mode"], active["unit"], active["target"]), ("amount", "minutes", 150))
        self.assertEqual(active["assigned_to"], f"[{kid_id}]")

        # another 10 minutes gives no more credit
        status, body = self.request("POST", "/api/fit/log", {
            "player_id": kid_id, "minutes": 10,
        }, token=gm_token)
        self.assertEqual(status, 400, body)

    def test_payload_enriches_me_with_cls_and_look(self):
        gm_token = self.bootstrap()
        status, me = self.request("GET", "/api/me", token=gm_token)
        self.assertEqual(status, 200)
        self.assertEqual(me["cls"], "Adventurer")
        self.assertEqual(me["look"], {})

        status, saved = self.request("POST", "/api/character", {
            "cls": "Wizard",
            "color": "#f9c076",
            "look": {"hair": "#ff0000", "eyes": "#00ff00", "beard": "#0000ff", "skin": "#ffffff"},
        }, token=gm_token)
        self.assertEqual(status, 200, saved)

        status, payload = self.request("GET", "/api/payload", token=gm_token)
        self.assertEqual(status, 200)
        self.assertEqual(payload["me"]["cls"], "Wizard")
        self.assertEqual(payload["me"]["look"]["hair"], "#ff0000")
        self.assertEqual(payload["me"]["color"], "#f9c076")

    def test_avatar_look_is_validated(self):
        gm_token = self.bootstrap()
        look = {"race": "catfolk", "body": "f", "hairStyle": "bun", "beardStyle": "none",
                "outfit": "robe", "skin": "#F2A65A", "c1": "", "c2": "#5d5878", "junk": "x"}
        status, _ = self.request("POST", "/api/character", {"look": look}, token=gm_token)
        self.assertEqual(status, 200)
        _, me = self.request("GET", "/api/me", token=gm_token)
        self.assertEqual(me["look"]["race"], "catfolk")
        self.assertEqual(me["look"]["skin"], "#f2a65a")
        self.assertNotIn("junk", me["look"])
        # Saving part of a look keeps the rest.
        self.request("POST", "/api/character", {"look": {"hairStyle": "mohawk"}}, token=gm_token)
        _, me = self.request("GET", "/api/me", token=gm_token)
        self.assertEqual((me["look"]["race"], me["look"]["hairStyle"]), ("catfolk", "mohawk"))
        # He, she and they are all saved.
        for body in ("m", "f", "n"):
            status, _ = self.request("POST", "/api/character", {"look": {"body": body}}, token=gm_token)
            self.assertEqual(status, 200, body)
            _, me = self.request("GET", "/api/me", token=gm_token)
            self.assertEqual(me["look"]["body"], body)
        for bad in ({"race": "dragon"}, {"body": "x"}, {"skin": "red"}, {"hair": "#12345"}):
            status, err = self.request("POST", "/api/character", {"look": bad}, token=gm_token)
            self.assertEqual(status, 400, (bad, err))

    def test_gm_scoping(self):
        a_token = self.bootstrap("GM_A", "a")
        _, pa = self.request("POST", "/api/parties", {"name": "A"}, token=a_token)
        self.request("POST", "/api/players", {
            "name": "KidA", "is_kid": True, "pin": "1111", "party_id": pa["id"],
        }, token=a_token)

        # GM_A creates GM_B and assigns to a new party B
        status, gm_b = self.request("POST", "/api/players", {
            "name": "GM_B", "is_kid": False, "is_gm": True, "pin": "b", "party_id": None,
        }, token=a_token)
        self.assertEqual(status, 200, gm_b)
        status, login = self.request("POST", "/api/login", {"name": "GM_B", "pin": "b"})
        self.assertEqual(status, 200, login)
        b_token = login["token"]
        _, pb = self.request("POST", "/api/parties", {"name": "B"}, token=b_token)
        self.request("POST", "/api/players", {
            "name": "KidB", "is_kid": True, "pin": "2222", "party_id": pb["id"],
        }, token=b_token)

        status, body = self.request("GET", "/api/players", token=a_token)
        self.assertEqual(status, 200)
        names = {p["name"] for p in body["players"]}
        self.assertIn("KidA", names)
        self.assertNotIn("KidB", names)

        status, err = self.request("POST", "/api/quest", {
            "title": "Spy", "diff": "easy", "party_id": pb["id"], "assigned_to": [],
        }, token=a_token)
        self.assertEqual(status, 403, err)


if __name__ == "__main__":
    unittest.main()
