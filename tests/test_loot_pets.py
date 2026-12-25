"""Phase 4: loot, level chests, trophies, armory, equipping and pets."""
import json
import os
import random
import shutil
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

import heroes
import loot
import official_art
import pets as petrules
import starter_pack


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


class TestAmountHabitsAndGold(EngineCase):
    def last_monday(self):
        return heroes.week_start(date.today()) - timedelta(days=7)

    def amount_habit(self, target=30, title="Pages", unit="pages"):
        return heroes.save_habit(self.conn, {
            "title": title, "stat": "INT", "count_mode": "amount", "unit": unit, "target": target,
            "assigned_to": [self.kid_id], "trophy_enabled": True,
        }, self.gm)

    def log_amount(self, habit_id, amount, d, by=None):
        return heroes.log_habit_amount(self.conn, {
            "habit_id": habit_id, "player_id": self.kid_id, "amount": amount, "date": d.isoformat(),
        }, by or self.gm)

    def test_amount_habit_xp_cap_target_bonus_trophy_and_undo(self):
        h = self.amount_habit(target=100)
        self.assertEqual((h["count_mode"], h["unit"], h["target"]), ("amount", "pages", 100))
        with self.assertRaises(ValueError):
            heroes.tick_habit(self.conn, {"habit_id": h["id"], "player_id": self.kid_id}, self.gm)
        monday = self.last_monday()
        r1 = self.log_amount(h["id"], 30, monday)
        self.assertEqual((r1["credited"], r1["xp"], r1["bonus"]), (30, 10, False))
        # daily cap is 60 XP = 180 units; the second log credits only the remaining 150
        r2 = self.log_amount(h["id"], 200, monday)
        self.assertEqual((r2["credited"], r2["xp"], r2["bonus"]), (150, 50, True))
        with self.assertRaises(ValueError):
            self.log_amount(h["id"], 5, monday)
        # 60 daily XP + 50 target bonus + 25 trophy bonus; 10 target gold + 5 trophy gold
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (135, 15))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM trophy_weeks").fetchone()["c"], 1)
        trophy = self.conn.execute("SELECT * FROM inventory WHERE source='trophy'").fetchone()
        self.assertEqual(trophy["material"], "leather")
        # undoing the second log drops the week below the target: both bonuses and the trophy go
        heroes.undo_ledger(self.conn, r2["ledger_id"])
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (10, 0))
        self.assertIsNone(self.conn.execute("SELECT * FROM inventory WHERE source='trophy'").fetchone())
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM habit_target_weeks").fetchone()["c"], 0)

    def test_kid_habit_ticks_pay_gold_and_five_day_bonus(self):
        heroes.save_settings(self.conn, {"kid_approval": False}, self.gm)
        kid = self.player()
        h = heroes.save_habit(self.conn, {
            "title": "Make bed", "stat": "DEX", "week_aim": 7, "assigned_to": [self.kid_id],
        }, self.gm)
        monday = self.last_monday()
        for i in range(4):
            heroes.tick_habit(self.conn, {"habit_id": h["id"], "player_id": self.kid_id, "date": (monday + timedelta(days=i)).isoformat()}, kid)
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (4 * 5, 4 * 1))  # 1 gold per day, no bonus yet
        r5 = heroes.tick_habit(self.conn, {"habit_id": h["id"], "player_id": self.kid_id, "date": (monday + timedelta(days=4)).isoformat()}, kid)
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (5 * 5, 5 * 1 + heroes.HABIT_WEEK_BONUS_GOLD))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM habit_week_bonus").fetchone()["c"], 1)
        # a 6th day pays the daily gold but not a second weekly bonus
        r6 = heroes.tick_habit(self.conn, {"habit_id": h["id"], "player_id": self.kid_id, "date": (monday + timedelta(days=5)).isoformat()}, kid)
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (6 * 5, 6 * 1 + heroes.HABIT_WEEK_BONUS_GOLD))
        # undoing down to 4 days removes the bonus but keeps the reward for completed days
        heroes.undo_ledger(self.conn, r6["ledger_id"])
        heroes.undo_ledger(self.conn, r5["ledger_id"])
        kid = self.player()
        self.assertEqual((kid["xp"], kid["gold"]), (4 * 5, 4 * 1))
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM habit_week_bonus").fetchone()["c"], 0)

    def test_migration_moves_fitness_logs_and_targets(self):
        monday = self.last_monday()
        n = heroes.now_iso()
        self.conn.execute(
            "INSERT INTO fitness_targets (player_id, target, week, created, updated) VALUES (?, 120, ?, ?, ?)",
            (self.kid_id, monday.isoformat(), n, n),
        )
        for kind, amount in (("fitness", 60), ("fit", 60)):
            lid = self.conn.execute(
                """INSERT INTO ledger (kind, ref_id, player_id, party_id, xp, gold, amount, note, log_date, by,
                                       pending, undone, created, updated)
                   VALUES (?, NULL, ?, ?, ?, 0, ?, 'old workout', ?, 'GM', 0, 0, ?, ?)""",
                (kind, self.kid_id, self.party, amount // 3, amount, monday.isoformat(), n, n),
            ).lastrowid
            self.conn.execute(
                """INSERT INTO fitness_log (player_id, minutes, log_date, ledger_id, by, created, updated)
                   VALUES (?, ?, ?, ?, 'GM', ?, ?)""",
                (self.kid_id, amount, monday.isoformat(), lid, n, n),
            )
        heroes._migrate_fitness_to_habits(self.conn)
        habit = heroes.active_minutes_habit(self.conn, self.kid_id)
        self.assertIsNotNone(habit)
        self.assertEqual((habit["title"], habit["count_mode"], habit["unit"], habit["target"]), ("Active minutes", "amount", "minutes", 120))
        self.assertEqual(json.loads(habit["assigned_to"]), [self.kid_id])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM ledger WHERE kind IN ('fit','fitness')").fetchone()["c"], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM ledger WHERE kind='habit' AND ref_id=?", (habit["id"],)).fetchone()["c"], 2)
        week = heroes.week_summary(self.conn, self.kid_id, monday + timedelta(days=6))
        self.assertEqual((week["fit_minutes"], week["fit_target"]), (120, 120))
        # past week that met the target counts toward the habit trophy
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM trophy_weeks").fetchone()["c"], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM inventory WHERE source='trophy'").fetchone()["c"], 1)
        # running the migration again changes nothing
        heroes._migrate_fitness_to_habits(self.conn)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM habits WHERE title='Active minutes'").fetchone()["c"], 1)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM trophy_weeks").fetchone()["c"], 1)


