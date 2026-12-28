#!/usr/bin/env python3
"""Dashboard compatibility layer.

Translates the family dashboard's legacy /api/rpg payload format into Habit Hero's
internal format, and produces a dashboard-shaped payload so the dashboard's existing
front end (index.html / app.html) needs no changes during Phase 5.

The dashboard authenticates users with a parent PIN and per-phone unlock tokens.
When it proxies to Habit Hero it sends:
  - Authorization: Bearer <HABIT_HERO_SHARED_KEY>
  - X-Dashboard-Parent: true   (when the dashboard has a valid parent token)
  - body["by"] and body["person"] as free-text names

Habit Hero maps those names to player ids, treats parent-unlocked requests as GM
actions (recorded as by="dashboard"), and returns the dashboard payload shape.
"""

import json
import math
from datetime import date, datetime, timedelta

import clock
from heroes import (
    STATS,
    STAT_NAMES,
    diff_xp_gold,
    goal_xp_gold,
    level_of,
    player_stat_points,
    stat_score,
    week_start,
    now_iso,
    FIT_DEFAULT_TARGET,
    FIT_MINUTES_PER_XP,
    FIT_XP_DAILY_CAP,
)


# ---------------------------------------------------------------------------
# Actor / player lookup
# ---------------------------------------------------------------------------

def player_by_name(conn, name: str):
    """Case-insensitive player lookup by name."""
    if not name:
        return None
    return conn.execute(
        "SELECT * FROM players WHERE name=? COLLATE NOCASE", (name,)
    ).fetchone()


def dashboard_actor(conn, body: dict, parent: bool):
    """Return (acting_player, target_player_name, gm_override).

    The dashboard passes free-text names in body['by'] and body['person'].
    For parent-unlocked requests we treat the dashboard as a GM and record the
    action with by='dashboard', but we still need a real player id to satisfy
    GM scope checks. We pick the first GM in the database when no explicit actor
    is provided.
    """
    by_name = (body.get("by") or "").strip()
    person_name = (body.get("person") or by_name or "").strip()
    actor = player_by_name(conn, by_name)
    if actor is None and parent:
        actor = conn.execute(
            "SELECT * FROM players WHERE is_gm=1 ORDER BY id LIMIT 1"
        ).fetchone()
    return actor, person_name, bool(parent)


def require_actor(conn, body: dict, parent: bool):
    actor, person_name, gm = dashboard_actor(conn, body, parent)
    if actor is None:
        raise ValueError("Unknown player; import the dashboard first")
    return actor, person_name, gm


# ---------------------------------------------------------------------------
# Dashboard payload shape
# ---------------------------------------------------------------------------

