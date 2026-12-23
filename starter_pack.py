"""Habit Hero starter pack.

A ready-made game for a new family: 21 habits, 14 weekly quests, 17 bounties,
12 reward-shop treats, 10 pieces of armory stock and a set of pre-drawn
Workshop designs (20 gear items, 11 hair styles, 8 beards and 2 races:
Dwarf and Fairy).

The habits and weekly quests are created as unassigned templates (template=1)
so a game master can assign them to each kid, and players can ask for the
habits under "Pick a new habit"; bounties are open to everyone.
Four seasonal bounties start put away (hidden=1).

STARTER_GOALS are ideas only: goals belong to one hero, so nothing is added to
the game until a player proposes one or a game master gives one out.

`add_starter_pack(conn, by_player)` is idempotent: anything already in the
game with the same name (case-insensitive) is skipped.
"""

import json

# ---------------------------------------------------------------------------
# Starter lists (from the plan doc "Habit Hero starter pack and fitness plan")
# ---------------------------------------------------------------------------

STARTER_HABITS = [
    # title, stat, times a week, trophy item, count mode, unit, weekly target, difficulty
    # Difficulty only sets how long a player waits before picking another habit.
    ("Active minutes", "STR", 7, "gloves", "amount", "minutes", 150, "hard"),
    ("Brush teeth morning and night", "CON", 7, "circlet", "tick", None, None, "medium"),
    ("Eat a fruit or vegetable with every meal", "CON", 5, "circlet", "tick", None, None, "medium"),
    ("In bed on time", "CON", 5, "cape", "tick", None, None, "hard"),
    ("Make your bed", "DEX", 7, "broom", "tick", None, None, "easy"),
    ("Read for 20 minutes", "INT", 5, "tome", "tick", None, None, "hard"),
    ("Practice something (instrument, sport, skill)", "INT", 3, "tome", "tick", None, None, "medium"),
    ("Quiet time: draw, journal or rest without screens", "WIS", 3, "cape", "tick", None, None, "easy"),
    ("Do something kind without being asked", "CHA", 3, "boots", "tick", None, None, "easy"),
    ("Say thank you to someone", "CHA", 5, "boots", "tick", None, None, "easy"),
    ("Stretch for 5 minutes", "STR", 5, "gloves", "tick", None, None, "easy"),
    ("Eat a real breakfast", "CON", 5, "circlet", "tick", None, None, "medium"),
    ("Wash hands before meals", "CON", 7, "circlet", "tick", None, None, "easy"),
    ("Take a shower or bath", "CON", 5, "circlet", "tick", None, None, "medium"),
    ("Try a bite of something new", "CON", 2, "circlet", "tick", None, None, "medium"),
    ("Hang up your coat and put away your shoes", "DEX", 5, "broom", "tick", None, None, "easy"),
    ("Practice math facts", "INT", 4, "tome", "tick", None, None, "medium"),
    ("Name one good thing about today", "WIS", 5, "cape", "tick", None, None, "easy"),
    ("No screens for the last hour before bed", "WIS", 5, "cape", "tick", None, None, "hard"),
    ("Take five deep breaths when upset", "WIS", 3, "cape", "tick", None, None, "easy"),
    ("Call or message a grandparent", "CHA", 1, "boots", "tick", None, None, "easy"),
]

STARTER_QUESTS = [
    # title, stat, difficulty, times a week
    ("Feed the pet", "DEX", "easy", 7),
    ("Set or clear the table", "DEX", "easy", 5),
    ("Put away your clean laundry", "DEX", "easy", 1),
    ("Take out the trash and recycling", "DEX", "easy", 2),
    ("Tidy your room", "DEX", "medium", 2),
    ("Unload the dishwasher", "DEX", "medium", 3),
    ("Homework done before screens", "INT", "easy", 5),
    ("Pack your school bag the night before", "WIS", "easy", 5),
    ("Help a sibling or parent with their job", "CHA", "medium", 1),
    ("Water the plants", "DEX", "easy", 2),
    ("Change your bedsheets", "DEX", "medium", 1),
    ("Clean out your backpack", "DEX", "easy", 1),
    ("Pack your own lunch", "CON", "easy", 3),
    ("Plan one family dinner", "INT", "medium", 1),
]

STARTER_BOUNTIES = [
    # title, stat, difficulty, hidden (seasonal ones start put away)
    ("Wash the car", "DEX", "hard", False),
    ("Vacuum out the car", "DEX", "medium", False),
    ("Clean out the fridge", "DEX", "medium", False),
    ("Fold and put away a load of laundry", "DEX", "easy", False),
    ("Clean the bathroom sink and mirror", "DEX", "medium", False),
    ("Sweep the porch or garage", "DEX", "easy", False),
    ("Help cook dinner start to finish", "INT", "medium", False),
    ("Sort the toys and donate three", "WIS", "medium", False),
    ("Write a thank-you card", "CHA", "easy", False),
    ("Match all the lost socks", "DEX", "easy", False),
    ("Wipe the light switches and door handles", "DEX", "easy", False),
    ("Organize a junk drawer", "DEX", "medium", False),
    ("Teach someone a skill", "CHA", "medium", False),
    ("Rake the leaves", "STR", "hard", True),
    ("Shovel the walk", "STR", "hard", True),
    ("Put up or take down holiday decorations", "DEX", "epic", True),
    ("Weed a garden bed", "STR", "hard", True),
]

STARTER_GOALS = [
    # title, stat, size
    ("Learn to tie a tie", "INT", "small"),
    ("Memorize your address and a parent's number", "INT", "small"),
    ("Finish a chapter book", "INT", "big"),
    ("Cook a meal on your own", "DEX", "big"),
    ("Learn a song by heart", "INT", "big"),
    ("Read 10 books", "INT", "huge"),
    ("Run a mile without stopping", "STR", "huge"),
    ("Save up for something you want", "WIS", "huge"),
    ("Finish a book series", "INT", "legendary"),
    ("Run a 5K", "STR", "legendary"),
]

STARTER_REWARDS = [
    # title, price (gold)
    ("Pick tonight's dessert", 15),
    ("15 minutes of extra screen time", 20),
    ("Choose the music in the car for a day", 20),
    ("Choose the family movie", 30),
    ("Stay up 30 minutes late", 40),
    ("Skip one chore (not the pet)", 50),
    ("Breakfast in bed", 60),
    ("Pick where we eat out", 100),
    ("Friend over for the afternoon", 100),
    ("A small toy or book (up to $10)", 150),
    ("One-on-one outing with a parent", 200),
    ("Sleepover", 250),
]

STARTER_ARMORY = [
    # title, catalog item key, price (gold)
    ("Leather Cap", "cap:leather", 30),
    ("Leather Tunic", "tunic:leather", 30),
    ("Wooden Sword", "sword:wood", 30),
    ("Wooden Shield", "shield:wood", 30),
    ("Leather Boots", "boots:leather", 30),
    ("Leather Cape", "cape:leather", 30),
    ("Iron Helm", "helm:iron", 60),
    ("Bone Staff", "staff:bone", 60),
    ("Golden Tome", "tome:gold", 120),
    ("Crystal Sword", "sword:crystal", 250),
]

# ---------------------------------------------------------------------------
# Pixel drawing helpers (34x42 hero grid, y=0 at the top; human head top row 7)
# ---------------------------------------------------------------------------

W, H = 34, 42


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


def _both_cells(c, left):
    for (x, y), p in left.items():
        _put(c, x, y, p)
        _put(c, W - 1 - x, y, p)


def _ellipse(c, cx, cy, rx, ry, p):
    for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
        for x in range(int(cx - rx) - 1, int(cx + rx) + 2):
            inside = ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1
            if inside:
                _put(c, x, y, p)


def _line(c, x0, y0, x1, y1, p):
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    while True:
        _put(c, x0, y0, p)
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy


