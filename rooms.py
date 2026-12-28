"""Hero rooms: starter furniture, furniture shop, placement and room payload.

The room art rules are in docs/ROOM-ART-RULES.md. 1 tile = 16 x 16 art pixels,
the room is 13 tiles wide with 4 wall rows + 6 floor rows, and each piece is
drawn on a canvas sized to its footprint plus an overhang for tall floor pieces.
"""

import json
import math

import loot

TILE = 16
GRID_COLS = 13
WALL_ROWS = 4
FLOOR_ROWS = 6
ROOM_W = GRID_COLS * TILE                 # 208 art px
FLOOR_Y = WALL_ROWS * TILE                # 64 art px
ROOM_H = (WALL_ROWS + FLOOR_ROWS) * TILE  # 160 art px
OLD_W = OLD_H = 24                        # legacy 24 x 24 Workshop canvas

# slot -> footprint (tiles), overhang (art px)
FURNITURE_TYPES = {
    "bed": {"label": "Bed", "fw": 3, "fh": 3, "overhang": 16},
    "desk": {"label": "Desk or other wide piece", "fw": 3, "fh": 1, "overhang": 24},
    "bookshelf": {"label": "Bookshelf, chair or chest", "fw": 2, "fh": 1, "overhang": 32},
    "plant": {"label": "Plant, lamp or small table", "fw": 1, "fh": 1, "overhang": 16},
    "tree": {"label": "Small tree or tall clock", "fw": 1, "fh": 1, "overhang": 32},
    "rug": {"label": "Big rug", "fw": 4, "fh": 2, "overhang": 0},
    "rug_small": {"label": "Small rug", "fw": 2, "fh": 1, "overhang": 0},
    "window": {"label": "Window", "fw": 2, "fh": 2, "overhang": 0},
    "picture": {"label": "Picture, clock or poster", "fw": 1, "fh": 1, "overhang": 0},
    "banner": {"label": "Banner, map or shelf", "fw": 2, "fh": 1, "overhang": 0},
}
FURNITURE_SLOTS = tuple(FURNITURE_TYPES.keys())
WALL_SLOTS = ("window", "picture", "banner")
RUG_SLOTS = ("rug", "rug_small")
FOOTPRINTS = {slot: (t["fw"], t["fh"]) for slot, t in FURNITURE_TYPES.items()}
OVERHANGS = {slot: t["overhang"] for slot, t in FURNITURE_TYPES.items()}

# Where furniture placed in the old fixed spots lands after migrating to free placement.
LEGACY_SPOT_COORDS = {
    "wall3": (0, 0), "wall1": (2, 0), "window": (5, 0), "wall2": (8, 0), "wall4": (11, 0),
    "corner": (0, 0), "bed": (2, 0), "desk": (8, 0),
    "rug": (3, 3), "rug2": (7, 3), "corner2": (11, 5),
}
RARITY_PRICES = {"common": 20, "uncommon": 40, "rare": 80, "epic": 150, "legendary": 300}
DEFAULT_WALLPAPER = "#fbf3e6"
DEFAULT_FLOOR = "#f0e6d8"
FURNITURE_DROP_CHANCE = 0.03
HEX_COLOR = __import__("re").compile(r"^#[0-9a-fA-F]{6}$")


def footprint(slot: str):
    """Grid tiles (columns, rows) occupied by a furniture slot."""
    return FOOTPRINTS.get(slot, (1, 1))


def overhang(slot: str) -> int:
    """Art pixels a floor piece's canvas rises above its footprint."""
    return OVERHANGS.get(slot, 0)


def canvas_size(slot: str):
    fw, fh = footprint(slot)
    return fw * TILE, fh * TILE + overhang(slot)


def is_wall(slot: str) -> bool:
    return slot in WALL_SLOTS


def is_rug(slot: str) -> bool:
    return slot in RUG_SLOTS


def zone_rows(slot: str) -> int:
    return WALL_ROWS if is_wall(slot) else FLOOR_ROWS


# ---------------------------------------------------------------------------
# 16px-tile furniture art helpers
# ---------------------------------------------------------------------------


class _Art:
    """A small pixel canvas using the furniture paints: m l d a b e k w."""

    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.cells = {}

    def put(self, x, y, p):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.cells[(x, y)] = p

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.cells.get((x, y))
        return None

    def rect(self, x0, y0, x1, y1, p):
        xa, xb = sorted((x0, x1))
        ya, yb = sorted((y0, y1))
        for y in range(ya, yb + 1):
            for x in range(xa, xb + 1):
                self.put(x, y, p)

    def ellipse(self, cx, cy, rx, ry, p):
        for y in range(self.h):
            for x in range(self.w):
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    self.put(x, y, p)

    def star(self, cx, cy, p, s=2):
        for d in range(-s, s + 1):
            self.put(cx + d, cy, p)
            self.put(cx, cy + d, p)
        if s >= 2:
            for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
                self.put(cx + dx, cy + dy, p)

    def cells_list(self):
        return [[x, y, p] for (x, y), p in sorted(self.cells.items(), key=lambda kv: (kv[0][1], kv[0][0]))]


def _span_set(spans):
    return {(x, y) for y, x0, x1 in spans for x in range(x0, x1 + 1)}


