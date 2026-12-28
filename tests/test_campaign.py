"""Campaign: chapters, linked deeds, player actions, the storybook and the on/off setting."""
import json
import sqlite3
import unittest
from datetime import timedelta

import campaign
import clock
import heroes


class CampaignCase(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        heroes._init_schema(self.conn)
        heroes.start_events()
        self.party, self.other = self._party("P"), self._party("Q")
        self.gm = self._player("GM", self.party, gm=True)
        self.kid = self._player("Kid", self.party)
        self.sis = self._player("Sis", self.party)
        self.out = self._player("Out", self.other)
        self.out_gm = self._player("OutGM", self.other, gm=True)
        self.quest = heroes.save_quest(self.conn, {"title": "Dishes", "party_id": self.party, "repeats": 9,
                                                   "assigned_to": [self.kid["id"], self.sis["id"]]}, self.gm)["id"]
        self.habit = heroes.save_habit(self.conn, {"title": "Read", "party_id": self.party}, self.gm)["id"]
        self.turn(True)

    def tearDown(self):
        heroes.drain_events()
        self.conn.close()

    def _party(self, name):
        n = heroes.now_iso()
        return self.conn.execute("INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)", (name, n, n)).lastrowid

    def _player(self, name, party, gm=False):
        n = heroes.now_iso()
        pid = self.conn.execute("INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
                                (name, party, int(gm), int(not gm), n, n)).lastrowid
        if gm:
            self.conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (pid, party, n))
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone()

    def turn(self, on):
        heroes.save_settings(self.conn, {"campaign_on": on}, self.gm)

    def write(self, **extra):
        return campaign.save_chapter(self.conn, {
            "title": "The bridge", "scene": "It is blocked. What do you do?", "next_scene": "SECRET", "goal": 2,
            "links": [{"kind": "quest", "id": self.quest, "line": "Save the silver"}, {"kind": "habit", "id": self.habit}],
            **extra}, self.gm)

    def seen(self, who, screen=False):
        return heroes.rpg_payload(self.conn, who, screen=screen)["campaign"]

    def tick(self, who, back=0, by=None):
        return heroes.tick_habit(self.conn, {"habit_id": self.habit, "player_id": who["id"],
                                             "date": (clock.today() - timedelta(days=back)).isoformat()}, by or self.gm)["ledger_id"]

    def wash(self, who, by=None):
        return heroes.do_quest(self.conn, {"quest_id": self.quest, "player_id": who["id"]}, by or self.gm)["ledger_id"]

    def act(self, who, chapter, body="I hide", reply_to=None):
        return campaign.add_action(self.conn, {"chapter_id": chapter["id"], "body": body, "reply_to": reply_to}, who)["id"]

    # ---------------------------------------------------------------- setting

    def test_off_by_default_and_off_keeps_everything(self):
        self.assertEqual(heroes.DEFAULT_SETTINGS["campaign_on"], "0")
        ch = self.write()
        self.act(self.kid, ch)
        self.turn(False)
        self.assertIsNone(self.seen(self.gm))
        for refused in (lambda: self.act(self.kid, ch), lambda: campaign.storybook(self.conn, self.kid), self.write,
                        lambda: campaign.end_chapter(self.conn, {"chapter_id": ch["id"], "ending": "x"}, self.gm),
                        lambda: campaign.delete_chapter(self.conn, {"chapter_id": ch["id"]}, self.gm)):
            with self.assertRaisesRegex(ValueError, "turned off"):
                refused()
        self.turn(True)
        self.assertEqual(len(self.seen(self.kid)["chapter"]["actions"]), 1)

    # ---------------------------------------------------------------- writing

    def test_only_this_partys_game_master_writes(self):
        ch = self.write()
        for who in (self.kid, self.out_gm):
            for call in (lambda: campaign.save_chapter(self.conn, {"id": ch["id"], "title": "x", "scene": "x"}, who),
                         lambda: campaign.end_chapter(self.conn, {"chapter_id": ch["id"], "ending": "x"}, who),
                         lambda: campaign.delete_chapter(self.conn, {"chapter_id": ch["id"]}, who)):
                with self.assertRaises(PermissionError):
                    call()
        self.assertIsNone(self.seen(self.out)["chapter"])

    def test_bad_chapters_are_refused(self):
        for bad in ({"title": " "}, {"scene": ""}, {"scene": "x" * 2001}, {"goal": -1}, {"goal": "many"}, {"links": []},
                    {"links": [{"kind": "goal", "id": 1}]}, {"links": [{"kind": "quest", "id": 999}]}, {"title": 5}):
            with self.assertRaises(ValueError, msg=bad):
                self.write(**bad)
        theirs = heroes.save_quest(self.conn, {"title": "Theirs", "party_id": self.other}, self.out_gm)["id"]
        with self.assertRaises(ValueError):
            self.write(links=[{"kind": "quest", "id": theirs}])
        self.write()
        with self.assertRaisesRegex(ValueError, "Finish the open chapter"):
            self.write()

    # ---------------------------------------------------------------- deeds

    def test_deeds_count_only_linked_approved_entries_since_it_opened(self):
        ch = self.write(goal=50)
        self.tick(self.kid, back=1)  # before the chapter
        other = heroes.save_habit(self.conn, {"title": "Floss", "party_id": self.party}, self.gm)["id"]
        heroes.tick_habit(self.conn, {"habit_id": other, "player_id": self.kid["id"]}, self.gm)
        self.assertEqual(self.seen(self.kid)["chapter"]["deeds"], 0)
        self.tick(self.kid)
        self.wash(self.kid)
        self.wash(self.kid)
        lid = self.wash(self.sis, by=self.sis)  # a kid's own entry waits for approval
        self.assertEqual(self.seen(self.kid)["chapter"]["deeds"], 3)
        heroes.approve_ledger(self.conn, lid, "GM")
        now = self.seen(self.kid)["chapter"]
        self.assertEqual((now["deeds"], {link["kind"]: link["deeds"] for link in now["links"]}), (4, {"quest": 3, "habit": 1}))
        heroes.undo_ledger(self.conn, lid)
        self.assertEqual(self.seen(self.kid)["chapter"]["deeds"], 3)
        self.assertEqual(now["id"], ch["id"])

    def test_an_amount_habit_counts_once_a_day(self):
        pages = heroes.save_habit(self.conn, {"title": "Pages", "party_id": self.party, "count_mode": "amount", "target": 50}, self.gm)["id"]
        self.write(links=[{"kind": "habit", "id": pages}])
        for who in (self.kid, self.kid, self.sis):
            heroes.log_habit_amount(self.conn, {"habit_id": pages, "player_id": who["id"], "amount": 5}, self.gm)
        self.assertEqual(self.seen(self.kid)["chapter"]["deeds"], 2)

    def test_next_scene_is_secret_until_the_bar_fills_then_stays(self):
        self.write()
        self.tick(self.kid)
        for who, screen in ((self.kid, False), (self.gm, True)):
            self.assertNotIn("SECRET", json.dumps(self.seen(who, screen)))
        self.assertEqual(self.seen(self.gm)["chapter"]["next_scene_draft"], "SECRET")
        lid = self.wash(self.sis)
        self.assertEqual(self.seen(self.kid)["chapter"]["next_scene"], "SECRET")
        heroes.undo_ledger(self.conn, lid)
        now = self.seen(self.kid)["chapter"]
        self.assertEqual((now["deeds"], now["filled"], now["next_scene"]), (1, True, "SECRET"))
        self.assertEqual(self.write(id=now["id"], goal=9)["goal"], 2)

    # ---------------------------------------------------------------- actions

    def test_players_act_and_add_to_each_other(self):
        ch = self.write()
        first = self.act(self.kid, ch, "  I distract it\n with a sandwich ")
        second = self.act(self.sis, ch, "I sneak behind", first)
        self.act(self.gm, ch, "It sniffs", second)  # additions stay one level deep
        actions = self.seen(self.kid)["chapter"]["actions"]
        self.assertEqual([a["reply_to"] for a in actions], [None, first, first])
        self.assertEqual(actions[0]["body"], "I distract it with a sandwich")
        self.assertEqual([a["can_delete"] for a in actions], [True, False, False])
        with self.assertRaises(PermissionError):
            self.act(self.out, ch)
        for bad in ("", "x" * 201, None):
            with self.assertRaises(ValueError):
                self.act(self.kid, ch, bad)

    def test_deleting_actions(self):
        ch = self.write()
        first = self.act(self.kid, ch)
        self.act(self.sis, ch, "I help", first)
        for who in (self.sis, self.out_gm):
            with self.assertRaises(PermissionError):
                campaign.delete_action(self.conn, {"action_id": first}, who)
        campaign.delete_action(self.conn, {"action_id": first}, self.gm)
        left = self.seen(self.kid)["chapter"]["actions"]
        self.assertEqual([(a["body"], a["reply_to"]) for a in left], [("I help", None)])
        with self.assertRaises(ValueError):
            self.act(self.gm, ch, "late", first)

    def test_action_limit(self):
        ch = self.write()
        for _ in range(campaign.ACTIONS_PER_HERO):
            self.act(self.kid, ch)
        with self.assertRaisesRegex(ValueError, "plenty"):
            self.act(self.kid, ch)
        self.act(self.sis, ch)

    # ---------------------------------------------------------------- storybook

    def test_ending_moves_it_to_the_storybook(self):
        ch = self.write()
        self.act(self.kid, ch)
        lid = self.tick(self.kid)
        campaign.end_chapter(self.conn, {"chapter_id": ch["id"], "ending": "They cross."}, self.gm)
        heroes.undo_ledger(self.conn, lid)
        now = self.seen(self.kid)
        self.assertEqual((now["chapter"], now["finished"]), (None, 1))
        page = campaign.storybook(self.conn, self.kid)["chapters"][0]
        self.assertEqual((page["ending"], page["deeds"], len(page["actions"])), ("They cross.", 1, 1))
        self.assertEqual(campaign.storybook(self.conn, self.out)["chapters"], [])
        with self.assertRaisesRegex(ValueError, "finished"):
            self.act(self.kid, ch)
        fixed = campaign.save_chapter(self.conn, {"id": ch["id"], "title": "Bridge", "scene": "s", "ending": "The end."}, self.gm)
        self.assertEqual((fixed["title"], fixed["ending"], len(fixed["links"])), ("Bridge", "The end.", 2))
        self.write()  # the next one can start

    def test_a_deleted_quest_or_player_does_not_break_it(self):
        ch = self.write()
        self.act(self.kid, ch)
        heroes.delete_quest(self.conn, {"quest_id": self.quest}, self.gm)
        heroes.delete_player(self.conn, {"id": self.kid["id"]}, self.gm)
        now = self.seen(self.gm)["chapter"]
        self.assertEqual((len(now["links"]), now["actions"]), (2, []))

    def test_delete_chapter(self):
        ch = self.write()
        self.act(self.kid, ch)
        campaign.delete_chapter(self.conn, {"chapter_id": ch["id"]}, self.gm)
        for table in ("chapters", "chapter_links", "chapter_actions"):
            self.assertEqual(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
