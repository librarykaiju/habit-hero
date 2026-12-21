"""Hero rooms: starter furniture, furniture shop, placement and room payload."""

import json

import loot

W = H = 24
FURNITURE_SLOTS = ("bed", "desk", "rug", "window", "wall", "corner")
SPOTS = ("bed", "desk", "rug", "window", "wall1", "wall2", "corner")
RARITY_PRICES = {"common": 20, "uncommon": 40, "rare": 80, "epic": 150, "legendary": 300}
DEFAULT_WALLPAPER = "#fbf3e6"
DEFAULT_FLOOR = "#e8d8bf"
FURNITURE_DROP_CHANCE = 0.03
HEX_COLOR = __import__("re").compile(r"^#[0-9a-fA-F]{6}$")


# ---------------------------------------------------------------------------
# 24x24 furniture art helpers
# ---------------------------------------------------------------------------


def _put(c, x, y, p):
    if 0 <= x < W and 0 <= y < H:
        c[(x, y)] = p


def _rect(c, x0, y0, x1, y1, p):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            _put(c, x, y, p)


def _both(c, x0, y0, x1, y1, p):
    _rect(c, x0, y0, x1, y1, p)
    _rect(c, W - 1 - x1, y0, W - 1 - x0, y1, p)


def _ellipse(c, cx, cy, rx, ry, p):
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                _put(c, x, y, p)


def _paint(c, pts, p):
    for x, y in pts:
        if (x, y) in c:
            c[(x, y)] = p


def _cells(c):
    return [[x, y, p] for (x, y), p in sorted(c.items(), key=lambda kv: (kv[0][1], kv[0][0]))]


def _star(c, cx, cy, p, s=2):
    for d in range(-s, s + 1):
        _put(c, cx + d, cy, p)
        _put(c, cx, cy + d, p)
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        _put(c, cx + dx, cy + dy, p)


def _bed_cells(color, accent, starry=False):
    c = {}
    _rect(c, 2, 6, 4, 20, "a")
    _rect(c, 20, 9, 21, 20, "a")
    _rect(c, 4, 15, 21, 19, "a")
    _paint(c, [(4, 19), (20, 19), (21, 19), (21, 18)], "d")
    _rect(c, 5, 13, 20, 15, "w")
    _paint(c, [(5, 15), (20, 15)], "l")
    _rect(c, 11, 13, 20, 18, "m")
    _paint(c, [(12, 16), (15, 17), (18, 16), (13, 18), (17, 18)], "d")
    _paint(c, [(12, 13), (13, 13), (14, 13), (15, 13)], "l")
    _rect(c, 6, 11, 10, 13, "w")
    _paint(c, [(6, 13), (7, 13), (8, 13), (9, 13), (10, 13)], "l")
    _paint(c, [(6, 11), (7, 11), (8, 11)], "l")
    if starry:
        _star(c, 13, 15, "a", 1)
        _star(c, 17, 16, "a", 1)
        _put(c, 15, 14, "w")
        _put(c, 19, 14, "w")
        _put(c, 12, 17, "w")
    return _cells(c)