def dashboard_rpg_payload(conn, actor) -> dict:
    """Return the dashboard-shaped payload the existing front end expects."""
    from heroes import visible_party_ids, active_minutes_habit

    today = clock.today()
    day = today.isoformat()
    monday = week_start(today)
    visible = visible_party_ids(conn, actor)

    # Players (called "chars" in the dashboard payload)
    players = []
    earned = {}
    classes = {}
    for p in conn.execute("SELECT * FROM players ORDER BY name"):
        if p["id"] == actor["id"] or p["party_id"] in visible:
            players.append(dict(p))
            earned[p["name"].lower()] = {"xp": 0, "gold": 0, "stats": {}}
            classes[p["name"].lower()] = "Adventurer"  # TODO: import classes

    # Ledger is the single source of truth for XP/gold/stats.
    ledger_rows = []
    for r in conn.execute(
        "SELECT * FROM ledger WHERE pending=0 AND undone=0 ORDER BY created DESC, id DESC LIMIT 500"
    ):
        owner = conn.execute("SELECT party_id, name FROM players WHERE id=?", (r["player_id"],)).fetchone()
        if owner and owner["party_id"] in visible:
            ledger_rows.append(r)
            e = earned.setdefault(owner["name"].lower(), {"xp": 0, "gold": 0, "stats": {}})
            e["xp"] += r["xp"] or 0
            e["gold"] += r["gold"] or 0
            stat = _ledger_stat(conn, r) or "CHA"
            if stat in STATS:
                e["stats"][stat] = e["stats"].get(stat, 0) + (r["xp"] or 0)

    # Quests, in dashboard shape
    quests = []
    for q in conn.execute("SELECT * FROM quests ORDER BY id"):
        if q["template"]:
            continue
        if q["party_id"] is not None and q["party_id"] not in visible:
            continue
        assigned = _assigned_names(conn, q["assigned_to"])
        quests.append({
            "id": q["id"],
            "title": q["title"],
            "notes": "",
            "stat": _quest_stat(q),
            "diff": q["diff"],
            "xp": q["xp"],
            "gold": q["gold"],
            "needs_ok": 1,
            "repeat": "once" if q["bounty"] else ("daily" if q["repeats"] else "once"),
            "days": 127,
            "who": ",".join(assigned),
            "active": 0 if q["hidden"] else 1,
            "party_id": q["party_id"],
        })

    # Done state for today / once quests, derived from ledger.
    today_done = [dict(r) for r in conn.execute(
        "SELECT * FROM ledger WHERE kind='quest' AND log_date=? AND pending=0 AND undone=0", (day,)
    )]
    once_done = [dict(r) for r in conn.execute(
        "SELECT * FROM ledger WHERE kind='quest' AND undone=0"
    )]
    week_done = {}
    for r in conn.execute(
        "SELECT ref_id AS quest_id, player_id, COUNT(DISTINCT log_date) AS n FROM ledger WHERE kind='quest' AND log_date>=? AND pending=0 AND undone=0 GROUP BY ref_id, player_id",
        (monday.isoformat(),),
    ):
        owner = conn.execute("SELECT name FROM players WHERE id=?", (r["player_id"],)).fetchone()
        if owner:
            week_done[(r["quest_id"], owner["name"].lower())] = r["n"]

    def state_for(q, person):
        pool = once_done if q["repeat"] == "once" else today_done
        mine = [d for d in pool if d["ref_id"] == q["id"] and d["player_id"] == person["id"]]
        if mine:
            return {"state": "approved" if not mine[0]["pending"] else "pending", "done_id": mine[0]["id"]}
        if not _who_list(q["who"]):
            other = [d for d in pool if d["ref_id"] == q["id"]]
            if other:
                owner = conn.execute("SELECT name FROM players WHERE id=?", (other[0]["player_id"],)).fetchone()
                return {"state": "taken", "by": owner["name"] if owner else ""}
        return {"state": "todo"}

    days_so_far = today.weekday() + 1
    todo = {}
    for p in players:
        mine = []
        for q in quests:
            if not _scheduled(q, today):
                continue
            assigned = _who_list(q["who"])
            if assigned and p["name"].lower() not in (w.lower() for w in assigned):
                continue
            st = state_for(q, p)
            if not assigned and st["state"] == "taken":
                continue
            item = {k: q[k] for k in ("id", "title", "notes", "stat", "xp", "gold", "needs_ok", "repeat")}
            item.update(st, bounty=not assigned)
            if q["repeat"] == "daily":
                item["week"] = f"{week_done.get((q['id'], p['name'].lower()), 0)} of {days_so_far} days this week"
            mine.append(item)
        todo[p["name"]] = mine

    bounty = [dict({k: q[k] for k in ("id", "title", "notes", "stat", "xp", "gold", "needs_ok", "repeat")},
                   **state_for(q, {"id": -1}), bounty=True)
              for q in quests if _scheduled(q, today) and not _who_list(q["who"])]

    pending = [dict(r) for r in conn.execute(
        "SELECT * FROM ledger WHERE pending=1 AND undone=0 ORDER BY created, id"
    )]

    # Habits: derive ticks from ledger entries of kind='habit'.
    habits = []
    hlog = {}
    for r in conn.execute(
        "SELECT ref_id AS habit_id, log_date, COUNT(*) AS n FROM ledger WHERE kind='habit' AND pending=0 AND undone=0 AND log_date>=? GROUP BY ref_id, log_date",
        (monday.isoformat(),),
    ):
        hlog[(r["habit_id"], r["log_date"])] = r["n"]
    for h in conn.execute("SELECT * FROM habits ORDER BY id"):
        if h["template"] or (h["count_mode"] or "tick") == "amount":
            continue
        if h["party_id"] is not None and h["party_id"] not in visible:
            continue
        assigned_people = _assigned_names(conn, h["assigned_to"])
        habits.append({
            "id": h["id"],
            "title": h["title"],
            "stat": h["stat"],
            "per_day": 1,
            "week_aim": h["week_aim"],
            "xp": 5,
            "gold": 0,
            "active": 1,
            "person": assigned_people[0] if assigned_people else "",
        })
    for h in habits:
        h["today"] = hlog.get((h["id"], day), 0)
        h["week"] = [hlog.get((h["id"], d), 0) >= 1 for d in _week_days(monday)]
        h["week_done"] = sum(h["week"])

    # Goals
    goals = []
    for g in conn.execute("SELECT * FROM goals ORDER BY id"):
        owner = conn.execute("SELECT party_id FROM players WHERE id=?", (g["player_id"],)).fetchone()
        if owner and owner["party_id"] not in visible:
            continue
        goals.append(dict(g))
    for g in goals:
        g["pct"] = min(100, round(100 * g["progress"] / max(1, g["target"])))
        g["recent"] = []

    # Rewards
    rewards = []
    for r in conn.execute("SELECT * FROM rewards ORDER BY id"):
        if r["party_id"] is not None and r["party_id"] not in visible:
            continue
        rewards.append({
            "id": r["id"],
            "title": r["title"],
            "cost": r["price"],
            "who": "",
            "active": 1,
        })

    # Fitness: read weekly minutes from each hero's Active minutes amount habit.
    fitness = {}
    week_days = _week_days(monday)
    for p in players:
        pid = p["id"]
        habit = active_minutes_habit(conn, pid)
        if habit:
            wk = [dict(r) for r in conn.execute(
                """SELECT id, player_id, log_date, amount AS minutes, by, created, updated
                   FROM ledger WHERE kind='habit' AND ref_id=? AND player_id=? AND pending=0 AND undone=0
                   AND amount IS NOT NULL AND log_date>=? ORDER BY created DESC, id DESC""",
                (habit["id"], pid, monday.isoformat()),
            )]
            target = habit["target"] or FIT_DEFAULT_TARGET
        else:
            wk = []
            target = FIT_DEFAULT_TARGET
        for r in wk:
            r["day"] = r["log_date"]
            r["ledger_id"] = r["id"]
        week_total = sum(int(r["minutes"] or 0) for r in wk)
        fitness[p["name"]] = {
            "target": target,
            "week": week_total,
            "today": sum(int(r["minutes"] or 0) for r in wk if r["day"] == day),
            "by_day": [sum(int(r["minutes"] or 0) for r in wk if r["day"] == d) for d in week_days],
            "bonus": bool(target and week_total >= target),
            "recent": wk[:10],
        }

    goals_done = {r["p"]: r["n"] for r in conn.execute(
        "SELECT lower(p.name) AS p, COUNT(*) AS n FROM goals g JOIN players p ON p.id=g.player_id WHERE g.status='completed' GROUP BY lower(p.name)"
    )}

    chars = []
    for p in players:
        e = earned.get(p["name"].lower(), {"xp": 0, "gold": 0, "stats": {}})
        lvl, floor, nxt = _level_info(e["xp"])
        mine = todo.get(p["name"], [])
        cls = classes.get(p["name"].lower(), "Adventurer")
        try:
            av = json.loads(p["avatar"] or "{}")
            if isinstance(av, dict) and av.get("cls"):
                cls = av["cls"]
        except Exception:
            pass
        points = player_stat_points(conn, p["id"])
        chars.append({
            "name": p["name"],
            "color": p["color"] or "#76f9af",
            "cls": cls,
            "xp": e["xp"],
            "level": lvl,
            "lvl_floor": floor,
            "lvl_next": nxt,
            "gold": e["gold"],
            "stats": {s: stat_score(e["stats"].get(s, 0), points[s]) for s in STATS},
            "left": sum(1 for i in mine if i["state"] == "todo" and not i["bounty"]),
            "done_today": sum(1 for i in mine if i["state"] in ("approved", "pending")),
            "goals_done": goals_done.get(p["name"].lower(), 0),
            "photo": "",
        })

    return {
        "now": int(datetime.now().timestamp()),
        "today": day,
        "stats": STATS,
        "diffs": ["easy", "medium", "hard", "epic"],
        "classes": {s: STAT_NAMES[s] for s in STATS},
        "chars": chars,
        "todo": todo,
        "bounty": bounty,
        "pending": pending,
        "quests": quests,
        "rewards": rewards,
        "redeems": [],
        "log": [dict(r) for r in ledger_rows[:300]],
        "on": True,
        "goals_on": True,
        "goals": goals,
        "goal_sizes": ["small", "big", "huge", "legendary"],
        "habits_on": True,
        "habits": habits,
        "fitness_on": True,
        "fitness": fitness,
        "fit_kinds": ["Walk", "Run", "Bike", "Sport", "Play", "Other"],
        "fit_rules": {
            "xp_per": FIT_MINUTES_PER_XP,
            "day_cap": FIT_XP_DAILY_CAP,
            "bonus": (50, 10),
        },
        "photos": {},
    }


