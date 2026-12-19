"""Habit Hero item catalog and loot rules.

Pure data and dice: no database access here. heroes.py calls these and
stores the results. Items are cosmetic only; they never change XP, gold or
stats.

Defaults chosen for the open details in the original design notes:
- Drop chance per completed entry: quests easy 12%, medium 22%, hard 35%,
  epic 60%; habit days 6%; workouts 8%; goals small 50%, big 75%, huge and
  legendary 100%.
- Rarity odds shift toward rarer items on harder quests and later level
  chests (RARITY_WEIGHTS below).
- Armory prices: common 30, uncommon 60, rare 120, epic 250, legendary 500.
- An epic roll has a 10% chance to be the Slime Buddy pet, a legendary roll
  15% to be the Kaiju Hatchling, while the hero doesn't own one yet.
"""

RARITIES = ("common", "uncommon", "rare", "epic", "legendary")

MATERIALS = {
    # key: (display prefix, color, rarity)
    "wood": ("Wooden", "#a8743e", "common"),
    "leather": ("Leather", "#8f5a2f", "common"),
    "bone": ("Bone", "#e8dcc0", "uncommon"),
    "iron": ("Iron", "#a7b1bb", "uncommon"),
    "gold": ("Golden", "#e9b82f", "rare"),
    "crystal": ("Crystal", "#86dcef", "epic"),
    "flame": ("Ember", "#ff6b2c", "legendary"),
}

# shape: (display name, slot, materials it comes in)
SHAPES = {
    "cap": ("Cap", "head", ("leather", "iron", "gold")),
    "helm": ("Helm", "head", ("iron", "gold", "crystal", "flame")),
    "tunic": ("Tunic", "body", ("leather", "iron", "gold", "crystal")),
    "sword": ("Sword", "weapon", ("wood", "iron", "gold", "crystal", "flame")),
    "staff": ("Staff", "weapon", ("wood", "bone", "crystal", "flame")),
    "shield": ("Shield", "offhand", ("wood", "iron", "gold", "crystal")),
    "tome": ("Tome", "offhand", ("leather", "gold", "crystal")),
    "cape": ("Cape", "back", ("leather", "gold", "crystal", "flame")),
    "boots": ("Boots", "feet", ("leather", "iron", "gold", "crystal")),
    "gloves": ("Gloves", "gloves", ("leather", "iron", "gold", "flame")),
}

SLOTS = ("head", "body", "weapon", "offhand", "back", "feet", "gloves", "pet")

# Rare pets that only come from loot. line keys match creatures.js.
RARE_PETS = {
    "pet:slime": {"name": "Slime Buddy", "line": "slime", "rarity": "epic", "chance": 0.10, "color": "#76f9af"},
    "pet:kaiju": {"name": "Kaiju Hatchling", "line": "kaiju", "rarity": "legendary", "chance": 0.15, "color": "#7692f9"},
}

# Habit trophies: one themed item per stat; repeat weeks upgrade the material.
TROPHY_SHAPES = {
    "STR": ("gloves", "Strength Gauntlets"),
    "CON": ("boots", "Sprout Boots"),
    "DEX": ("broom", "Tidy Broom"),
    "INT": ("tome", "Scholar's Tome"),
    "WIS": ("circlet", "Moon Circlet"),
    "CHA": ("cape", "Kindness Cape"),
}
TROPHY_SLOTS = {"gloves": "gloves", "boots": "feet", "broom": "weapon", "tome": "offhand", "circlet": "head", "cape": "back"}
# (total weeks reached, material). Total weeks, not consecutive ones.
TROPHY_TIERS = ((1, "leather"), (4, "iron"), (10, "gold"), (25, "crystal"), (52, "flame"))
TROPHY_RARITY = {"leather": "common", "iron": "uncommon", "gold": "rare", "crystal": "epic", "flame": "legendary"}

DROP_CHANCE = {
    ("quest", "easy"): 0.12,
    ("quest", "medium"): 0.22,
    ("quest", "hard"): 0.35,
    ("quest", "epic"): 0.60,
    ("habit", None): 0.06,
    ("fit", None): 0.08,
    ("goal", "small"): 0.50,
    ("goal", "big"): 0.75,
    ("goal", "huge"): 1.0,
    ("goal", "legendary"): 1.0,
}

