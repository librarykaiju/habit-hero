"""Hero rooms: starter furniture, furniture shop, placement and room payload."""

import json

import loot

W = H = 24
FURNITURE_SLOTS = ("bed", "desk", "rug", "window", "wall", "corner")
# Free-placement grid: 13 columns across the room, 3 rows on the wall (above the
# trophy shelf) and 7 rows on the floor. Each cell is 24x24 scene units.
GRID_COLS = 13
WALL_ROWS = 2
FLOOR_ROWS = 7
CELL = 24
WALL_SLOTS = ("window", "wall")
FOOTPRINTS = {
    "bed": (3, 4),
    "desk": (3, 3),
    "rug": (4, 2),
    "corner": (2, 2),
    "window": (2, 2),
    "wall": (2, 2),
}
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


def _poly(c, pts, p):
    """Fill a polygon on the 24x24 grid (pixel centers inside the edges)."""
    n = len(pts)
    for y in range(H):
        for x in range(W):
            px, py = x + 0.5, y + 0.5
            inside = False
            j = n - 1
            for i in range(n):
                xi, yi = pts[i]
                xj, yj = pts[j]
                if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
                    inside = not inside
                j = i
            if inside:
                _put(c, x, y, p)


def _cells(c):
    return [[x, y, p] for (x, y), p in sorted(c.items(), key=lambda kv: (kv[0][1], kv[0][0]))]


def _star(c, cx, cy, p, s=2):
    for d in range(-s, s + 1):
        _put(c, cx + d, cy, p)
        _put(c, cx, cy + d, p)
    for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        _put(c, cx + dx, cy + dy, p)


def _bed_cells(color, accent, starry=False):
    """Classic wooden-frame bed: headboard flush at the wall, pillow, blanket, footboard."""
    c = {}
    # headboard against the wall (starts at row 0 so the bed sits flush)
    _rect(c, 3, 0, 20, 2, "a")
    # wooden side rails
    _rect(c, 3, 3, 4, 19, "a")
    _rect(c, 19, 3, 20, 19, "a")
    # sheet / mattress
    _rect(c, 5, 3, 18, 19, "w")
    # one wide pillow with a soft shadow
    _rect(c, 6, 4, 17, 8, "w")
    _paint(c, [(6, 8), (7, 8), (8, 8), (9, 8), (10, 8), (11, 8), (12, 8), (13, 8), (14, 8),
               (15, 8), (16, 8), (17, 8)], "l")
    # turned-back sheet
    _rect(c, 5, 9, 18, 10, "w")
    _paint(c, [(5, 9), (6, 9), (7, 9), (8, 9), (9, 9), (10, 9), (11, 9), (12, 9), (13, 9),
               (14, 9), (15, 9), (16, 9), (17, 9), (18, 9)], "l")
    # blanket with folded top edge
    _rect(c, 5, 11, 18, 18, "m")
    _paint(c, [(6, 11), (7, 11), (8, 11), (9, 11), (10, 11), (11, 11), (12, 11), (13, 11),
               (14, 11), (15, 11), (16, 11), (17, 11)], "l")
    _paint(c, [(5, 11), (5, 12), (5, 13), (5, 14), (5, 15), (5, 16), (5, 17), (5, 18),
               (18, 11), (18, 12), (18, 13), (18, 14), (18, 15), (18, 16), (18, 17), (18, 18),
               (6, 18), (7, 18), (8, 18), (9, 18), (10, 18), (11, 18), (12, 18), (13, 18),
               (14, 18), (15, 18), (16, 18), (17, 18)], "d")
    if starry:
        for (x, y) in [(8, 12), (14, 12), (11, 14), (16, 15), (7, 15), (12, 16)]:
            if (x, y) in c:
                c[(x, y)] = "a"
        _put(c, 11, 12, "w")
        _put(c, 8, 15, "w")
    else:
        _paint(c, [(8, 12), (8, 13), (8, 14), (8, 15), (8, 16),
                   (15, 12), (15, 13), (15, 14), (15, 15), (15, 16)], "d")
    # footboard and legs
    _rect(c, 3, 19, 20, 21, "a")
    _rect(c, 3, 21, 4, 23, "a")
    _rect(c, 19, 21, 20, 23, "a")
    return _cells(c)