def _rug_cells(color, accent, star=False):
    c = {}
    _ellipse(c, 12, 12, 10.5, 6.5, "m")
    inside = set(c)
    for x, y in list(inside):
        if any((x + dx, y + dy) not in inside for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            c[(x, y)] = "d"
    _ellipse(c, 12, 12, 7.5, 4.4, "a")
    _ellipse(c, 12, 12, 5.5, 3.0, "m")
    if star:
        _star(c, 12, 12, "a", 2)
    else:
        _ellipse(c, 12, 12, 2.0, 1.2, "a")
    _paint(c, [(4, 9), (5, 8), (6, 7), (7, 7)], "l")
    return _cells(c)


def _desk_cells():
    c = {}
    _rect(c, 2, 8, 21, 10, "m")
    _paint(c, [(2, 8), (3, 8), (4, 8), (5, 8), (6, 8), (7, 8), (8, 8), (9, 8), (10, 8), (11, 8)], "l")
    _paint(c, [(12, 10), (13, 10), (20, 10), (21, 10), (21, 9)], "d")
    _rect(c, 4, 11, 19, 17, "m")
    _paint(c, [(4, 17), (19, 17), (19, 16)], "d")
    for y in range(11, 17):
        _put(c, 11, y, "d")
        _put(c, 12, y, "d")
    _put(c, 7, 14, "a")
    _put(c, 8, 14, "a")
    _put(c, 15, 14, "a")
    _put(c, 16, 14, "a")
    _rect(c, 4, 18, 5, 22, "m")
    _rect(c, 18, 18, 19, 22, "m")
    _paint(c, [(5, 22), (19, 22), (19, 21), (5, 21)], "d")
    _rect(c, 13, 5, 17, 7, "a")
    _paint(c, [(13, 5), (14, 5), (15, 5), (16, 5)], "w")
    _paint(c, [(13, 7), (14, 7), (15, 7), (16, 7), (17, 7)], "m")
    return _cells(c)


def _window_cells():
    c = {}
    _rect(c, 3, 2, 20, 21, "m")
    _paint(c, [(3, 2), (4, 2), (5, 2), (6, 2), (7, 2), (8, 2), (3, 3), (3, 4), (3, 5)], "l")
    _paint(c, [(20, 21), (19, 21), (18, 21), (17, 21), (20, 20), (20, 19)], "d")
    _rect(c, 5, 4, 18, 19, "a")
    _rect(c, 11, 4, 12, 19, "m")
    _rect(c, 5, 11, 18, 12, "m")
    _rect(c, 6, 6, 8, 6, "w")
    _rect(c, 7, 5, 8, 5, "w")
    _rect(c, 14, 15, 16, 15, "w")
    _rect(c, 15, 14, 16, 14, "w")
    _rect(c, 1, 22, 22, 22, "m")
    _paint(c, [(1, 22), (2, 22), (3, 22)], "l")
    _paint(c, [(20, 22), (21, 22), (22, 22)], "d")
    return _cells(c)


def _moon_window_cells():
    c = {}
    _rect(c, 3, 2, 20, 21, "m")
    _paint(c, [(3, 2), (4, 2), (5, 2), (6, 2), (7, 2), (8, 2), (3, 3), (3, 4), (3, 5)], "l")
    _paint(c, [(20, 21), (19, 21), (18, 21), (17, 21), (20, 20), (20, 19)], "d")
    _rect(c, 5, 4, 18, 19, "l")
    _rect(c, 11, 4, 12, 19, "m")
    _rect(c, 5, 11, 18, 12, "m")
    _ellipse(c, 15.0, 9.0, 2.4, 2.4, "a")
    _ellipse(c, 16.0, 8.4, 1.8, 1.8, "l")
    for x, y in ((7, 6), (8, 14), (6, 16), (16, 15), (17, 5)):
        _put(c, x, y, "w")
    _rect(c, 1, 22, 22, 22, "m")
    _paint(c, [(1, 22), (2, 22), (3, 22)], "l")
    _paint(c, [(20, 22), (21, 22), (22, 22)], "d")
    return _cells(c)


def _framed_picture_cells():
    c = {}
    _rect(c, 3, 2, 20, 21, "m")
    _paint(c, [(3, 2), (4, 2), (5, 2), (6, 2), (3, 3), (3, 4)], "l")
    _paint(c, [(20, 21), (19, 21), (18, 21), (20, 20), (20, 19)], "d")
    _rect(c, 5, 4, 18, 19, "w")
    _rect(c, 14, 6, 16, 8, "a")
    _rect(c, 5, 15, 18, 19, "a")
    _paint(c, [(5, 15), (6, 15), (7, 14), (8, 14), (9, 15), (10, 15), (11, 15), (15, 14),
               (16, 14), (17, 15), (18, 15)], "m")
    _paint(c, [(6, 16), (7, 16), (8, 16), (9, 16), (10, 16)], "l")
    return _cells(c)


def _banner_cells():
    c = {}
    _rect(c, 1, 3, 22, 3, "d")
    for x0, p in ((0, "m"), (5, "a"), (10, "m"), (15, "a"), (20, "m")):
        _rect(c, x0, 4, x0 + 3, 10, p)
        _rect(c, x0 + 1, 11, x0 + 2, 12, p)
        if p == "m":
            _paint(c, [(x0, 4), (x0 + 1, 4)], "l")
            _paint(c, [(x0 + 3, 9), (x0 + 3, 10)], "d")
    return _cells(c)


def _clock_cells():
    c = {}
    _ellipse(c, 12, 11, 9, 9, "m")
    _paint(c, [(5, 5), (6, 4), (7, 3), (8, 3), (9, 3)], "l")
    _paint(c, [(17, 17), (18, 16), (19, 15), (18, 18), (17, 19), (16, 19)], "d")
    _ellipse(c, 12, 11, 7, 7, "a")
    _rect(c, 12, 6, 12, 11, "d")
    _rect(c, 12, 11, 16, 11, "d")
    _put(c, 12, 11, "m")
    for x, y in ((12, 5), (12, 17), (6, 11), (18, 11)):
        _put(c, x, y, "d")
    return _cells(c)


def _star_poster_cells():
    c = {}
    _rect(c, 4, 2, 19, 21, "m")
    _paint(c, [(4, 2), (5, 2), (6, 2), (4, 3), (4, 4)], "l")
    _paint(c, [(19, 21), (18, 21), (17, 21), (19, 20), (19, 19)], "d")
    _rect(c, 6, 4, 17, 19, "l")
    _star(c, 12, 11, "a", 4)
    _paint(c, [(8, 6), (9, 6), (8, 7), (15, 15), (16, 15)], "w")
    _rect(c, 8, 17, 15, 17, "m")
    return _cells(c)


def _mirror_cells():
    c = {}
    _ellipse(c, 12, 11, 8, 9, "m")
    _ellipse(c, 12, 11, 6, 7, "a")
    _paint(c, [(7, 6), (8, 5), (9, 5), (7, 7)], "w")
    _paint(c, [(9, 13), (8, 12), (10, 5)], "l")
    _paint(c, [(16, 16), (17, 15), (18, 13)], "d")
    _rect(c, 11, 20, 12, 22, "m")
    _put(c, 12, 22, "d")
    return _cells(c)


def _potted_plant_cells():
    c = {}
    _rect(c, 7, 13, 16, 14, "a")
    _rect(c, 8, 15, 15, 18, "a")
    _rect(c, 9, 19, 14, 21, "a")
    _paint(c, [(7, 13), (8, 13)], "w")
    _paint(c, [(14, 21), (15, 18), (16, 14)], "d")
    _ellipse(c, 12, 6, 5, 4, "m")
    _ellipse(c, 6, 9, 3, 2.5, "m")
    _ellipse(c, 18, 9, 3, 2.5, "m")
    _ellipse(c, 10, 11, 2.5, 2.2, "m")
    _ellipse(c, 14, 11, 2.5, 2.2, "m")
    _paint(c, [(9, 3), (10, 2), (11, 2), (12, 2), (13, 3), (8, 5), (4, 8), (5, 8), (3, 9)], "l")
    _paint(c, [(15, 8), (16, 9), (17, 9), (19, 10), (14, 12), (11, 12), (15, 6), (16, 5)], "d")
    _rect(c, 11, 11, 12, 13, "d")
    return _cells(c)


def _floor_lamp_cells():
    c = {}
    _ellipse(c, 12, 21, 5, 2, "a")
    _rect(c, 11, 10, 12, 20, "a")
    _paint(c, [(12, 10), (12, 11), (12, 12), (12, 13), (12, 14), (12, 15), (12, 16), (12, 17), (12, 18), (12, 19), (12, 20)], "d")
    _rect(c, 10, 3, 13, 3, "m")
    _rect(c, 9, 4, 14, 4, "m")
    _rect(c, 8, 5, 15, 6, "m")
    _rect(c, 7, 7, 16, 9, "m")
    _paint(c, [(10, 3), (9, 4), (8, 5), (7, 7), (7, 8), (8, 6)], "l")
    _paint(c, [(15, 6), (16, 7), (16, 8), (16, 9), (15, 9), (14, 9)], "d")
    _rect(c, 8, 10, 15, 10, "a")
    return _cells(c)


def _small_tree_cells():
    c = {}
    _rect(c, 8, 18, 15, 21, "a")
    _paint(c, [(8, 18), (9, 18)], "w")
    _paint(c, [(14, 21), (15, 19)], "d")
    _rect(c, 11, 13, 12, 18, "a")
    _paint(c, [(12, 13), (12, 14), (12, 15), (12, 16), (12, 17)], "d")
    _ellipse(c, 12, 7, 8, 6, "m")
    _ellipse(c, 6, 10, 3, 3, "m")
    _ellipse(c, 18, 10, 3, 3, "m")
    _ellipse(c, 12, 11, 5, 2.5, "m")
    _paint(c, [(8, 3), (9, 2), (10, 2), (11, 2), (12, 2), (13, 3), (7, 5), (8, 4), (5, 8), (4, 9)], "l")
    _paint(c, [(15, 9), (16, 10), (17, 10), (19, 11), (14, 12), (13, 12), (16, 7), (15, 4)], "d")
    return _cells(c)


STARTER_FURNITURE = [
    {"name": "Cozy Bed", "slot": "bed", "rarity": "common", "price": 15, "color": "#7692f9", "accent": "#a8743e",
     "pixels": _bed_cells("#7692f9", "#a8743e")},
    {"name": "Starry Bed", "slot": "bed", "rarity": "rare", "price": 60, "color": "#5d5878", "accent": "#f9c076",
     "pixels": _bed_cells("#5d5878", "#f9c076", starry=True)},
    {"name": "Oak Desk", "slot": "desk", "rarity": "common", "price": 20, "color": "#a8743e", "accent": "#e9b82f",
     "pixels": _desk_cells()},
    {"name": "Round Rug", "slot": "rug", "rarity": "common", "price": 10, "color": "#f99176", "accent": "#f9c076",
     "pixels": _rug_cells("#f99176", "#f9c076")},
    {"name": "Star Rug", "slot": "rug", "rarity": "uncommon", "price": 30, "color": "#7692f9", "accent": "#f9c076",
     "pixels": _rug_cells("#7692f9", "#f9c076", star=True)},
    {"name": "Sunny Window", "slot": "window", "rarity": "common", "price": 15, "color": "#fffcf6", "accent": "#76d4f9",
     "pixels": _window_cells()},
    {"name": "Moon Window", "slot": "window", "rarity": "rare", "price": 60, "color": "#3a3a5c", "accent": "#f9c076",
     "pixels": _moon_window_cells()},
    {"name": "Framed Picture", "slot": "wall", "rarity": "common", "price": 10, "color": "#8f5a2f", "accent": "#f9c076",
     "pixels": _framed_picture_cells()},
    {"name": "Pennant Banner", "slot": "wall", "rarity": "common", "price": 12, "color": "#f976e4", "accent": "#76e9f9",
     "pixels": _banner_cells()},
    {"name": "Wall Clock", "slot": "wall", "rarity": "common", "price": 15, "color": "#8f5a2f", "accent": "#fffcf6",
     "pixels": _clock_cells()},
    {"name": "Star Poster", "slot": "wall", "rarity": "uncommon", "price": 25, "color": "#7692f9", "accent": "#f9c076",
     "pixels": _star_poster_cells()},
    {"name": "Wall Mirror", "slot": "wall", "rarity": "uncommon", "price": 30, "color": "#e9b82f", "accent": "#86dcef",
     "pixels": _mirror_cells()},
    {"name": "Potted Plant", "slot": "corner", "rarity": "common", "price": 15, "color": "#4caf6a", "accent": "#c06a3a",
     "pixels": _potted_plant_cells()},
    {"name": "Floor Lamp", "slot": "corner", "rarity": "common", "price": 20, "color": "#f9c076", "accent": "#5d5878",
     "pixels": _floor_lamp_cells()},
    {"name": "Small Tree", "slot": "corner", "rarity": "uncommon", "price": 30, "color": "#4caf6a", "accent": "#a8743e",
     "pixels": _small_tree_cells()},
]


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------


def _clean_pixels(raw) -> str:
    if not isinstance(raw, list) or not raw:
        raise ValueError("Draw the furniture first")
    if len(raw) > W * H:
        raise ValueError("Too many pixels")
    seen = {}
    for cell in raw:
        if not (isinstance(cell, list) and len(cell) == 3):
            raise ValueError("Bad pixel")
        x, y, paint = cell
        if not (isinstance(x, int) and isinstance(y, int) and 0 <= x < W and 0 <= y < H and paint in "mldakw"):
            raise ValueError("Bad pixel")
        seen[(x, y)] = paint
    return json.dumps([[x, y, c] for (x, y), c in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0]))])


