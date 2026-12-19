#!/usr/bin/env python3
"""One-time import from family-dashboard SQLite + settings.json people list.

Usage:
    python import_dashboard.py family.db settings.json

Creates or populates `data/habithero.db` next to this script with:
  - one party named after the first non-empty party in dashboard data, or "Family"
  - players for every person in settings.json (parents are GMs, kids are players)
  - colors from settings.json color_rules
  - classes from dashboard chars table
  - quests, habits, goals, rewards
  - approved/pending done rows, redeems, workouts as ledger entries

The dashboard must be stopped from writing RPG data before import. After import,
set HABIT_HERO_SHARED_KEY on both sides and the dashboard proxies to Habit Hero.
"""

import json
import os
import shutil
import sqlite3
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_DIR = Path(os.environ.get("HABIT_HERO_DATA_DIR", HERE / "data"))
DB_PATH = DATA_DIR / "habithero.db"

DIFF_MAP = {"easy": "easy", "medium": "medium", "hard": "hard", "epic": "epic"}


def now_iso():
    import heroes

    return heroes.now_iso()


def _json_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    try:
        v = json.loads(value)
        return v if isinstance(v, list) else []
    except Exception:
        return []


def ensure_schema(conn):
    """Create Habit Hero schema if missing."""
    import heroes

    heroes._init_schema(conn)


