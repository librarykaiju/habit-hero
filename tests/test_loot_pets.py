"""Phase 4: loot, level chests, trophies, armory, equipping and pets."""
import random
import sqlite3
import unittest
from datetime import date, datetime, timedelta, timezone

import heroes
import loot
import pets as petrules


class AlwaysDrop:
    """Rigged dice: every drop roll succeeds and picks the first option."""

    def random(self):
        return 0.0

    def choices(self, population, weights=None, k=1):
        return [population[0]] * k

    def choice(self, seq):
        return seq[0]


class NeverDrop(AlwaysDrop):
    def random(self):
        return 0.999


class TestCatalog(unittest.TestCase):
    def test_catalog_size_and_keys(self):
        gear = [i for i in loot.CATALOG if i["slot"] != "pet"]
        self.assertTrue(35 <= len(gear) <= 45, len(gear))
        self.assertEqual(len({i["key"] for i in loot.CATALOG}), len(loot.CATALOG))
        self.assertEqual({i["rarity"] for i in gear}, set(loot.RARITIES))

    def test_trophy_tiers_count_total_weeks(self):
        self.assertIsNone(loot.trophy_material(0))
        self.assertEqual(loot.trophy_material(1), "leather")
        self.assertEqual(loot.trophy_material(3), "leather")
        self.assertEqual(loot.trophy_material(4), "iron")
        self.assertEqual(loot.trophy_material(10), "gold")
        self.assertEqual(loot.trophy_material(25), "crystal")
        self.assertEqual(loot.trophy_material(52), "flame")
        item = loot.trophy_item("WIS", 4, "Calm Crown")
        self.assertEqual(item["name"], "Iron Calm Crown")
        self.assertEqual(item["rarity"], "uncommon")

    def test_drop_odds_rise_with_difficulty(self):
        self.assertLess(loot.drop_chance("quest", "easy"), loot.drop_chance("quest", "epic"))
        rng = random.Random(7)
        hits = sum(1 for _ in range(4000) if loot.roll_drop(rng, "quest", "epic", set()))
        self.assertAlmostEqual(hits / 4000, 0.60, delta=0.04)


class TestPetRules(unittest.TestCase):
    def test_drift_floors_at_20(self):
        now = datetime(2026, 12, 19, 12)
        self.assertEqual(petrules.drift(80, (now - timedelta(days=1)).isoformat(), now), 60)
        self.assertEqual(petrules.drift(80, (now - timedelta(days=10)).isoformat(), now), 20)
        self.assertEqual(petrules.drift(15, (now - timedelta(days=10)).isoformat(), now), 15)

    def test_stages_and_moods(self):
        self.assertEqual(petrules.stage_for(0), "baby")
        self.assertEqual(petrules.stage_for(60), "grown")
        self.assertEqual(petrules.stage_for(200), "elder")
        self.assertEqual(petrules.mood(90, 90), "happy")
        self.assertEqual(petrules.mood(40, 90), "hungry")
        self.assertEqual(petrules.mood(20, 20), "napping")

    def test_hatch_line_leans_and_breaks_ties(self):
        ticks = [("2026-12-01", "INT"), ("2026-12-02", "INT"), ("2026-12-03", "STR")]
        self.assertEqual(petrules.hatch_line(ticks), "bookwyrm")
        tie = [("2026-12-01", "STR"), ("2026-12-02", "CHA")]
        self.assertEqual(petrules.hatch_line(tie), "emberkit")  # most recent wins
        same_day = [("2026-12-02", "WIS"), ("2026-12-02", "CON")]
        self.assertEqual(petrules.hatch_line(same_day), "sproutle")  # then stat order