def _rug_cells(color, accent, star=False):
    """Flat decorative rug lying on the plank floor."""
    c = {}
    if star:
        # woven border
        _rect(c, 1, 2, 22, 21, "d")
        _rect(c, 2, 3, 21, 20, "a")
        _rect(c, 3, 4, 20, 19, "m")
        # inner border frame
        for x in range(5, 19):
            _put(c, x, 6, "a")
            _put(c, x, 17, "a")
        for y in range(6, 18):
            _put(c, 5, y, "a")
            _put(c, 18, y, "a")
        # woven lattice dots
        for (x, y) in ((8, 8), (12, 8), (16, 8), (8, 15), (16, 15)):
            _put(c, x, y, "l")
        # central star motif
        _star(c, 12, 12, "a", 3)
        _star(c, 12, 12, "m", 1)
        # fringe along the short edges
        for x in range(2, 22, 3):
            _put(c, x, 1, "w")
            _put(c, x, 22, "w")
    else:
        _ellipse(c, 12, 12, 10.8, 8.8, "d")
        _ellipse(c, 12, 12, 9.8, 7.8, "m")
        _ellipse(c, 12, 12, 7.0, 5.4, "a")
        _ellipse(c, 12, 12, 5.4, 4.2, "m")
        _ellipse(c, 12, 12, 2.6, 2.0, "a")
        _paint(c, [(7, 8), (8, 7), (9, 6), (6, 9)], "l")
        _paint(c, [(16, 16), (17, 15), (18, 14), (18, 15)], "d")
        # woven dashes in the outer ring
        for (x, y) in ((6, 11), (7, 9), (9, 7), (12, 5), (15, 7), (17, 10), (17, 14), (15, 16),
                       (12, 18), (9, 17), (6, 15)):
            _put(c, x, y, "d")
    return _cells(c)


def _desk_cells():
    """Classic wooden writing desk: desktop flush at the wall, two drawers, legs."""
    c = {}
    # desktop slab (rows 0..3 so the desk sits flush over the wall seam)
    _rect(c, 1, 0, 22, 3, "m")
    _paint(c, [(2, 0), (3, 0), (4, 0), (5, 0), (6, 0), (7, 0), (8, 0), (9, 0), (10, 0), (11, 0),
               (12, 0), (13, 0), (14, 0), (15, 0), (16, 0), (17, 0), (18, 0), (19, 0), (20, 0),
               (21, 0)], "l")
    _paint(c, [(1, 3), (2, 3), (3, 3), (4, 3), (5, 3), (6, 3), (7, 3), (8, 3), (9, 3), (10, 3),
               (11, 3), (12, 3), (13, 3), (14, 3), (15, 3), (16, 3), (17, 3), (18, 3), (19, 3),
               (20, 3), (21, 3), (22, 3)], "d")
    # book and paper resting on the desktop
    _rect(c, 5, 0, 9, 2, "a")
    _paint(c, [(8, 0), (8, 1), (8, 2)], "w")
    _rect(c, 14, 0, 18, 2, "w")
    _paint(c, [(14, 2), (15, 2), (17, 2)], "l")
    # apron with two drawers
    _rect(c, 3, 4, 20, 12, "m")
    _paint(c, [(3, 4), (4, 4), (5, 4), (6, 4), (7, 4), (8, 4), (9, 4), (10, 4), (11, 4),
               (12, 4), (13, 4), (14, 4), (15, 4), (16, 4), (17, 4), (18, 4), (19, 4),
               (20, 4)], "d")
    # inset drawer fronts
    _paint(c, [(4, 6), (5, 6), (6, 6), (7, 6), (8, 6), (9, 6), (10, 6), (11, 6),
               (12, 6), (13, 6), (14, 6), (15, 6), (16, 6), (17, 6), (18, 6), (19, 6),
               (4, 11), (5, 11), (6, 11), (7, 11), (8, 11), (9, 11), (10, 11), (11, 11),
               (12, 11), (13, 11), (14, 11), (15, 11), (16, 11), (17, 11), (18, 11), (19, 11)], "d")
    for y in range(6, 12):
        _put(c, 4, y, "d"); _put(c, 11, y, "d")
        _put(c, 12, y, "d"); _put(c, 19, y, "d")
    _paint(c, [(7, 8), (8, 8), (7, 9), (8, 9), (15, 8), (16, 8), (15, 9), (16, 9)], "a")
    # legs
    _rect(c, 3, 13, 4, 21, "m")
    _rect(c, 19, 13, 20, 21, "m")
    _paint(c, [(3, 21), (4, 21), (19, 21), (20, 21)], "d")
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
    """Leafy potted plant in a terracotta pot."""
    c = {}
    # pot with a rim and tapered base
    _rect(c, 6, 14, 17, 15, "a")
    _paint(c, [(7, 14), (8, 14), (9, 14)], "w")
    _rect(c, 7, 16, 16, 20, "a")
    _rect(c, 8, 21, 15, 22, "a")
    _paint(c, [(8, 15), (7, 16), (7, 17), (8, 22)], "a")
    # stem
    _rect(c, 11, 11, 12, 14, "d")
    # leafy canopy
    _ellipse(c, 12, 7, 6.2, 4.6, "m")
    _ellipse(c, 7, 9, 3.0, 2.6, "m")
    _ellipse(c, 17, 9, 3.0, 2.6, "m")
    _ellipse(c, 10, 10, 3.0, 2.4, "m")
    _ellipse(c, 14, 10, 3.0, 2.4, "m")
    _ellipse(c, 9, 5, 2.4, 1.8, "l")
    _paint(c, [(8, 3), (9, 3), (10, 3), (7, 5), (8, 4), (11, 2), (12, 2)], "l")
    _paint(c, [(15, 6), (16, 8), (17, 9), (18, 9), (18, 10), (15, 11), (14, 12), (11, 12),
               (13, 11), (19, 10)], "d")
    return _cells(c)