def dashboard_party_for_kiosk(conn, actor) -> dict:
    """Kitchen Party panel payload in dashboard shape."""
    payload = dashboard_rpg_payload(conn, actor)
    members = []
    for c in payload["chars"]:
        pct = round(100 * (c["xp"] - c["lvl_floor"]) / max(1, c["lvl_next"] - c["lvl_floor"]))
        members.append({
            "name": c["name"],
            "color": c["color"],
            "cls": c["cls"],
            "level": c["level"],
            "pct": max(2, pct),
            "left": c["left"],
            "done": c["done_today"],
            "gold": c["gold"],
            "goals": c["goals_done"],
            "goal": "",
            "photo": "",
        })
    return {"on": True, "quests": any(q.get("active", 1) for q in payload.get("quests", [])), "members": members}


# ---------------------------------------------------------------------------
# Op translation
# ---------------------------------------------------------------------------

def translate_dashboard_op(conn, op: str, body: dict, parent: bool):
    """Return (internal_op, internal_body, acting_player, target_name, gm_override).

    internal_op uses Habit Hero's /api/* endpoint names; internal_body uses
    Habit Hero field names (player_id, quest_id, etc.).
    """
    actor, target_name, gm = require_actor(conn, body, parent)
    target = player_by_name(conn, target_name) if target_name else actor

    def pid(p):
        return p["id"] if p else actor["id"]

    if op == "quest_done":
        return "/api/quest/done", {
            "quest_id": int(body["id"]),
            "player_id": pid(target),
            "date": body.get("day") or clock.today().isoformat(),
        }, actor, target_name, gm

    if op == "quest_undo":
        return "/api/quest/undo", {"done_id": int(body["id"])}, actor, target_name, gm

    if op == "approve":
        return "/api/approve", {"ids": body.get("ids") or [body.get("id")]}, actor, target_name, gm

    if op == "reject":
        return "/api/reject", {"ids": body.get("ids") or [body.get("id")]}, actor, target_name, gm

    if op == "bonus":
        return "/api/bonus", {
            "player_id": pid(target),
            "xp": int(body.get("xp") or 0),
            "gold": int(body.get("gold") or 0),
            "stat": body.get("stat") if body.get("stat") in STATS else "CHA",
            "note": body.get("note") or "Bonus",
        }, actor, target_name, gm

    if op == "quest_save":
        diff = body.get("diff") if body.get("diff") in ("easy", "medium", "hard", "epic") else "easy"
        xp, gold = diff_xp_gold(diff)
        return "/api/quest", {
            "id": body.get("id"),
            "title": body.get("title"),
            "diff": diff,
            "xp": int(body["xp"]) if body.get("xp") not in (None, "") else xp,
            "gold": int(body["gold"]) if body.get("gold") not in (None, "") else gold,
            "stats": [body.get("stat")] if body.get("stat") in STATS else [],
            "assigned_to": _who_list(body.get("who")),
            "party_id": None,
        }, actor, target_name, gm

    if op == "quest_delete":
        return "/api/quest/delete", {"quest_id": int(body["id"])}, actor, target_name, gm

    if op == "reward_save":
        return "/api/reward", {
            "id": body.get("id"),
            "title": body.get("title"),
            "cost": int(body.get("cost") or 1),
            "assigned_to": _who_list(body.get("who")),
        }, actor, target_name, gm

    if op == "reward_delete":
        return "/api/reward/delete", {"reward_id": int(body["id"])}, actor, target_name, gm

    if op == "redeem":
        return "/api/reward/redeem", {
            "reward_id": int(body["id"]),
            "player_id": pid(target),
        }, actor, target_name, gm

    if op == "redeem_ok":
        return "/api/reward/approve", {"reward_id": int(body["id"])}, actor, target_name, gm

    if op == "redeem_deny":
        return "/api/reward/deny", {"reward_id": int(body["id"])}, actor, target_name, gm

    if op == "goal_propose":
        size = body.get("size") if body.get("size") in ("small", "big", "huge", "legendary") else "big"
        xp, gold = goal_xp_gold(size)
        return "/api/goal", {
            "id": body.get("id"),
            "title": body.get("title"),
            "size": size,
            "stat": body.get("stat") if body.get("stat") in STATS else "INT",
            "player_id": pid(target),
        }, actor, target_name, gm

    if op == "goal_save":
        return translate_dashboard_op(conn, "goal_propose", body, parent)

    if op in ("goal_decline", "goal_notyet"):
        return "/api/goal/notyet", {"goal_id": int(body["id"])}, actor, target_name, gm

    if op == "goal_progress":
        return "/api/goal/progress", {
            "goal_id": int(body["id"]),
            "amount": int(body.get("delta") or 1),
        }, actor, target_name, gm

    if op == "goal_ok":
        return "/api/goal/ok", {"goal_id": int(body["id"])}, actor, target_name, gm

    if op == "goal_delete":
        return "/api/goal/delete", {"goal_id": int(body["id"])}, actor, target_name, gm

    if op == "habit_save":
        return "/api/habit", {
            "id": body.get("id"),
            "title": body.get("title"),
            "stat": body.get("stat") if body.get("stat") in STATS else "CON",
            "week_aim": int(body.get("week_aim") or 7),
            "assigned_to": [target_name] if target_name else [],
        }, actor, target_name, gm

    if op == "habit_delete":
        return "/api/habit/delete", {"habit_id": int(body["id"])}, actor, target_name, gm

    if op == "habit_tick":
        return "/api/habit/tick", {
            "habit_id": int(body["id"]),
            "player_id": pid(target),
            "date": body.get("day") or clock.today().isoformat(),
        }, actor, target_name, gm

    if op == "fit_log":
        return "/api/fit/log", {
            "player_id": pid(target),
            "minutes": int(body.get("minutes") or 0),
            "kind": body.get("kind") or "Other",
            "note": body.get("note") or "",
            "date": body.get("day") or clock.today().isoformat(),
        }, actor, target_name, gm

    if op == "fit_undo":
        # Dashboard fit_undo sends the workout done_id in body["id"]
        return "/api/fit/undo", {"log_id": int(body["id"])}, actor, target_name, gm

    if op == "fit_target":
        return "/api/fit/target", {
            "player_id": pid(target),
            "target": int(body.get("minutes") or body.get("target") or FIT_DEFAULT_TARGET),
        }, actor, target_name, gm

    if op == "char_save":
        return "/api/character", {
            "player_id": pid(target),
            "color": body.get("color"),
            "cls": body.get("cls"),
            "look": body.get("look"),
        }, actor, target_name, gm

    if op == "party_for_kiosk":
        return "__party_for_kiosk__", {}, actor, target_name, gm

    raise ValueError(f"Unknown dashboard op: {op}")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _json_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    try:
        v = json.loads(value)
        return v if isinstance(v, list) else []
    except Exception:
        return []