class EngineCase(unittest.TestCase):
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
        self.gm = self.conn.execute("SELECT * FROM players WHERE id=?", (self.gm_id,)).fetchone()
        heroes.start_events()

    def tearDown(self):
        heroes.drain_events()
        heroes.LOOT_RNG = self.saved_rng
        self.conn.close()

    def player(self, pid=None):
        return self.conn.execute("SELECT * FROM players WHERE id=?", (pid or self.kid_id,)).fetchone()

    def habit(self, aim=3, stat="CON", trophy=True, title="Brush teeth"):
        return heroes.save_habit(self.conn, {"title": title, "stat": stat, "week_aim": aim, "trophy_enabled": trophy}, self.gm)

    def tick(self, habit_id, d):
        return heroes.tick_habit(self.conn, {"habit_id": habit_id, "player_id": self.kid_id, "date": d.isoformat()}, self.gm)


class TestLoot(EngineCase):
    def test_every_player_starts_with_an_egg(self):
        pets = self.conn.execute("SELECT * FROM pets WHERE player_id=?", (self.kid_id,)).fetchall()
        self.assertEqual(len(pets), 1)
        self.assertEqual(pets[0]["stage"], "egg")
        self.assertEqual(pets[0]["active"], 1)

    def test_quest_drop_and_undo_removes_it(self):
        heroes.LOOT_RNG = AlwaysDrop()
        q = heroes.save_quest(self.conn, {"title": "Dishes", "diff": "hard"}, self.gm)
        res = heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id}, self.gm)
        inv = self.conn.execute("SELECT * FROM inventory WHERE ledger_id=?", (res["ledger_id"],)).fetchall()
        self.assertEqual(len(inv), 1)
        events = heroes.drain_events()
        self.assertTrue(any(e["type"] == "loot" for e in events))
        heroes.undo_ledger(self.conn, res["ledger_id"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM inventory WHERE ledger_id=?", (res["ledger_id"],)).fetchone()["c"], 0)

    def test_pending_entry_drops_only_when_approved_and_reject_gives_nothing(self):
        heroes.LOOT_RNG = AlwaysDrop()
        kid = self.player()
        q = heroes.save_quest(self.conn, {"title": "Dishes", "diff": "easy"}, self.gm)
        res = heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id}, kid)
        self.assertTrue(res["pending"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM inventory WHERE player_id=?", (self.kid_id,)).fetchone()["c"], 0)
        heroes.reject_ledger(self.conn, res["ledger_id"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM inventory WHERE player_id=?", (self.kid_id,)).fetchone()["c"], 0)
        res = heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id}, kid)
        heroes.approve_ledger(self.conn, res["ledger_id"], "GM")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM inventory WHERE ledger_id=?", (res["ledger_id"],)).fetchone()["c"], 1)

    def test_level_chests_once_per_level_and_backfilled(self):
        heroes._apply_xp_gold(self.conn, self.kid_id, 1000, 0)  # level 5
        levels = [r["level"] for r in self.conn.execute("SELECT level FROM level_chests WHERE player_id=? ORDER BY level", (self.kid_id,))]
        self.assertEqual(levels, [2, 3, 4, 5])
        heroes._deduct_xp_gold(self.conn, self.kid_id, 1000, 0)
        heroes._apply_xp_gold(self.conn, self.kid_id, 1000, 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM level_chests WHERE player_id=?", (self.kid_id,)).fetchone()["c"], 4)
        # backfill for a hero imported at level 3
        self.conn.execute("UPDATE players SET xp=300 WHERE id=?", (self.gm_id,))
        heroes.backfill_player_extras(self.conn)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM level_chests WHERE player_id=?", (self.gm_id,)).fetchone()["c"], 2)

    def test_rare_pet_from_loot_joins_stable(self):
        rng = AlwaysDrop()
        item = loot.pick_item(rng, "epic", set())
        self.assertEqual(item["key"], "pet:slime")
        heroes.grant_item(self.conn, self.kid_id, item, "loot")
        lines = [r["line"] for r in self.conn.execute("SELECT line FROM pets WHERE player_id=?", (self.kid_id,))]
        self.assertIn("slime", lines)
        self.assertNotEqual(loot.pick_item(rng, "epic", {"pet:slime"})["key"], "pet:slime")

    def test_armory_buy_and_equip(self):
        a = heroes.save_armory(self.conn, {"item_key": "sword:iron"}, self.gm)
        self.assertEqual(a["title"], "Iron Sword")
        self.assertEqual(a["price"], 60)
        kid = self.player()
        with self.assertRaises(ValueError):
            heroes.buy_armory(self.conn, {"armory_id": a["id"]}, kid)
        heroes._apply_xp_gold(self.conn, self.kid_id, 0, 100)
        heroes.buy_armory(self.conn, {"armory_id": a["id"]}, kid)
        self.assertEqual(self.player()["gold"], 40)
        inv = self.conn.execute("SELECT * FROM inventory WHERE player_id=? AND item_key='sword:iron'", (self.kid_id,)).fetchone()
        heroes.equip_item(self.conn, {"inventory_id": inv["id"]}, kid)
        heroes.grant_item(self.conn, self.kid_id, loot.catalog_item("staff:wood"), "loot")
        staff = self.conn.execute("SELECT * FROM inventory WHERE item_key='staff:wood'").fetchone()
        heroes.equip_item(self.conn, {"inventory_id": staff["id"]}, kid)
        equipped = [r["item_key"] for r in self.conn.execute("SELECT item_key FROM inventory WHERE player_id=? AND equipped=1", (self.kid_id,))]
        self.assertEqual(equipped, ["staff:wood"])  # one item per slot


class TestTrophies(EngineCase):
    def monday(self):
        return heroes.week_start(date.today())

    def test_weekly_aim_pays_bonus_and_item_then_undo_takes_it_back(self):
        h = self.habit(aim=3)
        start = self.monday() - timedelta(days=7)  # last week, inside the backlog window
        ids = [self.tick(h["id"], start + timedelta(days=i))["ledger_id"] for i in range(3)]
        kid = self.player()
        self.assertEqual(kid["xp"], 3 * 5 + heroes.TROPHY_BONUS_XP)
        self.assertEqual(kid["gold"], 3 * 1 + heroes.TROPHY_BONUS_GOLD)
        item = self.conn.execute("SELECT * FROM inventory WHERE player_id=? AND source='trophy'", (self.kid_id,)).fetchone()
        self.assertEqual(item["material"], "leather")
        self.assertEqual(item["name"], "Leather Sprout Boots")
        # a 4th day that week pays the daily XP but no second trophy
        self.tick(h["id"], start + timedelta(days=3))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM trophy_weeks").fetchone()["c"], 1)
        # undoing days until the week drops below the aim removes the bonus and the item
        heroes.undo_ledger(self.conn, ids[0])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM trophy_weeks").fetchone()["c"], 1)
        heroes.undo_ledger(self.conn, ids[1])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM trophy_weeks").fetchone()["c"], 0)
        self.assertIsNone(self.conn.execute("SELECT * FROM inventory WHERE source='trophy'").fetchone())
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (2 * 5, 2 * 1))

    def test_material_upgrades_by_total_weeks(self):
        h = self.habit(aim=1)
        # four separate weeks (backlogged) upgrade leather to iron
        self.conn.execute("UPDATE settings SET value='60' WHERE key='backlog_days'")
        for w in range(4):
            self.tick(h["id"], self.monday() - timedelta(days=7 * w))
        items = self.conn.execute("SELECT * FROM inventory WHERE source='trophy'").fetchall()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["material"], "iron")
        events = [e for e in heroes.drain_events() if e["type"] == "trophy"]
        self.assertTrue(events[-1]["upgraded"])

    def test_trophy_switched_off_still_pays_but_gives_no_item(self):
        h = self.habit(aim=1, trophy=False)
        self.tick(h["id"], date.today())
        self.assertEqual(self.player()["xp"], 5 + heroes.TROPHY_BONUS_XP)
        self.assertIsNone(self.conn.execute("SELECT * FROM inventory WHERE source='trophy'").fetchone())

    def test_trophy_bonus_cannot_be_undone_directly(self):
        h = self.habit(aim=1)
        self.tick(h["id"], date.today())
        bonus = self.conn.execute("SELECT id FROM ledger WHERE kind='trophy'").fetchone()
        with self.assertRaises(ValueError):
            heroes.undo_ledger(self.conn, bonus["id"])


class TestPets(EngineCase):
    def test_treats_hatching_care_and_bond(self):
        h1 = self.habit(aim=7, stat="INT", title="Read")
        h2 = self.habit(aim=7, stat="STR", title="Push-ups")
        today = date.today()
        for i in range(7):
            d = today - timedelta(days=i)
            self.tick(h1["id"], d)
            if i < 2:
                self.tick(h2["id"], d)  # same day, still one treat
        self.assertEqual(self.player()["treats"], 7)
        pet = self.conn.execute("SELECT * FROM pets WHERE player_id=?", (self.kid_id,)).fetchone()
        self.assertEqual((pet["stage"], pet["line"]), ("baby", "bookwyrm"))
        self.assertTrue(any(e["type"] == "pet" and e.get("hatched") for e in heroes.drain_events()))

        kid = self.player()
        fed = heroes.feed_pet(self.conn, {"pet_id": pet["id"]}, kid)
        self.assertEqual(fed["full"], 90)
        self.assertEqual(fed["bond"], petrules.TREAT_BOND)
        self.assertEqual(self.player()["treats"], 6)
        played = heroes.play_pet(self.conn, {"pet_id": pet["id"]}, kid)
        self.assertEqual(played["happy"], 95)
        with self.assertRaises(ValueError):
            heroes.play_pet(self.conn, {"pet_id": pet["id"]}, kid)
        # bond only rises, and grows the pet
        self.conn.execute("UPDATE pets SET bond=58 WHERE id=?", (pet["id"],))
        grown = heroes.feed_pet(self.conn, {"pet_id": pet["id"]}, kid)
        self.assertEqual(grown["stage"], "grown")

    def test_undo_takes_back_the_days_treat(self):
        h = self.habit()
        r = self.tick(h["id"], date.today())
        self.assertEqual(self.player()["treats"], 1)
        heroes.undo_ledger(self.conn, r["ledger_id"])
        self.assertEqual(self.player()["treats"], 0)

    def test_only_active_pet_drifts_and_switching(self):
        heroes.grant_item(self.conn, self.kid_id, loot.catalog_item("pet:slime"), "loot")
        egg, slime = self.conn.execute("SELECT * FROM pets WHERE player_id=? ORDER BY id", (self.kid_id,)).fetchall()
        self.assertEqual((egg["active"], slime["active"]), (1, 0))
        old = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=2)).isoformat()
        self.conn.execute("UPDATE pets SET last_tick=? WHERE id=?", (old, slime["id"]))
        self.assertEqual(heroes.pet_dict(self.conn, slime["id"])["full"], 70)  # in the stable: frozen
        heroes.set_active_pet(self.conn, {"pet_id": slime["id"]}, self.player())
        self.assertEqual(heroes.pet_dict(self.conn, slime["id"])["full"], 70)  # drift starts now
        self.conn.execute("UPDATE pets SET last_tick=? WHERE id=?", (old, slime["id"]))
        self.assertEqual(heroes.pet_dict(self.conn, slime["id"])["full"], 30)
        self.assertEqual(heroes.pet_dict(self.conn, egg["id"])["active"], 0)

    def test_drawing_pet_needs_setting_and_gm(self):
        img = "data:image/png;base64,iVBORw0KGgo="
        body = {"player_id": self.kid_id, "line": "moonmoth", "name": "Scribble", "image": img}
        with self.assertRaises(PermissionError):
            heroes.add_drawing_pet(self.conn, body, self.gm)
        heroes.save_settings(self.conn, {"pet_drawings": True}, self.gm)
        with self.assertRaises(PermissionError):
            heroes.add_drawing_pet(self.conn, body, self.player())
        pet = heroes.add_drawing_pet(self.conn, body, self.gm)
        self.assertEqual((pet["name"], pet["line"], pet["drawing"]), ("Scribble", "moonmoth", img))


if __name__ == "__main__":
    unittest.main()