RARITY_WEIGHTS = {
    "easy": (60, 25, 10, 4, 1),
    "medium": (50, 28, 15, 5, 2),
    "hard": (38, 30, 20, 9, 3),
    "epic": (25, 30, 25, 14, 6),
    "chest_low": (45, 30, 17, 6, 2),
    "chest_mid": (30, 32, 23, 11, 4),
    "chest_high": (18, 30, 28, 16, 8),
}

ARMORY_PRICES = {"common": 30, "uncommon": 60, "rare": 120, "epic": 250, "legendary": 500}


def _item(shape: str, material: str) -> dict:
    sname, slot, _ = SHAPES[shape]
    prefix, color, rarity = MATERIALS[material]
    return {
        "key": f"{shape}:{material}",
        "shape": shape,
        "material": material,
        "name": f"{prefix} {sname}",
        "slot": slot,
        "rarity": rarity,
        "color": color,
        "price": ARMORY_PRICES[rarity],
    }


def build_catalog() -> list[dict]:
    items = [_item(shape, mat) for shape, (_, _, mats) in SHAPES.items() for mat in mats]
    for key, pet in RARE_PETS.items():
        items.append({
            "key": key, "shape": "pet", "material": pet["line"], "name": pet["name"], "slot": "pet",
            "rarity": pet["rarity"], "color": pet["color"], "price": ARMORY_PRICES[pet["rarity"]],
            "line": pet["line"],
        })
    return items


CATALOG = build_catalog()
CATALOG_BY_KEY = {i["key"]: i for i in CATALOG}


def catalog_item(key: str) -> dict | None:
    return CATALOG_BY_KEY.get(key)


def drop_chance(kind: str, tier: str | None) -> float:
    if kind in ("habit", "fit"):
        tier = None
    return DROP_CHANCE.get((kind, tier), 0.0)


def weights_for(kind: str, tier: str | None) -> tuple:
    if kind == "quest" and tier in RARITY_WEIGHTS:
        return RARITY_WEIGHTS[tier]
    if kind == "goal":
        return RARITY_WEIGHTS["hard" if tier in ("small", "big") else "epic"]
    return RARITY_WEIGHTS["easy"]


def chest_weights(level: int) -> tuple:
    if level < 5:
        return RARITY_WEIGHTS["chest_low"]
    if level < 10:
        return RARITY_WEIGHTS["chest_mid"]
    return RARITY_WEIGHTS["chest_high"]


def roll_rarity(rng, weights) -> str:
    return rng.choices(RARITIES, weights=weights, k=1)[0]


def pick_item(rng, rarity: str, owned_keys: set[str]) -> dict:
    """An item of this rarity, preferring ones the hero doesn't own yet.
    Epic and legendary rolls may turn into a rare pet the hero lacks."""
    for key, pet in RARE_PETS.items():
        if pet["rarity"] == rarity and key not in owned_keys and rng.random() < pet["chance"]:
            return CATALOG_BY_KEY[key]
    pool = [i for i in CATALOG if i["rarity"] == rarity and i["slot"] != "pet"]
    fresh = [i for i in pool if i["key"] not in owned_keys]
    return rng.choice(fresh or pool)


def roll_drop(rng, kind: str, tier: str | None, owned_keys: set[str]) -> dict | None:
    """Return a catalog item if this completed entry drops loot, else None."""
    chance = drop_chance(kind, tier)
    if chance <= 0 or rng.random() >= chance:
        return None
    return pick_item(rng, roll_rarity(rng, weights_for(kind, tier)), owned_keys)


def roll_chest(rng, level: int, owned_keys: set[str]) -> dict:
    return pick_item(rng, roll_rarity(rng, chest_weights(level)), owned_keys)


def trophy_material(weeks: int) -> str | None:
    material = None
    for need, mat in TROPHY_TIERS:
        if weeks >= need:
            material = mat
    return material


def trophy_item(stat: str, weeks: int, custom_title: str | None = None) -> dict | None:
    material = trophy_material(weeks)
    if not material:
        return None
    shape, base_name = TROPHY_SHAPES.get(stat, TROPHY_SHAPES["CHA"])
    prefix, color, _ = MATERIALS[material]
    title = (custom_title or "").strip() or base_name
    return {
        "key": f"trophy:{stat}",
        "shape": shape,
        "material": material,
        "name": f"{prefix} {title}",
        "slot": TROPHY_SLOTS[shape],
        "rarity": TROPHY_RARITY[material],
        "color": color,
        "trophy": True,
    }
