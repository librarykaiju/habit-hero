"""Habit Hero weekly party boss: one shared, no-punishment adventure per party per week.

Rules (see the handoff section "Next feature: weekly party boss"):
- One boss per party per week, Monday to Sunday, the same week the character sheet
  uses. The party_bosses row is created lazily the first time a party member's payload
  is built. The boss is picked in rotation from BOSSES, never the same one two weeks
  running.
- Damage is computed, never stored: floor(XP / 5) for every counted ledger row with a
  log_date inside the week, from players in the party, not undone and not pending
  approval (pending rows count once approved). Undoing an entry takes its damage back.
- HP = boss_hp_per_hero (setting, default 40) x heroes in the party (every player in
  the party, GMs included when they have a party). HP is stored when the boss appears,
  so heroes joining mid-week do not move the goal.
- Defeat: the first time damage >= HP, record defeated_on and pay out once to every
  hero who dealt at least 1 damage: +10 gold, +1 treat, and a ledger row (kind 'bonus',
  note "Defeated <boss name>"). A later undo never takes the win or the rewards back.
- No punishment, ever: if Sunday ends with the boss standing it slips away with a
  friendly line; nobody loses XP, gold, treats or items.
- Rage lines (cosmetic only): the boss's line changes at 50% and 20% HP remaining.
- Settings: boss_on (default on), boss_hp_per_hero (default 40); a GM can skip this
  week's boss for a party (a skipped week stores boss_id NULL and shows no boss).
- Optional boss trophy items were skipped (Brandon, 2026-12-22). Boss art lives in
  static/creatures.js (BOSS_SPRITES, HH.bossSvg).
"""

from datetime import date, timedelta

import clock

DEFAULT_HP_PER_HERO = 40
HP_PER_HERO_MIN = 1
HP_PER_HERO_MAX = 999
DEFEAT_GOLD = 10
DEFEAT_TREATS = 1
RAGE_THRESHOLDS = (50, 20)

BOSSES = [
    {
        "id": "laundry_golem",
        "name": "Laundry Golem",
        "sprite": "laundry_golem",
        "color": "#76d4f9",
        "intro": "A towering heap of unwashed socks has stomped out of the laundry basket!",
        "hit_lines": ["Ouch! That was a folded towel!", "Hey, I was saving that sock!", "Not the spin cycle!"],
        "rage_lines": [(50, "You're shaking my fabric softener!"), (20, "Not the delicate cycle!")],
        "slip_line": "The Laundry Golem wanders off to find a drier. It'll be back next week.",
        "defeat_line": "The Laundry Golem collapses into a warm pile of clean towels!",
    },
    {
        "id": "dust_bunny_king",
        "name": "Dust Bunny King",
        "sprite": "dust_bunny_king",
        "color": "#f9c076",
        "intro": "The Dust Bunny King has claimed the corner under the bed as his kingdom!",
        "hit_lines": ["My royal fluff!", "Guards! Sweep them away!", "Not my crown!"],
        "rage_lines": [(50, "You're messing up my royal fluff!"), (20, "Somebody fetch the royal broom!")],
        "slip_line": "The Dust Bunny King scurries under the sofa to plot his return.",
        "defeat_line": "The Dust Bunny King sneezes himself into a puff of clean air!",
    },
    {
        "id": "sock_hydra",
        "name": "Sock Hydra",
        "sprite": "sock_hydra",
        "color": "#76f9af",
        "intro": "The Sock Hydra has three heads and not one matching pair!",
        "hit_lines": ["That was my good stripe!", "Hiss! I mean, roar!", "You'll never find our other halves!"],
        "rage_lines": [(50, "Hey! Those were my warm socks!"), (20, "I'm coming unraveled!")],
        "slip_line": "The Sock Hydra slithers back into the drier with one sock from every pair.",
        "defeat_line": "All three heads are dizzy! The Sock Hydra ties itself into a neat ball.",
    },
    {
        "id": "couch_dragon",
        "name": "Couch Dragon",
        "sprite": "couch_dragon",
        "color": "#7692f9",
        "intro": "The Couch Dragon has swallowed the TV remote and is sitting on the good cushions!",
        "hit_lines": ["Rarr! Mind the upholstery!", "I was napping there!", "My buttons!"],
        "rage_lines": [(50, "You woke me from my nap!"), (20, "There are crumbs in my cushions!")],
        "slip_line": "The Couch Dragon fluffs its pillows and drifts off for a long nap.",
        "defeat_line": "The Couch Dragon yawns, coughs up the remote, and flops into a nap.",
    },
]
BOSS_IDS = [b["id"] for b in BOSSES]
BOSS_BY_ID = {b["id"]: b for b in BOSSES}