def _floor_lamp_cells():
    """3/4 floor lamp with a tall shade and stand."""
    c = {}
    _ellipse(c, 12, 21, 5, 2, "a")
    _rect(c, 11, 10, 12, 20, "a")
    _rect(c, 10, 3, 13, 3, "m")
    _rect(c, 9, 4, 14, 4, "m")
    _rect(c, 8, 5, 15, 6, "m")
    _rect(c, 7, 7, 16, 9, "m")
    _paint(c, [(10, 3), (9, 4), (8, 5), (7, 7), (7, 8), (8, 6)], "l")
    _paint(c, [(15, 6), (16, 7), (16, 8), (16, 9), (15, 9), (14, 9)], "d")
    _rect(c, 8, 10, 15, 10, "a")
    return _cells(c)


def _small_tree_cells():
    """3/4 small tree in a pot."""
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
    {"name": "Cozy Bed", "slot": "bed", "rarity": "common", "price": 15, "color": "#7692f9", "accent": "#c98a52",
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
    """Seed the official starter furniture pieces, refreshing their art on boot."""
    n = "2026-12-21T00:00:00"
    for item in STARTER_FURNITURE:
        pixels = json.dumps(item["pixels"])
        row = conn.execute("SELECT * FROM custom_furniture WHERE lower(name)=lower(?)", (item["name"],)).fetchone()
        if row:
            if row["official"] and row["artist"] == "Habit Hero":
                conn.execute(
                    """UPDATE custom_furniture SET slot=?, rarity=?, price=?, color=?, accent=?, pixels=?
                       WHERE id=?""",
                    (item["slot"], item["rarity"], item["price"], item["color"], item["accent"],
                     pixels, row["id"]),
                )
            continue
        conn.execute(
            """INSERT INTO custom_furniture (name, slot, rarity, price, color, accent, pixels,
                                             official, artist, license, credit_url, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, 'Habit Hero', 'CC-BY-4.0', NULL, ?, ?)""",
            (item["name"], item["slot"], item["rarity"], item["price"], item["color"], item["accent"],
             pixels, n, n),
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


def footprint(slot: str):
    """Grid cells (width, height) occupied by a furniture slot."""
    return FOOTPRINTS.get(slot, (2, 2))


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


def place_furniture(conn, data: dict, by_player) -> dict:
    import heroes

    owned_id = int(data["owned_id"])
    row = conn.execute("SELECT * FROM player_furniture WHERE id=?", (owned_id,)).fetchone()
    if not row:
        raise ValueError("Furniture not found")
    _assert_owner_or_gm(conn, by_player, row["player_id"])
    item = conn.execute("SELECT * FROM custom_furniture WHERE id=?", (row["furniture_id"],)).fetchone()
    slot = item["slot"]
    fw, fh = footprint(slot)
    on_wall = slot in WALL_SLOTS
    rows_max = WALL_ROWS if on_wall else FLOOR_ROWS
    try:
        x = int(data["x"])
        y = int(data["y"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Pick a tile in the room")
    if x < 0 or y < 0 or x + fw > GRID_COLS or y + fh > rows_max:
        raise ValueError("That doesn't fit there")
    # Rugs are underlays: they may overlap anything. Other pieces cannot overlap
    # another solid piece in the same zone (wall pieces vs floor pieces).
    if slot != "rug":
        for other in _placed_rows(conn, row["player_id"]):
            if other["id"] == owned_id:
                continue
            if (other["slot"] in WALL_SLOTS) != on_wall:
                continue
            if other["slot"] == "rug":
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
                "spot": r["spot"], "x": r["x"], "y": r["y"], "source": r["source"],
                "name": f["name"], "slot": f["slot"], "rarity": f["rarity"], "price": f["price"],
                "color": f["color"], "accent": f["accent"], "pixels": f["pixels"],
                "official": f["official"], "artist": f.get("artist"), "license": f.get("license"),
            })
    rooms = [get_room(conn, pid) for pid in player_ids]
    return {"furniture": furniture, "player_furniture": owned, "rooms": rooms}
