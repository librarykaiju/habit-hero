"""Every player can use the Workshop; only game masters manage other people's designs."""
import sqlite3
import unittest

import heroes
import rooms
from test_loot_pets import EngineCase

PIX = [[10, 10, "m"], [11, 10, "a"]]
LOOK = {"kind": "hair", "name": "Spikes", "data": {"front": [[10, 4, "h"]], "back": []}}


class TestWorkshopForEveryone(EngineCase):
    def setUp(self):
        super().setUp()
        n = heroes.now_iso()
        self.sib_id = self.conn.execute(
            "INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) VALUES ('Sib', ?, 0, 1, ?, ?)",
            (self.party, n, n)).lastrowid

    def furn_slot(self):
        return next(iter(rooms.FURNITURE_TYPES))

    def test_kid_draws_and_manages_own_gear(self):
        item = heroes.save_custom_item(self.conn, {"name": "Cape", "slot": "back", "pixels": PIX, "party_id": None}, self.player())
        self.assertEqual(item["created_by"], self.kid_id)
        self.assertEqual(item["party_id"], self.party)  # kept in the kid's own game
        item = heroes.save_custom_item(self.conn, {"id": item["id"], "name": "Red cape", "slot": "back", "pixels": PIX}, self.player())
        self.assertEqual(item["name"], "Red cape")
        with self.assertRaises(PermissionError):
            heroes.save_custom_item(self.conn, {"id": item["id"], "name": "Mine now", "slot": "back", "pixels": PIX}, self.player(self.sib_id))
        with self.assertRaises(PermissionError):
            heroes.delete_custom_item(self.conn, {"id": item["id"]}, self.player(self.sib_id))
        heroes.save_custom_item(self.conn, {"id": item["id"], "name": "GM cape", "slot": "back", "pixels": PIX}, self.gm)
        heroes.delete_custom_item(self.conn, {"id": item["id"]}, self.player())

    def test_kid_cannot_touch_gm_designs(self):
        item = heroes.save_custom_item(self.conn, {"name": "Crown", "slot": "head", "pixels": PIX}, self.gm)
        with self.assertRaises(PermissionError):
            heroes.delete_custom_item(self.conn, {"id": item["id"]}, self.player())
        look = heroes.save_custom_look(self.conn, dict(LOOK), self.gm)
        with self.assertRaises(PermissionError):
            heroes.delete_custom_look(self.conn, {"id": look["id"]}, self.player())

    def test_kid_looks(self):
        look = heroes.save_custom_look(self.conn, dict(LOOK), self.player())
        self.assertEqual(look["created_by"], self.kid_id)
        with self.assertRaises(PermissionError):
            heroes.save_custom_look(self.conn, dict(LOOK, id=look["id"]), self.player(self.sib_id))
        heroes.delete_custom_look(self.conn, {"id": look["id"]}, self.player())

    def test_kid_furniture_uses_default_price(self):
        slot = self.furn_slot()
        t = rooms.FURNITURE_TYPES[slot]
        pix = [[0, t["overhang"], "m"]]
        f = rooms.save_custom_furniture(self.conn, {"name": "Stool", "slot": slot, "rarity": "common", "price": 0, "pixels": pix}, self.player())
        self.assertEqual(f["price"], rooms.RARITY_PRICES["common"])
        self.assertEqual(f["created_by"], self.kid_id)
        with self.assertRaises(PermissionError):
            rooms.delete_custom_furniture(self.conn, {"id": f["id"]}, self.player(self.sib_id))
        g = rooms.save_custom_furniture(self.conn, {"id": f["id"], "name": "Stool", "slot": slot, "rarity": "common", "price": 3, "pixels": pix}, self.gm)
        self.assertEqual(g["price"], 3)
        g = rooms.save_custom_furniture(self.conn, {"id": f["id"], "name": "Tall stool", "slot": slot, "rarity": "common", "price": 0, "pixels": pix}, self.player())
        self.assertEqual(g["price"], 3)  # a kid's edit keeps the GM's price
        rooms.delete_custom_furniture(self.conn, {"id": f["id"]}, self.player())

    def test_giving_items_stays_gm_only(self):
        item = heroes.save_custom_item(self.conn, {"name": "Cape", "slot": "back", "pixels": PIX}, self.player())
        with self.assertRaises(PermissionError):
            heroes.give_item(self.conn, {"item_key": item["key"], "player_id": self.kid_id}, self.player())


if __name__ == "__main__":
    unittest.main()
