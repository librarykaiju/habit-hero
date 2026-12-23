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


class TestDashboardCompat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = 8198
        cls.data_dir = tempfile.mkdtemp(prefix="habithero_dash_")
        cls.saved_port = heroes.PORT
        cls.saved_data_dir = heroes.DATA_DIR
        cls.saved_db_path = heroes.DB_PATH
        cls.saved_shared_key = heroes.SHARED_KEY
        os.environ["HABIT_HERO_PORT"] = str(cls.port)
        os.environ["HABIT_HERO_DATA_DIR"] = cls.data_dir
        os.environ["HABIT_HERO_SHARED_KEY"] = "dashboard-secret"
        heroes.PORT = cls.port
        heroes.DATA_DIR = cls.data_dir
        heroes.DB_PATH = os.path.join(cls.data_dir, "habithero.db")
        heroes.SHARED_KEY = "dashboard-secret"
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
        heroes.SHARED_KEY = cls.saved_shared_key
        shutil.rmtree(cls.data_dir, ignore_errors=True)

    def setUp(self):
        with heroes._db_lock, heroes._conn() as conn:
            for table in ["approvals", "fitness_log", "fitness_targets", "ledger", "goals", "habits", "quests", "rewards", "armory", "inventory", "custom_items", "custom_looks", "message_reads", "messages", "pet_tricks", "pets", "level_chests", "trophy_weeks", "habit_target_weeks", "habit_week_bonus", "party_bosses", "game_plays", "sessions", "gm_parties", "login_fails", "players", "parties", "settings"]:
                try:
                    conn.execute(f"DELETE FROM {table}")
                except Exception:
                    pass
            heroes._init_schema(conn)

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def request(self, method, path, body=None, token=None, shared_key=None, parent=False, expect_json=True):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.url(path), data=data, method=method)
        req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        if shared_key:
            req.add_header("Authorization", f"Bearer {shared_key}")
            if parent:
                req.add_header("X-Dashboard-Parent", "true")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if expect_json else raw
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
        return body["token"]

    def test_shared_key_get_rpg_requires_gm(self):
        # No players yet; shared key should not authenticate.
        status, body = self.request("GET", "/api/rpg", shared_key="dashboard-secret")
        self.assertEqual(status, 401, body)

    def test_shared_key_get_rpg(self):
        self.bootstrap("Mom", "secret")
        status, body = self.request("GET", "/api/rpg", shared_key="dashboard-secret")
        self.assertEqual(status, 200, body)
        self.assertIn("chars", body)
        self.assertIn("quests", body)
        self.assertEqual(body["on"], True)

    def test_dashboard_quest_done_and_undo(self):
        token = self.bootstrap("Mom", "secret")
        status, party = self.request("POST", "/api/parties", {"name": "Family"}, token=token)
        self.assertEqual(status, 200, party)
        status, quest = self.request("POST", "/api/quest", {
            "title": "Take out trash", "diff": "easy", "party_id": party["id"],
            "assigned_to": ["Linc"],
        }, token=token)
        self.assertEqual(status, 200, quest)
        # Need a Linc player for the dashboard op.
        status, linc = self.request("POST", "/api/players", {
            "name": "Linc", "is_kid": True, "pin": "1234", "party_id": party["id"], "color": "#e22400",
        }, token=token)
        self.assertEqual(status, 200, linc)

        # Dashboard-style quest done (parent unlocked)
        status, body = self.request("POST", "/api/rpg", {
            "op": "quest_done", "id": quest["id"], "person": "Linc", "by": "Mom",
        }, shared_key="dashboard-secret", parent=True)
        self.assertEqual(status, 200, body)
        linc_char = next(c for c in body["chars"] if c["name"] == "Linc")
        self.assertGreater(linc_char["xp"], 0)

        with heroes._db_lock, heroes._conn() as conn:
            by = conn.execute("SELECT by FROM ledger WHERE kind='quest' ORDER BY id DESC LIMIT 1").fetchone()["by"]
        self.assertEqual(by, "Mom (dashboard)")

        # Find the done entry in the log
        done_entry = next((e for e in body["log"] if e.get("kind") == "quest"), None)
        self.assertIsNotNone(done_entry)

        # Dashboard-style undo
        status, body = self.request("POST", "/api/rpg", {
            "op": "quest_undo", "id": done_entry["id"], "by": "Mom",
        }, shared_key="dashboard-secret", parent=True)
        self.assertEqual(status, 200, body)
        linc_char = next(c for c in body["chars"] if c["name"] == "Linc")
        self.assertEqual(linc_char["xp"], 0)


    def test_dashboard_fitness_reads_active_minutes_habit(self):
        token = self.bootstrap("Mom", "secret")
        status, party = self.request("POST", "/api/parties", {"name": "Family"}, token=token)
        self.assertEqual(status, 200, party)
        status, linc = self.request("POST", "/api/players", {
            "name": "Linc", "is_kid": True, "pin": "1234", "party_id": party["id"], "color": "#e22400",
        }, token=token)
        self.assertEqual(status, 200, linc)
        status, body = self.request("POST", "/api/rpg", {
            "op": "fit_target", "person": "Linc", "minutes": 90, "by": "Mom",
        }, shared_key="dashboard-secret", parent=True)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["fitness"]["Linc"]["target"], 90)
        status, body = self.request("POST", "/api/rpg", {
            "op": "fit_log", "person": "Linc", "minutes": 60, "by": "Mom",
        }, shared_key="dashboard-secret", parent=True)
        self.assertEqual(status, 200, body)
        fit = body["fitness"]["Linc"]
        self.assertEqual((fit["target"], fit["week"], fit["today"]), (90, 60, 60))
        self.assertTrue(fit["recent"])
        # The Active minutes habit exists for Linc and is not also shown as a tick habit.
        with heroes._db_lock, heroes._conn() as conn:
            habit = heroes.active_minutes_habit(conn, linc["id"])
        self.assertIsNotNone(habit)
        self.assertEqual((habit["unit"], habit["target"]), ("minutes", 90))
        self.assertFalse(any(h["title"] == "Active minutes" for h in body["habits"]))
        # Finishing the target pays the fitness bonus and the habit trophy.
        status, body = self.request("POST", "/api/rpg", {
            "op": "fit_log", "person": "Linc", "minutes": 30, "by": "Mom",
        }, shared_key="dashboard-secret", parent=True)
        self.assertEqual(status, 200, body)
        self.assertEqual(body["fitness"]["Linc"]["week"], 90)
        linc_char = next(c for c in body["chars"] if c["name"] == "Linc")
        self.assertEqual((linc_char["xp"], linc_char["gold"]), (30 + 50 + 25, 10 + 5))


if __name__ == "__main__":
    unittest.main()