def _thick_line(c, x0, y0, x1, y1, p, size=2):
    """A line drawn with a square brush of `size` x `size` pixels."""
    pts = {}
    _line(pts, x0, y0, x1, y1, p)
    for (px, py) in pts:
        for oy in range(size):
            for ox in range(size):
                _put(c, px + ox, py + oy, p)


def _cells(c):
    return [[x, y, p] for (x, y), p in sorted(c.items(), key=lambda kv: (kv[0][1], kv[0][0]))]


def _paint(c, pts, p):
    for (x, y) in pts:
        if (x, y) in c:
            c[(x, y)] = p


# ---------------------------------------------------------------------------
# Starter gear, drawn in the Workshop (forge paint letters m l d a k w)
# ---------------------------------------------------------------------------


def _party_hat():
    c = {}
    # pom-pom at the tip
    _rect(c, 15, 0, 18, 0, "a")
    # cone
    rows = {1: (16, 17), 2: (15, 18), 3: (14, 19), 4: (13, 20), 5: (12, 21), 6: (11, 22)}
    for y, (x0, x1) in rows.items():
        for x in range(x0, x1 + 1):
            p = "a" if (x - y) in (7, 10, 13) else "m"
            if x == x0 and y >= 4:
                p = "l"
            elif x == x1 and y >= 4:
                p = "d"
            _put(c, x, y, p)
    # base band sitting on the head
    _rect(c, 10, 7, 23, 7, "a")
    _paint(c, [(10, 7), (11, 7)], "l")
    return _cells(c)


def _chef_hat():
    c = {}
    # puffy top: three billows above a band
    _rect(c, 11, 5, 22, 6, "m")
    _rect(c, 11, 7, 22, 7, "a")
    _ellipse(c, 17.0, 2.6, 4.6, 2.9, "m")
    _ellipse(c, 11.5, 2.9, 3.0, 2.7, "m")
    _ellipse(c, 22.5, 2.9, 3.0, 2.7, "m")
    _paint(c, [(13, 1), (13, 2), (20, 1), (20, 2), (9, 4), (10, 4), (23, 4), (24, 4)], "d")
    _paint(c, [(14, 0), (15, 0), (16, 0), (17, 0), (11, 1), (12, 1), (10, 2), (10, 3),
               (18, 0), (19, 0)], "l")
    _paint(c, [(11, 5), (22, 5), (11, 6), (22, 6)], "d")
    return _cells(c)


def _wizard_hat():
    c = {}
    # tall, straight, pointed cone that widens to cover the whole top of the head
    cone = {
        0: (16, 17), 1: (15, 18), 2: (14, 19), 3: (13, 20), 4: (12, 21), 5: (11, 22),
        6: (10, 23), 7: (9, 24),
    }
    for y, (x0, x1) in cone.items():
        _rect(c, x0, y, x1, y, "m")
        _put(c, x0, y, "l")
        _put(c, x1, y, "d")
    # gold stars on the cone
    _paint(c, [(15, 2), (18, 3), (14, 4), (19, 5), (16, 6), (11, 7), (21, 7)], "a")
    # gold band at the base of the cone
    _rect(c, 8, 8, 25, 8, "a")
    _paint(c, [(8, 8), (9, 8), (10, 8)], "l")
    # raised brim with a curved underside that meets the sides of the head flush
    _rect(c, 4, 9, 29, 9, "m")
    _paint(c, [(4, 9), (5, 9), (6, 9), (7, 9), (8, 9), (9, 9), (10, 9), (11, 9), (12, 9)], "l")
    _paint(c, [(24, 9), (25, 9), (26, 9), (27, 9), (28, 9), (29, 9)], "d")
    _rect(c, 6, 10, 27, 10, "m")
    _paint(c, [(6, 10), (7, 10), (8, 10), (9, 10), (10, 10)], "l")
    _paint(c, [(24, 10), (25, 10), (26, 10), (27, 10)], "d")
    _rect(c, 9, 11, 24, 11, "d")
    return _cells(c)


def _headphones():
    c = {}
    # band arcs over the head and down both sides
    _rect(c, 13, 3, 20, 3, "m")
    _rect(c, 10, 4, 23, 4, "m")
    _both(c, 9, 5, 10, 5, "m")
    _both(c, 8, 6, 9, 12, "m")
    # highlight on the left/top of the band, shade on the right
    _paint(c, [(14, 3), (15, 3), (16, 3), (11, 4), (12, 4), (13, 4), (9, 5), (8, 6), (8, 7), (8, 8)], "l")
    _paint(c, [(21, 4), (22, 4), (23, 4), (23, 5), (24, 5), (25, 6), (25, 7), (25, 8), (24, 11), (25, 10)], "d")
    # ear cups
    left = {}
    _ellipse(left, 8.5, 16.0, 3.0, 4.0, "m")
    _ellipse(left, 8.5, 16.0, 1.6, 2.6, "a")
    _paint(left, [(6, 13), (7, 12), (8, 12), (9, 12), (6, 14)], "l")
    _paint(left, [(10, 19), (11, 18), (11, 17), (11, 16), (10, 13), (11, 15)], "d")
    _both_cells(c, left)
    return _cells(c)


def _backpack():
    c = {}
    left = {}
    _rect(left, 7, 22, 9, 22, "m")
    _rect(left, 6, 23, 9, 33, "m")
    _rect(left, 7, 34, 9, 34, "m")
    _rect(left, 6, 27, 8, 28, "a")
    _paint(left, [(6, 23), (6, 24), (6, 25), (6, 26)], "l")
    _paint(left, [(6, 30), (6, 31), (6, 32), (7, 34)], "d")
    _both_cells(c, left)
    _rect(c, 11, 18, 22, 18, "m")
    _rect(c, 10, 19, 23, 21, "m")
    _rect(c, 13, 18, 14, 21, "a")
    _rect(c, 19, 18, 20, 21, "a")
    _paint(c, [(15, 19), (16, 19), (17, 19), (18, 19)], "l")
    _paint(c, [(10, 21), (11, 21), (22, 21), (23, 21)], "d")
    return _cells(c)


def _dumbbell():
    c = {}
    # Held sideways in the right hand: staggered weight plates on each end of a short bar.
    _rect(c, 19, 26, 20, 33, "m")   # left outer plate
    _rect(c, 21, 27, 22, 32, "m")   # left inner plate
    _rect(c, 23, 29, 28, 30, "m")   # handle
    _rect(c, 29, 27, 30, 32, "m")   # right inner plate
    _rect(c, 31, 26, 32, 33, "m")   # right outer plate
    _paint(c, [(22, 27), (22, 28), (22, 31), (22, 32), (29, 27), (29, 28), (29, 31), (29, 32),
               (23, 29), (24, 29), (25, 29)], "l")
    _paint(c, [(20, 33), (19, 33), (22, 32), (30, 32), (32, 33), (31, 33), (27, 30), (28, 30),
               (23, 30), (21, 32), (29, 32), (31, 32)], "d")
    _paint(c, [(22, 29), (22, 30), (29, 29), (29, 30)], "a")
    return _cells(c)


def _paintbrush():
    c = {}
    _thick_line(c, 23, 34, 26, 22, "m", 2)
    _paint(c, [(23, 34), (24, 32), (24, 30), (25, 28), (25, 26), (26, 24)], "l")
    _paint(c, [(24, 35), (25, 34), (26, 32), (27, 30), (27, 28), (28, 26)], "d")
    _thick_line(c, 26, 21, 27, 19, "l", 2)
    _ellipse(c, 28.5, 14.5, 3.0, 4.0, "a")
    _paint(c, [(27, 12), (28, 11), (29, 11), (29, 12), (30, 13)], "w")
    _paint(c, [(26, 16), (27, 17), (29, 18), (30, 16)], "d")
    _put(c, 31, 19, "a")
    _put(c, 30, 20, "a")
    return _cells(c)


