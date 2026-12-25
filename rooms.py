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
    "desk": {"label": "Desk", "fw": 3, "fh": 1, "overhang": 24},
    "bookshelf": {"label": "Bookshelf or wardrobe", "fw": 2, "fh": 1, "overhang": 32},
    "plant": {"label": "Plant or lamp", "fw": 1, "fh": 1, "overhang": 16},
    "tree": {"label": "Small tree", "fw": 1, "fh": 1, "overhang": 32},
    "rug": {"label": "Big rug", "fw": 4, "fh": 2, "overhang": 0},
    "rug_small": {"label": "Small rug", "fw": 2, "fh": 1, "overhang": 0},
    "window": {"label": "Window", "fw": 2, "fh": 2, "overhang": 0},
    "picture": {"label": "Picture, clock or poster", "fw": 1, "fh": 1, "overhang": 0},
    "banner": {"label": "Banner or shelf", "fw": 2, "fh": 1, "overhang": 0},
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
    """A small pixel canvas using the six furniture paints: m l d a k w."""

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
        heroes.date.today(), by_player["name"], note=f"Bought {item['name']}",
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