def import_dashboard(family_db_path, settings_json_path):
    family_db_path = Path(family_db_path)
    settings = json.loads(Path(settings_json_path).read_text(encoding="utf-8"))
    people = settings.get("people", [])
    color_rules = settings.get("color_rules", [])
    colors = {}
    for rule in color_rules:
        for name in rule.get("words", "").split(","):
            colors[name.strip().lower()] = rule.get("color", "#76f9af")

    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)

    # Copy family.db to a temp path first because a bind-mounted RO SQLite
    # in WAL mode cannot be opened directly inside the container.
    tmp_db = Path("/tmp/family_import.db")
    shutil.copy(family_db_path, tmp_db)
    fam = sqlite3.connect(tmp_db)
    fam.row_factory = sqlite3.Row

    # Heuristic: parents are people whose names match common parent aliases or
    # appear in color_rules alongside "Mom"/"Dad".
    parent_aliases = {"mom", "dad", "lauren", "brandon"}
    parents = set()
    for p in people:
        if p["name"].lower() in parent_aliases:
            parents.add(p["name"])

    # Create party
    cur = conn.execute("INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)", ("Family", now_iso(), now_iso()))
    party_id = cur.lastrowid

    # Create players. Every imported player is in the family party; parents are
    # GMs and are also recorded in gm_parties so party scoping works.
    player_ids = {}
    classes = {r["name"].lower(): r["cls"] for r in fam.execute("SELECT name, cls FROM chars")}
    for p in people:
        name = p["name"]
        is_gm = name in parents
        color = p.get("color") or colors.get(name.lower()) or "#76f9af"
        avatar = None
        cls = classes.get(name.lower())
        if cls:
            avatar = json.dumps({"cls": cls})
        cur = conn.execute(
            """INSERT INTO players (name, color, avatar, xp, gold, is_gm, is_kid, party_id, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, color, avatar, 0, 0, 1 if is_gm else 0, 0 if is_gm else 1, party_id, now_iso(), now_iso()),
        )
        player_ids[name.lower()] = cur.lastrowid
        if is_gm:
            conn.execute(
                "INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
                (cur.lastrowid, party_id, now_iso()),
            )

    def pid(name):
        return player_ids.get((name or "").strip().lower())

    # Quests
    quest_ids = {}
    for q in fam.execute("SELECT * FROM quests"):
        diff = DIFF_MAP.get(q["diff"], "easy")
        who = q["who"] or ""
        cur = conn.execute(
            """INSERT INTO quests (title, diff, xp, gold, stats, repeats, party_id, assigned_to, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                q["title"],
                diff,
                q["xp"],
                q["gold"],
                json.dumps([q["stat"]] if q["stat"] else []),
                7 if q["repeat"] in ("daily", "days") else 1,
                party_id,
                json.dumps(_json_list(who) if who else []),
                now_iso(),
                now_iso(),
            ),
        )
        quest_ids[q["id"]] = cur.lastrowid

    # Habits
    habit_ids = {}
    for h in fam.execute("SELECT * FROM habits"):
        cur = conn.execute(
            """INSERT INTO habits (title, stat, week_aim, party_id, assigned_to, trophy_enabled, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                h["title"],
                h["stat"],
                h["week_aim"],
                party_id,
                json.dumps([h["person"]] if h["person"] else []),
                1,
                now_iso(),
                now_iso(),
            ),
        )
        habit_ids[h["id"]] = cur.lastrowid

    # Goals
    goal_ids = {}
    for g in fam.execute("SELECT * FROM goals"):
        p = pid(g["person"])
        if not p:
            continue
        size = g["size"] if g["size"] in ("small", "big", "huge", "legendary") else "big"
        cur = conn.execute(
            """INSERT INTO goals (title, size, stat, player_id, progress, proposed, status, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                g["title"],
                size,
                g["stat"],
                p,
                g["progress"],
                1 if g["status"] == "proposed" else 0,
                g["status"] if g["status"] in ("active", "proposed", "claimed", "completed", "declined") else "active",
                now_iso(),
                now_iso(),
            ),
        )
        goal_ids[g["id"]] = cur.lastrowid

    # Rewards
    for r in fam.execute("SELECT * FROM rewards"):
        conn.execute(
            """INSERT INTO rewards (title, price, party_id, created, updated)
               VALUES (?, ?, ?, ?, ?)""",
            (r["title"], r["cost"], party_id, now_iso(), now_iso()),
        )

    # Done ledger
    for d in fam.execute("SELECT * FROM done"):
        if d["quest_id"]:
            kind, ref_id = "quest", quest_ids.get(d["quest_id"])
        elif d["note"] == "habit":
            h = fam.execute("SELECT * FROM habits WHERE title=?", (d["title"],)).fetchone()
            kind, ref_id = "habit", habit_ids.get(h["id"]) if h else None
        elif d["note"] == "goal":
            g = fam.execute("SELECT * FROM goals WHERE title=? AND person=?", (d["title"], d["person"])).fetchone()
            kind, ref_id = "goal", goal_ids.get(g["id"]) if g else None
        else:
            kind, ref_id = "bonus", None
        p = pid(d["person"])
        if not p:
            continue
        pending = 1 if d["status"] == "pending" else 0
        conn.execute(
            """INSERT INTO ledger (kind, ref_id, player_id, party_id, xp, gold, amount, note, log_date, by, pending, undone, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                kind,
                ref_id,
                p,
                party_id,
                d["xp"],
                d["gold"],
                None,
                d["title"],
                d["day"],
                d["decided_by"] or "import",
                pending,
                0,
                now_iso(),
                now_iso(),
            ),
        )
        if d["status"] == "approved":
            conn.execute("UPDATE players SET xp=xp+?, gold=gold+?, updated=? WHERE id=?", (d["xp"], d["gold"], now_iso(), p))

    # Redeems
    for r in fam.execute("SELECT * FROM redeems"):
        p = pid(r["person"])
        if not p:
            continue
        if r["status"] in ("approved", "pending"):
            conn.execute(
                """INSERT INTO ledger (kind, ref_id, player_id, party_id, xp, gold, amount, note, log_date, by, pending, undone, created, updated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                ("redeem", None, p, party_id, 0, -r["cost"], None, r["title"], date.today().isoformat(), "import", 1 if r["status"] == "pending" else 0, 0, now_iso(), now_iso()),
            )
            if r["status"] == "approved":
                conn.execute("UPDATE players SET gold=MAX(0, gold-?), updated=? WHERE id=?", (r["cost"], now_iso(), p))

    # Fitness targets
    for t in fam.execute("SELECT * FROM fit_targets"):
        p = pid(t["name"])
        if not p:
            continue
        week = date.today().isoformat()[:7] + "-W01"
        conn.execute(
            """INSERT INTO fitness_targets (player_id, target, week, created, updated)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(player_id, week) DO UPDATE SET target=excluded.target, updated=excluded.updated""",
            (p, t["minutes"], week, now_iso(), now_iso()),
        )

    # Workouts
    for w in fam.execute("SELECT * FROM workouts"):
        p = pid(w["person"])
        if not p:
            continue
        minutes = w["minutes"]
        xp = min(minutes // 3, 60)
        note = w["note"] or w["kind"] or "workout"
        cur = conn.execute(
            """INSERT INTO ledger (kind, ref_id, player_id, party_id, xp, gold, amount, note, log_date, by, pending, undone, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            ("fitness", None, p, party_id, xp, 0, minutes, note, w["day"], "import", 0, 0, now_iso(), now_iso()),
        )
        conn.execute(
            """INSERT INTO fitness_log (player_id, minutes, log_date, ledger_id, by, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (p, minutes, w["day"], cur.lastrowid, "import", now_iso(), now_iso()),
        )
        conn.execute("UPDATE players SET xp=xp+?, updated=? WHERE id=?", (xp, now_iso(), p))

    conn.commit()
    fam.close()
    conn.close()
    print(f"Imported into {DB_PATH}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("usage: python import_dashboard.py family.db settings.json")
        sys.exit(1)
    import_dashboard(sys.argv[1], sys.argv[2])