def _soccer_ball():
    c = {}
    _ellipse(c, 7.5, 27.5, 6.3, 6.3, "m")
    # dark centre pentagon
    _paint(c, [(7, 25), (6, 26), (7, 26), (8, 26), (6, 27), (7, 27), (8, 27),
               (6, 28), (7, 28), (8, 28), (7, 29)], "a")
    # surrounding patches around the rim
    _paint(c, [(6, 22), (7, 22), (8, 22), (7, 21),
               (2, 24), (3, 24), (2, 25), (3, 25),
               (11, 24), (12, 24), (11, 25), (12, 25),
               (2, 29), (3, 29), (2, 30), (3, 30),
               (11, 29), (12, 29), (11, 30), (12, 30),
               (6, 32), (7, 32), (8, 32), (7, 33)], "a")
    # seams between the patches
    _paint(c, [(7, 24), (7, 23), (7, 30), (7, 31),
               (5, 27), (4, 27), (9, 27), (10, 27)], "d")
    _paint(c, [(3, 23), (4, 22), (5, 22)], "l")
    return _cells(c)


def _fairy_wings():
    c = {}
    left = {}
    _ellipse(left, 5.0, 19.0, 4.5, 5.5, "m")
    _ellipse(left, 6.0, 28.5, 3.5, 4.5, "m")
    _paint(left, [(2, 17), (2, 18), (3, 15), (4, 14), (3, 20), (4, 21),
                  (2, 25), (2, 26), (3, 27), (3, 28), (2, 30), (3, 31)], "a")
    _paint(left, [(5, 15), (6, 16), (6, 17), (7, 25), (6, 26), (5, 27)], "l")
    _paint(left, [(4, 18), (5, 20), (5, 30)], "d")
    _both_cells(c, left)
    return _cells(c)


def _mystery_mask():
    c = {}
    left = {}
    _rect(left, 10, 13, 15, 13, "m")
    _rect(left, 10, 14, 11, 15, "m")
    _rect(left, 14, 14, 15, 15, "m")
    _rect(left, 10, 16, 15, 16, "m")
    _rect(left, 11, 17, 14, 17, "m")
    _paint(left, [(8, 12), (9, 12), (8, 13), (8, 14), (9, 11)], "a")
    _paint(left, [(11, 13), (13, 13), (12, 16)], "l")
    _paint(left, [(10, 16), (15, 14), (11, 17)], "d")
    _both_cells(c, left)
    _rect(c, 16, 13, 17, 13, "m")
    _rect(c, 16, 14, 17, 16, "m")
    _paint(c, [(16, 15), (17, 15)], "a")
    # white eye lenses
    _both(c, 11, 14, 14, 15, "w")
    return _cells(c)


def _battle_axe():
    c = {}
    # wooden shaft held in the right hand
    _rect(c, 24, 9, 25, 37, "a")
    for y in (23, 25, 27, 32, 34):
        _rect(c, 24, y, 25, y, "m")
    # big bearded blade on the right of the shaft
    blade = {10: (26, 29), 11: (26, 31), 12: (26, 32), 13: (26, 33), 14: (26, 33),
             15: (26, 33), 16: (26, 33), 17: (26, 33), 18: (26, 33), 19: (26, 32),
             20: (26, 31), 21: (27, 29)}
    for y, (x0, x1) in blade.items():
        _rect(c, x0, y, x1, y, "m")
    # bright cutting edge and darker inner bevel
    _paint(c, [(29, 10), (31, 11), (32, 12), (33, 13), (33, 14), (33, 15), (33, 16),
               (33, 17), (33, 18), (32, 19), (31, 20), (29, 21),
               (30, 10), (31, 12), (32, 13), (32, 14), (32, 15), (32, 16), (32, 17),
               (32, 18), (30, 20)], "l")
    _paint(c, [(26, 11), (26, 12), (26, 13), (26, 14), (26, 15), (26, 16), (26, 17),
               (26, 18), (26, 19), (26, 20), (27, 11), (27, 20), (27, 12), (27, 19),
               (28, 12), (28, 19)], "d")
    # small back spike and steel top spike
    _rect(c, 22, 14, 23, 16, "m")
    _paint(c, [(22, 14), (22, 15)], "l")
    _paint(c, [(22, 16), (23, 16)], "d")
    _rect(c, 24, 6, 25, 8, "m")
    _paint(c, [(24, 6), (24, 7), (24, 8)], "l")
    _paint(c, [(25, 8)], "d")
    return _cells(c)


def _longbow():
    c = {}
    stave = {8: (26, 27), 9: (27, 28), 10: (28, 29), 11: (29, 30), 12: (29, 30),
             13: (30, 31), 14: (30, 31), 15: (30, 31), 16: (30, 31), 17: (30, 31),
             18: (30, 31), 19: (30, 31), 20: (30, 31), 21: (30, 31), 22: (30, 31),
             23: (30, 31), 24: (30, 31), 25: (30, 31), 26: (30, 31), 27: (30, 31),
             28: (29, 30), 29: (29, 30), 30: (28, 29), 31: (27, 28), 32: (27, 28),
             33: (26, 27), 34: (26, 27)}
    for y, (x0, x1) in stave.items():
        _rect(c, x0, y, x1, y, "m")
    _paint(c, [(26, 8), (27, 9), (28, 10), (29, 11), (29, 12), (30, 13), (30, 14), (30, 15), (30, 16), (30, 17), (30, 18)], "l")
    _paint(c, [(31, 15), (31, 16), (31, 17), (31, 18), (31, 19), (31, 20), (31, 21), (31, 22), (31, 23),
               (31, 24), (31, 25), (31, 26), (31, 27), (30, 28), (30, 29), (29, 30), (28, 31), (28, 32),
               (27, 33), (27, 34)], "d")
    _rect(c, 26, 9, 26, 33, "a")
    return _cells(c)


def _spear():
    c = {}
    # wooden shaft held upright in the right hand
    _rect(c, 24, 16, 25, 37, "a")
    for y in (22, 24, 30, 32):
        _rect(c, 24, y, 25, y, "m")
    # leaf-shaped steel blade
    blade = {3: (25, 25), 4: (24, 26), 5: (24, 26), 6: (23, 27), 7: (23, 27),
             8: (22, 28), 9: (22, 28), 10: (22, 28), 11: (23, 27), 12: (23, 27),
             13: (24, 26), 14: (24, 26)}
    for y, (x0, x1) in blade.items():
        _rect(c, x0, y, x1, y, "m")
    # bevelled edges and central vein
    _paint(c, [(24, 4), (24, 5), (23, 6), (23, 7), (22, 8), (22, 9), (23, 9), (23, 10), (24, 11), (24, 12)],
           "l")
    _paint(c, [(26, 4), (26, 5), (27, 6), (27, 7), (28, 8), (28, 9), (28, 10), (27, 11), (27, 12),
               (26, 13), (26, 14)], "d")
    _paint(c, [(25, 5), (25, 6), (25, 7), (25, 8), (25, 9), (25, 12), (25, 13)], "l")
    # steel socket joining blade to shaft
    _rect(c, 24, 15, 25, 15, "m")
    _paint(c, [(25, 15)], "d")
    return _cells(c)


def _knight_helm():
    c = {}
    dome = {5: (14, 19), 6: (12, 21), 7: (10, 23), 8: (9, 24), 9: (8, 25),
            10: (8, 25), 11: (8, 25), 12: (9, 24), 13: (10, 23)}
    for y, (x0, x1) in dome.items():
        _rect(c, x0, y, x1, y, "m")
    _rect(c, 8, 13, 10, 19, "m")
    _rect(c, 23, 13, 25, 19, "m")
    _rect(c, 10, 12, 23, 12, "a")
    _rect(c, 15, 3, 18, 5, "a")
    _rect(c, 16, 2, 17, 8, "a")
    _rect(c, 16, 12, 17, 18, "m")
    _paint(c, [(14, 5), (15, 5), (13, 6), (12, 7), (11, 8), (10, 9), (9, 10), (9, 11)], "l")
    _paint(c, [(22, 6), (23, 7), (24, 8), (25, 9), (24, 10), (24, 11), (21, 6), (20, 7)], "d")
    _paint(c, [(17, 14), (17, 15), (17, 16), (17, 17), (17, 18), (10, 18), (10, 19), (24, 18), (25, 19)], "d")
    _paint(c, [(16, 2), (17, 2), (15, 3), (16, 3)], "l")
    return _cells(c)