class TestRooms(EngineCase):
    def setUp(self):
        super().setUp()
        heroes.rooms.ensure_starter_furniture(self.conn)
        self.heroes = self.conn.execute("SELECT * FROM players WHERE id=?", (self.kid_id,)).fetchone()

    def test_every_hero_gets_a_free_starter_room_once(self):
        import rooms
        owned = lambda: self.conn.execute(
            """SELECT cf.name, pf.x, pf.y, pf.source FROM player_furniture pf
               JOIN custom_furniture cf ON cf.id = pf.furniture_id WHERE pf.player_id=? ORDER BY cf.name""",
            (self.kid_id,)).fetchall()
        self.assertEqual(rooms.grant_starter_rooms(self.conn), 4)  # GM and kid each get bed + rug
        self.assertEqual([(r["name"], r["x"], r["y"], r["source"]) for r in owned()],
                         [("Cozy Bed", 0, 0, "starter"), ("Star Rug", 0, 3, "starter")])
        # Moving or putting a piece away is never undone by a later boot.
        self.conn.execute("UPDATE player_furniture SET x=NULL, y=NULL WHERE player_id=?", (self.kid_id,))
        self.assertEqual(rooms.grant_starter_rooms(self.conn), 0)
        self.assertEqual([(r["x"], r["y"]) for r in owned()], [(None, None), (None, None)])

    def test_new_hero_starts_with_bed_and_rug(self):
        p = heroes.save_player(self.conn, {"name": "Newbie", "pin": "1234", "party_id": self.party}, self.gm)
        names = {r["name"] for r in self.conn.execute(
            """SELECT cf.name FROM player_furniture pf JOIN custom_furniture cf ON cf.id = pf.furniture_id
               WHERE pf.player_id=? AND pf.x IS NOT NULL""", (p["id"],))}
        self.assertEqual(names, {"Cozy Bed", "Star Rug"})

    def test_starter_furniture_and_shop_and_placement(self):
        import rooms
        furn = self.conn.execute("SELECT * FROM custom_furniture ORDER BY id").fetchall()
        self.assertEqual(len(furn), 41)
        self.assertTrue(all(f["official"] == 1 and f["artist"] == "Habit Hero" for f in furn))
        for f in furn:
            t = rooms.FURNITURE_TYPES[f["slot"]]
            self.assertEqual((f["fw"], f["fh"], f["overhang"]), (t["fw"], t["fh"], t["overhang"]), f["name"])
            cw, ch = rooms.canvas_size(f["slot"])
            pixels = json.loads(f["pixels"])
            self.assertTrue(all(0 <= p[0] < cw and 0 <= p[1] < ch for p in pixels), f["name"])
            self.assertTrue(all(p[2] in "mldabekw" for p in pixels), f["name"])
            # No ink outlines on furniture: ink is for inside details (piano keys, a dark
            # fireplace), so an ink pixel never touches the empty space around the piece.
            drawn = {(p[0], p[1]) for p in pixels}
            for x, y, paint in pixels:
                if paint == "k":
                    around = {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)}
                    self.assertTrue(around <= drawn, f"{f['name']} has an ink edge at {x},{y}")
        self.assertEqual(rooms.FOOTPRINTS, {
            "bed": (3, 3), "desk": (3, 1), "bookshelf": (2, 1), "plant": (1, 1), "tree": (1, 1),
            "rug": (4, 2), "rug_small": (2, 1), "window": (2, 2), "picture": (1, 1), "banner": (2, 1),
        })
        self.assertEqual(rooms.canvas_size("bed"), (48, 64))
        self.assertEqual(rooms.canvas_size("desk"), (48, 40))
        self.assertEqual(rooms.canvas_size("bookshelf"), (32, 48))
        self.assertEqual(rooms.canvas_size("plant"), (16, 32))
        self.assertEqual(rooms.canvas_size("tree"), (16, 48))
        self.assertEqual(rooms.canvas_size("rug"), (64, 32))
        self.assertEqual(rooms.canvas_size("rug_small"), (32, 16))
        self.assertEqual(rooms.canvas_size("window"), (32, 32))
        self.assertEqual(rooms.canvas_size("picture"), (16, 16))
        self.assertEqual(rooms.canvas_size("banner"), (32, 16))
        self.assertEqual((rooms.GRID_COLS, rooms.WALL_ROWS, rooms.FLOOR_ROWS), (13, 4, 6))
        self.assertEqual((rooms.ROOM_W, rooms.ROOM_H, rooms.FLOOR_Y), (208, 160, 64))
        names = {f["name"] for f in furn}
        self.assertTrue({"Oak Bookshelf", "Trophy Shelf", "Cozy Bed", "Round Rug", "Star Rug"} <= names)
        bed = next(f for f in furn if f["slot"] == "bed")
        heroes._apply_xp_gold(self.conn, self.kid_id, 0, 50)
        res = rooms.buy_furniture(self.conn, {"furniture_id": bed["id"]}, self.heroes)
        self.assertEqual(self.player()["gold"], 50 - bed["price"])
        with self.assertRaises(ValueError):
            rooms.buy_furniture(self.conn, {"furniture_id": bed["id"]}, self.heroes)
        placed = rooms.place_furniture(self.conn, {"owned_id": res["owned_id"], "x": 2, "y": 0}, self.heroes)
        self.assertEqual((placed["x"], placed["y"]), (2, 0))
        owned = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (res["owned_id"],)).fetchone()
        self.assertEqual((owned["x"], owned["y"]), (2, 0))
        # A 3-tile-wide bed at column 11 runs off the 13-column grid.
        with self.assertRaises(ValueError):
            rooms.place_furniture(self.conn, {"owned_id": res["owned_id"], "x": 11, "y": 0}, self.heroes)
        rooms.remove_furniture(self.conn, {"owned_id": res["owned_id"]}, self.heroes)
        owned = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (res["owned_id"],)).fetchone()
        self.assertIsNone(owned["x"])
        self.assertIsNone(owned["y"])
        # room colors
        r = rooms.set_room_colors(self.conn, {"wallpaper": "#f9e0c0", "floor": "#c9a77c"}, self.heroes)
        self.assertEqual((r["wallpaper"], r["floor"]), ("#f9e0c0", "#c9a77c"))
        with self.assertRaises(ValueError):
            rooms.set_room_colors(self.conn, {"wallpaper": "pink"}, self.heroes)

    def test_wall_spots_and_furniture_loot_drop_and_undo(self):
        import rooms
        furn = self.conn.execute("SELECT * FROM custom_furniture ORDER BY id").fetchall()
        pictures = [f for f in furn if f["slot"] == "picture"]
        rugs = [f for f in furn if f["slot"] == "rug"]
        small_rugs = [f for f in furn if f["slot"] == "rug_small"]
        heroes._apply_xp_gold(self.conn, self.kid_id, 0, 200)
        a = rooms.buy_furniture(self.conn, {"furniture_id": pictures[0]["id"]}, self.heroes)
        b = rooms.buy_furniture(self.conn, {"furniture_id": pictures[1]["id"]}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": a["owned_id"], "x": 2, "y": 1}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": a["owned_id"], "x": 8, "y": 3}, self.heroes)
        row = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (a["owned_id"],)).fetchone()
        self.assertEqual((row["x"], row["y"]), (8, 3))
        rooms.place_furniture(self.conn, {"owned_id": b["owned_id"], "x": 2, "y": 1}, self.heroes)
        with self.assertRaises(ValueError):
            rooms.place_furniture(self.conn, {"owned_id": b["owned_id"], "x": 8, "y": 3}, self.heroes)
        # Wall pieces can't go off the 4-row wall grid.
        with self.assertRaises(ValueError):
            rooms.place_furniture(self.conn, {"owned_id": b["owned_id"], "x": 2, "y": 4}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": b["owned_id"], "x": 2, "y": 2}, self.heroes)
        # A 2x2 window cannot hang at row 3 (3 + 2 > 4), but fits at row 2.
        window = next(f for f in furn if f["slot"] == "window")
        w = rooms.buy_furniture(self.conn, {"furniture_id": window["id"]}, self.heroes)
        with self.assertRaises(ValueError):
            rooms.place_furniture(self.conn, {"owned_id": w["owned_id"], "x": 4, "y": 3}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": w["owned_id"], "x": 4, "y": 2}, self.heroes)
        # Rugs are underlays: both rugs can share tiles.
        r1 = rooms.buy_furniture(self.conn, {"furniture_id": rugs[0]["id"]}, self.heroes)
        r2 = rooms.buy_furniture(self.conn, {"furniture_id": small_rugs[0]["id"]}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": r1["owned_id"], "x": 3, "y": 3}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": r2["owned_id"], "x": 3, "y": 3}, self.heroes)
        # A 4x2 rug can't sit at floor row 5 (5 + 2 > 6); a 2x1 small rug can.
        with self.assertRaises(ValueError):
            rooms.place_furniture(self.conn, {"owned_id": r1["owned_id"], "x": 3, "y": 5}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": r2["owned_id"], "x": 3, "y": 5}, self.heroes)
        # Solid floor pieces can't overlap each other.
        desk = next(f for f in furn if f["slot"] == "desk")
        d = rooms.buy_furniture(self.conn, {"furniture_id": desk["id"]}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": d["owned_id"], "x": 4, "y": 4}, self.heroes)
        plant = next(f for f in furn if f["slot"] == "plant")
        c = rooms.buy_furniture(self.conn, {"furniture_id": plant["id"]}, self.heroes)
        with self.assertRaises(ValueError):
            rooms.place_furniture(self.conn, {"owned_id": c["owned_id"], "x": 4, "y": 4}, self.heroes)
        rooms.place_furniture(self.conn, {"owned_id": c["owned_id"], "x": 4, "y": 5}, self.heroes)
        # A floor piece can overlap a rug (rugs are drawn underneath).
        rooms.place_furniture(self.conn, {"owned_id": c["owned_id"], "x": 3, "y": 3}, self.heroes)
        # a furniture drop from loot is granted and undone with its ledger entry
        item = rooms.roll_furniture_drop(self.conn, AlwaysDrop(), self.kid_id, 999)
        self.assertIsNotNone(item)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM player_furniture WHERE ledger_id=999").fetchone()["c"], 1)
        heroes.on_entry_reverted(self.conn, {"id": 999, "kind": "quest", "player_id": self.kid_id, "log_date": "2026-12-21"})
        self.assertEqual(self.conn.execute("SELECT COUNT(*) c FROM player_furniture WHERE ledger_id=999").fetchone()["c"], 0)

    def test_legacy_spots_migrate_to_free_placement(self):
        import rooms
        furn = self.conn.execute("SELECT * FROM custom_furniture ORDER BY id").fetchall()
        bed = next(f for f in furn if f["slot"] == "bed")
        wall = next(f for f in furn if f["slot"] == "picture")
        heroes._apply_xp_gold(self.conn, self.kid_id, 0, 100)
        b = rooms.buy_furniture(self.conn, {"furniture_id": bed["id"]}, self.heroes)
        w = rooms.buy_furniture(self.conn, {"furniture_id": wall["id"]}, self.heroes)
        self.conn.execute("UPDATE player_furniture SET spot='bed' WHERE id=?", (b["owned_id"],))
        self.conn.execute("UPDATE player_furniture SET spot='wall3' WHERE id=?", (w["owned_id"],))
        rooms.migrate_legacy_spots(self.conn)
        rb = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (b["owned_id"],)).fetchone()
        rw = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (w["owned_id"],)).fetchone()
        self.assertEqual((rb["x"], rb["y"], rb["spot"]), (2, 0, None))
        self.assertEqual((rw["x"], rw["y"], rw["spot"]), (0, 0, None))
        # Every legacy fixed spot lands on a valid tile for its new footprint.
        self.assertEqual(rooms.LEGACY_SPOT_COORDS["corner2"], (11, 5))
        self.assertTrue(rooms._placement_fits(11, 5, "plant"))
        self.assertTrue(rooms._placement_fits(2, 0, "bed"))
        self.assertTrue(rooms._placement_fits(8, 0, "desk"))

    def test_legacy_furniture_art_and_placements_migrate(self):
        import rooms
        n = heroes.now_iso()
        old_pixels = json.dumps([[0, 0, "m"], [12, 12, "a"], [23, 23, "d"]])
        custom = self.conn.execute(
            """INSERT INTO custom_furniture (name, slot, rarity, price, color, accent, pixels, official, created, updated)
               VALUES ('Old Corner Thing', 'corner', 'common', 20, '#4caf6a', '#c06a3a', ?, 0, ?, ?)""",
            (old_pixels, n, n),
        ).lastrowid
        old_wall = self.conn.execute(
            """INSERT INTO custom_furniture (name, slot, rarity, price, color, accent, pixels, official, created, updated)
               VALUES ('Old Banner', 'wall', 'common', 20, '#f976e4', '#76e9f9', ?, 0, ?, ?)""",
            (old_pixels, n, n),
        ).lastrowid
        self.assertEqual(rooms.migrate_furniture(self.conn), 2)
        row = self.conn.execute("SELECT * FROM custom_furniture WHERE id=?", (custom,)).fetchone()
        self.assertEqual((row["slot"], row["fw"], row["fh"], row["overhang"]), ("plant", 1, 1, 16))
        px = json.loads(row["pixels"])
        cw, ch = rooms.canvas_size("plant")
        self.assertTrue(px and all(0 <= x < cw and 0 <= y < ch for x, y, _ in px))
        wall = self.conn.execute("SELECT * FROM custom_furniture WHERE id=?", (old_wall,)).fetchone()
        self.assertEqual((wall["slot"], wall["fw"], wall["fh"], wall["overhang"]), ("banner", 2, 1, 0))
        # migrate_furniture is idempotent
        self.assertEqual(rooms.migrate_furniture(self.conn), 0)
        # An old free placement that is now off-grid gets moved to the nearest free tile.
        heroes._apply_xp_gold(self.conn, self.kid_id, 0, 50)
        bed = self.conn.execute("SELECT * FROM custom_furniture WHERE slot='bed' ORDER BY id").fetchone()
        b = rooms.buy_furniture(self.conn, {"furniture_id": bed["id"]}, self.heroes)
        self.conn.execute("UPDATE player_furniture SET x=0, y=4 WHERE id=?", (b["owned_id"],))
        self.assertEqual(rooms.reconcile_placements(self.conn), 1)
        row = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (b["owned_id"],)).fetchone()
        self.assertEqual((row["x"], row["y"]), (0, 3))
        self.assertTrue(rooms._placement_fits(row["x"], row["y"], "bed"))

    def test_gm_furniture_draw_and_official_protection(self):
        import rooms
        data = {"name": "Test Lamp", "slot": "plant", "rarity": "common", "color": "#f9c076",
                "accent": "#5d5878", "pixels": [[1, 1, "m"], [2, 2, "a"], [3, 2, "b"], [4, 2, "e"]]}
        item = rooms.save_custom_furniture(self.conn, data, self.gm)
        self.assertEqual((item["slot"], item["price"], item["official"]), ("plant", 20, 0))
        self.assertEqual((item["fw"], item["fh"], item["overhang"], item["canvas_w"], item["canvas_h"]),
                         (1, 1, 16, 16, 32))
        # Editing a piece to a larger canvas keeps its art and re-fits hero placements.
        rooms.give_furniture(self.conn, self.kid_id, item["id"])
        owned_row = self.conn.execute("SELECT * FROM player_furniture WHERE furniture_id=?", (item["id"],)).fetchone()
        rooms.place_furniture(self.conn, {"owned_id": owned_row["id"], "x": 12, "y": 5}, self.heroes)
        edited = rooms.save_custom_furniture(self.conn, {
            "id": item["id"], "name": "Test Tree", "slot": "tree", "rarity": "common",
            "color": "#f9c076", "accent": "#5d5878", "pixels": [[1, 1, "m"], [2, 2, "a"]],
        }, self.gm)
        self.assertEqual((edited["slot"], edited["fw"], edited["fh"], edited["overhang"]), ("tree", 1, 1, 32))
        placed = self.conn.execute("SELECT * FROM player_furniture WHERE id=?", (owned_row["id"],)).fetchone()
        self.assertEqual((placed["x"], placed["y"]), (12, 5))
        with self.assertRaises(ValueError):
            rooms.delete_custom_furniture(self.conn, {"id": item["id"]}, self.gm)
        official = self.conn.execute("SELECT * FROM custom_furniture WHERE official=1 LIMIT 1").fetchone()
        with self.assertRaises(ValueError):
            rooms.save_custom_furniture(self.conn, {"id": official["id"], "name": "X", "slot": "bed",
                                                    "pixels": [[1, 1, "m"]]}, self.gm)
        with self.assertRaises(ValueError):
            rooms.delete_custom_furniture(self.conn, {"id": official["id"]}, self.gm)
        for bad in ({"name": "Bad", "slot": "sofa", "pixels": [[1, 1, "m"]]},
                    {"name": "Bad", "slot": "bed", "pixels": [[48, 1, "m"]]},
                    {"name": "Bad", "slot": "bed", "pixels": [[0, 64, "m"]]},
                    {"name": "Bad", "slot": "picture", "pixels": [[16, 1, "m"]]},
                    {"name": "Bad", "slot": "bed", "pixels": []}):
            with self.assertRaises(ValueError):
                rooms.save_custom_furniture(self.conn, bad, self.gm)