def furniture_dict(row) -> dict:
    d = dict(row)
    d["key"] = f"furn:{row['id']}"
    d["shape"] = "custom"
    d["pixels"] = json.loads(row["pixels"]) if isinstance(row["pixels"], str) else row["pixels"]
    return d


def ensure_starter_furniture(conn):
    """Seed the official starter furniture pieces once."""
    n = "2026-12-21T00:00:00"
    for item in STARTER_FURNITURE:
        if conn.execute("SELECT 1 FROM custom_furniture WHERE lower(name)=lower(?)", (item["name"],)).fetchone():
            continue
        conn.execute(
            """INSERT INTO custom_furniture (name, slot, rarity, price, color, accent, pixels,
                                             official, artist, license, credit_url, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, 'Habit Hero', 'CC-BY-4.0', NULL, ?, ?)""",
            (item["name"], item["slot"], item["rarity"], item["price"], item["color"], item["accent"],
             json.dumps(item["pixels"]), n, n),
        )


def save_custom_furniture(conn, data: dict, by_player, official: bool = False,
                          artist: str | None = None, license: str | None = None,
                          credit_url: str | None = None) -> dict:
    import heroes

    heroes.assert_gm_scope(conn, by_player, None)
    name = (data.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give the furniture a name")
    slot = data.get("slot")
    if slot not in FURNITURE_SLOTS:
        raise ValueError("Pick where it goes in the room")
    rarity = data.get("rarity") or "common"
    if rarity not in loot.RARITIES:
        raise ValueError("Unknown rarity")
    color = data.get("color") or "#8f5a2f"
    accent = data.get("accent") or "#f9c076"
    if not (HEX_COLOR.match(color) and HEX_COLOR.match(accent)):
        raise ValueError("Colors must look like #a1b2c3")
    try:
        price = int(data.get("price")) if data.get("price") not in (None, "") else RARITY_PRICES.get(rarity, 20)
    except (TypeError, ValueError):
        price = RARITY_PRICES.get(rarity, 20)
    if price < 0:
        raise ValueError("Price cannot be negative")
    pixels = _clean_pixels(data.get("pixels"))
    n = heroes.now_iso()
    item_id = data.get("id")
    if item_id:
        item_id = int(item_id)
        old = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (item_id,)).fetchone()
        if not old:
            raise ValueError("Furniture not found")
        if old["official"] and not official:
            raise ValueError("Official designs can't be edited. Copy it as a new design instead.")
        conn.execute(
            """UPDATE custom_furniture SET name=?, slot=?, rarity=?, price=?, color=?, accent=?, pixels=?, updated=?
               WHERE id=?""", (name, slot, rarity, price, color, accent, pixels, n, item_id),
        )
        conn.execute(
            "UPDATE player_furniture SET updated=? WHERE furniture_id=?", (n, item_id)
        )
    else:
        item_id = conn.execute(
            """INSERT INTO custom_furniture (name, slot, rarity, price, color, accent, pixels,
                                             official, artist, license, credit_url, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, slot, rarity, price, color, accent, pixels,
             1 if official else 0,
             (artist or data.get("artist") or ("Habit Hero" if official else None)) if official else None,
             (license or data.get("license") or ("CC-BY-4.0" if official else None)) if official else None,
             (credit_url or data.get("credit_url")) if official else None,
             n, n),
        ).lastrowid
    return furniture_dict(conn.execute("SELECT * FROM custom_furniture WHERE id=?", (item_id,)).fetchone())


def delete_custom_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    heroes.assert_gm_scope(conn, by_player, None)
    item_id = int(data.get("id") or data.get("furniture_id"))
    row = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (item_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    if row["official"]:
        raise ValueError("Official designs can't be deleted")
    owned = conn.execute("SELECT COUNT(*) AS c FROM player_furniture WHERE furniture_id=?", (item_id,)).fetchone()["c"]
    if owned:
        raise ValueError("Heroes own this piece, so it can't be deleted")
    conn.execute("DELETE FROM custom_furniture WHERE id=?", (item_id,))
    return {"deleted": item_id}


def _assert_owner_or_gm(conn, by_player, player_id: int):
    if by_player["id"] == player_id:
        return
    import heroes
    target = conn.execute("SELECT party_id FROM players WHERE id=?", (player_id,)).fetchone()
    if not target:
        raise ValueError("Player not found")
    heroes.assert_gm_scope(conn, by_player, target["party_id"])


def get_room(conn, player_id: int) -> dict:
    row = conn.execute("SELECT * FROM rooms WHERE player_id=?", (player_id,)).fetchone()
    if row:
        return {"player_id": player_id, "wallpaper": row["wallpaper"], "floor": row["floor"]}
    return {"player_id": player_id, "wallpaper": DEFAULT_WALLPAPER, "floor": DEFAULT_FLOOR}


def set_room_colors(conn, data: dict, by_player) -> dict:
    import heroes

    player_id = int(data.get("player_id") or by_player["id"])
    _assert_owner_or_gm(conn, by_player, player_id)
    current = get_room(conn, player_id)
    wallpaper = data.get("wallpaper") or current["wallpaper"]
    floor = data.get("floor") or current["floor"]
    if not (HEX_COLOR.match(wallpaper) and HEX_COLOR.match(floor)):
        raise ValueError("Colors must look like #a1b2c3")
    conn.execute(
        """INSERT INTO rooms (player_id, wallpaper, floor, updated) VALUES (?, ?, ?, ?)
           ON CONFLICT(player_id) DO UPDATE SET wallpaper=?, floor=?, updated=?""",
        (player_id, wallpaper, floor, heroes.now_iso(), wallpaper, floor, heroes.now_iso()),
    )
    return get_room(conn, player_id)


def buy_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    furniture_id = int(data["furniture_id"])
    player_id = int(data.get("player_id") or by_player["id"])
    _assert_owner_or_gm(conn, by_player, player_id)
    item = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (furniture_id,)).fetchone()
    if not item:
        raise ValueError("Furniture not found")
    if conn.execute("SELECT 1 FROM player_furniture WHERE player_id=? AND furniture_id=?",
                    (player_id, furniture_id)).fetchone():
        raise ValueError("You already own this piece")
    player = conn.execute("SELECT gold, party_id FROM players WHERE id=?", (player_id,)).fetchone()
    if not player:
        raise ValueError("Player not found")
    if (player["gold"] or 0) < item["price"]:
        raise ValueError("Not enough gold")
    n = heroes.now_iso()
    lid = heroes.add_ledger(
        conn, "furniture", furniture_id, player_id, player["party_id"], 0, -item["price"],
        heroes.date.today(), by_player["name"], note=f"Bought {item['name']}",
    )
    cur = conn.execute(
        """INSERT INTO player_furniture (player_id, furniture_id, spot, source, ledger_id, created, updated)
           VALUES (?, ?, NULL, 'shop', ?, ?, ?)""",
        (player_id, furniture_id, lid, n, n),
    )
    return {"ledger_id": lid, "owned_id": cur.lastrowid}


def place_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    owned_id = int(data["owned_id"])
    row = conn.execute("SELECT * FROM player_furniture WHERE id=?", (owned_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    _assert_owner_or_gm(conn, by_player, row["player_id"])
    item = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (row["furniture_id"],)).fetchone()
    spot = data.get("spot")
    if spot not in SPOTS:
        raise ValueError("Unknown room spot")
    if item["slot"] == "wall":
        if spot not in ("wall1", "wall2"):
            raise ValueError("Wall pieces go on a wall spot")
    elif spot != item["slot"]:
        raise ValueError("That piece goes in the " + item["slot"] + " spot")
    # one piece per spot: the old one goes back to storage
    conn.execute("UPDATE player_furniture SET spot=NULL, updated=? WHERE player_id=? AND spot=? AND id IS NOT ?",
                 (heroes.now_iso(), row["player_id"], spot, owned_id))
    conn.execute("UPDATE player_furniture SET spot=?, updated=? WHERE id=?", (spot, heroes.now_iso(), owned_id))
    return {"owned_id": owned_id, "spot": spot}


def remove_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    owned_id = int(data["owned_id"])
    row = conn.execute("SELECT * FROM player_furniture WHERE id=?", (owned_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    _assert_owner_or_gm(conn, by_player, row["player_id"])
    conn.execute("UPDATE player_furniture SET spot=NULL, updated=? WHERE id=?", (heroes.now_iso(), owned_id))
    return {"owned_id": owned_id, "spot": None}


def give_furniture(conn, player_id: int, furniture_id: int, source: str = "loot",
                   ledger_id: int | None = None) -> int | None:
    """Give a hero a furniture piece. Returns the owned row id, or None if owned."""
    if conn.execute("SELECT 1 FROM player_furniture WHERE player_id=? AND furniture_id=?",
                    (player_id, furniture_id)).fetchone():
        return None
    n = "2026-12-21T00:00:01"
    cur = conn.execute(
        """INSERT INTO player_furniture (player_id, furniture_id, spot, source, ledger_id, created, updated)
           VALUES (?, ?, NULL, ?, ?, ?, ?)""",
        (player_id, furniture_id, source, ledger_id, n, n),
    )
    return cur.lastrowid


def roll_furniture_drop(conn, rng, player_id: int, ledger_id: int) -> dict | None:
    """A small chance to drop an unowned official furniture piece."""
    if rng.random() >= FURNITURE_DROP_CHANCE:
        return None
    owned = {r["furniture_id"] for r in conn.execute(
        "SELECT furniture_id FROM player_furniture WHERE player_id=?", (player_id,))}
    pool = [r for r in conn.execute(
        "SELECT * FROM custom_furniture WHERE official=1 ORDER BY id") if r["id"] not in owned]
    if not pool:
        return None
    pick = rng.choice(pool)
    owned_id = give_furniture(conn, player_id, pick["id"], "loot", ledger_id)
    if owned_id is None:
        return None
    return {"owned_id": owned_id, "item": furniture_dict(pick)}


def room_payload(conn, player_ids) -> dict:
    furniture = [furniture_dict(r) for r in conn.execute("SELECT * FROM custom_furniture ORDER BY name")]
    fmap = {f["id"]: f for f in furniture}
    owned = []
    if player_ids:
        marks = ",".join("?" for _ in player_ids)
        for r in conn.execute(
            f"SELECT * FROM player_furniture WHERE player_id IN ({marks}) ORDER BY id", tuple(player_ids)
        ):
            f = fmap.get(r["furniture_id"])
            if not f:
                continue
            owned.append({
                "id": r["id"], "player_id": r["player_id"], "furniture_id": r["furniture_id"],
                "spot": r["spot"], "source": r["source"],
                "name": f["name"], "slot": f["slot"], "rarity": f["rarity"], "price": f["price"],
                "color": f["color"], "accent": f["accent"], "pixels": f["pixels"],
                "official": f["official"], "artist": f.get("artist"), "license": f.get("license"),
            })
    rooms = [get_room(conn, pid) for pid in player_ids]
    return {"furniture": furniture, "player_furniture": owned, "rooms": rooms}
