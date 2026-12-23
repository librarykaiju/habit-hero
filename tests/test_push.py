"""Phone alerts: who gets them, what they say, quiet hours, batching and device cleanup."""
import base64
import json
import os
import re
import shutil
import sqlite3
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import heroes
import push

ROOT = os.path.join(os.path.dirname(__file__), "..")
CENTRAL_WINTER = timezone(timedelta(hours=-6))
NOON = datetime(2026, 12, 23, 18, 0)  # 12:00 Central, in UTC like the rest of the app
KEYS = {"p256dh": base64.urlsafe_b64encode(b"\x04" + b"k" * 64).decode().rstrip("="),
        "auth": base64.urlsafe_b64encode(b"a" * 16).decode().rstrip("=")}


def endpoint(n):
    return f"https://fcm.googleapis.com/fcm/send/device-{n}"


class PushCase(unittest.TestCase):
    """Works with or without pywebpush installed: sending is faked, the rest is real."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="habithero_push_test_")
        self.db = os.path.join(self.dir, "test.db")
        for patch in (mock.patch.object(push, "available", lambda: True),
                      mock.patch.object(push, "ZONE", CENTRAL_WINTER)):
            patch.start()
            self.addCleanup(patch.stop)
        self.lock = threading.RLock()
        self.conn = self.connect()
        heroes._init_schema(self.conn)
        n = heroes.now_iso()
        self.conn.execute("INSERT INTO push_keys VALUES (1, 'the-private-key', 'the-public-key', ?)", (n,))
        self.party = self.conn.execute("INSERT INTO parties (name, created, updated) VALUES ('Family', ?, ?)", (n, n)).lastrowid
        self.other = self.conn.execute("INSERT INTO parties (name, created, updated) VALUES ('Cousins', ?, ?)", (n, n)).lastrowid
        self.dad = self.add("Dad", self.party, gm=1)
        self.mom = self.add("Mom", self.party, gm=1)
        self.kid = self.add("Linc", self.party)
        self.kid2 = self.add("Bay", self.party)
        self.cousin = self.add("Cousin", self.other)
        self.other_gm = self.add("Aunt", self.other, gm=1)
        self.everyone = [self.dad, self.mom, self.kid, self.kid2, self.cousin, self.other_gm]
        self.habits = [self.conn.execute(
            "INSERT INTO habits (title, stat, party_id, assigned_to, created, updated) VALUES (?, 'CON', ?, '[]', ?, ?)",
            (f"Secret habit {i}", self.party, n, n)).lastrowid for i in range(5)]
        self.sent = []
        self.result = "ok"
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def connect(self):
        conn = sqlite3.connect(self.db, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    def add(self, name, party, gm=0):
        n = heroes.now_iso()
        pid = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
            (name, party, gm, 0 if gm else 1, n, n)).lastrowid
        if gm:
            self.conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (pid, party, n))
        token = heroes.create_session(self.conn, pid, "test")
        setattr(self, f"token_{pid}", token)
        return pid

    def login(self, pid):
        return heroes.load_session_player(self.conn, getattr(self, f"token_{pid}"))

    def sign_up(self, *pids):
        for pid in pids:
            push.subscribe(self.conn, {"endpoint": endpoint(pid), "keys": KEYS}, self.login(pid))

    def message(self, sender, to="party", body="Private words"):
        return heroes.send_message(self.conn, {"to_player": to, "body": body}, self.login(sender))

    def tick(self, i=0, kid=None):
        kid = kid or self.kid
        return heroes.tick_habit(self.conn, {"habit_id": self.habits[i], "player_id": kid}, self.login(kid))["ledger_id"]

    def run_worker(self, now=NOON):
        """Run the sender once and return [(player id, title)]."""
        self.conn.commit()
        before = len(self.sent)

        def sender(device, alert, private_key, ttl):
            self.assertEqual(private_key, "the-private-key")
            self.sent.append((device["player_id"], alert, ttl))
            return self.result(device) if callable(self.result) else self.result

        # One shared connection, committed the way heroes.py does it.
        push.run_once(lambda: self.conn, self.lock, now=now, sender=sender)
        return [(p, a["title"]) for p, a, _ in self.sent[before:]]

    def count(self, table):
        return self.conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"]


class TestMessages(PushCase):
    def test_party_message_goes_to_the_party_but_not_the_sender_or_other_parties(self):
        self.sign_up(*self.everyone)
        self.message(self.dad)
        self.assertEqual(sorted(self.run_worker()),
                         [(p, "New message from Dad") for p in sorted([self.mom, self.kid, self.kid2])])

    def test_private_message_alerts_only_the_recipient(self):
        self.sign_up(*self.everyone)
        self.message(self.kid, to=self.kid2)
        self.assertEqual(self.run_worker(), [(self.kid2, "New message from Linc")])

    def test_alert_never_contains_the_text(self):
        self.sign_up(self.kid)
        self.message(self.dad, to=self.kid, body="Surprise party at six")
        self.run_worker()
        self.assertNotIn("Surprise", json.dumps(self.sent[0][1]))

    def test_read_and_deleted_messages_are_skipped(self):
        self.sign_up(self.kid)
        self.message(self.dad)
        heroes.mark_messages_read(self.conn, self.login(self.kid))
        gone = self.message(self.dad)
        heroes.delete_message(self.conn, {"id": gone["id"]}, self.login(self.dad))
        self.assertEqual(self.run_worker(), [])
        self.assertEqual(self.count("push_queue"), 0)

    def test_several_waiting_messages_make_one_alert(self):
        self.sign_up(self.kid)
        self.message(self.dad)
        self.message(self.mom)
        self.message(self.dad)
        self.assertEqual(self.run_worker(), [(self.kid, "3 new messages from Dad and Mom")])

    def test_nothing_is_queued_without_a_device_or_with_the_choice_off(self):
        self.sign_up(self.kid)
        push.save_prefs(self.conn, {"messages": False}, self.login(self.kid))
        self.message(self.dad)
        self.assertEqual(self.count("push_queue"), 0)


class TestApprovals(PushCase):
    def test_first_goes_now_and_the_rest_of_the_hour_together(self):
        self.sign_up(*self.everyone)
        self.tick(0)
        self.assertEqual(sorted(self.run_worker()),
                         [(g, "Linc has something waiting for approval") for g in sorted([self.dad, self.mom])])
        self.tick(1)
        self.tick(2)
        self.tick(0, self.kid2)
        self.assertEqual(self.run_worker(NOON + timedelta(minutes=59)), [])
        self.assertEqual({t for _, t in self.run_worker(NOON + timedelta(minutes=60))},
                         {"Linc and Bay have 3 things waiting for approval"})
        self.assertEqual(self.run_worker(NOON + timedelta(hours=5)), [])

    def test_each_quiet_spell_starts_with_an_alert_right_away(self):
        self.sign_up(self.dad)
        self.tick(0)
        self.run_worker()
        self.tick(1)
        self.assertEqual(len(self.run_worker(NOON + timedelta(hours=2))), 1)

    def test_handled_entries_are_skipped_and_dont_start_the_hour(self):
        self.sign_up(self.dad)
        lid = self.tick(0)
        heroes.approve_ledger(self.conn, lid, "Mom")
        self.assertEqual(self.run_worker(), [])
        self.tick(1)
        self.assertEqual(len(self.run_worker()), 1)

    def test_alert_doesnt_say_what_was_logged(self):
        self.sign_up(self.dad)
        self.tick(0)
        self.run_worker()
        self.assertNotIn("Secret habit", json.dumps(self.sent[0][1]))

    def test_a_game_masters_own_entry_needs_no_alert(self):
        self.sign_up(self.dad, self.mom)
        heroes.tick_habit(self.conn, {"habit_id": self.habits[0], "player_id": self.kid}, self.login(self.dad))
        self.assertEqual(self.run_worker(), [])


class TestQuietHours(PushCase):
    def test_held_overnight_then_sent_as_one(self):
        self.sign_up(self.kid)
        self.message(self.dad)
        self.message(self.dad)
        nine_pm = datetime(2026, 12, 24, 3, 0)
        self.assertEqual(self.run_worker(nine_pm), [])
        self.assertEqual(self.run_worker(nine_pm + timedelta(hours=9, minutes=59)), [])
        self.assertEqual(self.run_worker(nine_pm + timedelta(hours=10)), [(self.kid, "2 new messages from Dad")])

    def test_just_before_quiet_hours_a_push_doesnt_wait_past_them(self):
        self.sign_up(self.kid)
        self.message(self.dad)
        self.run_worker(datetime(2026, 12, 24, 2, 50))  # 8:50 PM Central
        self.assertEqual(self.sent[0][2], 600)

    def test_same_start_and_end_means_no_quiet_hours(self):
        heroes.save_settings(self.conn, {"quiet_start": "08:00", "quiet_end": "08:00"}, self.login(self.dad))
        self.assertEqual(push.quiet_state(self.conn, datetime(2026, 12, 24, 5, 0)), (False, push.MAX_TTL))

    def test_daytime_range_and_bad_times(self):
        heroes.save_settings(self.conn, {"quiet_start": "08:00", "quiet_end": "15:00"}, self.login(self.dad))
        self.assertTrue(push.quiet_state(self.conn, NOON)[0])
        self.assertFalse(push.quiet_state(self.conn, NOON + timedelta(hours=3))[0])
        with self.assertRaises(ValueError):
            heroes.save_settings(self.conn, {"quiet_start": "25:00"}, self.login(self.dad))

    def test_the_test_alert_ignores_quiet_hours(self):
        self.sign_up(self.kid)
        push.queue_test(self.conn, self.login(self.kid))
        self.assertEqual(len(self.run_worker(datetime(2026, 12, 24, 6, 0))), 1)

    @unittest.skipIf(push.ZONE is None, "no time zone data on this computer")
    def test_default_zone_is_central_summer_and_winter(self):
        zone = push._load_zone()
        for month, hour in ((7, 7), (12, 6)):
            self.assertEqual(datetime(2026, month, 1, 12, tzinfo=timezone.utc).astimezone(zone).hour, hour)


class TestDevices(PushCase):
    def test_dead_devices_are_forgotten_and_others_kept(self):
        self.sign_up(self.kid)
        push.subscribe(self.conn, {"endpoint": endpoint("tablet"), "keys": KEYS}, self.login(self.kid))
        self.result = lambda d: "gone" if d["endpoint"] == endpoint("tablet") else "ok"
        self.message(self.dad)
        self.run_worker()
        left = [r["endpoint"] for r in self.conn.execute("SELECT endpoint FROM push_subscriptions")]
        self.assertEqual(left, [endpoint(self.kid)])

    def test_trouble_is_retried_later_then_given_up(self):
        self.sign_up(self.kid)
        self.message(self.dad)
        self.result = "retry"
        now = NOON
        self.assertEqual(len(self.run_worker(now)), 1)
        self.assertEqual(self.run_worker(now), [])
        for _ in range(push.MAX_TRIES + 2):
            now += timedelta(minutes=20)
            self.run_worker(now)
        self.assertEqual(len(self.sent), push.MAX_TRIES)
        self.assertEqual(self.count("push_queue"), 0)
        self.assertEqual(self.count("push_subscriptions"), 1)

    def test_a_shared_device_follows_the_latest_login(self):
        self.sign_up(self.kid)
        push.subscribe(self.conn, {"endpoint": endpoint(self.kid), "keys": KEYS}, self.login(self.kid2))
        self.message(self.dad, to=self.kid)
        self.assertEqual(self.run_worker(), [])
        self.message(self.dad, to=self.kid2)
        self.assertEqual(self.run_worker(), [(self.kid2, "New message from Dad")])

    def test_ending_a_login_ends_its_alerts(self):
        self.sign_up(self.kid)
        self.message(self.dad)
        self.conn.execute("DELETE FROM sessions WHERE player_id=?", (self.kid,))
        self.assertEqual(self.count("push_subscriptions"), 0)
        self.assertEqual(self.run_worker(), [])

    def test_only_known_push_services_and_real_keys(self):
        good = ("https://web.push.apple.com/abc", "https://updates.push.services.mozilla.com/wpush/v2/x",
                "https://wns2-bn3p.notify.windows.com/w/?token=x", endpoint(1))
        for url in good:
            push.subscribe(self.conn, {"endpoint": url, "keys": KEYS}, self.login(self.kid))
        for url in ("http://fcm.googleapis.com/x", "https://10.0.0.1/x", "https://localhost/x", None, "",
                    "https://fcm.googleapis.com.evil.test/x", "https://fcm.googleapis.com:8443/x",
                    "https://evilpush.apple.com/x", "https://a@fcm.googleapis.com/x"):
            with self.assertRaises(ValueError, msg=url):
                push.subscribe(self.conn, {"endpoint": url, "keys": KEYS}, self.login(self.kid))
        for bad in (None, {}, {**KEYS, "auth": "zz"}, {**KEYS, "p256dh": 5}):
            with self.assertRaises(ValueError):
                push.subscribe(self.conn, {"endpoint": endpoint(1), "keys": bad}, self.login(self.kid))

    def test_you_can_only_remove_your_own_device(self):
        self.sign_up(self.kid)
        push.unsubscribe(self.conn, {"endpoint": endpoint(self.kid)}, self.login(self.kid2))
        self.assertEqual(self.count("push_subscriptions"), 1)
        push.unsubscribe(self.conn, {"endpoint": endpoint(self.kid)}, self.login(self.kid))
        self.assertEqual(self.count("push_subscriptions"), 0)


class TestSecrets(PushCase):
    def test_private_key_and_device_addresses_stay_on_the_server(self):
        self.sign_up(*self.everyone)
        settings = heroes.save_settings(self.conn, {"quiet_start": "20:00"}, self.login(self.dad))
        out = json.dumps([settings, heroes.rpg_payload(self.conn, self.login(self.dad))], cls=heroes.JSONEncoder)
        self.assertIn("the-public-key", out)
        self.assertNotIn("the-private-key", out)
        self.assertNotIn("fcm.googleapis.com", out)
        self.assertIsNone(heroes.rpg_payload(self.conn, self.login(self.dad), screen=True)["push"])

    def test_without_the_package_everything_else_works(self):
        with mock.patch.object(push, "available", lambda: False):
            self.message(self.dad)
            self.tick(0)
            self.assertFalse(heroes.rpg_payload(self.conn, self.login(self.kid))["push"]["available"])
        self.assertEqual(self.count("push_queue"), 0)


class TestServiceWorker(unittest.TestCase):
    def test_worker_is_push_only(self):
        with open(os.path.join(ROOT, "static", "sw.js"), encoding="utf-8") as f:
            code = re.sub(r"//.*", "", f.read())
        self.assertEqual(set(re.findall(r'addEventListener\("(\w+)"', code)), {"install", "push", "notificationclick"})
        for word in ("caches", "respondWith", "importScripts", "onfetch"):
            self.assertNotIn(word, code)


@unittest.skipUnless(push.available(), "pywebpush is not installed")
class TestRealSending(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        heroes._init_schema(self.conn)
        self.phone = ec.generate_private_key(ec.SECP256R1())
        self.device = {"endpoint": "https://web.push.apple.com/abc", "auth": KEYS["auth"], "p256dh": push._b64(
            self.phone.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))}

    def tearDown(self):
        self.conn.close()

    def post(self, status):
        response = mock.Mock(status_code=status, reason="", text="", headers={})
        return mock.patch.object(push.requests.Session, "post", return_value=response)

    def test_the_phone_can_read_it_and_the_signature_matches_the_public_key(self):
        import http_ece
        from py_vapid import Vapid
        pair = push.keys(self.conn)
        self.assertEqual(pair["private_key"], push.keys(self.conn)["private_key"])
        with self.post(201) as post:
            self.assertEqual(push.send(self.device, {"title": "Hi"}, pair["private_key"], 90), "ok")
        sent = post.call_args.kwargs
        text = http_ece.decrypt(sent["data"], private_key=self.phone, auth_secret=b"a" * 16, version="aes128gcm")
        self.assertEqual(json.loads(text), {"title": "Hi"})
        self.assertEqual(sent["headers"]["ttl"], "90")
        signed = sent["headers"]["Authorization"]
        self.assertIn(f"k={pair['public_key']}", signed)
        self.assertTrue(Vapid.verify(signed))
        claims = json.loads(push._unb64(re.search(r"t=[^.]+\.([^.]+)\.", signed).group(1)))
        self.assertEqual(claims["aud"], "https://web.push.apple.com")

    def test_answers_from_the_push_service(self):
        private = push.keys(self.conn)["private_key"]
        for status, want in ((410, "gone"), (404, "gone"), (429, "retry"), (503, "retry"), (403, "failed")):
            with self.post(status):
                self.assertEqual(push.send(self.device, {"title": "Hi"}, private, 60), want, status)


if __name__ == "__main__":
    unittest.main()