def _shadow_hat():
    c = {}
    cone = {0: (19, 22), 1: (20, 23), 2: (20, 24), 3: (18, 23), 4: (16, 22),
            5: (14, 21), 6: (12, 22), 7: (10, 23), 8: (9, 24)}
    for y, (x0, x1) in cone.items():
        _rect(c, x0, y, x1, y, "m")
        _put(c, x0, y, "l")
        _put(c, x1, y, "d")
    _paint(c, [(17, 4), (16, 5), (17, 5), (18, 5), (17, 6)], "a")
    _rect(c, 9, 9, 24, 9, "a")
    _rect(c, 5, 10, 28, 10, "m")
    _paint(c, [(5, 10), (6, 10), (7, 10), (8, 10), (9, 10), (10, 10), (11, 10), (12, 10), (13, 10)], "l")
    _paint(c, [(23, 10), (24, 10), (25, 10), (26, 10), (27, 10), (28, 10)], "d")
    _rect(c, 7, 11, 26, 11, "m")
    _paint(c, [(7, 11), (8, 11), (9, 11), (10, 11), (11, 11)], "l")
    _paint(c, [(23, 11), (24, 11), (25, 11), (26, 11)], "d")
    _rect(c, 9, 12, 24, 12, "d")
    return _cells(c)


def _breastplate():
    c = {}
    _rect(c, 11, 22, 14, 22, "m")
    _rect(c, 19, 22, 22, 22, "m")
    _rect(c, 9, 23, 24, 24, "m")
    _rect(c, 10, 25, 23, 28, "m")
    _rect(c, 11, 29, 22, 30, "m")
    _paint(c, [(16, 25), (17, 25), (15, 26), (16, 26), (17, 26), (18, 26),
               (15, 27), (16, 27), (17, 27), (18, 27), (16, 28), (17, 28)], "a")
    _rect(c, 11, 29, 22, 29, "a")
    _paint(c, [(9, 23), (10, 23), (11, 23), (12, 23), (10, 24), (11, 24), (10, 25), (11, 25),
               (12, 25), (10, 26), (11, 26), (11, 27), (12, 27)], "l")
    _paint(c, [(23, 23), (24, 23), (24, 24), (22, 24), (23, 24), (22, 25), (23, 25), (23, 26),
               (22, 27), (23, 27), (22, 28), (23, 28), (21, 29), (22, 29), (20, 30), (21, 30), (22, 30)], "d")
    return _cells(c)


def _travelers_cloak():
    c = {}
    rows = {22: (10, 23), 23: (9, 24), 24: (8, 25), 25: (7, 26), 26: (7, 26), 27: (6, 27),
            28: (6, 27), 29: (6, 27), 30: (5, 28), 31: (5, 28), 32: (5, 28), 33: (4, 29),
            34: (4, 29), 35: (4, 29), 36: (4, 29), 37: (4, 29)}
    for y, (x0, x1) in rows.items():
        _rect(c, x0, y, x1, y, "m")
    _paint(c, [(6, 27), (6, 28), (6, 29), (5, 30), (5, 31), (5, 32), (4, 33), (4, 34), (4, 35), (4, 36), (4, 37)], "a")
    _paint(c, [(27, 27), (27, 28), (27, 29), (28, 30), (28, 31), (28, 32), (29, 33), (29, 34), (29, 35), (29, 36), (29, 37)], "a")
    _rect(c, 4, 37, 29, 37, "a")
    _paint(c, [(10, 22), (11, 22), (12, 22), (23, 22), (22, 22), (21, 22)], "l")
    _paint(c, [(8, 24), (8, 25), (7, 26), (7, 27), (6, 28)], "l")
    _paint(c, [(25, 24), (25, 25), (26, 26), (26, 27), (27, 28), (27, 29), (28, 30), (28, 31)], "d")
    return _cells(c)


