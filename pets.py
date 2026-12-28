"""Habit Hero pet rules: a light, no-punishment Tamagotchi.

Pure functions; heroes.py owns the database rows.

- Two meters, Full and Happy, 0 to 100. Each drifts down 20 a day and
  never goes below 20. Only the active pet's meters move.
- Each habit day earns 1 treat (backlogged days count). Each finished
  quest or bounty earns 1, or 2 if it's hard. Feeding a treat adds 20 Full
  and 3 Bond.
- One play a day adds 25 Happy and 5 Bond.
- Brushing once a day (rubbing off the mud splats) adds 2 Bond. It does not
  change Full or Happy, and costs nothing.
- Bond only rises. Stages: egg, then baby, grown at 60 Bond, elder at 200.
- Tricks are cosmetic and learned in order (High-five, Spin, Bow). One practice
  a day per pet spends 1 treat and adds 1 practice star; 3 stars learns the
  trick. Tricks give no XP, gold, stats or Bond.
- The first egg hatches after 7 habit days, into the line of the stat
  those days leaned toward. Ties go to the stat ticked most recently, then
  to the usual STR, CON, DEX, INT, WIS, CHA order.
- Each time a pet grows up, the hero gets a new egg. It hatches after 7
  more habit days into the top stat's line among lines the hero doesn't
  own yet. Once all six are owned, an egg cracks into a Shimmer treat,
  which gives any pet a random new color.
"""

from datetime import date, datetime, timezone

import clock

METER_MAX = 100
METER_FLOOR = 20
DRIFT_PER_DAY = 20
START_METER = 70
TREAT_FULL = 20
TREAT_BOND = 3
PLAY_HAPPY = 25
PLAY_BOND = 5
BRUSH_BOND = 2
TRICK_STARS = 3
GROWN_AT = 60
ELDER_AT = 200
HATCH_DAYS = 7

# Tricks are learned in this order, one practice star at a time. The move
# pattern is a short copy-along routine in the browser; the server records
# only the completed practice.
TRICKS = [
    {"id": "highfive", "name": "High-five", "pattern": ("up", "up", "right"), "bubble": "High-five!"},
    {"id": "spin", "name": "Spin", "pattern": ("left", "right", "left"), "bubble": "Whee!"},
    {"id": "bow", "name": "Bow", "pattern": ("down", "down", "up"), "bubble": "Thank you!"},
]
TRICK_BY_ID = {trick["id"]: trick for trick in TRICKS}
TRICK_ORDER = tuple(trick["id"] for trick in TRICKS)

LINES = {
    # line key: (stat, display name, color)
    "pebblepup": ("STR", "Pebblepup", "#f976e4"),
    "sproutle": ("CON", "Sproutle", "#76f9af"),
    "dustbunny": ("DEX", "Dust Bunny", "#f9c076"),
    "bookwyrm": ("INT", "Bookwyrm", "#76d4f9"),
    "moonmoth": ("WIS", "Moonmoth", "#7692f9"),
    "emberkit": ("CHA", "Emberkit", "#f99176"),
    # rare, loot only
    "slime": (None, "Slime Buddy", "#76f9af"),
    "kaiju": (None, "Kaiju Hatchling", "#7692f9"),
}
LINE_FOR_STAT = {stat: key for key, (stat, _, _) in LINES.items() if stat}
STAT_ORDER = ("STR", "CON", "DEX", "INT", "WIS", "CHA")


def line_color(line: str | None) -> str:
    return LINES.get(line, (None, None, "#f9c076"))[2] if line else "#f9c076"


def line_name(line: str | None) -> str:
    return LINES.get(line, (None, "Egg", None))[1] if line else "Egg"


def stage_for(bond: int) -> str:
    if bond >= ELDER_AT:
        return "elder"
    if bond >= GROWN_AT:
        return "grown"
    return "baby"


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def drift(value: int, last_tick: str | None, now: datetime) -> int:
    """Meter value after drifting down since last_tick. Never below the floor,
    and a meter already under the floor is left alone."""
    last = _parse(last_tick)
    if last is None or value <= METER_FLOOR:
        return value
    days = max(0.0, (now - last).total_seconds() / 86400)
    return max(METER_FLOOR, int(round(value - DRIFT_PER_DAY * days)))


def mood(full: int, happy: int) -> str:
    if full <= 30 and happy <= 30:
        return "napping"
    if full < 50:
        return "hungry"
    if happy < 40:
        return "napping"
    return "happy"


def hatch_line(ticks: list[tuple[str, str]], owned: set | frozenset = frozenset()) -> str | None:
    """ticks: (log_date, stat) for the habit days that hatched the egg.
    Returns the pet line for the stat they leaned toward, skipping lines in
    `owned`. None when every stat line is already owned."""
    counts: dict[str, int] = {}
    latest: dict[str, str] = {}
    for day, stat in ticks:
        if stat not in STAT_ORDER:
            continue
        counts[stat] = counts.get(stat, 0) + 1
        latest[stat] = max(latest.get(stat, ""), day)
    free = [s for s in STAT_ORDER if LINE_FOR_STAT[s] not in owned]
    if not free:
        return None
    # Rank: most ticks, then most recent, then the usual order. CON leads when nothing was ticked.
    def rank(s):
        return (counts.get(s, 0), latest.get(s, ""), not counts.get(s) and s == "CON", -STAT_ORDER.index(s))
    return LINE_FOR_STAT[max(free, key=rank)]


# Shimmer treat colors: bright, kid-friendly, and readable with the ink outline.
SHIMMER_COLORS = ("#f976e4", "#76f9af", "#f9c076", "#76d4f9", "#7692f9", "#f99176", "#c776f9",
                  "#f9f176", "#76f9e8", "#f97676", "#a8f976", "#f9a8d8", "#ffd700", "#b0b8ff")


def shimmer_color(rng, current: str | None) -> str:
    return rng.choice([c for c in SHIMMER_COLORS if c != (current or "").lower()])


def did_today(timestamp: str | None, today: date) -> bool:
    """timestamp is a UTC timestamp; "today" is the server's local day, so
    compare in local time (in the evening, UTC is already tomorrow)."""
    if not timestamp:
        return False
    try:
        when = datetime.fromisoformat(timestamp)
    except ValueError:
        return timestamp[:10] == today.isoformat()
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return clock.local(when).date() == today


def played_today(last_play: str | None, today: date) -> bool:
    return did_today(last_play, today)