def _assigned_names(conn, raw) -> list:
    """assigned_to is stored either as player ids (the app) or names (the
    dashboard / import). Return names for the dashboard payload."""
    out = []
    for v in _json_list(raw):
        if isinstance(v, bool):
            continue
        if isinstance(v, int) or (isinstance(v, str) and v.strip().isdigit()):
            row = conn.execute("SELECT name FROM players WHERE id=?", (int(v),)).fetchone()
            out.append(row["name"] if row else str(v))
        elif v not in (None, ""):
            out.append(str(v))
    return out


def _who_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return [v.strip() for v in value if v and str(v).strip()]
    return [v.strip() for v in str(value).split(",") if v.strip()]


def _week_days(monday: date) -> list[str]:
    return [(monday + timedelta(days=i)).isoformat() for i in range(7)]


def _level_info(xp: int) -> tuple[int, int, int]:
    lvl = level_of(xp)
    floor = 50 * lvl * (lvl - 1)
    nxt = 50 * (lvl + 1) * lvl
    return lvl, floor, nxt


def _quest_stat(q) -> str:
    if q["stats"]:
        stats = _json_list(q["stats"])
        if stats:
            return stats[0]
    return "DEX"


def _scheduled(q, today) -> bool:
    """Dashboard scheduled() equivalent: a quest is on for today."""
    if not q.get("active", 1):
        return False
    if q["repeat"] == "once":
        return True
    if q["repeat"] == "daily":
        return True
    # Map days bitfield (Mon=1..Sun=64)
    days = int(q.get("days") or 127)
    dow = today.weekday()
    return bool(days & (1 << dow))


def _ledger_stat(conn, row) -> str:
    """Derive the stat for a ledger row from the referenced quest/habit/goal."""
    if row["kind"] == "quest":
        q = conn.execute("SELECT stats FROM quests WHERE id=?", (row["ref_id"],)).fetchone()
        if q:
            return _quest_stat(q)
    if row["kind"] == "habit":
        h = conn.execute("SELECT stat FROM habits WHERE id=?", (row["ref_id"],)).fetchone()
        if h:
            return h["stat"]
    if row["kind"] == "goal":
        g = conn.execute("SELECT stat FROM goals WHERE id=?", (row["ref_id"],)).fetchone()
        if g:
            return g["stat"]
    if row["kind"] == "fitness":
        return "STR"
    return "CHA"