def week_bounds(today: date | None = None) -> tuple[date, date]:
    """Monday and Sunday of the week containing today."""
    today = today or clock.today()
    start = today - timedelta(days=today.weekday())
    return start, start + timedelta(days=6)


def bosses_enabled(conn) -> bool:
    from heroes import get_setting
    value = str(get_setting(conn, "boss_on", "1")).strip().lower()
    return value not in ("0", "false", "off", "no", "")


def hp_per_hero(conn) -> int:
    from heroes import get_int_setting
    value = get_int_setting(conn, "boss_hp_per_hero", DEFAULT_HP_PER_HERO)
    return max(HP_PER_HERO_MIN, min(HP_PER_HERO_MAX, value))


def party_heroes(conn, party_id: int):
    return conn.execute("SELECT id, name, color FROM players WHERE party_id=? ORDER BY id", (party_id,)).fetchall()


def row_for_week(conn, party_id: int, start: date):
    return conn.execute(
        "SELECT * FROM party_bosses WHERE party_id=? AND week_start=?",
        (party_id, start.isoformat()),
    ).fetchone()


def pick_boss_id(conn, party_id: int, start: date) -> str:
    """Next boss in catalog rotation. Never the same as the party's last real boss."""
    last = conn.execute(
        """SELECT boss_id FROM party_bosses
           WHERE party_id=? AND week_start<? AND boss_id IS NOT NULL
           ORDER BY week_start DESC LIMIT 1""",
        (party_id, start.isoformat()),
    ).fetchone()
    if last and last["boss_id"] in BOSS_BY_ID:
        return BOSS_IDS[(BOSS_IDS.index(last["boss_id"]) + 1) % len(BOSS_IDS)]
    # First boss for a party (or the catalog changed): vary the starting point by party and week.
    return BOSS_IDS[(int(party_id) + start.toordinal() // 7) % len(BOSS_IDS)]


def ensure_current_boss(conn, party_id: int, today: date | None = None):
    """Return this week's row for the party, creating it if needed.
    Returns None when bosses are off, the party has no heroes, or this week is skipped."""
    if party_id is None or not bosses_enabled(conn):
        return None
    start, _end = week_bounds(today)
    row = row_for_week(conn, party_id, start)
    if row is not None:
        return row
    hero_count = len(party_heroes(conn, party_id))
    if hero_count <= 0:
        return None
    boss_id = pick_boss_id(conn, party_id, start)
    hp = hp_per_hero(conn) * hero_count
    conn.execute(
        "INSERT OR IGNORE INTO party_bosses (party_id, week_start, boss_id, hp) VALUES (?, ?, ?, ?)",
        (party_id, start.isoformat(), boss_id, hp),
    )
    return row_for_week(conn, party_id, start)


def counted_rows(conn, party_id: int, start: date, end: date):
    """This week's counted ledger rows for players in the party, newest first."""
    return conn.execute(
        """SELECT l.id, l.kind, l.ref_id, l.player_id, l.xp, l.gold, l.note, l.log_date, l.created,
                  p.name AS player_name, p.color AS player_color
           FROM ledger l JOIN players p ON p.id = l.player_id
           WHERE p.party_id = ? AND l.undone = 0 AND l.pending = 0
             AND l.log_date >= ? AND l.log_date <= ? AND l.xp > 0
           ORDER BY l.created DESC, l.id DESC""",
        (party_id, start.isoformat(), end.isoformat()),
    ).fetchall()


def damage_for(conn, party_id: int, today: date | None = None) -> dict:
    """Damage dealt this week per hero (str(player_id) -> damage, 0 included for every hero)."""
    start, end = week_bounds(today)
    by_player = {str(p["id"]): 0 for p in party_heroes(conn, party_id)}
    for r in counted_rows(conn, party_id, start, end):
        key = str(r["player_id"])
        by_player[key] = by_player.get(key, 0) + (r["xp"] or 0) // 5
    return by_player


def line_for(meta: dict, left: int, hp: int, defeated: bool) -> tuple[str, int]:
    """The boss's current line and rage threshold (50, 20, or 0). Cosmetic only."""
    if defeated:
        return meta["defeat_line"], 0
    if hp > 0:
        pct = left * 100 / hp
        for at, line in sorted(meta["rage_lines"], key=lambda pair: pair[0]):
            if pct <= at:
                return line, at
    return meta["intro"], 0


def _pay_defeat(conn, row, meta: dict, by_player: dict, today: date):
    """Record the win and pay every hero who dealt 1+ damage, exactly once."""
    from heroes import add_ledger
    if row["defeated_on"] and row["rewarded"]:
        return
    conn.execute(
        "UPDATE party_bosses SET defeated_on=COALESCE(defeated_on, ?), rewarded=1 WHERE id=?",
        (today.isoformat(), row["id"]),
    )
    for key, dmg in by_player.items():
        if dmg < 1:
            continue
        pid = int(key)
        add_ledger(
            conn, "bonus", row["id"], pid, row["party_id"], 0, DEFEAT_GOLD, today, "boss",
            pending=False, note=f"Defeated {meta['name']}",
        )
        conn.execute("UPDATE players SET treats=COALESCE(treats,0)+? WHERE id=?", (DEFEAT_TREATS, pid))


def boss_payload(conn, party_id: int | None, today: date | None = None) -> dict | None:
    """This week's boss for a party, or None when bosses are off or the week is skipped.
    Also settles a defeat the first time damage reaches HP."""
    if party_id is None or not bosses_enabled(conn):
        return None
    today = today or clock.today()
    start, end = week_bounds(today)
    row = ensure_current_boss(conn, party_id, today)
    if row is None or not row["boss_id"] or row["boss_id"] not in BOSS_BY_ID:
        return None
    meta = BOSS_BY_ID[row["boss_id"]]
    heroes = party_heroes(conn, party_id)
    rows = counted_rows(conn, party_id, start, end)
    damage = sum((r["xp"] or 0) // 5 for r in rows)
    by_player = {str(p["id"]): 0 for p in heroes}
    for r in rows:
        key = str(r["player_id"])
        by_player[key] = by_player.get(key, 0) + (r["xp"] or 0) // 5
    defeated = bool(row["defeated_on"])
    if (not defeated and damage >= row["hp"]) or (defeated and not row["rewarded"]):
        _pay_defeat(conn, row, meta, by_player, today)
        row = conn.execute("SELECT * FROM party_bosses WHERE id=?", (row["id"],)).fetchone()
        defeated = bool(row["defeated_on"])
    hp = row["hp"]
    left = 0 if defeated else max(0, hp - damage)
    line, rage = line_for(meta, left, hp, defeated)
    last_hits = [
        {"player": r["player_name"], "player_id": r["player_id"], "damage": (r["xp"] or 0) // 5,
         "note": r["note"] or r["kind"], "when": r["created"]}
        for r in rows if (r["xp"] or 0) // 5 > 0
    ][:5]
    return {
        "id": meta["id"],
        "name": meta["name"],
        "sprite": meta["sprite"],
        "color": meta["color"],
        "intro": meta["intro"],
        "defeat_line": meta["defeat_line"],
        "line": line,
        "rage": rage,
        "hp": hp,
        "damage": damage,
        "left": left,
        "by_player": by_player,
        "defeated_on": row["defeated_on"],
        "days_left": max(0, (end - today).days),
        "last_hits": last_hits,
        "week_start": start.isoformat(),
    }


def skip_week(conn, party_id: int, today: date | None = None) -> dict:
    """GM action: skip this week's boss for a party. Nothing is taken from anyone."""
    start, _end = week_bounds(today)
    row = row_for_week(conn, party_id, start)
    if row is not None and row["defeated_on"]:
        raise ValueError("This week's boss is already defeated")
    if row is not None:
        conn.execute(
            "UPDATE party_bosses SET boss_id=NULL, hp=0, defeated_on=NULL, rewarded=0 WHERE id=?",
            (row["id"],),
        )
    else:
        conn.execute(
            "INSERT INTO party_bosses (party_id, week_start, boss_id, hp, defeated_on, rewarded) "
            "VALUES (?, ?, NULL, 0, NULL, 0)",
            (party_id, start.isoformat()),
        )
    return {"skipped": True, "week_start": start.isoformat()}