def _round_shield():
    c = {}
    _ellipse(c, 7.5, 27.5, 5.8, 6.4, "m")
    inside = set(c)
    for (x, y) in list(inside):
        if any((x + dx, y + dy) not in inside for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            c[(x, y)] = "a"
    _ellipse(c, 7.5, 27.5, 1.6, 1.8, "a")
    _paint(c, [(4, 25), (4, 26), (4, 27), (4, 28), (5, 23), (5, 24), (5, 29), (5, 30), (6, 22), (6, 31)], "l")
    _paint(c, [(3, 25), (3, 26), (3, 27), (3, 28), (4, 29), (4, 30), (5, 31), (6, 32)], "d")
    c[(6, 26)] = "w"
    c[(6, 27)] = "w"
    return _cells(c)


def _winged_boots():
    c = {}
    _both(c, 11, 32, 15, 36, "m")
    _both(c, 10, 37, 15, 39, "m")
    _both(c, 11, 32, 15, 33, "a")
    left_wing = {}
    for (x, y) in [(10, 34), (9, 34), (8, 35), (9, 35), (9, 36), (10, 36), (8, 36)]:
        left_wing[(x, y)] = "a"
    _both_cells(c, left_wing)
    _both(c, 10, 39, 15, 39, "d")
    _both(c, 11, 34, 11, 36, "l")
    _both(c, 14, 34, 15, 38, "d")
    return _cells(c)


def _gauntlets():
    c = {}
    _both(c, 7, 27, 10, 28, "m")
    _both(c, 8, 29, 10, 31, "m")
    _both(c, 7, 28, 10, 28, "a")
    _both(c, 8, 29, 8, 31, "l")
    _both(c, 10, 29, 10, 31, "d")
    _both(c, 9, 30, 9, 30, "a")
    return _cells(c)


STARTER_GEAR = [
    {"name": "Party Hat", "slot": "head", "rarity": "common", "color": "#f976e4", "accent": "#f9c076", "pixels": _party_hat()},
    {"name": "Chef Hat", "slot": "head", "rarity": "common", "color": "#fffcf6", "accent": "#f99176", "pixels": _chef_hat()},
    {"name": "Wizard Hat", "slot": "head", "rarity": "uncommon", "color": "#7692f9", "accent": "#f9c076", "pixels": _wizard_hat()},
    {"name": "Headphones", "slot": "head", "rarity": "uncommon", "color": "#5d5878", "accent": "#f976e4", "pixels": _headphones()},
    {"name": "Backpack", "slot": "back", "rarity": "common", "color": "#8f5a2f", "accent": "#f9c076", "pixels": _backpack()},
    {"name": "Dumbbell", "slot": "weapon", "rarity": "common", "color": "#5d5878", "accent": "#f9c076", "pixels": _dumbbell()},
    {"name": "Paintbrush", "slot": "weapon", "rarity": "common", "color": "#a8743e", "accent": "#f976e4", "pixels": _paintbrush()},
    {"name": "Soccer Ball", "slot": "offhand", "rarity": "common", "color": "#fffcf6", "accent": "#5d5878", "pixels": _soccer_ball()},
    {"name": "Fairy Wings", "slot": "back", "rarity": "rare", "color": "#86dcef", "accent": "#f976e4", "pixels": _fairy_wings()},
    {"name": "Mystery Mask", "slot": "head", "rarity": "uncommon", "color": "#7692f9", "accent": "#f976e4", "pixels": _mystery_mask()},
    {"name": "Battle Axe", "slot": "weapon", "rarity": "uncommon", "color": "#a7b1bb", "accent": "#8f5a2f", "pixels": _battle_axe()},
    {"name": "Longbow", "slot": "weapon", "rarity": "common", "color": "#8f5a2f", "accent": "#e8dcc0", "pixels": _longbow()},
    {"name": "Spear", "slot": "weapon", "rarity": "common", "color": "#a7b1bb", "accent": "#a8743e", "pixels": _spear()},
    {"name": "Knight Helm", "slot": "head", "rarity": "uncommon", "color": "#a7b1bb", "accent": "#f9c076", "pixels": _knight_helm()},
    {"name": "Shadow Hat", "slot": "head", "rarity": "rare", "color": "#5d5878", "accent": "#f9c076", "pixels": _shadow_hat()},
    {"name": "Breastplate", "slot": "body", "rarity": "uncommon", "color": "#a7b1bb", "accent": "#f9c076", "pixels": _breastplate()},
    {"name": "Traveler's Cloak", "slot": "back", "rarity": "uncommon", "color": "#962c4a", "accent": "#f9c076", "pixels": _travelers_cloak()},
    {"name": "Round Shield", "slot": "offhand", "rarity": "common", "color": "#8f5a2f", "accent": "#a7b1bb", "pixels": _round_shield()},
    {"name": "Winged Boots", "slot": "feet", "rarity": "uncommon", "color": "#8f5a2f", "accent": "#e9b82f", "pixels": _winged_boots()},
    {"name": "Gauntlets", "slot": "gloves", "rarity": "uncommon", "color": "#a7b1bb", "accent": "#f9c076", "pixels": _gauntlets()},
]

# ---------------------------------------------------------------------------
# Starter hair styles (paint h l d k w; drawn on a bald human, head top row 7)
# ---------------------------------------------------------------------------


def _hair_pigtails():
    front, back = {}, {}
    _rect(front, 13, 5, 20, 5, "h")
    _rect(front, 11, 6, 22, 6, "h")
    _rect(front, 10, 7, 23, 7, "h")
    _rect(front, 9, 8, 24, 11, "h")
    _rect(front, 9, 12, 24, 12, "h")
    _both(front, 9, 13, 10, 14, "h")
    _paint(front, [(12, 6), (13, 6), (14, 7), (15, 7), (11, 9), (12, 9), (13, 9), (14, 10)], "l")
    _paint(front, [(22, 8), (23, 9), (23, 10), (10, 10), (23, 11), (11, 12), (12, 12)], "d")
    left = {}
    _ellipse(left, 5.5, 15.0, 3.0, 5.0, "h")
    _rect(left, 5, 19, 8, 20, "h")
    _rect(left, 6, 11, 8, 12, "l")
    _paint(left, [(4, 13), (4, 14), (4, 15), (4, 16), (5, 17), (5, 18)], "l")
    _paint(left, [(7, 14), (7, 15), (8, 16), (8, 17), (7, 18), (8, 19), (8, 20)], "d")
    _both_cells(back, left)
    return _cells(front), _cells(back)


def _hair_braids():
    front, back = {}, {}
    _rect(front, 13, 5, 20, 5, "h")
    _rect(front, 11, 6, 22, 6, "h")
    _rect(front, 10, 7, 23, 7, "h")
    _rect(front, 9, 8, 24, 11, "h")
    _rect(front, 9, 12, 15, 12, "h")
    _rect(front, 18, 12, 24, 12, "h")
    _both(front, 9, 13, 10, 16, "h")
    _paint(front, [(14, 6), (15, 6), (12, 8), (13, 8), (11, 10), (12, 10)], "l")
    _paint(front, [(20, 6), (21, 7), (22, 8), (22, 9), (23, 11)], "d")
    _rect(front, 16, 5, 17, 5, "d")
    _rect(front, 16, 6, 17, 11, "l")
    left = {}
    for y in range(12, 31):
        bulge = (y // 3) % 2 == 0
        x0 = 5 if bulge else 6
        for x in range(x0, 9):
            p = "h"
            if y % 3 == 2 and x in (x0, 8):
                p = "d"
            if x == 6 and y % 3 == 0:
                p = "l"
            _put(left, x, y, p)
    for x in (6, 7):
        left[(x, 30)] = "k"
        left[(x, 31)] = "h"
        left[(x, 33)] = "d"
        left[(x, 32)] = "h"
    _both_cells(back, left)
    return _cells(front), _cells(back)


def _hair_curls():
    front, back = {}, {}
    _ellipse(front, 17.0, 5.0, 10.5, 5.2, "h")
    _rect(front, 9, 10, 24, 12, "h")
    left = {}
    _ellipse(left, 7.5, 12.0, 3.5, 5.0, "h")
    _ellipse(left, 8.0, 18.5, 3.0, 4.0, "h")
    _paint(left, [(5, 10), (5, 11), (5, 12), (6, 9), (9, 16), (9, 17), (7, 20), (8, 21)], "l")
    _paint(left, [(10, 14), (10, 15), (10, 19), (9, 22), (8, 22)], "d")
    _both_cells(front, left)
    for (x, y) in [(10, 3), (11, 2), (12, 2), (13, 3), (11, 4), (12, 4), (13, 4), (14, 5), (15, 6), (16, 7)]:
        _put(front, x, y, "l")
    _paint(front, [(9, 13), (10, 13), (13, 13), (14, 13), (17, 13), (18, 13), (21, 13), (22, 13), (23, 13), (24, 13)], "h")
    _paint(front, [(18, 3), (19, 3), (20, 4), (21, 5), (22, 6), (23, 8), (23, 9)], "d")
    _both(back, 8, 20, 11, 23, "h")
    _both(back, 9, 23, 10, 24, "d")
    return _cells(front), _cells(back)


def _hair_buzz():
    front = {}
    _rect(front, 12, 6, 21, 6, "h")
    _rect(front, 10, 7, 23, 7, "h")
    _rect(front, 9, 8, 24, 8, "h")
    _both(front, 9, 9, 10, 11, "h")
    _both(front, 9, 12, 9, 13, "h")
    _paint(front, [(12, 6), (14, 6), (17, 6), (20, 6), (11, 7), (13, 7), (16, 7), (19, 7),
                   (21, 7), (15, 8), (18, 8), (22, 8), (10, 9), (9, 10), (23, 10), (24, 9)], "d")
    _paint(front, [(14, 7), (15, 7), (17, 7), (18, 7), (12, 8), (13, 8), (16, 8)], "l")
    return _cells(front), []


def _hair_side_part():
    front = {}
    _rect(front, 12, 4, 22, 4, "h")
    _rect(front, 10, 5, 24, 5, "h")
    _rect(front, 9, 6, 24, 6, "h")
    _rect(front, 9, 7, 24, 11, "h")
    _rect(front, 9, 12, 12, 12, "h")
    _rect(front, 13, 12, 24, 12, "h")
    _rect(front, 15, 13, 24, 13, "h")
    _both(front, 9, 13, 10, 15, "h")
    _rect(front, 13, 5, 13, 11, "d")
    _paint(front, [(15, 5), (16, 5), (17, 5), (18, 5), (19, 6), (20, 6), (21, 7), (22, 8), (23, 9), (23, 10),
                   (15, 8), (17, 9), (19, 10), (21, 11), (16, 12), (18, 12), (21, 12), (22, 12)], "l")
    _paint(front, [(10, 11), (11, 11), (10, 12), (24, 11), (24, 13), (23, 15), (22, 12), (20, 13)], "d")
    return _cells(front), []


def _hair_space_buns():
    front = {}
    _rect(front, 13, 5, 20, 5, "h")
    _rect(front, 11, 6, 22, 6, "h")
    _rect(front, 10, 7, 23, 7, "h")
    _rect(front, 9, 8, 24, 11, "h")
    _rect(front, 9, 12, 24, 12, "h")
    _both(front, 9, 13, 10, 14, "h")
    left = {}
    _ellipse(left, 10.5, 3.0, 3.0, 3.0, "h")
    _paint(left, [(9, 2), (9, 3), (10, 1), (10, 2), (11, 1), (11, 2)], "l")
    _paint(left, [(12, 4), (13, 3), (13, 4), (11, 5), (12, 5)], "d")
    _both_cells(front, left)
    _paint(front, [(13, 6), (14, 6), (15, 7), (13, 9), (14, 9), (15, 10), (16, 6), (17, 6)], "l")
    _paint(front, [(21, 6), (21, 8), (22, 9), (23, 10), (24, 11)], "d")
    return _cells(front), []


def _hair_topknot():
    front = {}
    _rect(front, 15, 0, 18, 0, "h")
    _rect(front, 14, 1, 19, 3, "h")
    _rect(front, 15, 4, 18, 4, "d")
    _rect(front, 13, 5, 20, 5, "h")
    _rect(front, 11, 6, 22, 6, "h")
    _rect(front, 10, 7, 23, 7, "h")
    _rect(front, 9, 8, 24, 11, "h")
    _rect(front, 9, 12, 24, 12, "h")
    _both(front, 9, 13, 10, 14, "h")
    _paint(front, [(15, 1), (16, 1), (14, 2), (15, 2), (16, 2), (12, 6), (13, 6), (14, 7), (15, 7),
                   (11, 9), (12, 9), (13, 9), (14, 10)], "l")
    _paint(front, [(18, 1), (19, 2), (18, 3), (18, 4), (21, 6), (22, 7), (22, 8), (23, 9), (23, 10),
                   (23, 11), (11, 12), (12, 12)], "d")
    return _cells(front), []


def _hair_wavy_bob():
    front = {}
    _rect(front, 13, 4, 20, 4, "h")
    _rect(front, 11, 5, 22, 5, "h")
    _rect(front, 10, 6, 23, 6, "h")
    _rect(front, 9, 7, 24, 11, "h")
    _rect(front, 9, 12, 24, 12, "h")
    left = {}
    _rect(left, 8, 11, 10, 17, "h")
    _rect(left, 7, 13, 9, 18, "h")
    _rect(left, 8, 19, 10, 20, "h")
    _rect(left, 6, 15, 7, 17, "h")
    _paint(left, [(8, 12), (8, 13), (8, 14), (9, 18), (8, 19), (6, 16)], "l")
    _paint(left, [(10, 15), (10, 16), (10, 17), (9, 20), (7, 18), (10, 11)], "d")
    _both_cells(front, left)
    _paint(front, [(14, 5), (15, 5), (13, 6), (14, 6), (15, 6), (16, 7), (14, 8), (15, 8), (16, 8), (17, 9), (18, 9)], "l")
    _paint(front, [(20, 5), (21, 6), (22, 7), (23, 8), (23, 9), (22, 10), (21, 11), (12, 11),
                   (13, 12), (14, 12), (20, 12), (21, 12)], "d")
    return _cells(front), []


def _hair_messy_fringe():
    front = {}
    _rect(front, 13, 4, 20, 4, "h")
    _rect(front, 11, 5, 22, 5, "h")
    _rect(front, 10, 6, 23, 6, "h")
    _rect(front, 9, 7, 24, 10, "h")
    for (x, y) in [(12, 3), (13, 3), (15, 2), (16, 2), (18, 3), (19, 3), (21, 4), (10, 5), (23, 5)]:
        front[(x, y)] = "h"
    _rect(front, 9, 11, 24, 11, "h")
    for x in (9, 10, 12, 14, 15, 17, 18, 20, 22, 24):
        front[(x, 12)] = "h"
    for (x, y) in [(11, 13), (13, 13), (16, 13), (18, 13), (21, 13), (23, 13)]:
        front[(x, y)] = "h"
    _both(front, 9, 13, 10, 15, "h")
    _paint(front, [(13, 4), (14, 4), (12, 5), (13, 5), (15, 2), (16, 2), (11, 7), (12, 7), (13, 7), (14, 8), (15, 8)], "l")
    _paint(front, [(20, 4), (21, 5), (22, 6), (23, 7), (23, 8), (22, 9), (10, 10), (11, 11), (21, 11),
                   (23, 12), (11, 12)], "d")
    return _cells(front), []


def _hair_twin_tails():
    front, back = {}, {}
    _rect(front, 13, 5, 20, 5, "h")
    _rect(front, 11, 6, 22, 6, "h")
    _rect(front, 10, 7, 23, 7, "h")
    _rect(front, 9, 8, 24, 11, "h")
    _rect(front, 9, 12, 24, 12, "h")
    _both(front, 9, 13, 10, 14, "h")
    _paint(front, [(13, 5), (14, 5), (12, 6), (13, 6), (11, 8), (12, 8), (13, 8), (14, 9)], "l")
    _paint(front, [(20, 5), (21, 6), (22, 7), (23, 8), (23, 9), (22, 10), (23, 11), (11, 12), (12, 12)], "d")
    left = {}
    _rect(left, 6, 6, 8, 8, "h")
    _rect(left, 4, 7, 7, 11, "h")
    _rect(left, 3, 9, 6, 13, "h")
    _rect(left, 4, 14, 6, 15, "h")
    _paint(left, [(7, 7), (8, 7), (8, 8), (6, 8)], "l")
    _paint(left, [(4, 8), (3, 10), (3, 11), (4, 14), (5, 15)], "d")
    _paint(left, [(5, 8), (4, 9), (4, 10), (5, 11)], "l")
    _both_cells(back, left)
    return _cells(front), _cells(back)


def _hair_pixie():
    front = {}
    _rect(front, 13, 4, 20, 4, "h")
    _rect(front, 11, 5, 22, 5, "h")
    _rect(front, 10, 6, 23, 6, "h")
    _rect(front, 9, 7, 24, 9, "h")
    _rect(front, 9, 10, 10, 13, "h")
    _rect(front, 23, 10, 24, 13, "h")
    _rect(front, 10, 10, 23, 10, "h")
    for x in (10, 11, 13, 14, 16, 17, 19, 20, 22, 23):
        _put(front, x, 11, "h")
    for x in (11, 14, 17, 20, 23):
        _put(front, x, 12, "h")
    _put(front, 25, 9, "h")
    _put(front, 25, 10, "h")
    _put(front, 24, 11, "h")
    _paint(front, [(13, 4), (14, 4), (12, 5), (13, 5), (11, 7), (12, 7), (13, 7), (14, 8), (15, 8)], "l")
    _paint(front, [(20, 4), (21, 5), (22, 6), (23, 7), (23, 8), (22, 9), (21, 10), (11, 13), (23, 13), (25, 10)], "d")
    return _cells(front), []


STARTER_HAIR = [
    ("Pigtails", _hair_pigtails),
    ("Braids", _hair_braids),
    ("Big Curls", _hair_curls),
    ("Buzz Cut", _hair_buzz),
    ("Side Part", _hair_side_part),
    ("Space Buns", _hair_space_buns),
    ("Topknot", _hair_topknot),
    ("Wavy Bob", _hair_wavy_bob),
    ("Messy Fringe", _hair_messy_fringe),
    ("Twin Tails", _hair_twin_tails),
    ("Pixie Cut", _hair_pixie),
]

# ---------------------------------------------------------------------------
# Starter beards (paint h l d k w; front layer only)
# ---------------------------------------------------------------------------


def _beard_mustache():
    c = {}
    left = {}
    _rect(left, 13, 17, 15, 17, "h")
    _rect(left, 12, 18, 15, 18, "h")
    _rect(left, 11, 19, 12, 19, "h")
    _paint(left, [(14, 17), (13, 17), (12, 18), (11, 19)], "l")
    _paint(left, [(15, 18), (15, 17)], "d")
    _both_cells(c, left)
    _rect(c, 16, 17, 17, 18, "h")
    _put(c, 16, 17, "l")
    return _cells(c), []


def _beard_goatee():
    c = {}
    left = {}
    _rect(left, 13, 17, 15, 17, "h")
    _rect(left, 12, 18, 15, 18, "h")
    _paint(left, [(14, 17), (13, 17)], "l")
    _both_cells(c, left)
    _rect(c, 16, 17, 17, 17, "h")
    _rect(c, 15, 20, 18, 20, "h")
    _rect(c, 14, 21, 19, 21, "h")
    _rect(c, 15, 22, 18, 22, "h")
    _rect(c, 16, 23, 17, 23, "h")
    _paint(c, [(15, 20), (16, 21), (17, 22)], "l")
    _paint(c, [(18, 21), (18, 22), (19, 21), (18, 23)], "d")
    return _cells(c), []


def _beard_braided():
    c = {}
    _both(c, 10, 16, 11, 18, "h")
    _rect(c, 10, 18, 23, 18, "h")
    _rect(c, 10, 19, 15, 19, "h")
    _rect(c, 18, 19, 23, 19, "h")
    _rect(c, 10, 20, 23, 20, "h")
    _rect(c, 11, 21, 22, 21, "h")
    _rect(c, 12, 22, 21, 22, "h")
    _rect(c, 14, 23, 19, 23, "h")
    _paint(c, [(12, 18), (13, 18), (12, 19), (13, 20), (14, 20), (15, 20), (14, 21), (15, 22), (18, 21), (19, 20)], "l")
    _paint(c, [(10, 20), (11, 20), (11, 21), (12, 21), (13, 22), (14, 22), (20, 22), (21, 22),
               (22, 21), (23, 20), (22, 20), (23, 19), (23, 18), (22, 18)], "d")
    for y in range(24, 32):
        block = (y - 24) // 2
        if block % 2 == 0:
            x0, x1 = 15, 18
            for x in range(x0, x1 + 1):
                p = "d" if x in (15, 18) else "h"
                if y % 4 == 3 and x in (16, 17):
                    p = "l"
                c[(x, y)] = p
        else:
            for x in (16, 17):
                c[(x, y)] = "l" if y % 4 == 3 else "h"
    for x in (15, 16, 17, 18):
        c[(x, 31)] = "k"
    for x in (16, 17):
        c[(x, 32)] = "h"
        c[(x, 33)] = "d"
    return _cells(c), []


def _beard_long():
    c = {}
    _both(c, 10, 16, 11, 18, "h")
    _rect(c, 10, 18, 23, 19, "h")
    _rect(c, 10, 20, 23, 21, "h")
    _rect(c, 11, 22, 22, 22, "h")
    _rect(c, 12, 23, 21, 24, "h")
    _rect(c, 13, 25, 20, 26, "h")
    _rect(c, 14, 27, 19, 28, "h")
    _rect(c, 15, 29, 18, 30, "h")
    _rect(c, 16, 31, 17, 32, "h")
    for (x, y) in [(11, 23), (22, 23), (12, 25), (21, 25), (13, 27), (20, 27), (14, 29), (19, 29),
                   (11, 24), (22, 24), (12, 26), (21, 26)]:
        c[(x, y)] = "h"
    _paint(c, [(12, 19), (13, 19), (12, 20), (13, 20), (14, 21), (15, 21), (14, 22), (15, 22),
               (16, 23), (17, 23), (15, 24), (16, 24), (16, 25), (17, 25), (16, 27), (17, 27),
               (16, 29), (17, 29)], "l")
    _paint(c, [(10, 20), (11, 21), (12, 22), (13, 23), (11, 24), (12, 25), (13, 26), (14, 27),
               (15, 28), (14, 29), (15, 30), (16, 31), (17, 32), (19, 18), (22, 18), (22, 19),
               (22, 20), (21, 21), (21, 22), (20, 23), (21, 24), (20, 25), (21, 26), (19, 27),
               (20, 28), (18, 29), (19, 30), (17, 31)], "d")
    return _cells(c), []


def _beard_handlebar():
    c = {}
    left = {}
    _rect(left, 13, 17, 15, 17, "h")
    _rect(left, 12, 18, 15, 18, "h")
    _rect(left, 11, 18, 12, 19, "h")
    _rect(left, 10, 17, 11, 17, "h")
    _put(left, 9, 16, "h")
    _put(left, 10, 16, "h")
    _put(left, 9, 15, "h")
    _paint(left, [(14, 17), (13, 17), (12, 18), (11, 19), (10, 17), (9, 16)], "l")
    _paint(left, [(15, 18), (15, 17)], "d")
    _both_cells(c, left)
    _rect(c, 16, 17, 17, 18, "h")
    _put(c, 16, 17, "l")
    return _cells(c), []


def _beard_chinstrap():
    left = {}
    _rect(left, 10, 15, 11, 17, "h")
    for (x, y) in [(10, 18), (11, 18), (12, 19), (12, 20), (13, 20), (14, 21), (15, 21)]:
        left[(x, y)] = "h"
    _paint(left, [(11, 18), (12, 19), (13, 20), (14, 21)], "l")
    _paint(left, [(10, 17), (12, 20), (15, 21)], "d")
    c = {}
    _both_cells(c, left)
    for (x, y) in [(16, 21), (17, 21), (16, 22), (17, 22)]:
        c[(x, y)] = "h"
    c[(16, 21)] = "l"
    c[(17, 22)] = "d"
    return _cells(c), []


def _beard_mutton():
    left = {}
    _rect(left, 10, 16, 11, 18, "h")
    _rect(left, 10, 19, 12, 21, "h")
    _rect(left, 11, 22, 12, 22, "h")
    _put(left, 13, 20, "h")
    _put(left, 13, 21, "h")
    _put(left, 13, 19, "h")
    _paint(left, [(10, 16), (10, 17), (10, 18), (10, 19), (11, 20), (12, 21)], "l")
    _paint(left, [(11, 18), (12, 21), (12, 22), (11, 22), (13, 21), (13, 20)], "d")
    c = {}
    _both_cells(c, left)
    return _cells(c), []


def _beard_stubble():
    c = {}
    for (x, y) in [(10, 17), (11, 18), (10, 19), (11, 20), (12, 20), (13, 21), (14, 21), (15, 21),
                   (18, 21), (19, 21), (20, 21), (21, 20), (22, 20), (23, 19), (22, 18), (23, 17),
                   (13, 17), (14, 17), (19, 17), (20, 17), (15, 18), (18, 18), (16, 20), (17, 20)]:
        c[(x, y)] = "d"
    return _cells(c), []


STARTER_BEARDS = [
    ("Mustache", _beard_mustache),
    ("Goatee", _beard_goatee),
    ("Braided Beard", _beard_braided),
    ("Long Beard", _beard_long),
    ("Handlebar Mustache", _beard_handlebar),
    ("Chinstrap", _beard_chinstrap),
    ("Mutton Chops", _beard_mutton),
    ("Stubble", _beard_stubble),
]

# ---------------------------------------------------------------------------
# Starter races (paint s l d a k w; own skins, accent, short and noEars)
# ---------------------------------------------------------------------------


def _race_dwarf():
    front = {}
    _both(front, 11, 13, 14, 13, "a")
    _rect(front, 16, 15, 17, 16, "l")
    _put(front, 15, 16, "d")
    _put(front, 18, 16, "d")
    _put(front, 15, 17, "s")
    _put(front, 18, 17, "s")
    _both(front, 10, 16, 11, 18, "a")
    _rect(front, 13, 17, 20, 17, "a")
    _rect(front, 12, 18, 21, 18, "a")
    _rect(front, 10, 19, 15, 19, "a")
    _rect(front, 18, 19, 23, 19, "a")
    _rect(front, 10, 20, 23, 20, "a")
    _rect(front, 11, 21, 22, 21, "a")
    _rect(front, 13, 22, 20, 22, "a")
    _rect(front, 15, 23, 18, 23, "a")
    _paint(front, [(13, 19), (14, 19), (13, 20), (14, 20), (18, 19), (19, 19), (18, 20), (19, 20),
                   (15, 22), (16, 22)], "l")
    _paint(front, [(10, 20), (23, 20), (11, 21), (12, 21), (21, 21), (22, 21), (13, 22), (20, 22),
                   (15, 23), (18, 23), (12, 17), (21, 17), (12, 18), (21, 18)], "d")
    return _cells(front), []


def _race_fairy():
    front = {}
    left = {}
    for (x, y) in [(8, 16), (7, 15), (6, 14), (5, 13), (4, 12),
                   (8, 15), (7, 14), (6, 13), (5, 12), (4, 11), (3, 10)]:
        left[(x, y)] = "s"
    _paint(left, [(6, 14), (5, 13), (5, 12), (4, 11)], "l")
    _both_cells(front, left)
    _paint(front, [(14, 8), (16, 7), (17, 7), (19, 8), (15, 9), (18, 9), (16, 10), (17, 10)], "a")
    _put(front, 11, 18, "a")
    _put(front, 22, 18, "a")
    _put(front, 11, 17, "l")
    _put(front, 22, 17, "l")
    back = {}
    leftw = {}
    _ellipse(leftw, 4.5, 17.5, 4.5, 6.0, "l")
    _ellipse(leftw, 5.5, 27.0, 3.5, 5.0, "l")
    _paint(leftw, [(1, 15), (1, 16), (2, 13), (3, 12), (2, 19), (3, 20), (1, 17),
                   (1, 25), (2, 24), (2, 28), (3, 29), (4, 31)], "a")
    _paint(leftw, [(4, 15), (5, 15), (5, 16), (6, 17), (5, 26), (6, 27), (6, 28), (7, 29)], "w")
    _both_cells(back, leftw)
    return _cells(front), _cells(back)


STARTER_RACES = [
    ("Dwarf", _race_dwarf, {
        "skins": ["#f5d0a9", "#e8b48a", "#c68642", "#8d5524", "#5c3a21"],
        "accent": "#8f5a2f", "short": True, "noEars": False,
    }),
    ("Fairy", _race_fairy, {
        "skins": ["#f7dcc4", "#f2c9e0", "#c7e8f9", "#d9f2c0"],
        "accent": "#f9c076", "short": False, "noEars": True,
    }),
]


def starter_looks():
    """All starter looks as {kind, name, data} dicts."""
    looks = []
    for name, build in STARTER_HAIR:
        front, back = build()
        looks.append({"kind": "hair", "name": name, "data": {"front": front, "back": back}})
    for name, build in STARTER_BEARDS:
        front, back = build()
        looks.append({"kind": "beard", "name": name, "data": {"front": front, "back": []}})
    for name, build, extra in STARTER_RACES:
        front, back = build()
        data = {"front": front, "back": back}
        data.update(extra)
        looks.append({"kind": "race", "name": name, "data": data})
    return looks


# ---------------------------------------------------------------------------
# Loading the pack into the database
# ---------------------------------------------------------------------------

CATEGORIES = ("habits", "quests", "bounties", "rewards", "armory", "gear", "hair", "beards", "races", "furniture")


def add_starter_pack(conn, by_player) -> dict:
    """Add the starter pack to the game, skipping anything with a name that
    already exists. Only a game master can call this. Returns a summary:
    {"added": {...}, "skipped": {...}, "added_total": n, "skipped_total": n}."""
    import heroes  # late import: heroes imports this module at load time

    heroes.assert_gm_scope(conn, by_player, None)
    n = heroes.now_iso()
    added = {k: 0 for k in CATEGORIES}
    skipped = {k: 0 for k in CATEGORIES}

    def exists(table, column, name, extra_sql="", extra_args=()):
        row = conn.execute(
            f"SELECT 1 FROM {table} WHERE lower({column})=lower(?){extra_sql} LIMIT 1",
            (name, *extra_args),
        ).fetchone()
        return row is not None

    # Habits (unassigned templates)
    for title, stat, aim, trophy_item, count_mode, unit, target, diff in STARTER_HABITS:
        if exists("habits", "title", title):
            skipped["habits"] += 1
            continue
        conn.execute(
            """INSERT INTO habits (title, stat, week_aim, party_id, assigned_to, trophy_enabled,
                                   trophy_title, trophy_item, template, count_mode, unit, target, diff,
                                   created, updated)
               VALUES (?, ?, ?, NULL, '[]', 1, NULL, ?, 1, ?, ?, ?, ?, ?, ?)""",
            (title, stat, aim, trophy_item, count_mode, unit, target, diff, n, n),
        )
        added["habits"] += 1

    # Weekly quests (unassigned templates)
    for title, stat, diff, repeats in STARTER_QUESTS:
        if exists("quests", "title", title):
            skipped["quests"] += 1
            continue
        xp, gold = heroes.diff_xp_gold(diff)
        conn.execute(
            """INSERT INTO quests (title, diff, xp, gold, stats, stat, repeats, party_id, assigned_to,
                                   due, hidden, bounty, template, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, NULL, '[]', NULL, 0, 0, 1, ?, ?)""",
            (title, diff, xp, gold, json.dumps([stat]), stat, repeats, n, n),
        )
        added["quests"] += 1

    # Bounties (open to everyone; seasonal ones start put away)
    for title, stat, diff, hidden in STARTER_BOUNTIES:
        if exists("quests", "title", title):
            skipped["bounties"] += 1
            continue
        xp, gold = heroes.diff_xp_gold(diff)
        conn.execute(
            """INSERT INTO quests (title, diff, xp, gold, stats, stat, repeats, party_id, assigned_to,
                                   due, hidden, bounty, template, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, 1, NULL, '[]', NULL, ?, 1, 0, ?, ?)""",
            (title, diff, xp, gold, json.dumps([stat]), stat, 1 if hidden else 0, n, n),
        )
        added["bounties"] += 1

    # Reward-shop treats
    for title, price in STARTER_REWARDS:
        if exists("rewards", "title", title):
            skipped["rewards"] += 1
            continue
        conn.execute(
            "INSERT INTO rewards (title, price, party_id, created, updated) VALUES (?, ?, NULL, ?, ?)",
            (title, price, n, n),
        )
        added["rewards"] += 1

    # Armory stock (catalog gear at catalog prices)
    for title, item_key, price in STARTER_ARMORY:
        if exists("armory", "title", title, " OR item_key=?", (item_key,)):
            skipped["armory"] += 1
            continue
        conn.execute(
            "INSERT INTO armory (title, price, item_key, party_id, created, updated) VALUES (?, ?, ?, NULL, ?, ?)",
            (title, price, item_key, n, n),
        )
        added["armory"] += 1

    # Pre-drawn Workshop gear (official starter art)
    for item in STARTER_GEAR:
        if exists("custom_items", "name", item["name"]):
            skipped["gear"] += 1
            continue
        heroes.save_custom_item(conn, dict(item), by_player, official=True)
        added["gear"] += 1

    # Pre-drawn hair, beards and races (official starter art)
    for look in starter_looks():
        bucket = {"hair": "hair", "beard": "beards", "race": "races"}[look["kind"]]
        if exists("custom_looks", "name", look["name"], " AND kind=?", (look["kind"],)):
            skipped[bucket] += 1
            continue
        heroes.save_custom_look(
            conn, {"kind": look["kind"], "name": look["name"], "data": look["data"]}, by_player, official=True
        )
        added[bucket] += 1

    # Approved community/official art packs from official_art/*.json
    import official_art
    extra = official_art.sync_official_packs(conn, by_player)
    for bucket in ("gear", "hair", "beards", "races", "furniture"):
        added[bucket] += extra["added"][bucket]
        skipped[bucket] += extra["skipped"][bucket]

    return {
        "added": added,
        "skipped": skipped,
        "added_total": sum(added.values()),
        "skipped_total": sum(skipped.values()),
    }