def _paint_shape(art, inside, fill, light, outline, shade=None):
    for x, y in inside:
        edge = any((x + dx, y + dy) not in inside for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        art.put(x, y, outline if edge else fill)
    if light:
        for x, y in inside:
            if art.get(x, y) != fill:
                continue
            if (x, y - 1) not in inside or (x - 1, y) not in inside:
                art.put(x, y, light)
    if shade:
        for x, y in inside:
            if art.get(x, y) != fill:
                continue
            if (x, y + 1) not in inside or (x + 1, y) not in inside:
                art.put(x, y, shade)


def _blob(art, shapes, fill, light, outline):
    inside = set()
    for y in range(art.h):
        for x in range(art.w):
            for cx, cy, rx, ry in shapes:
                if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1:
                    inside.add((x, y))
                    break
    _paint_shape(art, inside, fill, light, outline)


def _draw_bed(art, starry=False):
    # 48 x 64: 3 tiles wide, 3 deep, 16 px of headboard rising into the wall.
    for x0 in (1, 43):
        art.rect(x0, 0, x0 + 3, 63, 'd')
        art.rect(x0 + 1, 1, x0 + 2, 62, 'a')
        art.put(x0 + 1, 1, 'w')
    art.rect(5, 2, 42, 20, 'd')
    art.rect(6, 3, 41, 19, 'a')
    art.rect(6, 3, 41, 4, 'w')
    art.rect(6, 5, 6, 19, 'w')
    for x in (14, 24, 34):
        art.rect(x, 7, x, 17, 'd')
    art.rect(5, 20, 42, 22, 'w')
    for x0 in (8, 25):
        art.rect(x0, 15, x0 + 14, 24, 'd')
        art.rect(x0 + 1, 16, x0 + 13, 23, 'w')
        art.rect(x0 + 1, 23, x0 + 13, 23, 'l')
        art.put(x0 + 4, 19, 'l')
        art.put(x0 + 5, 19, 'l')
    art.rect(5, 25, 42, 30, 'w')
    art.rect(5, 29, 42, 30, 'l')
    art.rect(5, 31, 42, 53, 'd')
    art.rect(6, 31, 41, 52, 'm')
    art.rect(6, 31, 41, 32, 'l')
    art.rect(6, 33, 6, 51, 'l')
    art.rect(41, 33, 41, 52, 'd')
    if starry:
        for x, y in ((13, 37), (24, 42), (34, 38), (17, 48), (31, 49)):
            art.put(x, y, 'w')
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                art.put(x + dx, y + dy, 'a')
    else:
        art.rect(6, 41, 41, 42, 'l')
        for x in range(9, 40, 6):
            art.put(x, 36, 'l')
            art.put(x + 3, 47, 'l')
    art.rect(1, 53, 46, 63, 'd')
    art.rect(2, 54, 45, 61, 'a')
    art.rect(2, 54, 45, 54, 'w')
    art.rect(8, 56, 39, 59, 'd')
    art.rect(9, 57, 38, 58, 'a')


def _draw_bookshelf(art):
    art.rect(2, 2, 29, 46, 'd')
    art.rect(3, 3, 28, 45, 'm')
    art.rect(3, 6, 3, 44, 'l')
    art.rect(0, 1, 31, 6, 'd')
    art.rect(1, 2, 30, 4, 'm')
    art.rect(2, 2, 29, 2, 'l')
    art.rect(1, 4, 30, 4, 'd')
    art.rect(2, 45, 5, 47, 'd')
    art.rect(3, 45, 4, 46, 'm')
    art.rect(26, 45, 29, 47, 'd')
    art.rect(27, 45, 28, 46, 'm')
    art.rect(5, 7, 26, 16, 'd')
    art.rect(5, 19, 26, 28, 'd')
    art.rect(5, 31, 26, 42, 'd')
    for sy in (17, 29, 42):
        art.rect(4, sy, 27, sy + 1, 'm')
        art.rect(4, sy, 27, sy, 'l')
        art.rect(4, sy + 1, 27, sy + 1, 'd')

    def books(x0, x1, base_y, heights, colors):
        x = x0
        i = 0
        while x + 1 <= x1:
            h = heights[i % len(heights)]
            c = colors[i % len(colors)]
            art.rect(x, base_y - h + 1, x + 1, base_y, c)
            art.put(x, base_y - h + 1, 'l')
            art.put(x + 1, base_y, 'd')
            if h >= 8:
                art.put(x, base_y - h // 2, 'w')
            x += 3
            i += 1
    books(6, 25, 16, [8, 6, 9, 7, 8, 6, 9], ['a', 'w', 'l', 'a', 'w', 'a', 'l'])
    books(6, 19, 28, [7, 9, 6, 8, 7, 9], ['w', 'a', 'l', 'w', 'a', 'w'])
    art.rect(21, 24, 26, 25, 'a')
    art.rect(21, 22, 26, 23, 'w')
    art.rect(22, 20, 25, 21, 'l')
    art.rect(21, 25, 26, 25, 'd')
    art.rect(21, 23, 26, 23, 'd')
    art.rect(22, 21, 25, 21, 'd')
    books(6, 25, 41, [8, 9, 7, 8, 6, 9, 7], ['a', 'l', 'w', 'a', 'w', 'l', 'a'])
    art.rect(3, 43, 28, 44, 'm')
    art.rect(3, 43, 28, 43, 'l')


def _draw_desk(art):
    art.rect(2, 5, 45, 13, 'd')
    art.rect(3, 6, 44, 12, 'm')
    art.rect(4, 6, 43, 8, 'l')
    art.rect(4, 9, 43, 11, 'm')
    art.rect(4, 12, 43, 12, 'd')
    art.rect(6, 2, 17, 7, 'd')
    art.rect(7, 3, 16, 6, 'a')
    art.rect(7, 6, 16, 6, 'w')
    art.rect(9, 3, 14, 3, 'l')
    art.rect(30, 3, 41, 8, 'd')
    art.rect(31, 4, 40, 7, 'w')
    art.rect(32, 5, 37, 5, 'l')
    art.rect(32, 6, 36, 6, 'l')
    art.put(39, 5, 'a')
    art.put(39, 6, 'd')
    art.put(38, 6, 'a')
    art.rect(4, 13, 43, 26, 'd')
    art.rect(5, 14, 42, 25, 'm')
    art.rect(5, 14, 42, 14, 'd')
    art.rect(5, 15, 5, 25, 'l')
    art.rect(42, 15, 42, 25, 'd')
    for x0, x1, kx in ((8, 21, 14), (26, 39, 32)):
        art.rect(x0, 16, x1, 24, 'd')
        art.rect(x0 + 1, 17, x1 - 1, 23, 'm')
        art.rect(x0 + 1, 17, x1 - 1, 17, 'l')
        art.rect(x0 + 1, 17, x0 + 1, 23, 'l')
        art.rect(x1 - 1, 18, x1 - 1, 23, 'd')
        art.rect(x0 + 1, 23, x1 - 1, 23, 'd')
        art.rect(kx, 19, kx + 1, 20, 'a')
        art.put(kx, 19, 'w')
    for x0 in (6, 37):
        art.rect(x0 - 1, 26, x0 + 4, 39, 'd')
        art.rect(x0, 27, x0 + 3, 38, 'm')
        art.rect(x0, 27, x0, 37, 'l')
        art.rect(x0 + 3, 28, x0 + 3, 38, 'd')
        art.rect(x0 - 1, 39, x0 + 4, 39, 'd')


def _draw_window(art, night=False):
    art.rect(2, 2, 29, 29, 'd')
    art.rect(3, 3, 28, 28, 'm')
    art.rect(3, 3, 28, 3, 'l')
    art.rect(3, 3, 3, 28, 'l')
    art.rect(28, 4, 28, 28, 'd')
    art.rect(6, 6, 25, 25, 'd')
    art.rect(7, 7, 24, 24, 'd' if night else 'a')
    if night:
        for x, y in ((9, 10), (12, 8), (22, 10), (9, 19), (13, 22), (22, 21), (18, 18), (11, 15)):
            art.put(x, y, 'w')
        art.ellipse(18.5, 12.5, 3.6, 3.6, 'a')
        art.ellipse(20.1, 11.4, 3.0, 3.0, 'd')
        art.put(16, 11, 'w')
        art.put(16, 13, 'w')
    else:
        art.ellipse(20.5, 10.5, 2.4, 2.4, 'w')
        for cx, cy, rx, ry in ((10.5, 12.5, 2.6, 1.4), (12.5, 12.0, 2.0, 1.5),
                               (19.0, 20.0, 2.8, 1.4), (21.0, 19.4, 2.0, 1.4)):
            art.ellipse(cx, cy, rx, ry, 'w')
        art.rect(9, 13, 13, 13, 'l')
        art.rect(18, 21, 22, 21, 'l')
    art.rect(15, 7, 16, 24, 'm')
    art.rect(7, 15, 24, 16, 'm')
    art.rect(15, 7, 15, 24, 'l')
    art.rect(7, 15, 24, 15, 'l')
    art.rect(1, 26, 30, 29, 'd')
    art.rect(2, 27, 29, 28, 'm')
    art.rect(2, 27, 29, 27, 'l')


def _draw_picture(art):
    art.rect(1, 1, 14, 14, 'd')
    art.rect(2, 2, 13, 13, 'm')
    art.rect(2, 2, 13, 2, 'l')
    art.rect(2, 2, 2, 13, 'l')
    art.rect(13, 6, 13, 13, 'd')
    art.rect(6, 13, 13, 13, 'd')
    art.rect(4, 4, 11, 11, 'd')
    art.rect(5, 5, 10, 10, 'w')
    art.rect(8, 5, 9, 6, 'a')
    art.rect(5, 10, 10, 10, 'm')
    art.rect(5, 9, 7, 9, 'm')
    art.put(6, 8, 'l')
    art.put(7, 8, 'l')
    art.put(9, 8, 'd')
    art.put(10, 9, 'd')
    art.put(7, 0, 'd')
    art.put(8, 0, 'd')


def _draw_clock(art):
    art.ellipse(8, 8, 6.8, 6.8, 'd')
    art.ellipse(8, 8, 5.9, 5.9, 'm')
    art.put(4, 4, 'l')
    art.put(5, 3, 'l')
    art.put(3, 5, 'l')
    art.put(10, 12, 'd')
    art.put(12, 10, 'd')
    art.ellipse(8, 8, 4.7, 4.7, 'a')
    art.rect(8, 4, 8, 8, 'd')
    art.rect(8, 8, 10, 8, 'd')
    art.put(8, 8, 'm')
    art.put(8, 4, 'd')
    art.put(5, 8, 'd')
    art.put(11, 8, 'd')
    art.put(8, 11, 'd')


def _draw_poster(art):
    art.rect(2, 0, 13, 15, 'd')
    art.rect(3, 1, 12, 14, 'm')
    art.rect(3, 1, 12, 1, 'l')
    art.rect(3, 14, 12, 14, 'd')
    art.star(8, 7, 'a', 3)
    art.rect(7, 7, 8, 7, 'w')
    art.rect(8, 6, 8, 8, 'w')
    art.put(4, 3, 'w')
    art.put(11, 11, 'w')
    art.put(10, 2, 'l')
    art.rect(5, 12, 10, 12, 'l')


def _draw_mirror(art):
    art.ellipse(8, 8, 6.8, 6.8, 'd')
    art.ellipse(8, 8, 5.8, 5.8, 'm')
    art.put(4, 4, 'l')
    art.put(5, 3, 'l')
    art.put(3, 5, 'l')
    art.put(11, 12, 'd')
    art.put(12, 11, 'd')
    art.ellipse(8, 8, 4.5, 4.5, 'a')
    art.put(5, 7, 'w')
    art.put(6, 6, 'w')
    art.put(7, 5, 'w')
    art.put(9, 10, 'l')
    art.put(10, 9, 'l')


def _draw_banner(art):
    art.rect(1, 2, 30, 2, 'd')
    widths = [5, 5, 4, 4, 3, 3, 2, 2, 1, 1]
    for i in range(5):
        base = 1 + i * 6
        color = 'a' if i % 2 else 'm'
        for r, w in enumerate(widths):
            sx = base + (5 - w) // 2
            y = 3 + r
            for k in range(w):
                c = color
                if w > 1 and k == 0:
                    c = 'w' if color == 'a' else 'l'
                elif w > 1 and k == w - 1:
                    c = 'd'
                art.put(sx + k, y, c)
        art.put(base + 2, 2, 'w')


def _draw_trophy_shelf(art):
    art.rect(1, 10, 30, 13, 'd')
    art.rect(2, 10, 29, 12, 'm')
    art.rect(2, 10, 29, 10, 'l')
    art.rect(4, 13, 6, 15, 'd')
    art.put(5, 13, 'm')
    art.put(5, 14, 'm')
    art.rect(25, 13, 27, 15, 'd')
    art.put(26, 13, 'm')
    art.put(26, 14, 'm')

    def cup(x, top):
        art.rect(x, top, x + 5, top + 4, 'd')
        art.rect(x + 1, top + 1, x + 4, top + 3, 'a')
        art.put(x + 1, top + 1, 'w')
        art.put(x + 2, top + 1, 'w')
        art.put(x - 1, top + 1, 'a')
        art.put(x + 6, top + 1, 'a')
        art.rect(x + 2, top + 5, x + 3, 7, 'a')
        art.rect(x, 8, x + 5, 9, 'd')
        art.rect(x + 1, 8, x + 4, 8, 'a')
    cup(5, 3)
    cup(13, 1)
    cup(21, 3)


def _draw_plant(art):
    body = _span_set([[20, 4, 11], [21, 4, 11], [22, 4, 11], [23, 4, 11], [24, 4, 11], [25, 4, 11],
                      [26, 5, 10], [27, 5, 10], [28, 5, 10], [29, 5, 10], [30, 6, 9], [31, 6, 9]])
    _paint_shape(art, body, 'a', 'w', 'd', 'd')
    for x, y in ((6, 21), (6, 22), (6, 23), (7, 27), (7, 28)):
        art.put(x, y, 'w')
    art.rect(2, 17, 13, 20, 'd')
    art.rect(3, 18, 12, 19, 'a')
    art.rect(4, 18, 6, 18, 'w')
    art.rect(11, 19, 12, 19, 'd')
    art.rect(7, 12, 8, 17, 'd')
    art.rect(7, 13, 7, 16, 'l')
    _blob(art, [[8, 7, 5.2, 4.6], [4, 10, 3.0, 2.6], [12, 10, 3.0, 2.6],
                [5.2, 13, 2.6, 2.2], [10.8, 13, 2.6, 2.2]], 'm', 'l', 'd')
    for x, y in ((7, 5), (9, 8), (5, 10), (11, 11), (8, 12)):
        art.put(x, y, 'd')
    art.put(6, 4, 'w')
    art.put(7, 4, 'w')
    art.put(10, 9, 'l')
    art.put(3, 9, 'l')


def _draw_lamp(art):
    art.ellipse(8, 29.4, 4.9, 2.3, 'd')
    art.ellipse(8, 29.4, 4.2, 1.7, 'a')
    art.put(6, 29, 'w')
    art.put(7, 29, 'w')
    art.put(9, 30, 'd')
    art.rect(7, 15, 8, 29, 'd')
    art.rect(7, 15, 7, 28, 'a')
    art.put(7, 17, 'w')
    art.put(7, 21, 'w')
    shade = _span_set([[1, 5, 10], [2, 4, 11], [3, 4, 11], [4, 3, 12], [5, 3, 12], [6, 3, 12],
                       [7, 2, 13], [8, 2, 13], [9, 2, 13], [10, 1, 14], [11, 1, 14], [12, 1, 14],
                       [13, 1, 14], [14, 1, 14]])
    _paint_shape(art, shade, 'm', 'l', 'd', 'd')
    for x in range(2, 14):
        if (x, 13) in shade:
            art.put(x, 13, 'l')
    for x, y in ((5, 3), (4, 5), (3, 8), (2, 11)):
        art.put(x, y, 'w')


def _draw_tree(art):
    body = _span_set([[39, 4, 11], [40, 4, 11], [41, 4, 11], [42, 4, 11], [43, 5, 10],
                      [44, 5, 10], [45, 5, 10], [46, 5, 10], [47, 5, 10]])
    _paint_shape(art, body, 'a', 'w', 'd', 'd')
    for x, y in ((6, 40), (6, 41), (7, 44)):
        art.put(x, y, 'w')
    art.rect(2, 35, 13, 38, 'd')
    art.rect(3, 36, 12, 37, 'a')
    art.rect(4, 36, 6, 36, 'w')
    art.rect(11, 37, 12, 37, 'd')
    art.rect(6, 23, 9, 36, 'd')
    art.rect(7, 24, 8, 35, 'a')
    art.put(7, 26, 'w')
    art.put(7, 29, 'w')
    art.put(8, 32, 'd')
    _blob(art, [[8, 11, 6.4, 8.2], [8, 4.6, 4.2, 3.2], [3.3, 14, 3.1, 3.6], [12.7, 14, 3.1, 3.6],
                [8, 21, 5.0, 4.4], [4.5, 20, 2.4, 2.3], [11.5, 20, 2.4, 2.3]], 'm', 'l', 'd')
    for x, y in ((7, 9), (10, 12), (5, 14), (11, 17), (8, 20), (6, 6)):
        art.put(x, y, 'd')
    art.put(6, 3, 'w')
    art.put(7, 3, 'w')
    art.put(4, 12, 'l')
    art.put(10, 5, 'l')


def _draw_big_rug(art):
    art.ellipse(32, 16, 30.4, 14.4, 'd')
    art.ellipse(32, 16, 29.2, 13.2, 'm')
    art.ellipse(32, 16, 23.5, 10.2, 'a')
    art.ellipse(32, 16, 21.8, 9.0, 'm')
    art.ellipse(32, 16, 14.0, 5.6, 'a')
    art.ellipse(32, 16, 12.2, 4.4, 'm')
    art.ellipse(32, 16, 4.2, 1.8, 'a')
    for x, y in ((9, 9), (10, 8), (11, 7), (13, 6), (14, 5), (16, 4), (8, 11), (7, 13)):
        art.put(x, y, 'l')
    for x, y in ((54, 21), (53, 19), (52, 18), (50, 24), (48, 25), (46, 26)):
        art.put(x, y, 'd')
    for k in range(28):
        a = (k / 28) * math.pi * 2
        x = round(32 + math.cos(a) * 26.2)
        y = round(16 + math.sin(a) * 11.6)
        art.put(x, y, 'l' if (x + y) % 2 == 0 else 'd')
    for x, y in ((27, 16), (37, 16), (32, 14), (32, 18)):
        art.put(x, y, 'a')


def _draw_star_rug(art):
    art.rect(1, 1, 30, 14, 'd')
    art.rect(2, 2, 29, 13, 'a')
    art.rect(3, 3, 28, 12, 'm')
    art.rect(4, 4, 27, 4, 'l')
    art.rect(4, 11, 27, 11, 'l')
    art.rect(4, 5, 4, 10, 'l')
    art.rect(27, 5, 27, 10, 'l')
    for x, y in ((3, 3), (28, 3), (3, 12), (28, 12)):
        art.put(x, y, 'w')
    art.star(16, 8, 'a', 3)
    art.rect(15, 7, 16, 8, 'w')
    for x, y in ((7, 5), (8, 10), (23, 5), (24, 10)):
        art.put(x, y, 'w')
    for x, y in ((10, 7), (21, 8)):
        art.put(x, y, 'l')
    for y in (4, 7, 10):
        art.put(0, y, 'w')
        art.put(31, y, 'w')


# Starter pack pieces that use the accent's own light and dark paints (b and e).
_MAIN = ('m', 'l', 'd')
_ACCENT = ('a', 'b', 'e')


def _box(art, x0, y0, x1, y1, pal=_MAIN):
    f, l, d = pal
    art.rect(x0, y0, x1, y1, d)
    art.rect(x0 + 1, y0 + 1, x1 - 1, y1 - 1, f)
    art.rect(x0 + 1, y0 + 1, x1 - 1, y0 + 1, l)
    art.rect(x0 + 1, y0 + 1, x0 + 1, y1 - 1, l)


def _shape(art, spans, pal=_MAIN):
    f, l, d = pal
    s = _span_set(spans)
    _paint_shape(art, s, f, l, d)
    return s


def _rows(art, x, y, lines):
    for j, line in enumerate(lines):
        for i, c in enumerate(line):
            if c != '.':
                art.put(x + i, y + j, c)


def _draw_fireplace(a):
    _box(a, 3, 11, 44, 39)
    # stones: offset courses
    for r, y in enumerate((16, 21, 26, 31, 36)):
        a.rect(4, y, 43, y, 'd')
        for x in ((10, 38) if r % 2 else (7, 41)):
            a.rect(x, y - 4, x, y, 'd')
    # opening with an arched top
    for y, x0, x1 in [(17, 17, 30), (18, 15, 32), (19, 14, 33)] + [(y, 13, 34) for y in range(20, 38)]:
        a.rect(x0, y, x1, y, 'd')
    for y, x0, x1 in [(18, 17, 30), (19, 16, 31), (20, 15, 32)] + [(y, 14, 33) for y in range(21, 37)]:
        a.rect(x0, y, x1, y, 'k')
    # fire
    fire = [[23, 24, 24], [24, 23, 24], [25, 23, 25], [26, 20, 20], [26, 22, 26], [27, 20, 27], [28, 19, 28],
            [29, 19, 28], [30, 18, 29], [31, 18, 29], [32, 18, 29], [33, 19, 28]]
    for y, x0, x1 in fire: a.rect(x0, y, x1, y, 'a')
    for y, x0, x1 in [(28, 23, 24), (29, 22, 25), (30, 21, 26), (31, 21, 26), (32, 21, 26), (33, 21, 26)]:
        a.rect(x0, y, x1, y, 'b')
    for y, x0, x1 in [(31, 23, 24), (32, 22, 25), (33, 22, 25)]: a.rect(x0, y, x1, y, 'w')
    a.rect(16, 34, 31, 36, 'e'); a.rect(17, 34, 30, 34, 'a')
    a.rect(23, 34, 24, 36, 'k')
    _box(a, 1, 36, 46, 39); a.rect(2, 37, 45, 37, 'l')
    # mantel
    _box(a, 0, 6, 47, 11); a.rect(1, 7, 46, 8, 'l'); a.rect(1, 10, 46, 10, 'd')
    # candles and a little clock on top
    for x in (6, 39):
        a.rect(x, 3, x + 2, 6, 'w'); a.rect(x + 2, 3, x + 2, 6, 'l'); a.rect(x + 1, 0, x + 1, 2, 'a')
        a.put(x + 1, 1, 'b')
    _shape(a, [[1, 21, 26], [2, 20, 27], [3, 20, 27], [4, 20, 27], [5, 20, 27], [6, 19, 28]], _ACCENT)
    a.rect(22, 3, 25, 5, 'w'); a.put(23, 3, 'k'); a.put(23, 4, 'k'); a.put(24, 4, 'k')


def _draw_armchair(a):
    for x in (4, 25): a.rect(x, 45, x + 2, 47, 'e'); a.put(x, 45, 'a')
    _shape(a, [[14, 9, 22], [15, 7, 24], [16, 6, 25]] + [[y, 5, 26] for y in range(17, 40)])
    a.rect(8, 17, 8, 31, 'l')
    for x in (12, 19): a.rect(x, 15, x, 31, 'd'); a.rect(x + 1, 16, x + 1, 31, 'l')  # back seams
    # seat: cushion top and front
    a.rect(7, 32, 24, 44, 'd'); a.rect(8, 33, 23, 38, 'l'); a.rect(8, 37, 23, 38, 'm')
    a.rect(8, 40, 23, 43, 'm')
    # arms
    for x0 in (1, 23):
        _shape(a, [[26, x0 + 2, x0 + 5], [27, x0 + 1, x0 + 6]] + [[y, x0, x0 + 7] for y in range(28, 46)])
        a.rect(x0 + 2, 28, x0 + 5, 29, 'l')
        a.rect(x0 + 1, 32, x0 + 6, 32, 'd')
    # pillow
    _box(a, 10, 25, 21, 34, _ACCENT)
    for x, y in ((10, 25), (21, 25), (10, 34), (21, 34)): a.put(x, y, 'l' if y == 34 else 'm')
    _rows(a, 13, 27, [".w.w..", "wwwww.", "wwwww.", ".www..", "..w..."])


def _draw_grandfather(a):
    _shape(a, [[1, 7, 8], [2, 5, 10], [3, 3, 12], [4, 2, 13]] + [[y, 1, 14] for y in range(5, 19)])
    a.ellipse(8, 11.5, 5, 5, 'e'); a.ellipse(8, 11.5, 4.1, 4.1, 'w')
    a.rect(8, 9, 8, 11, 'k'); a.rect(8, 11, 10, 11, 'k')
    a.put(8, 7, 'a')
    _box(a, 3, 18, 12, 40)
    a.rect(5, 21, 10, 38, 'd'); a.rect(6, 22, 9, 37, 'k')
    a.rect(7, 22, 8, 31, 'e')
    a.ellipse(8, 33, 2.2, 2.2, 'a'); a.put(7, 32, 'w')
    _box(a, 1, 39, 14, 46); a.rect(4, 42, 11, 43, 'd')
    a.rect(1, 46, 3, 47, 'd'); a.rect(12, 46, 14, 47, 'd')


def _draw_tea_table(a):
    # round top seen from a little above, one leg, a cup and a book
    a.ellipse(8, 19.5, 8, 4, 'd'); a.ellipse(8, 18.6, 7.2, 3.1, 'm')
    for x in range(3, 9): a.put(x, 16, 'l')
    a.put(2, 17, 'l'); a.put(1, 18, 'l')
    a.rect(6, 23, 9, 28, 'd'); a.rect(7, 23, 8, 28, 'm'); a.rect(7, 23, 7, 28, 'l')
    _shape(a, [[28, 5, 10], [29, 3, 12], [30, 2, 13], [31, 2, 13]])
    # cup
    a.rect(2, 12, 7, 17, 'e'); a.rect(3, 12, 6, 16, 'a'); a.rect(3, 12, 3, 16, 'b'); a.rect(3, 12, 6, 12, 'e')
    a.rect(8, 13, 9, 13, 'e'); a.put(9, 14, 'e'); a.rect(8, 15, 9, 15, 'e')
    a.put(4, 10, 'w'); a.put(5, 9, 'w'); a.put(4, 8, 'w'); a.put(5, 10, 'w'); a.put(4, 9, 'w')
    # cookies on a plate
    a.rect(9, 18, 14, 19, 'w'); a.rect(10, 16, 13, 17, 'e'); a.rect(10, 16, 12, 16, 'a')


def _draw_piano(a):
    _box(a, 2, 3, 45, 22); a.rect(1, 2, 46, 4, 'd'); a.rect(2, 2, 45, 3, 'l')
    # panel, music sheet and candle
    a.rect(5, 7, 42, 18, 'd'); a.rect(6, 8, 41, 17, 'm'); a.rect(6, 17, 41, 17, 'l')
    a.rect(18, 6, 30, 17, 'd'); a.rect(19, 7, 29, 16, 'w'); a.rect(24, 7, 24, 16, 'l')
    for x, y in ((20, 9), (21, 13), (26, 9), (27, 13)): a.rect(x, y, x + 2, y, 'k')
    for x in (10, 36):
        a.rect(x, 9, x + 2, 9, 'e'); a.rect(x, 12, x + 2, 14, 'a'); a.rect(x + 1, 10, x + 1, 13, 'a'); a.put(x + 1, 9, 'b')
    # keyboard ledge
    a.rect(0, 19, 47, 27, 'd'); a.rect(1, 20, 46, 26, 'm'); a.rect(1, 20, 46, 20, 'l')
    a.rect(4, 21, 43, 25, 'w'); a.rect(4, 25, 43, 25, 'l')
    for x in range(7, 43, 4): a.rect(x, 21, x, 25, 'l')
    for i, x in enumerate(range(6, 43, 4)):
        if i % 7 not in (2, 6): a.rect(x, 21, x + 1, 23, 'k')
    # lower body, legs, pedals
    _box(a, 4, 27, 43, 37); a.rect(5, 28, 42, 28, 'd'); a.rect(9, 31, 38, 34, 'd'); a.rect(10, 32, 37, 34, 'm')
    for x in (1, 42): _box(a, x, 27, x + 4, 39)
    a.rect(22, 36, 23, 38, 'a'); a.rect(26, 36, 27, 38, 'a'); a.put(22, 36, 'w'); a.put(26, 36, 'w')


def _draw_toy_chest(a):
    # toys peeking out: teddy, ball, wooden sword handle
    _shape(a, [[14, 4, 6], [15, 3, 7], [16, 3, 7], [17, 4, 6], [14, 14, 16], [15, 13, 17], [16, 13, 17], [17, 14, 16],
              [15, 8, 12], [16, 6, 14], [17, 5, 15]] + [[y, 4, 16] for y in range(18, 26)] + [[26, 5, 15], [27, 6, 14], [28, 7, 13], [29, 7, 13]], _ACCENT)
    a.put(5, 15, 'b'); a.put(15, 15, 'b')
    a.rect(7, 20, 7, 21, 'k'); a.rect(13, 20, 13, 21, 'k'); a.rect(8, 22, 12, 25, 'b'); a.rect(9, 22, 11, 22, 'k'); a.put(10, 23, 'k')
    a.ellipse(24, 22, 6, 6, 'd'); a.ellipse(24, 22, 5, 5, 'm')
    for y, x0, x1 in [(17, 23, 24), (18, 23, 25), (19, 23, 25)] + [(y, 23, 26) for y in range(20, 28)]: a.rect(x0, y, x1, y, 'w')
    a.rect(20, 19, 21, 21, 'l')
    # chest
    a.rect(0, 28, 31, 31, 'd'); a.rect(1, 29, 30, 30, 'l')
    _box(a, 1, 31, 30, 46)
    a.rect(2, 45, 4, 47, 'd'); a.rect(27, 45, 29, 47, 'd')
    a.rect(2, 41, 29, 41, 'd'); a.rect(2, 42, 29, 42, 'l')
    _rows(a, 12, 32, ['...aa...', '...aa...', 'aaaaaaaa', '.aaaaaa.', '..aaaa..', '.aaaaaa.', '.aa..aa.'])
    for x in (5, 26): a.rect(x, 35, x, 37, 'e'); a.put(x, 34, 'a')


def _draw_guitar(a):
    # stand
    a.rect(2, 30, 3, 31, 'e'); a.rect(12, 30, 13, 31, 'e'); a.rect(3, 29, 12, 29, 'e')
    # body
    _blob(a, [[8, 24.5, 6.2, 5.2], [8, 17.8, 4.9, 3.2]], 'm', 'l', 'd')
    a.rect(12, 23, 12, 27, 'm')
    a.rect(7, 19, 8, 22, 'k'); a.rect(6, 20, 9, 21, 'k')
    a.rect(5, 26, 10, 26, 'e')
    # neck and head
    a.rect(6, 4, 9, 17, 'e'); a.rect(7, 5, 8, 17, 'a')
    for y in (7, 10, 13): a.rect(7, y, 8, y, 'b')
    a.rect(5, 0, 10, 4, 'e'); a.rect(6, 1, 9, 3, 'a')
    for y in (1, 3): a.put(4, y, 'w'); a.put(11, y, 'w')


def _draw_checker_rug(a):
    a.rect(0, 1, 63, 30, 'd'); a.rect(1, 2, 62, 29, 'a'); a.rect(3, 3, 60, 28, 'd')
    for j in range(4):
        for i in range(8):
            x, y = 4 + i * 7, 4 + j * 6
            c = 'm' if (i + j) % 2 else 'w'
            a.rect(x, y, x + 6, y + 5, c)
            if c == 'm': a.rect(x, y, x + 6, y, 'l')
    for x in range(1, 63, 2): a.put(x, 0, 'a'); a.put(x, 31, 'a')
    a.rect(1, 2, 62, 2, 'b')


def _draw_fish_tank(a):
    # tank
    a.rect(3, 1, 44, 24, 'd'); a.rect(4, 2, 43, 3, 'l'); a.rect(4, 4, 43, 23, 'a')
    a.rect(4, 4, 43, 5, 'b')
    # sand, weeds, castle
    a.rect(4, 21, 43, 23, 'l'); a.rect(4, 23, 43, 23, 'm')
    for x, h in ((7, 9), (9, 12), (11, 7), (38, 11), (40, 8)):
        for k in range(h): a.put(x + (1 if (k // 2) % 2 else 0), 21 - k, 'e')
    _box(a, 27, 14, 34, 21); a.rect(27, 12, 28, 14, 'd'); a.rect(30, 12, 31, 14, 'd'); a.rect(33, 12, 34, 14, 'd')
    a.rect(30, 18, 31, 21, 'k')
    # fish
    fish = ["..www...w", ".wwwwwwww", "wkwwwwww.", ".wwwwwwww", "..www...w"]
    _rows(a, 14, 7, fish); _rows(a, 17, 9, ["l"]); _rows(a, 18, 8, ["l", "l", "l"])
    _rows(a, 31, 6, ['w...www..', 'ww.wwwwk.', '.wwwwwwww', 'ww.wwwww.', 'w...www..'])
    _rows(a, 17, 15, ["w...ww.", "wwwwwkw", "w...ww."])
    for x, y in ((25, 6), (24, 11), (12, 6), (36, 8)): a.put(x, y, 'w')
    a.rect(5, 6, 5, 13, 'b')
    # cabinet
    a.rect(1, 24, 46, 27, 'd'); a.rect(2, 25, 45, 26, 'l'); a.rect(2, 26, 45, 26, 'm')
    _box(a, 3, 27, 44, 38); a.rect(3, 38, 6, 39, 'd'); a.rect(41, 38, 44, 39, 'd')
    for x0 in (6, 25):
        _box(a, x0, 29, x0 + 16, 36)
    a.rect(20, 32, 20, 33, 'w'); a.rect(27, 32, 27, 33, 'w')


def _draw_cactus(a):
    _shape(a, [[4, 6, 9], [5, 5, 10]] + [[y, 5, 10] for y in range(6, 23)])
    # arms
    _shape(a, [[10, 1, 2]] + [[y, 0, 3] for y in range(11, 15)] + [[15, 0, 5], [16, 1, 5], [17, 2, 5]])
    _shape(a, [[7, 13, 14]] + [[y, 12, 15] for y in range(8, 11)] + [[11, 10, 15], [12, 10, 14], [13, 10, 13]])
    a.rect(5, 16, 5, 16, 'm'); a.rect(10, 12, 10, 12, 'm')
    for x, y in ((7, 8), (8, 12), (7, 16), (8, 20)): a.put(x, y, 'w')
    # flower
    a.rect(6, 1, 9, 3, 'b'); a.rect(7, 0, 8, 4, 'b'); a.rect(7, 2, 8, 2, 'w')
    # pot
    _shape(a, [[24, 3, 12], [25, 3, 12], [26, 3, 12], [27, 4, 11], [28, 4, 11], [29, 4, 11], [30, 5, 10], [31, 5, 10]], _ACCENT)
    _box(a, 2, 21, 13, 24, _ACCENT)


def _draw_flower_window(a):
    _box(a, 2, 1, 29, 25)
    a.rect(5, 4, 26, 22, 'd'); a.rect(6, 5, 25, 21, 'w')
    # hills and sun
    a.ellipse(11, 22, 8, 7, 'b'); a.ellipse(22, 23, 7, 6, 'a')
    a.rect(5, 22, 26, 22, 'd'); a.rect(3, 23, 28, 24, 'm')
    a.rect(15, 5, 16, 21, 'm'); a.rect(15, 5, 15, 21, 'l'); a.rect(6, 12, 25, 13, 'm'); a.rect(6, 12, 25, 12, 'l')
    # curtains
    for y in range(4, 19):
        w = 5 if y < 9 else 4 if y < 13 else 3
        a.rect(4, y, 4 + w, y, 'l'); a.rect(27 - w, y, 27, y, 'l')
        a.put(4 + w, y, 'd'); a.put(27 - w, y, 'd'); a.put(6, y, 'm'); a.put(25, y, 'm')
    # flower _box
    for i, x in enumerate((3, 8, 13, 18, 23)):
        y = 20 if i % 2 else 21
        a.rect(x, y + 3, x + 5, 26, 'e'); a.rect(x + 1, y + 4, x + 3, y + 4, 'a')
        _rows(a, x + 1, y, [".mm.", "mwwm", "mwwm", ".mm."])
    _box(a, 0, 26, 31, 31)


def _draw_plant_shelf(a):
    a.rect(0, 12, 31, 14, 'e'); a.rect(1, 12, 30, 12, 'b'); a.rect(1, 13, 30, 13, 'a')
    for x in (5, 25): a.rect(x, 14, x + 1, 15, 'e')
    # pots
    for x in (3, 13, 23):
        a.rect(x, 7, x + 5, 8, 'e'); a.rect(x + 1, 7, x + 4, 7, 'b'); a.rect(x, 9, x + 5, 11, 'e'); a.rect(x + 1, 8, x + 4, 11, 'a')
    # round bush, spiky plant, trailing vine
    _blob(a, [[6, 4, 4, 3.6]], 'm', 'l', 'd')
    _rows(a, 11, 0, ["d..dd..d..", "ld.lm.dm..", ".ldlmdm...", ".dllmmd...", "..dlmd....", "..dlmd....", "...lm....."])
    _blob(a, [[26, 5, 4, 2.6]], 'm', 'l', 'd')
    for x, y1 in ((22, 9), (30, 11)):
        a.rect(x, 5, x, y1, 'd'); a.put(x, 7, 'l'); a.put(x, y1, 'm')


def _draw_treasure(a):
    # open lid behind, gold piled up, front with lock
    _shape(a, [[15, 4, 27], [16, 3, 28], [17, 2, 29]] + [[y, 1, 30] for y in range(18, 29)])
    a.rect(4, 20, 27, 28, 'k')
    for x in (6, 23): a.rect(x, 15, x + 2, 20, 'e'); a.rect(x, 16, x + 1, 19, 'a')
    a.ellipse(16, 31, 13, 7.5, 'e'); a.ellipse(16, 31, 12, 6.6, 'a')
    for x, y in ((9, 28), (14, 25), (20, 27), (12, 29), (17, 29), (23, 30)):
        a.rect(x, y, x + 2, y, 'b'); a.rect(x, y + 1, x + 2, y + 1, 'e')
    a.put(15, 25, 'w'); a.put(21, 27, 'w'); a.put(9, 28, 'w')
    _rows(a, 16, 21, [".ww.", "wllw", ".ww."])
    _box(a, 0, 32, 31, 46); a.rect(1, 45, 30, 47, 'd')
    a.rect(0, 32, 31, 34, 'e'); a.rect(1, 32, 30, 33, 'a'); a.rect(1, 32, 30, 32, 'b')
    for y in (38, 42): a.rect(2, y, 29, y, 'd')
    for x in (4, 24): a.rect(x, 34, x + 3, 46, 'e'); a.rect(x + 1, 34, x + 2, 45, 'a')
    a.rect(12, 34, 19, 41, 'e'); a.rect(13, 34, 18, 40, 'a'); a.rect(13, 34, 13, 40, 'b'); a.rect(15, 36, 16, 38, 'k')


def _draw_armor(a):
    # Sized to the hero in static/sprite.js: 18 px head, 20 px body, 34 px tall,
    # plus one pixel of metal all round, so it looks like the hero could wear it.
    def sym(spans, pal=_MAIN):  # spans given as (y, left x), mirrored
        return _shape(a, [[y, x, 31 - x] for y, x in spans], pal)
    # legs and boots
    for x in (10, 16):
        _box(a, x, 33, x + 5, 40); a.rect(x + 1, 36, x + 4, 36, 'd'); a.rect(x + 1, 37, x + 4, 37, 'l')
    for x in (9, 16):
        _box(a, x, 39, x + 6, 42)
    # arms and gauntlets
    for x in (5, 22):
        _box(a, x, 25, x + 4, 34); a.rect(x + 1, 31, x + 3, 31, 'd'); a.rect(x + 1, 32, x + 3, 32, 'l')
    # chest, belt, skirt
    sym([(y, 8) for y in range(24, 35)])
    a.rect(15, 25, 15, 29, 'l'); a.rect(16, 25, 16, 29, 'd')
    a.rect(9, 30, 22, 31, 'e'); a.rect(9, 30, 22, 30, 'a'); a.rect(14, 30, 17, 31, 'b')
    for x in (12, 19): a.rect(x, 32, x, 34, 'd')
    # shoulders
    for x in (4, 21):
        _shape(a, [[23, x + 1, x + 5], [24, x, x + 6], [25, x, x + 6], [26, x, x + 6], [27, x + 1, x + 5]])
    # helm: the hero's big round head, with an eye slit where the eyes sit
    sym([(6, 10), (7, 9), (8, 8), (9, 7)] + [(y, 6) for y in range(10, 21)] + [(21, 7), (22, 8), (23, 10)])
    a.rect(6, 13, 25, 18, 'd'); a.rect(7, 13, 24, 13, 'l')
    a.rect(8, 15, 23, 17, 'k'); a.rect(15, 14, 16, 22, 'd'); a.rect(15, 14, 15, 21, 'l')
    for x in (10, 12, 19, 21): a.rect(x, 20, x, 21, 'k')
    # plume
    _shape(a, [[0, 13, 19], [1, 11, 22], [2, 11, 24], [3, 12, 25], [4, 13, 26], [5, 14, 26], [6, 14, 17], [6, 22, 27], [7, 23, 27], [8, 24, 27], [9, 25, 26]], _ACCENT)
    # plinth
    _box(a, 3, 43, 28, 47, _ACCENT)


def _draw_world_map(a):
    a.rect(1, 1, 30, 14, 'e'); a.rect(2, 2, 29, 13, 'w'); a.rect(2, 13, 29, 13, 'b'); a.rect(29, 2, 29, 13, 'b')
    for x in (0, 30): a.rect(x, 0, x + 1, 15, 'e'); a.rect(x, 1, x, 14, 'a')
    # land
    for y, x0, x1 in [(3, 4, 8), (4, 4, 10), (5, 5, 10), (6, 6, 9), (7, 7, 8), (8, 8, 10), (9, 8, 11), (10, 9, 10), (11, 9, 9),
                      (3, 15, 18), (4, 14, 20), (5, 15, 26), (4, 23, 26), (6, 16, 26), (7, 15, 19), (8, 16, 19), (9, 17, 18), (7, 22, 25), (8, 23, 24),
                      (10, 24, 27), (11, 24, 27)]:
        a.rect(x0, y, x1, y, 'm')
        a.put(x1, y, 'd')
    a.rect(4, 3, 7, 3, 'l'); a.rect(15, 3, 17, 3, 'l'); a.rect(23, 4, 25, 4, 'l')
    # dotted route to an X
    for x, y in ((12, 11), (14, 12), (16, 12), (18, 12)): a.put(x, y, 'k')
    _rows(a, 20, 10, ["a.a", ".a.", "a.a"])


def _draw_globe(a):
    # meridian ring, ocean, land, stand
    a.ellipse(8, 11, 8, 8.4, 'e'); a.ellipse(8, 11, 7.2, 7.6, 'a')
    a.ellipse(8, 11, 6.4, 6.8, 'd'); a.ellipse(8, 11, 5.6, 6.0, 'm')
    for y, x0, x1 in [(6, 5, 8), (7, 4, 9), (8, 4, 8), (9, 5, 7), (10, 6, 7), (11, 8, 10), (12, 8, 11), (13, 8, 11), (14, 9, 10), (15, 9, 9),
                      (8, 11, 12), (9, 11, 12)]:
        a.rect(x0, y, x1, y, 'a')
    a.rect(4, 7, 5, 8, 'w'); a.put(4, 11, 'l'); a.put(3, 10, 'l'); a.put(4, 12, 'l')
    a.rect(7, 0, 8, 3, 'e'); a.put(7, 1, 'b')
    a.rect(7, 19, 8, 27, 'e'); a.rect(7, 19, 7, 26, 'a'); a.rect(6, 22, 9, 23, 'e'); a.rect(7, 22, 8, 22, 'a')
    _shape(a, [[27, 5, 10], [28, 4, 11], [29, 2, 13], [30, 1, 14], [31, 1, 14]], _ACCENT)


def _pillow(a, x0, x1):
    a.rect(x0, 15, x1, 24, 'd'); a.rect(x0 + 1, 16, x1 - 1, 23, 'w'); a.rect(x0 + 1, 23, x1 - 1, 23, 'b')


def _blanket(a, x0, x1):
    # same rows as the other beds, so the sleeping hero lines up
    a.rect(x0, 25, x1, 30, 'w'); a.rect(x0, 29, x1, 30, 'b')
    a.rect(x0, 31, x1, 53, 'd'); a.rect(x0 + 1, 31, x1 - 1, 52, 'm'); a.rect(x0 + 1, 31, x1 - 1, 32, 'l'); a.rect(x0 + 1, 33, x0 + 1, 51, 'l')


def _draw_celestial_bed(a):
    # low purple panel, with a gold crescent cradling a star as the headboard
    _shape(a, [[y, 3, 44] for y in range(17, 34)])
    moon = {(x, y) for x in range(48) for y in range(30)
            if ((x + .5 - 24) / 22.5) ** 2 + ((y + .5 - 7) / 19) ** 2 <= 1
            and ((x + .5 - 24) / 19.6) ** 2 + ((y + .5 - 0) / 14.5) ** 2 > 1}
    for x, y in moon:
        edge = any((x + dx, y + dy) not in moon for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        a.put(x, y, 'e' if edge else 'a')
    for x, y in moon:
        if a.get(x, y) == 'a' and x < 24 and a.get(x - 1, y) == 'e': a.put(x, y, 'b')
    a.rect(23, 12, 24, 15, 'e')
    star = [[0, 23, 24], [1, 22, 25], [2, 22, 25], [3, 21, 26], [4, 17, 30], [5, 17, 30], [6, 18, 29], [7, 19, 28],
            [8, 20, 27], [9, 19, 28], [10, 19, 28], [11, 18, 22], [11, 25, 29], [12, 18, 20], [12, 27, 29]]
    _shape(a, star, _ACCENT)
    a.rect(23, 3, 24, 4, 'w'); a.put(22, 5, 'w')
    # posts
    for x in (1, 43): _box(a, x, 20, x + 3, 63); a.rect(x, 18, x + 3, 20, 'e'); a.rect(x + 1, 18, x + 2, 19, 'a')
    # pillows, gold fold, purple blanket
    a.rect(5, 23, 42, 26, 'w')
    for x0, x1 in ((8, 22), (25, 39)):
        a.rect(x0, 15, x1, 24, 'e'); a.rect(x0 + 1, 16, x1 - 1, 23, 'w'); a.rect(x0 + 1, 23, x1 - 1, 23, 'b')
    _blanket(a, 5, 42)
    a.rect(5, 26, 42, 30, 'a'); a.rect(5, 26, 42, 26, 'b'); a.rect(5, 30, 42, 30, 'e')
    a.rect(6, 50, 41, 51, 'a'); a.rect(6, 51, 41, 51, 'e')
    big = ['..a..', '..a..', 'aawaa', '..a..', '..a..']
    for x, y in ((9, 34), (34, 42)): _rows(a, x, y, big)
    for x, y in ((35, 34), (9, 43)): _rows(a, x, y, ['.aa.', 'aa..', 'a...', 'aa..', '.aa.'])
    for x, y in ((18, 36), (30, 37), (16, 46), (28, 47), (22, 41)): a.put(x, y, 'b')
    # footboard with the phases of the moon
    _box(a, 1, 53, 46, 63); a.rect(2, 54, 45, 54, 'a'); a.rect(2, 55, 45, 55, 'e')
    for x, r in ((8, ['.a.', 'a..', 'a..', '.a.']), (15, ['.aa.', 'aa..', 'aa..', '.aa.']), (22, ['.aa.', 'abba', 'aaaa', '.aa.']),
                 (29, ['.aa.', '..aa', '..aa', '.aa.']), (37, ['.a.', '..a', '..a', '.a.'])):
        _rows(a, x, 57, r)


def _draw_telescope(a):
    # tripod
    for k in range(20):
        y = 27 + k
        for x in (15 - k // 2, 16 + k // 2): a.rect(x, y, x + 1, y, 'e'); a.put(x, y, 'a')
        a.rect(15, y, 16, min(y, 42), 'e')
    a.rect(4, 46, 8, 47, 'e'); a.rect(24, 46, 28, 47, 'e'); a.rect(10, 37, 21, 37, 'e')
    # tube, pointing up to the right in even steps
    s = set()
    for k in range(12):
        x, y = 3 + 2 * k, 31 - k
        h = 5 if k < 4 else 7 if k < 9 else 9
        s |= {(xx, yy) for xx in (x, x + 1) for yy in range(y - h // 2 - 1, y + h // 2 + 1)}
    for x, y in s:
        edge = any((x + dx, y + dy) not in s for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
        a.put(x, y, 'd' if edge else 'm')
    for x, y in s:
        if a.get(x, y) == 'm' and a.get(x, y - 1) == 'd': a.put(x, y, 'l')
    for k in (4, 9):  # gold bands
        for x in (3 + 2 * k, 4 + 2 * k):
            ys = [y for xx, y in s if xx == x]
            for y in ys: a.put(x, y, 'a')
            a.put(x, min(ys), 'e'); a.put(x, max(ys), 'e'); a.put(x, min(ys) + 1, 'b')
    ys = [y for x, y in s if x == 26]
    a.rect(26, min(ys) + 1, 26, max(ys) - 1, 'w')
    a.ellipse(16, 28.5, 2.6, 2.6, 'e'); a.ellipse(16, 28.5, 1.6, 1.6, 'a')


def _draw_planet_rug(a):
    a.ellipse(32, 16, 31.5, 15.8, 'd'); a.ellipse(32, 16, 30, 14.4, 'a'); a.ellipse(32, 16, 28.4, 13, 'm')
    # ringed planet
    a.ellipse(32, 16, 17, 4.6, 'e'); a.ellipse(32, 16, 15.6, 3.4, 'b'); a.ellipse(32, 16, 12, 2, 'm')
    a.ellipse(32, 15.5, 9.4, 8.6, 'e'); a.ellipse(32, 15.5, 8.4, 7.6, 'a')
    a.rect(26, 11, 34, 12, 'b'); a.rect(25, 14, 30, 14, 'b'); a.rect(31, 20, 37, 20, 'e')
    for x in range(20, 44):
        y = 17 if 24 <= x < 40 else 16
        a.rect(x, y, x, y + 1, 'b'); a.put(x, y + 2, 'e')
    for x, y in ((13, 11), (50, 10), (47, 22), (17, 22)): _rows(a, x - 1, y - 1, ['.w.', 'www', '.w.'])
    for x, y in ((10, 17), (22, 7), (42, 6), (54, 16), (38, 26), (24, 26)): a.rect(x, y, x + 1, y, 'l')


def _draw_porthole(a):
    a.ellipse(16, 16, 15.6, 15.6, 'e'); a.ellipse(16, 16, 14.6, 14.6, 'a')
    for x, y in ((8, 4), (9, 3), (10, 3), (4, 8), (3, 9), (3, 10), (5, 6), (6, 5), (11, 2), (12, 2), (2, 11), (2, 12)): a.put(x, y, 'b')
    for x, y in ((15, 1), (15, 28), (1, 15), (28, 15), (5, 24), (24, 5), (25, 24)): a.rect(x, y, x + 1, y + 1, 'e')
    a.ellipse(16, 16, 11.6, 11.6, 'e'); a.ellipse(16, 16, 10.6, 10.6, 'm')
    # moon ground, planet, stars
    s = {(x, y) for y in range(20, 27) for x in range(5, 27) if ((x + .5 - 16) / 10.6) ** 2 + ((y + .5 - 16) / 10.6) ** 2 <= 1}
    for x, y in s:
        if y >= 21 + (abs(x - 15) // 5): a.put(x, y, 'w')
    a.rect(12, 23, 14, 23, 'l'); a.rect(18, 24, 21, 24, 'l')
    a.ellipse(19.5, 12, 3.6, 3.6, 'a'); a.rect(17, 10, 19, 10, 'b'); a.rect(19, 14, 21, 14, 'e')
    for x, y in ((9, 13), (13, 8), (12, 16), (24, 17), (22, 7)): a.put(x, y, 'w')
    _rows(a, 9, 9, ['.w.', 'www', '.w.'])


def _draw_leaf_bed(a):
    # wooden posts holding a leafy canopy
    a.rect(4, 6, 43, 30, 'e'); a.rect(5, 8, 42, 24, 'a')
    for x in (14, 24, 34): a.rect(x, 8, x, 24, 'e')
    a.rect(5, 22, 42, 26, 'w')
    _pillow(a, 8, 22); _pillow(a, 25, 39)
    _blanket(a, 5, 42)
    for x, y in ((11, 37), (24, 40), (36, 36), (15, 47), (32, 47)):  # leaves on the blanket
        _rows(a, x - 2, y - 1, ['.ww.', 'wwwl', '.wl.'])
    for x0 in (1, 43): _box(a, x0, 4, x0 + 3, 63, _ACCENT)
    _box(a, 1, 53, 46, 63, _ACCENT); a.rect(8, 56, 39, 60, 'e'); a.rect(9, 57, 38, 59, 'a'); a.rect(9, 57, 38, 57, 'b')
    _blob(a, [[5, 5, 5, 4.6], [13, 4, 5.4, 3.8], [22, 3.6, 5.6, 3.6], [31, 3.8, 5.6, 3.6], [39, 4.4, 5, 4], [43.4, 6, 4.4, 4.4]], 'm', 'l', 'd')
    for x, h in ((3, 12), (44, 14)):  # trailing vines
        for k in range(h): a.put(x + (k // 2) % 2, 8 + k, 'd')
        for k in range(1, h, 4): a.rect(x, 8 + k, x + 1, 9 + k, 'm'); a.put(x, 8 + k, 'l')
    for x, y in ((10, 4), (20, 3), (29, 4), (38, 5)): a.rect(x, y, x + 1, y, 'w')


def _draw_mushroom(a):
    _shape(a, [[y, 5, 10] for y in range(20, 28)] + [[28, 4, 11], [29, 4, 11], [30, 4, 11], [31, 5, 10]], _ACCENT)
    a.rect(6, 20, 9, 21, 'e')
    _shape(a, [[10, 5, 10], [11, 3, 12], [12, 2, 13], [13, 1, 14], [14, 1, 14]] + [[y, 0, 15] for y in range(15, 19)] + [[19, 1, 14], [20, 3, 12]])
    a.rect(5, 12, 7, 14, 'w'); a.rect(10, 13, 11, 14, 'w'); a.rect(2, 16, 3, 17, 'w'); a.rect(8, 16, 10, 17, 'w'); a.rect(13, 16, 13, 17, 'w')


def _draw_pet_basket(a):
    # woven basket, cushion inside, a bone-shaped toy
    a.ellipse(16, 36, 15.6, 7, 'e'); a.ellipse(16, 36, 14.6, 6, 'a')
    a.ellipse(16, 37, 12.6, 5, 'd'); a.ellipse(16, 37.4, 11.6, 4.2, 'm'); a.rect(8, 35, 18, 35, 'l'); a.rect(7, 36, 10, 36, 'l')
    _shape(a, [[38, 0, 6], [38, 25, 31], [39, 0, 9], [39, 22, 31], [40, 0, 31], [41, 0, 31], [42, 1, 30], [43, 1, 30], [44, 2, 29], [45, 3, 28], [46, 4, 27], [47, 6, 25]], _ACCENT)
    for r, y in enumerate((41, 43, 45)):
        for x in range(3 + (r % 2) * 2, 29, 4):
            if a.get(x + 1, y) == 'a' or a.get(x + 1, y) == 'b': a.rect(x, y, x + 1, y, 'e')
    _rows(a, 12, 35, ['ww....ww', 'wwwwwwww', 'wwwwwwww', 'ww....ww'])


def _draw_fairy_lights(a):
    ys = [2, 3, 4, 5, 5, 6, 6, 6, 6, 5, 5, 4, 3, 2, 1, 1]
    for i, y in enumerate(ys + ys[::-1][2:] + [2, 1]):
        if i < 32: a.put(i, y, 'd')
    a.rect(0, 0, 1, 2, 'd'); a.rect(15, 0, 16, 1, 'd'); a.rect(30, 0, 31, 2, 'd')
    for i, (x, y) in enumerate([(2, 5), (6, 7), (11, 6), (18, 5), (23, 7), (27, 5)]):
        f, l, d = _ACCENT if i % 2 == 0 else _MAIN
        a.rect(x, y, x + 1, y, 'd')
        _shape(a, [[y + 1, x - 1, x + 2], [y + 2, x - 1, x + 2], [y + 3, x - 1, x + 2], [y + 4, x - 1, x + 2], [y + 5, x, x + 1]], (f, l, d))
        a.put(x, y + 2, 'w')


def _starter_art(slot, draw_fn, **kw):
    cw, ch = canvas_size(slot)
    art = _Art(cw, ch)
    draw_fn(art, **kw)
    return art.cells_list()


STARTER_FURNITURE = [
    {"name": "Cozy Bed", "slot": "bed", "rarity": "common", "price": 15, "color": "#7692f9", "accent": "#c98a52",
     "pixels": _starter_art("bed", _draw_bed, starry=False)},
    {"name": "Starry Bed", "slot": "bed", "rarity": "rare", "price": 60, "color": "#5d5878", "accent": "#f9c076",
     "pixels": _starter_art("bed", _draw_bed, starry=True)},
    {"name": "Oak Desk", "slot": "desk", "rarity": "common", "price": 20, "color": "#a8743e", "accent": "#e9b82f",
     "pixels": _starter_art("desk", _draw_desk)},
    {"name": "Oak Bookshelf", "slot": "bookshelf", "rarity": "common", "price": 25, "color": "#a8743e", "accent": "#76d4f9",
     "pixels": _starter_art("bookshelf", _draw_bookshelf)},
    {"name": "Round Rug", "slot": "rug", "rarity": "common", "price": 10, "color": "#f99176", "accent": "#f9c076",
     "pixels": _starter_art("rug", _draw_big_rug)},
    {"name": "Star Rug", "slot": "rug_small", "rarity": "uncommon", "price": 30, "color": "#7692f9", "accent": "#f9c076",
     "pixels": _starter_art("rug_small", _draw_star_rug)},
    {"name": "Sunny Window", "slot": "window", "rarity": "common", "price": 15, "color": "#fffcf6", "accent": "#76d4f9",
     "pixels": _starter_art("window", _draw_window, night=False)},
    {"name": "Moon Window", "slot": "window", "rarity": "rare", "price": 60, "color": "#3a3a5c", "accent": "#f9c076",
     "pixels": _starter_art("window", _draw_window, night=True)},
    {"name": "Framed Picture", "slot": "picture", "rarity": "common", "price": 10, "color": "#8f5a2f", "accent": "#f9c076",
     "pixels": _starter_art("picture", _draw_picture)},
    {"name": "Pennant Banner", "slot": "banner", "rarity": "common", "price": 12, "color": "#f976e4", "accent": "#76e9f9",
     "pixels": _starter_art("banner", _draw_banner)},
    {"name": "Trophy Shelf", "slot": "banner", "rarity": "common", "price": 15, "color": "#8f5a2f", "accent": "#e9b82f",
     "pixels": _starter_art("banner", _draw_trophy_shelf)},
    {"name": "Wall Clock", "slot": "picture", "rarity": "common", "price": 15, "color": "#8f5a2f", "accent": "#fffcf6",
     "pixels": _starter_art("picture", _draw_clock)},
    {"name": "Star Poster", "slot": "picture", "rarity": "uncommon", "price": 25, "color": "#7692f9", "accent": "#f9c076",
     "pixels": _starter_art("picture", _draw_poster)},
    {"name": "Wall Mirror", "slot": "picture", "rarity": "uncommon", "price": 30, "color": "#e9b82f", "accent": "#86dcef",
     "pixels": _starter_art("picture", _draw_mirror)},
    {"name": "Potted Plant", "slot": "plant", "rarity": "common", "price": 15, "color": "#4caf6a", "accent": "#c06a3a",
     "pixels": _starter_art("plant", _draw_plant)},
    {"name": "Floor Lamp", "slot": "plant", "rarity": "common", "price": 20, "color": "#f9c076", "accent": "#5d5878",
     "pixels": _starter_art("plant", _draw_lamp)},
    {"name": "Small Tree", "slot": "tree", "rarity": "uncommon", "price": 30, "color": "#4caf6a", "accent": "#a8743e",
     "pixels": _starter_art("tree", _draw_tree)},
    {"name": "Stone Fireplace", "slot": "desk", "rarity": "rare", "price": 70, "color": "#9a93a8", "accent": "#f98f3c",
     "pixels": _starter_art("desk", _draw_fireplace)},
    {"name": "Comfy Armchair", "slot": "bookshelf", "rarity": "common", "price": 25, "color": "#3f9c8f", "accent": "#f9c076",
     "pixels": _starter_art("bookshelf", _draw_armchair)},
    {"name": "Grandfather Clock", "slot": "tree", "rarity": "uncommon", "price": 35, "color": "#9a5f38", "accent": "#e9b82f",
     "pixels": _starter_art("tree", _draw_grandfather)},
    {"name": "Tea Table", "slot": "plant", "rarity": "common", "price": 15, "color": "#b57a45", "accent": "#e8705f",
     "pixels": _starter_art("plant", _draw_tea_table)},
    {"name": "Upright Piano", "slot": "desk", "rarity": "rare", "price": 70, "color": "#8a4b3c", "accent": "#e9b82f",
     "pixels": _starter_art("desk", _draw_piano)},
    {"name": "Toy Chest", "slot": "bookshelf", "rarity": "common", "price": 25, "color": "#5b8def", "accent": "#d99a55",
     "pixels": _starter_art("bookshelf", _draw_toy_chest)},
    {"name": "Guitar", "slot": "plant", "rarity": "uncommon", "price": 30, "color": "#e08a3c", "accent": "#7a4a2c",
     "pixels": _starter_art("plant", _draw_guitar)},
    {"name": "Checker Rug", "slot": "rug", "rarity": "common", "price": 15, "color": "#e8705f", "accent": "#f9c076",
     "pixels": _starter_art("rug", _draw_checker_rug)},
    {"name": "Fish Tank", "slot": "desk", "rarity": "rare", "price": 70, "color": "#b57a45", "accent": "#4fb6e0",
     "pixels": _starter_art("desk", _draw_fish_tank)},
    {"name": "Cactus", "slot": "plant", "rarity": "common", "price": 12, "color": "#4caf6a", "accent": "#d9774a",
     "pixels": _starter_art("plant", _draw_cactus)},
    {"name": "Flower Window", "slot": "window", "rarity": "uncommon", "price": 35, "color": "#f08aa8", "accent": "#5fbf74",
     "pixels": _starter_art("window", _draw_flower_window)},
    {"name": "Plant Shelf", "slot": "banner", "rarity": "common", "price": 15, "color": "#4caf6a", "accent": "#c98a52",
     "pixels": _starter_art("banner", _draw_plant_shelf)},
    {"name": "Treasure Chest", "slot": "bookshelf", "rarity": "epic", "price": 150, "color": "#9a5f38", "accent": "#f2c230",
     "pixels": _starter_art("bookshelf", _draw_treasure)},
    {"name": "Suit of Armor", "slot": "bookshelf", "rarity": "rare", "price": 80, "color": "#a3aec2", "accent": "#d9534f",
     "pixels": _starter_art("bookshelf", _draw_armor)},
    {"name": "World Map", "slot": "banner", "rarity": "common", "price": 15, "color": "#5fae78", "accent": "#b57a45",
     "pixels": _starter_art("banner", _draw_world_map)},
    {"name": "Globe", "slot": "plant", "rarity": "uncommon", "price": 30, "color": "#4f8fe0", "accent": "#d9a441",
     "pixels": _starter_art("plant", _draw_globe)},
    {"name": "Celestial Bed", "slot": "bed", "rarity": "epic", "price": 150, "color": "#7a58c0", "accent": "#ecb93f",
     "pixels": _starter_art("bed", _draw_celestial_bed)},
    {"name": "Telescope", "slot": "bookshelf", "rarity": "rare", "price": 70, "color": "#6a7fd6", "accent": "#e9b82f",
     "pixels": _starter_art("bookshelf", _draw_telescope)},
    {"name": "Planet Rug", "slot": "rug", "rarity": "uncommon", "price": 35, "color": "#4a4a8c", "accent": "#f0a860",
     "pixels": _starter_art("rug", _draw_planet_rug)},
    {"name": "Space Porthole", "slot": "window", "rarity": "rare", "price": 70, "color": "#3a3a6c", "accent": "#c9a24a",
     "pixels": _starter_art("window", _draw_porthole)},
    {"name": "Leafy Bed", "slot": "bed", "rarity": "rare", "price": 60, "color": "#4caf6a", "accent": "#b57a45",
     "pixels": _starter_art("bed", _draw_leaf_bed)},
    {"name": "Mushroom Stool", "slot": "plant", "rarity": "common", "price": 12, "color": "#e2574c", "accent": "#f0d9b5",
     "pixels": _starter_art("plant", _draw_mushroom)},
    {"name": "Pet Basket", "slot": "bookshelf", "rarity": "common", "price": 20, "color": "#f08aa8", "accent": "#c98a52",
     "pixels": _starter_art("bookshelf", _draw_pet_basket)},
    {"name": "Fairy Lights", "slot": "banner", "rarity": "uncommon", "price": 30, "color": "#4caf6a", "accent": "#f9c94e",
     "pixels": _starter_art("banner", _draw_fairy_lights)},
]


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------


def _clean_pixels(raw, cw: int, ch: int) -> str:
    if not isinstance(raw, list) or not raw:
        raise ValueError("Draw the furniture first")
    if len(raw) > cw * ch:
        raise ValueError("Too many pixels")
    seen = {}
    for cell in raw:
        if not (isinstance(cell, list) and len(cell) == 3):
            raise ValueError("Bad pixel")
        x, y, paint = cell
        if not (isinstance(x, int) and isinstance(y, int) and 0 <= x < cw and 0 <= y < ch
                and paint in "mldabekw"):
            raise ValueError("Bad pixel")
        seen[(x, y)] = paint
    return json.dumps([[x, y, c] for (x, y), c in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0]))])


def furniture_dict(row) -> dict:
    d = dict(row)
    t = FURNITURE_TYPES.get(d.get("slot"), {"fw": 1, "fh": 1, "overhang": 0})
    d["fw"] = int(d["fw"]) if d.get("fw") is not None else t["fw"]
    d["fh"] = int(d["fh"]) if d.get("fh") is not None else t["fh"]
    d["overhang"] = int(d["overhang"]) if d.get("overhang") is not None else t["overhang"]
    d["canvas_w"] = d["fw"] * TILE
    d["canvas_h"] = d["fh"] * TILE + d["overhang"]
    d["key"] = f"furn:{row['id']}"
    d["shape"] = "custom"
    d["pixels"] = json.loads(row["pixels"]) if isinstance(row["pixels"], str) else row["pixels"]
    return d


def _legacy_slot(slot: str, name: str) -> str:
    if slot in FURNITURE_TYPES:
        return slot
    low = (name or "").lower()
    if slot == "wall":
        return "banner" if any(word in low for word in ("banner", "shelf", "trophy")) else "picture"
    if slot == "corner":
        return "tree" if "tree" in low else "plant"
    return "plant"


def _resample_legacy_pixels(raw, cw: int, ch: int):
    """Map old 24x24 Workshop art into a new canvas by nearest pixel."""
    if not isinstance(raw, list):
        return []
    seen = {}
    for cell in raw:
        if not (isinstance(cell, (list, tuple)) and len(cell) == 3):
            continue
        x, y, paint = cell
        if not (isinstance(x, int) and isinstance(y, int)):
            continue
        nx = min(cw - 1, max(0, x * cw // OLD_W))
        ny = min(ch - 1, max(0, y * ch // OLD_H))
        seen[(nx, ny)] = paint
    return [[x, y, p] for (x, y), p in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0]))]


def migrate_furniture(conn):
    """Move saved 24x24 designs and old slot names onto the new piece canvases."""
    rows = conn.execute(
        "SELECT * FROM custom_furniture WHERE fw IS NULL OR fh IS NULL OR overhang IS NULL"
    ).fetchall()
    for row in rows:
        slot = _legacy_slot(row["slot"], row["name"])
        t = FURNITURE_TYPES[slot]
        cw, ch = t["fw"] * TILE, t["fh"] * TILE + t["overhang"]
        try:
            raw = json.loads(row["pixels"]) if isinstance(row["pixels"], str) else (row["pixels"] or [])
        except (TypeError, ValueError):
            raw = []
        pixels = _resample_legacy_pixels(raw, cw, ch)
        conn.execute(
            "UPDATE custom_furniture SET slot=?, fw=?, fh=?, overhang=?, pixels=? WHERE id=?",
            (slot, t["fw"], t["fh"], t["overhang"], json.dumps(pixels), row["id"]),
        )
    return len(rows)


def ensure_starter_furniture(conn):
    """Seed the official starter furniture pieces, refreshing their art on boot."""
    migrate_furniture(conn)
    n = "2026-12-21T00:00:00"
    for item in STARTER_FURNITURE:
        slot = item["slot"]
        t = FURNITURE_TYPES[slot]
        pixels = json.dumps(item["pixels"])
        row = conn.execute("SELECT * FROM custom_furniture WHERE lower(name)=lower(?)", (item["name"],)).fetchone()
        if row:
            if row["official"] and row["artist"] == "Habit Hero":
                conn.execute(
                    """UPDATE custom_furniture SET slot=?, fw=?, fh=?, overhang=?, rarity=?, price=?,
                              color=?, accent=?, pixels=? WHERE id=?""",
                    (slot, t["fw"], t["fh"], t["overhang"], item["rarity"], item["price"],
                     item["color"], item["accent"], pixels, row["id"]),
                )
            continue
        conn.execute(
            """INSERT INTO custom_furniture (name, slot, fw, fh, overhang, rarity, price, color, accent,
                                             pixels, official, artist, license, credit_url, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'Habit Hero', 'CC-BY-4.0', NULL, ?, ?)""",
            (item["name"], slot, t["fw"], t["fh"], t["overhang"], item["rarity"], item["price"],
             item["color"], item["accent"], pixels, n, n),
        )


def save_custom_furniture(conn, data: dict, by_player, official: bool = False,
                          artist: str | None = None, license: str | None = None,
                          credit_url: str | None = None) -> dict:
    import heroes

    heroes.assert_design_rights(conn, by_player)
    name = (data.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give the furniture a name")
    slot = data.get("slot")
    if slot not in FURNITURE_TYPES:
        raise ValueError("Pick where it goes in the room")
    t = FURNITURE_TYPES[slot]
    fw, fh, oh = t["fw"], t["fh"], t["overhang"]
    cw, ch = fw * TILE, fh * TILE + oh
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
    if not by_player["is_gm"]:
        price = RARITY_PRICES.get(rarity, 20)  # only a game master sets prices
    if price < 0:
        raise ValueError("Price cannot be negative")
    pixels = _clean_pixels(data.get("pixels"), cw, ch)
    n = heroes.now_iso()
    item_id = data.get("id")
    if item_id:
        item_id = int(item_id)
        old = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (item_id,)).fetchone()
        if not old:
            raise ValueError("Furniture not found")
        if old["official"] and not official:
            raise ValueError("Official designs can't be edited. Remix it instead.")
        heroes.assert_design_rights(conn, by_player, old)
        if not by_player["is_gm"]:
            price = old["price"]
        conn.execute(
            """UPDATE custom_furniture SET name=?, slot=?, fw=?, fh=?, overhang=?, rarity=?, price=?,
                      color=?, accent=?, pixels=?, updated=? WHERE id=?""",
            (name, slot, fw, fh, oh, rarity, price, color, accent, pixels, n, item_id),
        )
        conn.execute(
            "UPDATE player_furniture SET updated=? WHERE furniture_id=?", (n, item_id)
        )
        reconcile_placements(conn, item_id)
    else:
        item_id = conn.execute(
            """INSERT INTO custom_furniture (name, slot, fw, fh, overhang, rarity, price, color, accent, pixels,
                                             official, artist, license, credit_url, created, updated, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, slot, fw, fh, oh, rarity, price, color, accent, pixels,
             1 if official else 0,
             (artist or data.get("artist") or ("Habit Hero" if official else None)) if official else None,
             (license or data.get("license") or ("CC-BY-4.0" if official else None)) if official else None,
             (credit_url or data.get("credit_url")) if official else None,
             n, n, None if official else by_player["id"]),
        ).lastrowid
        heroes.note_remix(conn, "custom_furniture", item_id, data, official)
    return furniture_dict(conn.execute("SELECT * FROM custom_furniture WHERE id=?", (item_id,)).fetchone())


def delete_custom_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    item_id = int(data.get("id") or data.get("furniture_id"))
    row = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (item_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    if row["official"]:
        raise ValueError("Official designs can't be deleted")
    heroes.assert_design_rights(conn, by_player, row)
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
        heroes.clock.today(), by_player["name"], note=f"Bought {item['name']}",
    )
    cur = conn.execute(
        """INSERT INTO player_furniture (player_id, furniture_id, spot, source, ledger_id, created, updated)
           VALUES (?, ?, NULL, 'shop', ?, ?, ?)""",
        (player_id, furniture_id, lid, n, n),
    )
    return {"ledger_id": lid, "owned_id": cur.lastrowid}


def _placed_rows(conn, player_id):
    return conn.execute(
        """SELECT pf.*, cf.slot FROM player_furniture pf
           JOIN custom_furniture cf ON cf.id = pf.furniture_id
           WHERE pf.player_id=? AND pf.x IS NOT NULL AND pf.y IS NOT NULL""",
        (player_id,),
    ).fetchall()


def _overlaps(ax, ay, aw, ah, bx, by, bw, bh):
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def migrate_legacy_spots(conn):
    """Move furniture placed in the old fixed spots onto free-placement coordinates once."""
    for row in conn.execute(
            "SELECT id, spot FROM player_furniture WHERE spot IS NOT NULL AND x IS NULL").fetchall():
        coords = LEGACY_SPOT_COORDS.get(row["spot"])
        if coords is None:
            conn.execute("UPDATE player_furniture SET spot=NULL WHERE id=?", (row["id"],))
            continue
        conn.execute("UPDATE player_furniture SET x=?, y=?, spot=NULL WHERE id=?",
                     (coords[0], coords[1], row["id"]))


def _placement_fits(x, y, slot):
    fw, fh = footprint(slot)
    return 0 <= x and 0 <= y and x + fw <= GRID_COLS and y + fh <= zone_rows(slot)


def _collides(x, y, slot, accepted):
    if is_rug(slot):
        return False
    fw, fh = footprint(slot)
    wall = is_wall(slot)
    for ax, ay, aslot in accepted:
        if is_rug(aslot) or is_wall(aslot) != wall:
            continue
        aw, ah = footprint(aslot)
        if _overlaps(x, y, fw, fh, ax, ay, aw, ah):
            return True
    return False


def reconcile_placements(conn, furniture_id=None):
    """Fit saved placements to the current grid/canvases.

    A piece that is now off-grid or overlaps another piece is moved to the nearest
    free tile; if there is no room it goes back into storage instead of being lost.
    """
    query = """SELECT pf.id, pf.player_id, pf.furniture_id, pf.x, pf.y, cf.slot
               FROM player_furniture pf JOIN custom_furniture cf ON cf.id = pf.furniture_id
               WHERE pf.x IS NOT NULL AND pf.y IS NOT NULL"""
    rows = conn.execute(query + " ORDER BY pf.id").fetchall()
    by_player = {}
    for row in rows:
        by_player.setdefault(row["player_id"], []).append(row)
    moved = 0
    for row_list in by_player.values():
        ordered = sorted(
            row_list,
            key=lambda r: (0 if furniture_id is not None and r["furniture_id"] == furniture_id else 1, r["id"]),
        )
        accepted = []
        for row in ordered:
            slot = row["slot"]
            x, y = row["x"], row["y"]
            if not _placement_fits(x, y, slot) or _collides(x, y, slot, accepted):
                fw, fh = footprint(slot)
                rows_max = zone_rows(slot)
                best = None
                best_d = None
                for ny in range(max(0, rows_max - fh) + 1):
                    for nx in range(max(0, GRID_COLS - fw) + 1):
                        if _collides(nx, ny, slot, accepted):
                            continue
                        d = (nx - x) ** 2 + (ny - y) ** 2
                        if best_d is None or d < best_d or (d == best_d and (ny, nx) < (best[1], best[0])):
                            best, best_d = (nx, ny), d
                if best is None:
                    conn.execute("UPDATE player_furniture SET x=NULL, y=NULL, spot=NULL WHERE id=?", (row["id"],))
                    moved += 1
                    continue
                x, y = best
                conn.execute("UPDATE player_furniture SET x=?, y=?, spot=NULL WHERE id=?", (x, y, row["id"]))
                moved += 1
            accepted.append((x, y, slot))
    return moved


def place_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    owned_id = int(data["owned_id"])
    row = conn.execute("SELECT * FROM player_furniture WHERE id=?", (owned_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    _assert_owner_or_gm(conn, by_player, row["player_id"])
    item = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (row["furniture_id"],)).fetchone()
    slot = item["slot"]
    if slot not in FURNITURE_TYPES:
        raise ValueError("Furniture not found")
    fw, fh = footprint(slot)
    on_wall = is_wall(slot)
    rows_max = zone_rows(slot)
    try:
        x = int(data["x"])
        y = int(data["y"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Pick a tile in the room")
    if x < 0 or y < 0 or x + fw > GRID_COLS or y + fh > rows_max:
        raise ValueError("That doesn't fit there")
    # Rugs are underlays: they may overlap anything. Other pieces cannot overlap
    # another solid piece in the same zone (wall pieces vs floor pieces).
    if not is_rug(slot):
        for other in _placed_rows(conn, row["player_id"]):
            if other["id"] == owned_id:
                continue
            if is_wall(other["slot"]) != on_wall:
                continue
            if is_rug(other["slot"]):
                continue
            ow, oh = footprint(other["slot"])
            if _overlaps(x, y, fw, fh, other["x"], other["y"], ow, oh):
                raise ValueError("Something is already there")
    conn.execute("UPDATE player_furniture SET x=?, y=?, spot=NULL, updated=? WHERE id=?",
                 (x, y, heroes.now_iso(), owned_id))
    return {"owned_id": owned_id, "x": x, "y": y}


def remove_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    owned_id = int(data["owned_id"])
    row = conn.execute("SELECT * FROM player_furniture WHERE id=?", (owned_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    _assert_owner_or_gm(conn, by_player, row["player_id"])
    conn.execute("UPDATE player_furniture SET x=NULL, y=NULL, spot=NULL, updated=? WHERE id=?",
                 (heroes.now_iso(), owned_id))
    return {"owned_id": owned_id, "x": None, "y": None}


# Every hero starts with a free bed and small rug, placed, so no room is empty.
STARTER_ROOM = (("Cozy Bed", 0, 0), ("Star Rug", 0, 3))


def grant_starter_room(conn, player_id: int) -> int:
    """Give one hero the free starter pieces they don't own yet. Returns pieces given."""
    given = 0
    for name, x, y in STARTER_ROOM:
        item = conn.execute(
            "SELECT id, slot FROM custom_furniture WHERE lower(name)=lower(?) AND official=1", (name,)
        ).fetchone()
        if not item:
            continue
        owned_id = give_furniture(conn, player_id, item["id"], source="starter")
        if owned_id is None:
            continue
        given += 1
        accepted = [(r["x"], r["y"], r["slot"]) for r in _placed_rows(conn, player_id) if r["id"] != owned_id]
        if _placement_fits(x, y, item["slot"]) and not _collides(x, y, item["slot"], accepted):
            conn.execute("UPDATE player_furniture SET x=?, y=? WHERE id=?", (x, y, owned_id))
    return given


def grant_starter_rooms(conn) -> int:
    """Once per hero: hand out the starter pieces (heroes who got them are skipped)."""
    total = 0
    for row in conn.execute(
            """SELECT id FROM players WHERE id NOT IN
               (SELECT player_id FROM player_furniture WHERE source='starter')""").fetchall():
        total += grant_starter_room(conn, row["id"])
    return total


def give_furniture(conn, player_id: int, furniture_id: int, source: str = "loot",
                   ledger_id: int | None = None) -> int | None:
    """Give a hero a furniture piece. Returns the owned row id, or None if owned."""
    if conn.execute("SELECT 1 FROM player_furniture WHERE player_id=? AND furniture_id=?",
                    (player_id, furniture_id)).fetchone():
        return None
    import heroes
    n = heroes.now_iso()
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
                "spot": r["spot"], "x": r["x"], "y": r["y"], "source": r["source"],
                "name": f["name"], "slot": f["slot"], "rarity": f["rarity"], "price": f["price"],
                "color": f["color"], "accent": f["accent"], "pixels": f["pixels"],
                "fw": f["fw"], "fh": f["fh"], "overhang": f["overhang"],
                "canvas_w": f["canvas_w"], "canvas_h": f["canvas_h"],
                "official": f["official"], "artist": f.get("artist"), "license": f.get("license"),
            })
    rooms = [get_room(conn, pid) for pid in player_ids]
    return {"furniture": furniture, "player_furniture": owned, "rooms": rooms}