class TestOfficialArt(EngineCase):
    def test_official_packs_are_credited_and_protected(self):
        folder = tempfile.mkdtemp(prefix="habithero_official_")
        try:
            pack = {
                "pack": "Test Pack", "license": "CC-BY-4.0",
                "items": [
                    {"kind": "gear", "name": "Test Blade", "artist": "Ada", "credit_url": "https://example.com/ada",
                     "slot": "weapon", "rarity": "rare", "color": "#a7b1bb", "accent": "#f9c076",
                     "pixels": [[24, 20, "m"], [25, 21, "a"]]},
                    {"kind": "look", "look_kind": "hair", "name": "Test Curls", "artist": "Ada",
                     "data": {"front": [[16, 4, "h"]], "back": []}},
                ],
            }
            with open(os.path.join(folder, "test.json"), "w", encoding="utf-8") as f:
                json.dump(pack, f)
            res = official_art.sync_official_packs(self.conn, self.gm, folder=folder)
            self.assertEqual(res["added"], {"gear": 1, "hair": 1, "beards": 0, "races": 0, "furniture": 0})
            item = self.conn.execute("SELECT * FROM custom_items WHERE name='Test Blade'").fetchone()
            self.assertEqual((item["official"], item["artist"], item["license"], item["credit_url"]),
                             (1, "Ada", "CC-BY-4.0", "https://example.com/ada"))
            look = self.conn.execute("SELECT * FROM custom_looks WHERE name='Test Curls'").fetchone()
            self.assertEqual((look["official"], look["artist"], look["license"]), (1, "Ada", "CC-BY-4.0"))
            # adding the pack again skips existing names
            again = official_art.sync_official_packs(self.conn, self.gm, folder=folder)
            self.assertEqual((again["added"]["gear"], again["skipped"]["gear"], again["skipped"]["hair"]), (0, 1, 1))
            # official designs cannot be edited or deleted in the Workshop
            with self.assertRaises(ValueError):
                heroes.save_custom_item(self.conn, {"id": item["id"], "name": "Changed", "slot": "weapon",
                                                    "pixels": [[24, 20, "m"]]}, self.gm)
            with self.assertRaises(ValueError):
                heroes.delete_custom_item(self.conn, {"id": item["id"]}, self.gm)
            with self.assertRaises(ValueError):
                heroes.save_custom_look(self.conn, {"id": look["id"], "kind": "hair", "name": "Changed",
                                                    "data": {"front": [[16, 4, "h"]], "back": []}}, self.gm)
            with self.assertRaises(ValueError):
                heroes.delete_custom_look(self.conn, {"id": look["id"]}, self.gm)
            # private designs stay private by default
            private = heroes.save_custom_item(self.conn, {"name": "My Blade", "slot": "weapon",
                                                          "pixels": [[24, 20, "m"]]}, self.gm)
            self.assertEqual((private["official"], private["artist"]), (0, None))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_old_starter_rows_marked_official_only_when_drawing_matches(self):
        gear = starter_pack.STARTER_GEAR[0]
        same = heroes.save_custom_item(self.conn, dict(gear), self.gm)
        changed = heroes.save_custom_item(self.conn, {**gear, "name": gear["name"], "pixels": gear["pixels"][:-1]}, self.gm)
        self.assertEqual((same["official"], changed["official"]), (0, 0))
        heroes._mark_starter_art_official(self.conn)
        rows = {r["id"]: r for r in self.conn.execute("SELECT * FROM custom_items WHERE name=?", (gear["name"],))}
        self.assertEqual((rows[same["id"]]["official"], rows[same["id"]]["artist"]), (1, "Habit Hero"))
        self.assertEqual(rows[changed["id"]]["official"], 0)
        self.assertEqual(changed["official"], 0)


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

    def test_bounty_reopens_by_gm_and_on_schedule(self):
        q = heroes.save_quest(self.conn, {"title": "Wash the car", "diff": "hard", "reopen_days": 7}, self.gm)
        self.assertEqual((q["bounty"], q["reopen_days"]), (1, 7))
        heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id,
                                    "date": (date.today() - timedelta(days=3)).isoformat()}, self.gm)
        self.assertIsNotNone(heroes.bounty_claim(self.conn, q["id"]))
        heroes.reopen_due_bounties(self.conn)  # 3 days in: still claimed
        self.assertIsNotNone(heroes.bounty_claim(self.conn, q["id"]))
        heroes.reopen_due_bounties(self.conn, date.today() + timedelta(days=4))
        self.assertIsNone(heroes.bounty_claim(self.conn, q["id"]))
        # the GM can reopen it right away too
        heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id}, self.gm)
        self.assertIsNotNone(heroes.bounty_claim(self.conn, q["id"]))
        out = heroes.reopen_bounty(self.conn, {"quest_id": q["id"]}, self.gm)
        self.assertIsNone(out["claimed_by"])
        with self.assertRaises(PermissionError):
            heroes.reopen_bounty(self.conn, {"quest_id": q["id"]}, self.player())

    def test_templates_stay_off_the_board_until_made_a_bounty(self):
        q = heroes.save_quest(self.conn, {"title": "Vacuum", "diff": "easy", "repeats": 3, "template": True}, self.gm)
        free = heroes.save_quest(self.conn, {"title": "Wash the car", "diff": "easy"}, self.gm)
        row = lambda i: self.conn.execute("SELECT * FROM quests WHERE id=?", (i,)).fetchone()
        # Older versions flagged templates as bounties on every start; a start now repairs that.
        self.conn.execute("UPDATE quests SET bounty=1 WHERE id=?", (q["id"],))
        heroes._migrate(self.conn)
        self.assertEqual((row(q["id"])["bounty"], row(q["id"])["template"], row(q["id"])["repeats"]), (0, 1, 3))
        self.assertEqual(row(free["id"])["bounty"], 1)
        with self.assertRaises(ValueError):
            heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id}, self.gm)
        with self.assertRaises(PermissionError):
            heroes.make_bounty(self.conn, {"quest_id": q["id"]}, self.player())
        with self.assertRaises(ValueError):
            heroes.make_bounty(self.conn, {"quest_id": free["id"]}, self.gm)
        out = heroes.make_bounty(self.conn, {"quest_id": q["id"]}, self.gm)
        self.assertEqual((out["bounty"], out["template"], out["assigned_to"], out["claimed_by"]), (1, 0, "[]", None))
        heroes._migrate(self.conn)
        self.assertEqual(row(q["id"])["bounty"], 1)
        heroes.do_quest(self.conn, {"quest_id": q["id"], "player_id": self.kid_id}, self.gm)
        self.assertEqual(heroes.bounty_claim(self.conn, q["id"])["player_id"], self.kid_id)

    def test_quests_earn_treats_hard_ones_two(self):
        easy = heroes.save_quest(self.conn, {"title": "Dishes", "diff": "easy"}, self.gm)
        hard = heroes.save_quest(self.conn, {"title": "Mow", "diff": "hard"}, self.gm)
        r1 = heroes.do_quest(self.conn, {"quest_id": easy["id"], "player_id": self.kid_id}, self.gm)
        self.assertEqual(self.player()["treats"], 1)
        r2 = heroes.do_quest(self.conn, {"quest_id": hard["id"], "player_id": self.kid_id}, self.gm)
        self.assertEqual(self.player()["treats"], 3)
        heroes.undo_ledger(self.conn, r2["ledger_id"])
        self.assertEqual(self.player()["treats"], 1)
        heroes.undo_ledger(self.conn, r1["ledger_id"])
        self.assertEqual(self.player()["treats"], 0)

    def _hatch_first(self, stat="INT"):
        h = self.habit(aim=7, stat=stat, title=f"{stat} habit")
        for i in range(7):
            self.tick(h["id"], date.today() - timedelta(days=7 + i))
        return h

    def test_growing_up_brings_a_new_egg_that_skips_owned_lines(self):
        h = self._hatch_first("INT")
        pet = self.conn.execute("SELECT * FROM pets WHERE player_id=?", (self.kid_id,)).fetchone()
        self.assertEqual(pet["line"], "bookwyrm")
        self.conn.execute("UPDATE pets SET bond=59, last_tick=? WHERE id=?", (heroes.now_iso(), pet["id"]))
        self.conn.execute("UPDATE players SET treats=5 WHERE id=?", (self.kid_id,))
        heroes.feed_pet(self.conn, {"pet_id": pet["id"]}, self.player())
        egg = self.conn.execute("SELECT * FROM pets WHERE player_id=? AND stage='egg'", (self.kid_id,)).fetchone()
        self.assertIsNotNone(egg)
        self.assertEqual(heroes.pet_dict(self.conn, egg)["hatch_days"], 0)  # old days don't count
        self.conn.execute("UPDATE pets SET created=? WHERE id=?", ((date.today() - timedelta(days=6)).isoformat(), egg["id"]))
        # more INT days: INT is owned, so the next pick is the runner-up stat
        str_h = self.habit(aim=7, stat="STR", title="Push-ups")
        for i in range(7):
            d = date.today() - timedelta(days=i)
            self.tick(h["id"], d)
            if i == 0:
                self.tick(str_h["id"], d)
        hatched = self.conn.execute("SELECT * FROM pets WHERE id=?", (egg["id"],)).fetchone()
        self.assertEqual(hatched["line"], "pebblepup")
        # no extra egg until another pet grows up
        heroes.backfill_player_extras(self.conn)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM pets WHERE player_id=? AND stage='egg'", (self.kid_id,)).fetchone())

    def test_egg_cracks_into_a_shimmer_when_every_line_is_owned(self):
        self._hatch_first("INT")
        for line in ("pebblepup", "sproutle", "dustbunny", "moonmoth", "emberkit"):
            heroes.add_pet(self.conn, self.kid_id, line)
        self.conn.execute("UPDATE pets SET stage='grown', bond=60 WHERE player_id=? AND line='bookwyrm'", (self.kid_id,))
        heroes.maybe_new_egg(self.conn, self.kid_id)
        self.conn.execute("UPDATE pets SET created=? WHERE player_id=? AND stage='egg'",
                          ((date.today() - timedelta(days=6)).isoformat(), self.kid_id))
        h = self.habit(aim=7, stat="WIS", title="Meditate")
        for i in range(7):
            self.tick(h["id"], date.today() - timedelta(days=i))
        self.assertIsNone(self.conn.execute("SELECT 1 FROM pets WHERE player_id=? AND stage='egg'", (self.kid_id,)).fetchone())
        self.assertEqual(self.player()["shimmers"], 1)
        pet = self.conn.execute("SELECT * FROM pets WHERE player_id=? AND line='bookwyrm'", (self.kid_id,)).fetchone()
        out = heroes.shimmer_pet(self.conn, {"pet_id": pet["id"]}, self.player())
        self.assertNotEqual(out["color"], petrules.line_color("bookwyrm"))
        self.assertEqual(self.player()["shimmers"], 0)
        with self.assertRaises(ValueError):
            heroes.shimmer_pet(self.conn, {"pet_id": pet["id"]}, self.player())
        # the cracked egg still counts, so no surprise extra egg
        heroes.maybe_new_egg(self.conn, self.kid_id)
        self.assertIsNone(self.conn.execute("SELECT 1 FROM pets WHERE player_id=? AND stage='egg'", (self.kid_id,)).fetchone())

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
