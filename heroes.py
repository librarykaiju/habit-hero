#!/usr/bin/env python3
"""Habit Hero server.

Phase 1 core app: schema, auth, RPG rules, quest/habit/goal/fitness/reward
management, backlog, GM actions, dashboard compatibility layer.

Run: python heroes.py
"""

import hashlib
import hmac
import json
import re
import os
import random
import secrets
import sqlite3
import threading
import time
import traceback
from datetime import date, datetime, timedelta, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import boss
import campaign
import clock
import games
import loot
import pets as petrules
import push
import rooms
import starter_pack

PORT = int(os.environ.get("HABIT_HERO_PORT", "8097"))
DATA_DIR = os.environ.get("HABIT_HERO_DATA_DIR", os.path.join(os.path.dirname(__file__), "data"))
DB_PATH = os.path.join(DATA_DIR, "habithero.db")
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
SHARED_KEY = os.environ.get("HABIT_HERO_SHARED_KEY", "")
if not SHARED_KEY:
    SHARED_KEY = os.environ.get("HABIT_HERO_DASHBOARD_KEY", "")

# ---------------------------------------------------------------------------
# Game rules
# ---------------------------------------------------------------------------

STATS = ("STR", "CON", "DEX", "INT", "WIS", "CHA")
STAT_NAMES = {
    "STR": "Fitness",
    "CON": "Healthy habits",
    "DEX": "Chores",
    "INT": "Reading and learning",
    "WIS": "Self-care",
    "CHA": "Kindness and helping",
}
DIFFS = {
    "easy": (10, 2),
    "medium": (25, 5),
    "hard": (50, 10),
    "epic": (100, 20),
}
GOAL_SIZES = {
    "small": (50, 10),
    "big": (150, 30),
    "huge": (300, 60),
    "legendary": (600, 120),
}
TROPHY_BONUS_XP = 25
TROPHY_BONUS_GOLD = 5
# Every habit tick pays 5 XP and 1 gold, whether a kid or a grown-up logs it.
HABIT_KID = (5, 1)
HABIT_PARENT = (5, 1)
# Once a week, doing habits on 5 different days pays a small gold bonus.
HABIT_WEEK_BONUS_DAYS = 5
HABIT_WEEK_BONUS_GOLD = 5
HABIT_COUNT_MODES = ("tick", "amount")
ACTIVE_MINUTES_TITLE = "Active minutes"
# How hard a habit is to keep up. It never changes XP: it only sets how many days
# a player waits after adding the habit before picking another one.
HABIT_DIFFS = ("easy", "medium", "hard")
HABIT_WAIT_DEFAULTS = {"easy": 4, "medium": 7, "hard": 14}
HABIT_WAIT_MAX = 90

# Fitness / amount-habit rules
FIT_MINUTES_PER_XP = 3
# Optional "what did you do" choices for minutes habits, as on the family dashboard.
FIT_KINDS = ["Walk", "Run", "Bike", "Elliptical", "Weights", "Sport", "Play", "Other"]
FIT_XP_DAILY_CAP = 60
FIT_DEFAULT_TARGET = 150
FIT_WEEKLY_BONUS_XP = 50
FIT_WEEKLY_BONUS_GOLD = 10

# Default backlog window in days
DEFAULT_BACKLOG_DAYS = 14

# GM-editable settings and their defaults (all stored as text).
DEFAULT_SETTINGS = {
    "backlog_days": str(DEFAULT_BACKLOG_DAYS),
    "kid_approval": "1",
    **{f"habit_wait_{k}": str(v) for k, v in HABIT_WAIT_DEFAULTS.items()},
    "pet_drawings": "0",
    "boss_on": "1",
    "boss_hp_per_hero": str(boss.DEFAULT_HP_PER_HERO),
    "campaign_on": "0",
    "game_gold": "1",
    "game_plays_per_day": str(games.DEFAULT_PLAYS_PER_DAY),
    **push.DEFAULT_SETTINGS,
}

# Dice for loot drops and chests. Tests swap this for a seeded or rigged one.
LOOT_RNG = random.Random()


def level_of(xp: int) -> int:
    """Return current level for xp; level L starts at 50*L*(L-1)."""
    if xp <= 0:
        return 1
    lo, hi = 1, 1
    while 50 * hi * (hi - 1) <= xp:
        hi *= 2
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if 50 * mid * (mid - 1) <= xp:
            lo = mid
        else:
            hi = mid - 1
    return lo


def stat_score(xp: int, points: int = 0) -> int:
    """min(30, 10 + floor(sqrt(xp/25)) + points a game master awarded)."""
    import math

    return min(30, 10 + int(math.isqrt(xp // 25)) + points)


def stat_mod(score: int) -> int:
    return (score - 10) // 2


def diff_xp_gold(diff: str) -> tuple[int, int]:
    return DIFFS.get(diff, DIFFS["easy"])


def goal_xp_gold(size: str) -> tuple[int, int]:
    return GOAL_SIZES.get(size, GOAL_SIZES["small"])


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


# ---------------------------------------------------------------------------
# Password / PIN hashing
# ---------------------------------------------------------------------------

SALT_LEN = 32
ITERATIONS = 100_000


def _hash_secret(secret: str, salt: bytes | None = None) -> str:
    if salt is None:
        salt = secrets.token_bytes(SALT_LEN)
    dk = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt, ITERATIONS)
    return salt.hex() + ":" + dk.hex()


def _verify_secret(secret: str, stored: str) -> bool:
    try:
        salt_hex, dk_hex = stored.split(":", 1)
        salt = bytes.fromhex(salt_hex)
        expected = _hash_secret(secret, salt)
        return hmac.compare_digest(stored, expected)
    except Exception:
        return False


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

_db_lock = threading.RLock()


def _conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _schema_sql() -> str:
    return """
        CREATE TABLE IF NOT EXISTS parties (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS players (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            party_id INTEGER REFERENCES parties(id) ON DELETE SET NULL,
            color TEXT,
            avatar TEXT,
            is_gm INTEGER NOT NULL DEFAULT 0,
            is_kid INTEGER NOT NULL DEFAULT 1,
            xp INTEGER NOT NULL DEFAULT 0,
            gold INTEGER NOT NULL DEFAULT 0,
            pin_hash TEXT,
            password_hash TEXT,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS gm_parties (
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
            created TEXT NOT NULL,
            PRIMARY KEY (player_id, party_id)
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            device TEXT,
            last_seen TEXT NOT NULL,
            created TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS login_fails (
            name TEXT PRIMARY KEY,
            fails INTEGER NOT NULL DEFAULT 0,
            last_fail TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS quests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            diff TEXT NOT NULL DEFAULT 'easy',
            xp INTEGER,
            gold INTEGER,
            stats TEXT,
            repeats INTEGER NOT NULL DEFAULT 1,
            party_id INTEGER REFERENCES parties(id) ON DELETE CASCADE,
            assigned_to TEXT NOT NULL,
            due TEXT,
            hidden INTEGER NOT NULL DEFAULT 0,
            bounty INTEGER NOT NULL DEFAULT 0,
            bounty_since TEXT,
            template INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS habits (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            stat TEXT NOT NULL,
            week_aim INTEGER NOT NULL DEFAULT 7,
            party_id INTEGER REFERENCES parties(id) ON DELETE CASCADE,
            assigned_to TEXT NOT NULL,
            trophy_enabled INTEGER NOT NULL DEFAULT 1,
            template INTEGER NOT NULL DEFAULT 0,
            count_mode TEXT NOT NULL DEFAULT 'tick',
            unit TEXT,
            target INTEGER,
            diff TEXT NOT NULL DEFAULT 'easy',
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        -- Habits players asked to add from the "Pick a new habit" list.
        CREATE TABLE IF NOT EXISTS habit_picks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            habit_id INTEGER REFERENCES habits(id) ON DELETE SET NULL,
            title TEXT NOT NULL,
            diff TEXT NOT NULL DEFAULT 'easy',
            status TEXT NOT NULL DEFAULT 'pending',
            added_on TEXT,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            size TEXT NOT NULL DEFAULT 'small',
            stat TEXT NOT NULL,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            progress INTEGER NOT NULL DEFAULT 0,
            proposed INTEGER NOT NULL DEFAULT 0,
            status TEXT DEFAULT 'active',
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS quotes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            text TEXT NOT NULL,
            source TEXT,
            author TEXT,
            party_id INTEGER REFERENCES parties(id) ON DELETE CASCADE,
            created TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
            from_player INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            to_player INTEGER REFERENCES players(id) ON DELETE CASCADE,
            body TEXT NOT NULL,
            created TEXT NOT NULL,
            deleted INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS message_reads (
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            read_at TEXT NOT NULL,
            PRIMARY KEY (player_id, message_id)
        );

        CREATE TABLE IF NOT EXISTS rewards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            price INTEGER NOT NULL,
            party_id INTEGER REFERENCES parties(id) ON DELETE CASCADE,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS armory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            price INTEGER NOT NULL,
            party_id INTEGER REFERENCES parties(id) ON DELETE CASCADE,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS ledger (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            ref_id INTEGER,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            party_id INTEGER REFERENCES parties(id) ON DELETE SET NULL,
            xp INTEGER NOT NULL DEFAULT 0,
            gold INTEGER NOT NULL DEFAULT 0,
            amount INTEGER,
            note TEXT,
            log_date TEXT NOT NULL,
            by TEXT,
            stat_point TEXT,
            pending INTEGER NOT NULL DEFAULT 0,
            undone INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ledger_id INTEGER NOT NULL REFERENCES ledger(id) ON DELETE CASCADE,
            requested_by INTEGER REFERENCES players(id) ON DELETE SET NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS fitness_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            minutes INTEGER NOT NULL,
            log_date TEXT NOT NULL,
            ledger_id INTEGER REFERENCES ledger(id) ON DELETE SET NULL,
            by TEXT,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS fitness_targets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            target INTEGER NOT NULL,
            week TEXT NOT NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            UNIQUE(player_id, week)
        );

        CREATE TABLE IF NOT EXISTS inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            item_key TEXT NOT NULL,
            name TEXT NOT NULL,
            slot TEXT NOT NULL,
            material TEXT,
            rarity TEXT NOT NULL,
            source TEXT NOT NULL,
            source_ref INTEGER,
            ledger_id INTEGER REFERENCES ledger(id) ON DELETE SET NULL,
            equipped INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS custom_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slot TEXT NOT NULL,
            rarity TEXT NOT NULL DEFAULT 'common',
            color TEXT NOT NULL DEFAULT '#a7b1bb',
            accent TEXT NOT NULL DEFAULT '#f9c076',
            pixels TEXT NOT NULL DEFAULT '[]',
            party_id INTEGER REFERENCES parties(id) ON DELETE CASCADE,
            official INTEGER NOT NULL DEFAULT 0,
            artist TEXT,
            license TEXT,
            credit_url TEXT,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS custom_looks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            name TEXT NOT NULL,
            data TEXT NOT NULL,
            official INTEGER NOT NULL DEFAULT 0,
            artist TEXT,
            license TEXT,
            credit_url TEXT,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS level_chests (
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            level INTEGER NOT NULL,
            inventory_id INTEGER,
            created TEXT NOT NULL,
            PRIMARY KEY (player_id, level)
        );

        CREATE TABLE IF NOT EXISTS trophy_weeks (
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
            week TEXT NOT NULL,
            trigger_ledger_id INTEGER,
            bonus_ledger_id INTEGER,
            created TEXT NOT NULL,
            PRIMARY KEY (player_id, habit_id, week)
        );

        CREATE TABLE IF NOT EXISTS habit_target_weeks (
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            habit_id INTEGER NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
            week TEXT NOT NULL,
            trigger_ledger_id INTEGER,
            bonus_ledger_id INTEGER,
            created TEXT NOT NULL,
            PRIMARY KEY (player_id, habit_id, week)
        );

        CREATE TABLE IF NOT EXISTS habit_week_bonus (
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            week TEXT NOT NULL,
            trigger_ledger_id INTEGER,
            bonus_ledger_id INTEGER,
            created TEXT NOT NULL,
            PRIMARY KEY (player_id, week)
        );

        CREATE TABLE IF NOT EXISTS pets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            line TEXT,
            name TEXT NOT NULL,
            stage TEXT NOT NULL DEFAULT 'egg',
            bond INTEGER NOT NULL DEFAULT 0,
            full INTEGER NOT NULL DEFAULT 70,
            happy INTEGER NOT NULL DEFAULT 70,
            last_tick TEXT,
            last_play TEXT,
            last_brush TEXT,
            last_practice TEXT,
            active INTEGER NOT NULL DEFAULT 0,
            rare INTEGER NOT NULL DEFAULT 0,
            drawing TEXT,
            ledger_id INTEGER REFERENCES ledger(id) ON DELETE SET NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS pet_tricks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pet_id INTEGER NOT NULL REFERENCES pets(id) ON DELETE CASCADE,
            trick TEXT NOT NULL,
            practices INTEGER NOT NULL DEFAULT 0,
            learned INTEGER NOT NULL DEFAULT 0,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            UNIQUE(pet_id, trick)
        );

        CREATE TABLE IF NOT EXISTS custom_furniture (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slot TEXT NOT NULL,
            fw INTEGER,
            fh INTEGER,
            overhang INTEGER,
            rarity TEXT NOT NULL DEFAULT 'common',
            price INTEGER NOT NULL DEFAULT 20,
            color TEXT NOT NULL DEFAULT '#8f5a2f',
            accent TEXT NOT NULL DEFAULT '#f9c076',
            pixels TEXT NOT NULL DEFAULT '[]',
            official INTEGER NOT NULL DEFAULT 0,
            artist TEXT,
            license TEXT,
            credit_url TEXT,
            created TEXT NOT NULL,
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS player_furniture (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            furniture_id INTEGER NOT NULL REFERENCES custom_furniture(id) ON DELETE CASCADE,
            spot TEXT,
            x INTEGER,
            y INTEGER,
            source TEXT NOT NULL DEFAULT 'shop',
            ledger_id INTEGER REFERENCES ledger(id) ON DELETE SET NULL,
            created TEXT NOT NULL,
            updated TEXT NOT NULL,
            UNIQUE(player_id, furniture_id)
        );

        CREATE TABLE IF NOT EXISTS rooms (
            player_id INTEGER PRIMARY KEY REFERENCES players(id) ON DELETE CASCADE,
            wallpaper TEXT NOT NULL DEFAULT '#fbf3e6',
            floor TEXT NOT NULL DEFAULT '#e8d8bf',
            updated TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS party_bosses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
            week_start TEXT NOT NULL,
            boss_id TEXT,
            hp INTEGER NOT NULL DEFAULT 0,
            defeated_on TEXT,
            rewarded INTEGER NOT NULL DEFAULT 0,
            UNIQUE(party_id, week_start)
        );

        CREATE TABLE IF NOT EXISTS game_plays (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
            game TEXT NOT NULL,
            score INTEGER NOT NULL,
            played_on TEXT NOT NULL,
            rewarded INTEGER NOT NULL DEFAULT 0,
            ledger_id INTEGER REFERENCES ledger(id) ON DELETE SET NULL,
            created TEXT NOT NULL
        );
    """


def _init_schema(conn: sqlite3.Connection):
    conn.executescript(_schema_sql())
    conn.executescript(push.SCHEMA)
    conn.executescript(campaign.SCHEMA)
    for key, value in DEFAULT_SETTINGS.items():
        conn.execute(
            "INSERT OR IGNORE INTO settings (key, value, updated) VALUES (?, ?, ?)",
            (key, value, now_iso()),
        )
    _migrate(conn)


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str):
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
        return True
    return False


def _migrate(conn: sqlite3.Connection):
    """Additive schema changes for databases created by older versions."""
    _ensure_column(conn, "quests", "stat", "TEXT")
    _ensure_column(conn, "ledger", "stat_point", "TEXT")
    _ensure_column(conn, "quests", "hidden", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "quests", "bounty", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "quests", "bounty_since", "TEXT")
    _ensure_column(conn, "quests", "template", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "quests", "reopen_days", "INTEGER")
    _ensure_column(conn, "quests", "bounty_after_id", "INTEGER")
    # A quest with no one assigned is a bounty on the board. Recurring chores
    # that become bounties start fresh, so old completions don't claim them.
    # Templates are unassigned too, but stay off the board until a GM posts them.
    for q in conn.execute("SELECT id, assigned_to, repeats, bounty, template FROM quests").fetchall():
        want = 0 if q["template"] or json.loads(q["assigned_to"] or "[]") else 1
        if want != q["bounty"]:
            since = now_iso() if want and q["repeats"] > 1 else None
            conn.execute("UPDATE quests SET bounty=?, bounty_since=? WHERE id=?", (want, since, q["id"]))
    _ensure_column(conn, "habits", "trophy_title", "TEXT")
    _ensure_column(conn, "habits", "trophy_item", "TEXT")
    _ensure_column(conn, "habits", "template", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "habits", "count_mode", "TEXT NOT NULL DEFAULT 'tick'")
    _ensure_column(conn, "habits", "unit", "TEXT")
    _ensure_column(conn, "habits", "target", "INTEGER")
    if _ensure_column(conn, "habits", "diff", "TEXT NOT NULL DEFAULT 'easy'"):
        # Starter habits added before difficulty existed get their level now.
        for starter in starter_pack.STARTER_HABITS:
            conn.execute("UPDATE habits SET diff=? WHERE lower(title)=lower(?)", (starter[-1], starter[0]))
    _ensure_column(conn, "armory", "item_key", "TEXT")
    _ensure_column(conn, "players", "treats", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "players", "shimmers", "INTEGER NOT NULL DEFAULT 0")
    if _ensure_column(conn, "players", "eggs_given", "INTEGER"):
        # Existing heroes: every egg-born pet (or egg) so far was one egg given.
        conn.execute("""UPDATE players SET eggs_given=(SELECT COUNT(*) FROM pets
                        WHERE pets.player_id=players.id AND rare=0 AND drawing IS NULL)""")
    _ensure_column(conn, "pets", "color", "TEXT")
    _ensure_column(conn, "pets", "last_brush", "TEXT")
    _ensure_column(conn, "pets", "last_practice", "TEXT")
    _ensure_column(conn, "player_furniture", "x", "INTEGER")
    _ensure_column(conn, "player_furniture", "y", "INTEGER")
    _ensure_column(conn, "custom_furniture", "fw", "INTEGER")
    _ensure_column(conn, "custom_furniture", "fh", "INTEGER")
    _ensure_column(conn, "custom_furniture", "overhang", "INTEGER")
    # Who drew a design: every player can use the Workshop and manage their own designs.
    for table in ("custom_items", "custom_looks", "custom_furniture"):
        _ensure_column(conn, table, "created_by", "INTEGER")
        _ensure_column(conn, table, "remix_of", "TEXT")  # the official design it started from, for credit
    for table in ("custom_items", "custom_looks"):
        _ensure_column(conn, table, "official", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, table, "artist", "TEXT")
        _ensure_column(conn, table, "license", "TEXT")
        _ensure_column(conn, table, "credit_url", "TEXT")


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with _db_lock, _conn() as conn:
        _init_schema(conn)
        _repair_imported_players(conn)
        backfill_player_extras(conn)
        _migrate_fitness_to_habits(conn)
        _mark_starter_art_official(conn)
        rooms.ensure_starter_furniture(conn)
        rooms.migrate_legacy_spots(conn)
        rooms.reconcile_placements(conn)
        rooms.grant_starter_rooms(conn)
        purge_old_messages(conn)


DEFAULT_IMPORT_PIN = "0000"


def _repair_imported_players(conn: sqlite3.Connection):
    """One-time repair for dashboards imported before the gm_parties fix.

    Some early imports set is_gm=1 but left party_id NULL and did not add a
    gm_parties row. That breaks party visibility. Fix: pick the first party,
    assign every GM to it, and add missing gm_parties rows. Also assign a
    default PIN to any player that has no credentials, so the GM can log in
    and change PINs via the Players screen.
    """
    party = conn.execute("SELECT id FROM parties ORDER BY id LIMIT 1").fetchone()
    if not party:
        return
    party_id = party["id"]

    # Assign GMs with no party to the first party.
    for gm in conn.execute("SELECT id FROM players WHERE is_gm=1 AND party_id IS NULL"):
        conn.execute("UPDATE players SET party_id=?, updated=? WHERE id=?", (party_id, now_iso(), gm["id"]))

    # Ensure every GM has a gm_parties row for their party.
    for gm in conn.execute("SELECT id, party_id FROM players WHERE is_gm=1"):
        if not gm["party_id"]:
            continue
        exists = conn.execute(
            "SELECT 1 FROM gm_parties WHERE player_id=? AND party_id=?", (gm["id"], gm["party_id"])
        ).fetchone()
        if not exists:
            conn.execute(
                "INSERT OR IGNORE INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
                (gm["id"], gm["party_id"], now_iso()),
            )

    # Assign a default PIN to any player that has no credentials so they can log in.
    default_hash = _hash_secret(DEFAULT_IMPORT_PIN)
    for p in conn.execute("SELECT id, pin_hash, password_hash FROM players"):
        if not p["pin_hash"] and not p["password_hash"]:
            conn.execute(
                "UPDATE players SET pin_hash=?, updated=? WHERE id=?",
                (default_hash, now_iso(), p["id"]),
            )


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


# ---------------------------------------------------------------------------
# Settings helpers
# ---------------------------------------------------------------------------


def get_setting(conn: sqlite3.Connection, key: str, default: str) -> str:
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def screen_key(conn: sqlite3.Connection) -> str:
    """The read-only key a wall screen (the kitchen TV) uses to show the Party page without logging in."""
    key = get_setting(conn, "screen_key", "")
    if not key:
        key = secrets.token_urlsafe(18)
        conn.execute("INSERT INTO settings (key, value, updated) VALUES ('screen_key', ?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated", (key, now_iso()))
    return key


def get_int_setting(conn: sqlite3.Connection, key: str, default: int) -> int:
    try:
        return int(get_setting(conn, key, str(default)))
    except Exception:
        return default


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------


def _fail_key(name: str) -> str:
    # Logins match names case-insensitively, so lockouts must too.
    return (name or "").strip().lower()


def is_locked(conn: sqlite3.Connection, name: str) -> bool:
    name = _fail_key(name)
    row = conn.execute("SELECT fails, last_fail FROM login_fails WHERE name=?", (name,)).fetchone()
    if not row:
        return False
    if row["fails"] < 5:
        return False
    last = datetime.fromisoformat(row["last_fail"])
    return datetime.now(timezone.utc).replace(tzinfo=None) - last < timedelta(minutes=10)


def record_fail(conn: sqlite3.Connection, name: str):
    name = _fail_key(name)
    conn.execute(
        """INSERT INTO login_fails (name, fails, last_fail)
           VALUES (?, 1, ?)
           ON CONFLICT(name) DO UPDATE SET fails=fails+1, last_fail=?""",
        (name, now_iso(), now_iso()),
    )


def clear_fails(conn: sqlite3.Connection, name: str):
    name = _fail_key(name)
    conn.execute("DELETE FROM login_fails WHERE name=?", (name,))


def create_session(conn: sqlite3.Connection, player_id: int, device: str | None) -> str:
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO sessions (token_hash, player_id, device, last_seen, created) VALUES (?, ?, ?, ?, ?)",
        (_hash_token(token), player_id, device, now_iso(), now_iso()),
    )
    return token


def load_session_player(conn: sqlite3.Connection, token: str | None) -> sqlite3.Row | None:
    if not token:
        return None
    row = conn.execute(
        """SELECT p.*, s.token_hash, s.last_seen FROM sessions s
           JOIN players p ON p.id=s.player_id
           WHERE s.token_hash=?""",
        (_hash_token(token),),
    ).fetchone()
    if row:
        conn.execute("UPDATE sessions SET last_seen=? WHERE token_hash=?", (now_iso(), _hash_token(token)))
    return row


class AuthRequired(PermissionError):
    """No valid session. Answered with 401 so clients know to show the login."""


def auth_for_request(handler: SimpleHTTPRequestHandler) -> sqlite3.Row | None:
    token = None
    # Prefer Authorization header
    auth = handler.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    # Fallback cookie
    if not token:
        cookie = handler.headers.get("Cookie", "")
        for part in cookie.split(";"):
            k, _, v = part.strip().partition("=")
            if k == "habithero_token":
                token = v
                break
    # Fallback query string (for dashboard shared-key compat later)
    if not token:
        qs = parse_qs(urlparse(handler.path).query)
        vals = qs.get("token")
        if vals:
            token = vals[0]
    if not token:
        return None
    with _db_lock, _conn() as conn:
        return load_session_player(conn, token)


# ---------------------------------------------------------------------------
# GM / party scoping helpers
# ---------------------------------------------------------------------------


def player_party_ids(conn: sqlite3.Connection, player_id: int) -> set[int]:
    rows = conn.execute("SELECT party_id FROM players WHERE id=?", (player_id,)).fetchall()
    return {r["party_id"] for r in rows if r["party_id"]}


def gm_party_ids(conn: sqlite3.Connection, player_id: int) -> set[int]:
    rows = conn.execute("SELECT party_id FROM gm_parties WHERE player_id=?", (player_id,)).fetchall()
    return {r["party_id"] for r in rows}


def visible_party_ids(conn: sqlite3.Connection, player: sqlite3.Row) -> set[int]:
    if player["is_gm"]:
        return gm_party_ids(conn, player["id"])
    return player_party_ids(conn, player["id"])


def is_gm_for(conn: sqlite3.Connection, gm_id: int, party_id: int | None) -> bool:
    player = conn.execute("SELECT is_gm FROM players WHERE id=?", (gm_id,)).fetchone()
    if not player:
        return False
    if not player["is_gm"]:
        return False
    gms = gm_party_ids(conn, gm_id)
    # GM without party assignments can act globally until assigned (bootstrap)
    if not gms:
        return True
    if party_id is None:
        return True
    return party_id in gms


def assert_gm_scope(conn: sqlite3.Connection, player: sqlite3.Row, party_id: int | None = None):
    if not player["is_gm"]:
        raise PermissionError("GM role required")
    if not is_gm_for(conn, player["id"], party_id):
        raise PermissionError("GM is not assigned to this party")


def assert_design_rights(conn: sqlite3.Connection, player: sqlite3.Row, row=None, party_id: int | None = None):
    """Workshop rights: game masters manage every design in their parties; other
    players can draw new designs and change or delete only the ones they made."""
    if player["is_gm"]:
        if row is not None and "party_id" in row.keys():
            party_id = row["party_id"]
        assert_gm_scope(conn, player, party_id)
        return
    if row is not None and row["created_by"] != player["id"]:
        raise PermissionError("You can only change designs you made")


def player_visible(conn: sqlite3.Connection, viewer: sqlite3.Row, target_id: int) -> bool:
    if viewer["id"] == target_id:
        return True
    target = conn.execute("SELECT party_id FROM players WHERE id=?", (target_id,)).fetchone()
    if not target:
        return False
    visible = visible_party_ids(conn, viewer)
    return target["party_id"] in visible


# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------


class JSONEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, sqlite3.Row):
            return dict(o)
        if isinstance(o, date):
            return o.isoformat()
        if isinstance(o, datetime):
            return o.isoformat()
        return super().default(o)


# ---------------------------------------------------------------------------
# RPG payload
# ---------------------------------------------------------------------------


def row_to_dict(row: sqlite3.Row) -> dict:
    return dict(row)


# ---------------------------------------------------------------------------
# Avatar / class helpers
# ---------------------------------------------------------------------------

CLASSES = (
    "Adventurer",
    "Ranger",
    "Bard",
    "Paladin",
    "Wizard",
    "Rogue",
    "Cleric",
    "Druid",
    "Monk",
    "Barbarian",
    "Artificer",
)


def player_class(player: sqlite3.Row | dict, default: str = "Adventurer") -> str:
    """Return a player's class, preferring the avatar JSON blob."""
    raw = player.get("avatar") if isinstance(player, dict) else player["avatar"]
    if raw:
        try:
            av = json.loads(raw)
            if isinstance(av, dict) and av.get("cls"):
                return av["cls"]
        except Exception:
            pass
    return default


# Avatar look choices. Purely cosmetic; must match static/sprite.js.
LOOK_CHOICES = {
    "race": {"human", "elf", "halfling", "catfolk"},
    "body": {"m", "f", "n"},  # he, she, they
    "hairStyle": {"short", "long", "ponytail", "bun", "curly", "spiky", "mohawk", "bald"},
    "beardStyle": {"none", "short", "full"},
    "outfit": {"tunic", "robe", "plate"},
}
LOOK_COLORS = {"hair", "eyes", "beard", "skin", "c1", "c2"}
_HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


LOOK_CUSTOM_KIND = {"race": "race", "hairStyle": "hair", "beardStyle": "beard"}


def sanitize_look(look: dict, conn: sqlite3.Connection | None = None) -> dict:
    """Keep only known look keys with valid values. Races, hair styles and
    beards made in the character modeler are "custom:<id>"."""
    if not isinstance(look, dict):
        raise ValueError("look must be an object")
    clean = {}
    for key, value in look.items():
        if key in LOOK_CHOICES:
            custom_ok = (
                conn is not None and key in LOOK_CUSTOM_KIND and isinstance(value, str)
                and re.fullmatch(r"custom:\d+", value)
                and conn.execute("SELECT 1 FROM custom_looks WHERE id=? AND kind=?",
                                 (int(value.split(":")[1]), LOOK_CUSTOM_KIND[key])).fetchone()
            )
            if value not in LOOK_CHOICES[key] and not custom_ok:
                raise ValueError(f"Unknown {key}: {value}")
            clean[key] = value
        elif key in LOOK_COLORS:
            if value in ("", None) and key == "c1":
                clean[key] = ""
            elif isinstance(value, str) and _HEX_COLOR.match(value):
                clean[key] = value.lower()
            else:
                raise ValueError(f"{key} must be a color like #a1b2c3")
    return clean


def player_look(player: sqlite3.Row | dict) -> dict:
    """Return the appearance/look dict from the avatar JSON blob."""
    raw = player.get("avatar") if isinstance(player, dict) else player["avatar"]
    if raw:
        try:
            av = json.loads(raw)
            if isinstance(av, dict):
                return av.get("look", {})
        except Exception:
            pass
    return {}


# ---------------------------------------------------------------------------
# Derived numbers: stat XP, this week's progress
# ---------------------------------------------------------------------------


def _quest_stats(raw_stats, single: str | None) -> list[str]:
    if single in STATS:
        return [single]
    try:
        lst = json.loads(raw_stats or "[]")
    except Exception:
        lst = []
    lst = [x for x in lst if x in STATS] if isinstance(lst, list) else []
    return lst or ["DEX"]


def player_stat_xp(conn: sqlite3.Connection, player_id: int) -> dict:
    """XP earned toward each stat. A quest with several stats splits its XP."""
    out = {st: 0 for st in STATS}
    rows = conn.execute(
        """SELECT l.kind, l.xp, l.ref_id, q.stats AS q_stats, q.stat AS q_stat,
                  h.stat AS h_stat, g.stat AS g_stat
           FROM ledger l
           LEFT JOIN quests q ON l.kind='quest' AND q.id=l.ref_id
           LEFT JOIN habits h ON l.kind IN ('habit','trophy') AND h.id=l.ref_id
           LEFT JOIN goals g ON l.kind='goal' AND g.id=l.ref_id
           WHERE l.player_id=? AND l.pending=0 AND l.undone=0 AND l.xp>0""",
        (player_id,),
    ).fetchall()
    for r in rows:
        kind = r["kind"]
        if kind == "quest":
            stats = _quest_stats(r["q_stats"], r["q_stat"])
            share = r["xp"] // len(stats)
            for st in stats:
                out[st] += share
        elif kind in ("habit", "trophy") and r["h_stat"] in STATS:
            out[r["h_stat"]] += r["xp"]
        elif kind == "goal" and r["g_stat"] in STATS:
            out[r["g_stat"]] += r["xp"]
        elif kind == "fit":
            out["STR"] += r["xp"]
    return out


def player_stat_points(conn: sqlite3.Connection, player_id: int) -> dict:
    """Whole points a game master awarded with a bonus, on top of what XP earns."""
    out = {st: 0 for st in STATS}
    for r in conn.execute(
        """SELECT stat_point, COUNT(*) AS c FROM ledger
           WHERE player_id=? AND stat_point IS NOT NULL AND pending=0 AND undone=0 GROUP BY stat_point""",
        (player_id,),
    ):
        if r["stat_point"] in out:
            out[r["stat_point"]] = r["c"]
    return out


def week_summary(conn: sqlite3.Connection, player_id: int, today: date | None = None) -> dict:
    """This week's progress for one hero (Monday start), counting pending entries separately."""
    today = today or clock.today()
    start = week_start(today).isoformat()
    quests: dict[str, int] = {}
    habits: dict[str, list[str]] = {}
    pending_habits: dict[str, list[str]] = {}
    habit_amounts: dict[str, int] = {}
    pending_habit_amounts: dict[str, int] = {}
    for r in conn.execute(
        """SELECT kind, ref_id, log_date, pending, amount FROM ledger
           WHERE player_id=? AND undone=0 AND log_date>=? AND kind IN ('quest','habit')""",
        (player_id, start),
    ):
        key = str(r["ref_id"])
        if r["kind"] == "quest" and not r["pending"]:
            quests[key] = quests.get(key, 0) + 1
        elif r["kind"] == "habit":
            bucket = pending_habits if r["pending"] else habits
            bucket.setdefault(key, []).append(r["log_date"])
            amt = r["amount"] or 0
            if amt:
                sums = pending_habit_amounts if r["pending"] else habit_amounts
                sums[key] = sums.get(key, 0) + amt
    fit_habit = active_minutes_habit(conn, player_id)
    done_today = conn.execute(
        """SELECT COUNT(*) AS c FROM ledger WHERE player_id=? AND undone=0 AND pending=0
           AND log_date=? AND kind IN ('quest','habit','fit','goal')""",
        (player_id, today.isoformat()),
    ).fetchone()["c"]
    return {
        "start": start,
        "quests": quests,
        "habits": habits,
        "pending_habits": pending_habits,
        "habit_amounts": habit_amounts,
        "pending_habit_amounts": pending_habit_amounts,
        "fit_minutes": _week_amount(conn, fit_habit["id"], player_id, week_start(today)) if fit_habit else 0,
        "fit_target": (fit_habit["target"] or FIT_DEFAULT_TARGET) if fit_habit else FIT_DEFAULT_TARGET,
        "done_today": done_today,
    }


def public_player(conn: sqlite3.Connection, p: sqlite3.Row) -> dict:
    """A player row without secrets, plus level, stats, class and look."""
    d = row_to_dict(p)
    for secret in ("pin_hash", "password_hash", "token_hash"):
        d.pop(secret, None)
    d["has_password"] = bool(p["password_hash"])
    d["level"] = level_of(d.get("xp", 0))
    d["stats"] = player_stat_xp(conn, p["id"])
    d["stat_points"] = player_stat_points(conn, p["id"])
    d["cls"] = player_class(p)
    d["look"] = player_look(p)
    d["week"] = week_summary(conn, p["id"])
    return d


# ---------------------------------------------------------------------------
# Party messages
# ---------------------------------------------------------------------------

MESSAGE_MAX_CHARS = 200
MESSAGE_RATE_LIMIT = 20
MESSAGE_RATE_WINDOW_MINUTES = 60
MESSAGE_KEEP_DAYS = 30
MESSAGE_SCREEN_DAYS = 3
MESSAGE_LIST_LIMIT = 100


def _utc_naive_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def clean_message_body(raw) -> str:
    """Plain text, trimmed, runs of blank lines collapsed, up to 200 characters."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Write a message first.")
    text = raw.replace("\r\n", "\n").replace("\r", "\n").strip()
    # Three or more line breaks (with or without spaces on the blank lines) become one blank line.
    text = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", text)
    if len(text) > MESSAGE_MAX_CHARS:
        raise ValueError(f"Messages can be up to {MESSAGE_MAX_CHARS} characters.")
    return text


def _message_target(conn: sqlite3.Connection, raw, sender: sqlite3.Row) -> int | None:
    """None for the whole party, or another member of the sender's party."""
    if raw is None or (isinstance(raw, str) and raw.strip().lower() in ("", "party", "everyone")):
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, str)):
        raise ValueError("Pick who the message is for.")
    try:
        target_id = int(raw)
    except (TypeError, ValueError):
        raise ValueError("Pick who the message is for.")
    if target_id == sender["id"]:
        raise ValueError("Pick someone else, or send it to the whole party.")
    target = conn.execute("SELECT id, party_id FROM players WHERE id=?", (target_id,)).fetchone()
    if not target or target["party_id"] is None or target["party_id"] != sender["party_id"]:
        raise ValueError("That person is not in your party.")
    return target_id


def message_dict(conn: sqlite3.Connection, row: sqlite3.Row, viewer: sqlite3.Row | None = None,
                 names: dict | None = None, screen: bool = False) -> dict:
    names = names if names is not None else {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM players")}
    mine = bool(viewer is not None and viewer["id"] == row["from_player"])
    can_delete = bool(viewer is not None and not screen and (
        mine or (row["to_player"] is None and viewer["is_gm"] and is_gm_for(conn, viewer["id"], row["party_id"]))
    ))
    return {
        "id": row["id"],
        "party_id": row["party_id"],
        "from_player": row["from_player"],
        "from_name": names.get(row["from_player"]) or "Someone",
        "to_player": row["to_player"],
        "to_name": names.get(row["to_player"]) if row["to_player"] is not None else None,
        "body": row["body"],
        "created": row["created"],
        "mine": mine,
        "can_delete": can_delete,
    }


def _message_visibility(conn: sqlite3.Connection, viewer: sqlite3.Row) -> tuple[str, list]:
    """SQL condition + parameters for the non-deleted messages this viewer may see.

    Party messages are visible in the viewer's parties. A private message matches
    only its sender (from_player) or recipient (to_player) -- never a GM who is
    neither, and never a third party member.
    """
    visible = sorted(visible_party_ids(conn, viewer))
    clauses = ["m.from_player=?", "m.to_player=?"]
    params: list = [viewer["id"], viewer["id"]]
    if visible:
        clauses.append(f"(m.to_player IS NULL AND m.party_id IN ({','.join('?' for _ in visible)}))")
        params.extend(visible)
    return "m.deleted=0 AND (" + " OR ".join(clauses) + ")", params


def messages_payload(conn: sqlite3.Connection, viewer: sqlite3.Row, screen: bool = False,
                     now: datetime | None = None) -> tuple[list[dict], int]:
    """(messages, unread) the viewer may see, newest last.

    Private messages appear only for their sender and recipient, never for a GM
    who is neither. A wall screen gets only party messages from the last 3 days
    and never private messages.
    """
    now = now or _utc_naive_now()
    names = {r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM players")}
    if screen:
        visible = sorted(visible_party_ids(conn, viewer))
        if not visible:
            return [], 0
        marks = ",".join("?" for _ in visible)
        cutoff = (now - timedelta(days=MESSAGE_SCREEN_DAYS)).isoformat()
        rows = conn.execute(
            f"""SELECT * FROM messages WHERE deleted=0 AND to_player IS NULL AND created >= ?
                AND party_id IN ({marks}) ORDER BY created DESC, id DESC LIMIT ?""",
            (cutoff, *visible, MESSAGE_LIST_LIMIT),
        ).fetchall()
        rows = list(reversed(rows))
        return [message_dict(conn, r, viewer=None, names=names, screen=True) for r in rows], 0
    where, params = _message_visibility(conn, viewer)
    rows = conn.execute(
        f"SELECT m.* FROM messages m WHERE {where} ORDER BY m.created DESC, m.id DESC LIMIT ?",
        (*params, MESSAGE_LIST_LIMIT),
    ).fetchall()
    rows = list(reversed(rows))
    unread = conn.execute(
        f"""SELECT COUNT(*) AS c FROM messages m WHERE {where} AND m.from_player<>?
            AND NOT EXISTS (SELECT 1 FROM message_reads r WHERE r.player_id=? AND r.message_id=m.id)""",
        (*params, viewer["id"], viewer["id"]),
    ).fetchone()["c"]
    return [message_dict(conn, r, viewer=viewer, names=names) for r in rows], int(unread)


def send_message(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    body = clean_message_body(data.get("body"))
    party_id = by_player["party_id"]
    if party_id is None:
        raise ValueError("Join a party before sending messages.")
    to_player = _message_target(conn, data.get("to_player", "party"), by_player)
    now = _utc_naive_now()
    since = (now - timedelta(minutes=MESSAGE_RATE_WINDOW_MINUTES)).isoformat()
    recent = conn.execute(
        "SELECT COUNT(*) AS c FROM messages WHERE from_player=? AND created>=?", (by_player["id"], since)
    ).fetchone()["c"]
    if recent >= MESSAGE_RATE_LIMIT:
        raise ValueError("Whoa, that's a lot of messages! Take a little break and try again soon.")
    cur = conn.execute(
        "INSERT INTO messages (party_id, from_player, to_player, body, created, deleted) VALUES (?, ?, ?, ?, ?, 0)",
        (party_id, by_player["id"], to_player, body, now.isoformat()),
    )
    row = conn.execute("SELECT * FROM messages WHERE id=?", (cur.lastrowid,)).fetchone()
    push.queue_message(conn, row["id"], [to_player] if to_player is not None else [
        p["id"] for p in conn.execute("SELECT * FROM players WHERE party_id=? AND id<>?", (party_id, by_player["id"])).fetchall()
        if party_id in visible_party_ids(conn, p)])
    return message_dict(conn, row, viewer=by_player)


def delete_message(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    try:
        message_id = int(data.get("id"))
    except (TypeError, ValueError):
        raise ValueError("Message not found")
    row = conn.execute("SELECT * FROM messages WHERE id=?", (message_id,)).fetchone()
    if not row or row["deleted"]:
        raise ValueError("Message not found")
    mine = row["from_player"] == by_player["id"]
    gm_party = row["to_player"] is None and bool(by_player["is_gm"]) and is_gm_for(conn, by_player["id"], row["party_id"])
    if not (mine or gm_party):
        raise PermissionError("You can only delete your own messages.")
    conn.execute("UPDATE messages SET deleted=1 WHERE id=?", (message_id,))
    return {"deleted": message_id}


def mark_messages_read(conn: sqlite3.Connection, by_player: sqlite3.Row) -> dict:
    """Mark every message this player can see as read (per-player read rows)."""
    where, params = _message_visibility(conn, by_player)
    now = _utc_naive_now().isoformat()
    conn.execute(
        f"""INSERT OR IGNORE INTO message_reads (player_id, message_id, read_at)
            SELECT ?, m.id, ? FROM messages m WHERE {where}""",
        (by_player["id"], now, *params),
    )
    return {"read": True, "messages_unread": 0}


def purge_old_messages(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    now = now or _utc_naive_now()
    cutoff = (now - timedelta(days=MESSAGE_KEEP_DAYS)).isoformat()
    conn.execute("DELETE FROM message_reads WHERE message_id IN (SELECT id FROM messages WHERE created<?)", (cutoff,))
    return conn.execute("DELETE FROM messages WHERE created<?", (cutoff,)).rowcount


def daily_message_cleanup(conn: sqlite3.Connection, now: datetime | None = None) -> int:
    """Once a day (same place other housekeeping runs), remove messages older than 30 days."""
    now = now or _utc_naive_now()
    day = now.date().isoformat()
    row = conn.execute("SELECT value FROM settings WHERE key='messages_cleaned_on'").fetchone()
    if row and row["value"] == day:
        return 0
    removed = purge_old_messages(conn, now)
    conn.execute(
        """INSERT INTO settings (key, value, updated) VALUES ('messages_cleaned_on', ?, ?)
           ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated""",
        (day, now.isoformat()),
    )
    return removed


# ---------------------------------------------------------------------------
# RPG payload
# ---------------------------------------------------------------------------


def rpg_payload(conn: sqlite3.Connection, player: sqlite3.Row, today: date | None = None, screen: bool = False) -> dict:
    """Everything the dashboard and front-end need."""
    daily_message_cleanup(conn)
    message_rows, message_unread = messages_payload(conn, player, screen=screen)
    visible = visible_party_ids(conn, player)
    boss_party = player["party_id"]
    if boss_party is None:
        visible_sorted = sorted(visible)
        boss_party = visible_sorted[0] if visible_sorted else None
    boss_data = boss.boss_payload(conn, boss_party, today)
    campaign_data = campaign.payload(conn, boss_party, player, screen=screen)
    games_data = games.player_games(conn, player, today)

    players = []
    for p in conn.execute("SELECT * FROM players ORDER BY name"):
        if p["id"] == player["id"] or p["party_id"] in visible:
            players.append(public_player(conn, p))

    parties = [row_to_dict(r) for r in conn.execute("SELECT * FROM parties ORDER BY name")]

    def in_visible(party_id):
        return party_id is None or party_id in visible

    reopen_due_bounties(conn)
    # Templates (unassigned starter habits and weekly quests) are only for game masters.
    quests = [quest_with_claim(conn, r) for r in conn.execute("SELECT * FROM quests ORDER BY title")
              if in_visible(r["party_id"]) and (player["is_gm"] or not r["template"])]
    habits = [row_to_dict(r) for r in conn.execute("SELECT * FROM habits ORDER BY title")
              if in_visible(r["party_id"]) and (player["is_gm"] or not r["template"])]
    visible_ids = {p["id"] for p in players}
    goals = [row_to_dict(r) for r in conn.execute("SELECT * FROM goals ORDER BY title") if r["player_id"] in visible_ids]
    rewards = [row_to_dict(r) for r in conn.execute("SELECT * FROM rewards ORDER BY title") if in_visible(r["party_id"])]
    armory = [row_to_dict(r) for r in conn.execute("SELECT * FROM armory ORDER BY title") if in_visible(r["party_id"])]

    # ledger: recent 200 entries the viewer is allowed to see
    ledger = []
    for r in conn.execute(
        "SELECT * FROM ledger ORDER BY created DESC, id DESC LIMIT 200"
    ):
        owner = conn.execute("SELECT party_id FROM players WHERE id=?", (r["player_id"],)).fetchone()
        if owner and owner["party_id"] in visible:
            ledger.append(row_to_dict(r))

    pending = []
    if player["is_gm"]:
        for a in conn.execute(
            """SELECT a.*, l.kind, l.ref_id, l.player_id, l.log_date, l.note
               FROM approvals a JOIN ledger l ON l.id=a.ledger_id
               WHERE a.status='pending' ORDER BY a.created, a.id"""
        ):
            owner = conn.execute("SELECT party_id FROM players WHERE id=?", (a["player_id"],)).fetchone()
            if owner and owner["party_id"] in visible:
                pending.append(row_to_dict(a))

    settings = {r["key"]: r["value"] for r in conn.execute("SELECT * FROM settings") if r["key"] != "screen_key"}

    fresh = conn.execute("SELECT * FROM players WHERE id=?", (player["id"],)).fetchone()
    me = public_player(conn, fresh or player)
    room_data = rooms.room_payload(conn, [p["id"] for p in players])

    return {
        "players": players,
        "parties": parties,
        "quests": quests,
        "habits": habits,
        "goals": goals,
        "goal_ideas": [{"title": t, "stat": s, "size": z} for t, s, z in starter_pack.STARTER_GOALS],
        "habit_ideas": habit_ideas(conn, player),
        "habit_pick": habit_pick_status(conn, player["id"]),
        "habit_requests": habit_requests(conn, player, visible),
        "rewards": rewards,
        "quotes": [row_to_dict(r) for r in conn.execute("SELECT * FROM quotes ORDER BY id") if in_visible(r["party_id"])],
        "messages": message_rows,
        "messages_unread": message_unread,
        "push": None if screen else push.payload(conn, player),
        "armory": armory,
        "custom_looks": [custom_look_dict(r) for r in conn.execute("SELECT * FROM custom_looks ORDER BY kind, name")],
        "custom_items": [custom_item_dict(r) for r in conn.execute("SELECT * FROM custom_items ORDER BY name")
                         if in_visible(r["party_id"])],
        "trophy_choices": [{"key": shape, "name": name, "slot": loot.TROPHY_SLOTS[shape]} for shape, name in TROPHY_CHOICES.items()],
        "ledger": ledger,
        "pending": pending,
        "inventory": [inventory_dict(r) for r in conn.execute("SELECT * FROM inventory ORDER BY id DESC") if r["player_id"] in visible_ids],
        "pets": [pet_dict(conn, r) for r in conn.execute("SELECT * FROM pets ORDER BY id") if r["player_id"] in visible_ids],
        "trophies": [
            {**row_to_dict(r), "material": loot.trophy_material(r["weeks"])}
            for r in conn.execute(
                """SELECT tw.player_id, tw.habit_id, COUNT(*) AS weeks, h.title AS habit
                   FROM trophy_weeks tw JOIN habits h ON h.id=tw.habit_id
                   GROUP BY tw.player_id, tw.habit_id"""
            ) if r["player_id"] in visible_ids
        ],
        "catalog": loot.CATALOG,
        "pet_lines": {k: {"stat": v[0], "name": v[1], "color": v[2]} for k, v in petrules.LINES.items()},
        "pet_rules": {"brush_bond": petrules.BRUSH_BOND, "trick_stars": petrules.TRICK_STARS},
        "settings": settings,
        "boss": boss_data,
        "campaign": campaign_data,
        "games": games_data,
        "screen_key": screen_key(conn) if player["is_gm"] else None,
        "furniture": room_data["furniture"],
        "player_furniture": room_data["player_furniture"],
        "rooms": room_data["rooms"],
        "me": me,
    }


# ---------------------------------------------------------------------------
# Ledger helpers
# ---------------------------------------------------------------------------


def add_ledger(
    conn: sqlite3.Connection,
    kind: str,
    ref_id: int | None,
    player_id: int,
    party_id: int | None,
    xp: int,
    gold: int,
    log_date: date,
    by: str | None,
    pending: bool = False,
    amount: int | None = None,
    note: str | None = None,
) -> int:
    cur = conn.execute(
        """INSERT INTO ledger
           (kind, ref_id, player_id, party_id, xp, gold, amount, note, log_date, by, pending, undone, created, updated)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
        (
            kind,
            ref_id,
            player_id,
            party_id,
            xp,
            gold,
            amount,
            note,
            log_date.isoformat(),
            by,
            1 if pending else 0,
            now_iso(),
            now_iso(),
        ),
    )
    lid = cur.lastrowid
    if pending:
        conn.execute(
            "INSERT INTO approvals (ledger_id, requested_by, status, created, updated) VALUES (?, ?, 'pending', ?, ?)",
            (lid, player_id, now_iso(), now_iso()),
        )
        push.queue_approval(conn, lid, approver_ids(conn, player_id))
    else:
        _apply_xp_gold(conn, player_id, xp, gold)
        on_entry_applied(conn, lid)
    return lid


def _apply_xp_gold(conn: sqlite3.Connection, player_id: int, xp: int, gold: int):
    before = conn.execute("SELECT xp FROM players WHERE id=?", (player_id,)).fetchone()
    conn.execute(
        "UPDATE players SET xp=COALESCE(xp,0)+?, gold=COALESCE(gold,0)+?, updated=? WHERE id=?",
        (xp, gold, now_iso(), player_id),
    )
    if before is not None and xp > 0:
        grant_level_chests(conn, player_id, level_of((before["xp"] or 0) + xp), announce=True)


def _deduct_xp_gold(conn: sqlite3.Connection, player_id: int, xp: int, gold: int):
    conn.execute(
        "UPDATE players SET xp=MAX(0, COALESCE(xp,0)-?), gold=MAX(0, COALESCE(gold,0)-?), updated=? WHERE id=?",
        (xp, gold, now_iso(), player_id),
    )


def approver_ids(conn: sqlite3.Connection, player_id: int) -> list[int]:
    """The game masters whose approval queue shows this player's entries."""
    return [r["player_id"] for r in conn.execute(
        """SELECT g.player_id FROM gm_parties g JOIN players gm ON gm.id=g.player_id AND gm.is_gm=1
           WHERE g.party_id=(SELECT party_id FROM players WHERE id=?)""", (player_id,))]


def approve_ledger(conn: sqlite3.Connection, ledger_id: int, by: str | None):
    row = conn.execute(
        "SELECT * FROM ledger WHERE id=? AND pending=1 AND undone=0", (ledger_id,)
    ).fetchone()
    if not row:
        raise ValueError("Pending entry not found")
    conn.execute("UPDATE ledger SET pending=0, updated=? WHERE id=?", (now_iso(), ledger_id))
    conn.execute("UPDATE approvals SET status='approved', updated=? WHERE ledger_id=?", (now_iso(), ledger_id))
    _apply_xp_gold(conn, row["player_id"], row["xp"], row["gold"])
    on_entry_applied(conn, ledger_id)


def reject_ledger(conn: sqlite3.Connection, ledger_id: int):
    row = conn.execute("SELECT * FROM ledger WHERE id=? AND pending=1", (ledger_id,)).fetchone()
    if not row:
        raise ValueError("Pending entry not found")
    conn.execute("UPDATE approvals SET status='rejected', updated=? WHERE ledger_id=?", (now_iso(), ledger_id))
    conn.execute("UPDATE ledger SET pending=0, undone=1, updated=? WHERE id=?", (now_iso(), ledger_id))


def undo_ledger(conn: sqlite3.Connection, ledger_id: int, actor_is_gm: bool = True) -> dict:
    row = conn.execute(
        "SELECT * FROM ledger WHERE id=? AND undone=0 AND pending=0", (ledger_id,)
    ).fetchone()
    if not row:
        raise ValueError("Entry not found or already undone")
    if row["kind"] in ("trophy", "habit_target", "habit_week"):
        raise ValueError("Weekly bonuses follow their habit days; undo a habit day instead")
    if row["kind"] == "bonus" and row["ref_id"] and conn.execute(
            "SELECT 1 FROM party_bosses WHERE id=?", (row["ref_id"],)).fetchone():
        raise ValueError("Boss defeat rewards can't be undone")
    # Non-GM can only undo their own recent entries (same calendar day)
    if not actor_is_gm:
        if row["log_date"] != clock.today().isoformat():
            raise PermissionError("Can only undo today's entries")
    # Refund/deduct
    _deduct_xp_gold(conn, row["player_id"], row["xp"], row["gold"])
    conn.execute("UPDATE ledger SET undone=1, updated=? WHERE id=?", (now_iso(), ledger_id))
    # Update dependent tables
    if row["kind"] == "fit":
        conn.execute("DELETE FROM fitness_log WHERE ledger_id=?", (ledger_id,))
    on_entry_reverted(conn, row)
    return row_to_dict(row)


# ---------------------------------------------------------------------------
# Events: loot, chests, trophies and pets announced back to the client
# ---------------------------------------------------------------------------

_events = threading.local()


def start_events():
    _events.items = []


def emit(event: dict):
    items = getattr(_events, "items", None)
    if items is not None:
        items.append(event)


def drain_events() -> list[dict]:
    items = getattr(_events, "items", None) or []
    _events.items = None
    return items


# ---------------------------------------------------------------------------
# Inventory, loot, level chests
# ---------------------------------------------------------------------------


def owned_keys(conn: sqlite3.Connection, player_id: int) -> set[str]:
    keys = {r["item_key"] for r in conn.execute("SELECT item_key FROM inventory WHERE player_id=?", (player_id,))}
    keys |= {"pet:" + r["line"] for r in conn.execute("SELECT line FROM pets WHERE player_id=? AND rare=1", (player_id,))}
    return keys


def inventory_dict(row: sqlite3.Row) -> dict:
    d = row_to_dict(row)
    key = d["item_key"]
    d["shape"] = key.split(":")[0]
    if key.startswith("trophy:"):
        key = key[len("trophy:"):]
        d["trophy"] = True
        # trophy:STR (by stat), trophy:gloves (a chosen shape) or trophy:custom:5 (an upload)
        d["shape"] = loot.TROPHY_SHAPES[key][0] if key in loot.TROPHY_SHAPES else key.split(":")[0]
    if key.startswith("custom:"):
        d["shape"] = "custom"
        art = custom_art(key)
        if art:
            d["pixels"], d["accent"] = art["pixels"], art["accent"]
            if not d.get("material"):
                d["color"] = art["color"]
                return d
    d["color"] = loot.MATERIALS.get(d.get("material") or "", (None, "#e9e3d6"))[1]
    return d


def grant_item(conn, player_id: int, item: dict, source: str, ledger_id: int | None = None,
               source_ref: int | None = None, event: dict | None = None) -> int | None:
    """Give a hero an item. Pet items become a pet in their stable."""
    n = now_iso()
    if item["slot"] == "pet":
        pet_id = add_pet(conn, player_id, item["line"], rare=True, ledger_id=ledger_id)
        if event is not None:
            emit({"type": "pet", "player_id": player_id, "pet": pet_dict(conn, pet_id),
                  "message": f"A {item['rarity']} pet joined your stable."})
        return None
    cur = conn.execute(
        """INSERT INTO inventory (player_id, item_key, name, slot, material, rarity, source, source_ref,
               ledger_id, equipped, created, updated)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)""",
        (player_id, item["key"], item["name"], item["slot"], item.get("material"), item["rarity"],
         source, source_ref, ledger_id, n, n),
    )
    inv_id = cur.lastrowid
    if event is not None:
        row = conn.execute("SELECT * FROM inventory WHERE id=?", (inv_id,)).fetchone()
        emit({**event, "player_id": player_id, "item": inventory_dict(row)})
    return inv_id


def grant_level_chests(conn, player_id: int, level: int, announce: bool = False):
    """One chest per level reached (from level 2). Never granted twice, even
    if an undo drops the hero back a level and they climb again."""
    have = {r["level"] for r in conn.execute("SELECT level FROM level_chests WHERE player_id=?", (player_id,))}
    for lvl in range(2, level + 1):
        if lvl in have:
            continue
        item = loot.roll_chest(LOOT_RNG, lvl, owned_keys(conn, player_id))
        inv_id = grant_item(conn, player_id, item, "chest", source_ref=lvl,
                            event={"type": "chest", "level": lvl} if announce else None)
        conn.execute(
            "INSERT INTO level_chests (player_id, level, inventory_id, created) VALUES (?, ?, ?, ?)",
            (player_id, lvl, inv_id, now_iso()),
        )


def backfill_player_extras(conn):
    """Every hero gets an egg, and chests for levels already reached (for
    imports and for databases from before loot existed)."""
    for p in conn.execute("SELECT id, xp FROM players").fetchall():
        ensure_egg(conn, p["id"])
        maybe_new_egg(conn, p["id"], announce=False)
        grant_level_chests(conn, p["id"], level_of(p["xp"] or 0))


def quest_treats(diff: str | None) -> int:
    """Pet treats for a finished quest or bounty: 2 for a hard one, else 1."""
    return 2 if diff == "hard" else 1


def on_entry_applied(conn, ledger_id: int):
    """Runs once an entry counts (logged by a GM, or approved): loot, treats,
    egg hatching and habit trophies."""
    row = conn.execute("SELECT * FROM ledger WHERE id=?", (ledger_id,)).fetchone()
    if not row or row["kind"] not in ("quest", "habit", "fit", "goal"):
        return
    tier = None
    if row["kind"] == "quest":
        q = conn.execute("SELECT diff FROM quests WHERE id=?", (row["ref_id"],)).fetchone()
        tier = q["diff"] if q else "easy"
    elif row["kind"] == "goal":
        g = conn.execute("SELECT size FROM goals WHERE id=?", (row["ref_id"],)).fetchone()
        tier = g["size"] if g else "small"
    if row["kind"] != "fit" or row["xp"] > 0:
        item = loot.roll_drop(LOOT_RNG, row["kind"], tier, owned_keys(conn, row["player_id"]))
        if item:
            grant_item(conn, row["player_id"], item, "loot", ledger_id=ledger_id,
                       event={"type": "loot", "from": row["note"] or row["kind"]})
    if row["kind"] == "quest":
        conn.execute("UPDATE players SET treats=COALESCE(treats,0)+? WHERE id=?",
                     (quest_treats(tier), row["player_id"]))
    if row["kind"] == "habit":
        _habit_day_applied(conn, row)
    if row["kind"] in ("quest", "habit", "goal"):
        dropped = rooms.roll_furniture_drop(conn, LOOT_RNG, row["player_id"], ledger_id)
        if dropped:
            emit({"type": "furniture", "player_id": row["player_id"], "item": dropped["item"],
                  "message": f"{dropped['item']['name']} arrived for your room!"})


def _habit_days(conn, player_id: int, log_date: str, exclude_id: int | None = None) -> int:
    return conn.execute(
        """SELECT COUNT(*) AS c FROM ledger WHERE player_id=? AND kind='habit' AND log_date=?
           AND pending=0 AND undone=0 AND id IS NOT ?""",
        (player_id, log_date, exclude_id),
    ).fetchone()["c"]


def _habit_day_applied(conn, row):
    pid = row["player_id"]
    # 1 treat for each habit day, however many habits were ticked that day.
    if _habit_days(conn, pid, row["log_date"], exclude_id=row["id"]) == 0:
        conn.execute("UPDATE players SET treats=COALESCE(treats,0)+1 WHERE id=?", (pid,))
    maybe_hatch(conn, pid)
    _check_trophy(conn, row)
    _check_habit_target_bonus(conn, row)
    _check_habit_week_bonus(conn, row)


def _week_count(conn, habit_id: int, player_id: int, week: date) -> int:
    end = week + timedelta(days=6)
    return conn.execute(
        """SELECT COUNT(DISTINCT log_date) AS c FROM ledger WHERE kind='habit' AND ref_id=? AND player_id=?
           AND pending=0 AND undone=0 AND log_date>=? AND log_date<=?""",
        (habit_id, player_id, week.isoformat(), end.isoformat()),
    ).fetchone()["c"]


def _week_amount(conn, habit_id: int, player_id: int, week: date) -> int:
    end = week + timedelta(days=6)
    row = conn.execute(
        """SELECT COALESCE(SUM(amount),0) AS total FROM ledger WHERE kind='habit' AND ref_id=? AND player_id=?
           AND pending=0 AND undone=0 AND log_date>=? AND log_date<=?""",
        (habit_id, player_id, week.isoformat(), end.isoformat()),
    ).fetchone()
    return int(row["total"] or 0)


def _habit_amount_on_date(conn, habit_id: int, player_id: int, log_date: str) -> int:
    """Credited units on a date, including pending logs so they reserve cap."""
    row = conn.execute(
        """SELECT COALESCE(SUM(amount),0) AS total FROM ledger WHERE kind='habit' AND ref_id=?
           AND player_id=? AND log_date=? AND undone=0""",
        (habit_id, player_id, log_date),
    ).fetchone()
    return int(row["total"] or 0)


def _habit_days_this_week(conn, player_id: int, week: date) -> int:
    end = week + timedelta(days=6)
    return conn.execute(
        """SELECT COUNT(DISTINCT log_date) AS c FROM ledger WHERE player_id=? AND kind='habit'
           AND pending=0 AND undone=0 AND log_date>=? AND log_date<=?""",
        (player_id, week.isoformat(), end.isoformat()),
    ).fetchone()["c"]


def _check_trophy(conn, row):
    habit = conn.execute("SELECT * FROM habits WHERE id=?", (row["ref_id"],)).fetchone()
    if not habit:
        return
    pid = row["player_id"]
    week = week_start(parse_date(row["log_date"]))
    if (habit["count_mode"] or "tick") == "amount":
        target = habit["target"] or 0
        if target <= 0 or _week_amount(conn, habit["id"], pid, week) < target:
            return
    elif _week_count(conn, habit["id"], pid, week) < habit["week_aim"]:
        return
    if conn.execute(
        "SELECT 1 FROM trophy_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], week.isoformat())
    ).fetchone():
        return
    bonus_id = add_ledger(conn, "trophy", habit["id"], pid, habit["party_id"], TROPHY_BONUS_XP, TROPHY_BONUS_GOLD,
                          parse_date(row["log_date"]), row["by"], note=f"Weekly aim: {habit['title']}")
    conn.execute(
        """INSERT INTO trophy_weeks (player_id, habit_id, week, trigger_ledger_id, bonus_ledger_id, created)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (pid, habit["id"], week.isoformat(), row["id"], bonus_id, now_iso()),
    )
    _sync_trophy_item(conn, pid, habit, announce=True)


def _check_habit_target_bonus(conn, row):
    """Amount habits pay the old fitness weekly bonus when their target is reached."""
    habit = conn.execute("SELECT * FROM habits WHERE id=?", (row["ref_id"],)).fetchone()
    if not habit or (habit["count_mode"] or "tick") != "amount":
        return
    target = habit["target"] or 0
    if target <= 0:
        return
    pid = row["player_id"]
    week = week_start(parse_date(row["log_date"])).isoformat()
    if _week_amount(conn, habit["id"], pid, parse_date(week)) < target:
        return
    if conn.execute(
        "SELECT 1 FROM habit_target_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], week)
    ).fetchone():
        return
    bonus_id = add_ledger(
        conn, "habit_target", habit["id"], pid, habit["party_id"], FIT_WEEKLY_BONUS_XP, FIT_WEEKLY_BONUS_GOLD,
        parse_date(row["log_date"]), row["by"], note=f"Weekly target: {habit['title']}",
    )
    conn.execute(
        """INSERT INTO habit_target_weeks (player_id, habit_id, week, trigger_ledger_id, bonus_ledger_id, created)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (pid, habit["id"], week, row["id"], bonus_id, now_iso()),
    )
    emit({"type": "bonus", "player_id": pid,
          "message": f"Weekly target reached for {habit['title']}: +{FIT_WEEKLY_BONUS_XP} XP, +{FIT_WEEKLY_BONUS_GOLD} gold"})


def _check_habit_week_bonus(conn, row):
    """Once a week, habit days on 5 different days pay a small gold bonus."""
    pid = row["player_id"]
    week = week_start(parse_date(row["log_date"]))
    if _habit_days_this_week(conn, pid, week) < HABIT_WEEK_BONUS_DAYS:
        return
    if conn.execute(
        "SELECT 1 FROM habit_week_bonus WHERE player_id=? AND week=?", (pid, week.isoformat())
    ).fetchone():
        return
    owner = conn.execute("SELECT party_id FROM players WHERE id=?", (pid,)).fetchone()
    bonus_id = add_ledger(
        conn, "habit_week", None, pid, owner["party_id"] if owner else None, 0, HABIT_WEEK_BONUS_GOLD,
        parse_date(row["log_date"]), row["by"],
        note=f"Habit bonus: {HABIT_WEEK_BONUS_DAYS} days this week",
    )
    conn.execute(
        """INSERT INTO habit_week_bonus (player_id, week, trigger_ledger_id, bonus_ledger_id, created)
           VALUES (?, ?, ?, ?, ?)""",
        (pid, week.isoformat(), row["id"], bonus_id, now_iso()),
    )
    emit({"type": "bonus", "player_id": pid,
          "message": f"Habit bonus: {HABIT_WEEK_BONUS_DAYS} days this week, +{HABIT_WEEK_BONUS_GOLD} gold"})


def _sync_trophy_item(conn, player_id: int, habit, announce: bool = False):
    """Make the hero's trophy item for this habit match its total weeks."""
    weeks = conn.execute(
        "SELECT COUNT(*) AS c FROM trophy_weeks WHERE player_id=? AND habit_id=?", (player_id, habit["id"])
    ).fetchone()["c"]
    current = conn.execute(
        "SELECT * FROM inventory WHERE player_id=? AND source='trophy' AND source_ref=?", (player_id, habit["id"])
    ).fetchone()
    item = habit_trophy_item(conn, habit, weeks) if habit["trophy_enabled"] else None
    event = {"type": "trophy", "habit": habit["title"], "weeks": weeks}
    if announce and not habit["trophy_enabled"]:
        emit({"type": "bonus", "player_id": player_id,
              "message": f"Weekly aim reached for {habit['title']}: +25 XP, +5 gold"})
    if item is None:
        if current:
            conn.execute("DELETE FROM inventory WHERE id=?", (current["id"],))
        return
    if current is None:
        grant_item(conn, player_id, item, "trophy", source_ref=habit["id"], event=event if announce else None)
        return
    upgraded = current["material"] != item["material"]
    conn.execute(
        "UPDATE inventory SET item_key=?, name=?, slot=?, material=?, rarity=?, updated=? WHERE id=?",
        (item["key"], item["name"], item["slot"], item["material"], item["rarity"], now_iso(), current["id"]),
    )
    if announce:
        row = conn.execute("SELECT * FROM inventory WHERE id=?", (current["id"],)).fetchone()
        emit({**event, "player_id": player_id, "upgraded": upgraded, "item": inventory_dict(row)})


def on_entry_reverted(conn, row):
    """An applied entry was undone: take back its loot, its treat and any
    trophy week that no longer holds. Nothing else is ever taken away."""
    conn.execute("DELETE FROM inventory WHERE ledger_id=?", (row["id"],))
    conn.execute("DELETE FROM player_furniture WHERE ledger_id=?", (row["id"],))
    for pet in conn.execute("SELECT id, player_id, active FROM pets WHERE ledger_id=?", (row["id"],)).fetchall():
        conn.execute("DELETE FROM pets WHERE id=?", (pet["id"],))
        if pet["active"]:
            _activate_fallback(conn, pet["player_id"])
    if row["kind"] == "quest":
        ref = row["ref_id"] if "ref_id" in row.keys() else None
        q = conn.execute("SELECT diff FROM quests WHERE id=?", (ref,)).fetchone() if ref else None
        conn.execute("UPDATE players SET treats=MAX(0, COALESCE(treats,0)-?) WHERE id=?",
                     (quest_treats(q["diff"] if q else "easy"), row["player_id"]))
    if row["kind"] != "habit":
        return
    pid = row["player_id"]
    if _habit_days(conn, pid, row["log_date"]) == 0:
        conn.execute("UPDATE players SET treats=MAX(0, COALESCE(treats,0)-1) WHERE id=?", (pid,))
    habit = conn.execute("SELECT * FROM habits WHERE id=?", (row["ref_id"],)).fetchone()
    if not habit:
        return
    week = week_start(parse_date(row["log_date"]))
    week_s = week.isoformat()
    is_amount = (habit["count_mode"] or "tick") == "amount"
    # Amount-habit weekly target bonus.
    ttw = conn.execute(
        "SELECT * FROM habit_target_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], week_s)
    ).fetchone()
    if ttw and is_amount and _week_amount(conn, habit["id"], pid, week) < (habit["target"] or 0):
        bonus = conn.execute(
            "SELECT * FROM ledger WHERE id=? AND undone=0", (ttw["bonus_ledger_id"],)
        ).fetchone() if ttw["bonus_ledger_id"] else None
        if bonus:
            _deduct_xp_gold(conn, pid, bonus["xp"], bonus["gold"])
            conn.execute("UPDATE ledger SET undone=1, updated=? WHERE id=?", (now_iso(), bonus["id"]))
        conn.execute(
            "DELETE FROM habit_target_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], week_s)
        )
    # Trophy week.
    tw = conn.execute(
        "SELECT * FROM trophy_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], week_s)
    ).fetchone()
    still_met = (_week_amount(conn, habit["id"], pid, week) >= (habit["target"] or 0)) if is_amount else (
        _week_count(conn, habit["id"], pid, week) >= habit["week_aim"]
    )
    if tw and not still_met:
        bonus = conn.execute(
            "SELECT * FROM ledger WHERE id=? AND undone=0", (tw["bonus_ledger_id"],)
        ).fetchone() if tw["bonus_ledger_id"] else None
        if bonus:
            _deduct_xp_gold(conn, pid, bonus["xp"], bonus["gold"])
            conn.execute("UPDATE ledger SET undone=1, updated=? WHERE id=?", (now_iso(), bonus["id"]))
        conn.execute(
            "DELETE FROM trophy_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], week_s)
        )
        _sync_trophy_item(conn, pid, habit)
    # Weekly 5-day habit bonus.
    hwb = conn.execute(
        "SELECT * FROM habit_week_bonus WHERE player_id=? AND week=?", (pid, week_s)
    ).fetchone()
    if hwb and _habit_days_this_week(conn, pid, week) < HABIT_WEEK_BONUS_DAYS:
        bonus = conn.execute(
            "SELECT * FROM ledger WHERE id=? AND undone=0", (hwb["bonus_ledger_id"],)
        ).fetchone() if hwb["bonus_ledger_id"] else None
        if bonus:
            _deduct_xp_gold(conn, pid, bonus["xp"], bonus["gold"])
            conn.execute("UPDATE ledger SET undone=1, updated=? WHERE id=?", (now_iso(), bonus["id"]))
        conn.execute("DELETE FROM habit_week_bonus WHERE player_id=? AND week=?", (pid, week_s))


def equip_item(conn, data: dict, by_player) -> dict:
    inv = conn.execute("SELECT * FROM inventory WHERE id=?", (int(data["inventory_id"]),)).fetchone()
    if not inv:
        raise ValueError("Item not found")
    _assert_owner_or_gm(conn, by_player, inv["player_id"])
    equip = bool(data.get("equip", True))
    if equip:
        conn.execute("UPDATE inventory SET equipped=0 WHERE player_id=? AND slot=?", (inv["player_id"], inv["slot"]))
    conn.execute("UPDATE inventory SET equipped=?, updated=? WHERE id=?", (1 if equip else 0, now_iso(), inv["id"]))
    return {"inventory_id": inv["id"], "equipped": equip}


# ---------------------------------------------------------------------------
# Gear forge: pixel gear a game master draws for the avatar
# ---------------------------------------------------------------------------
# A forged item is a list of [x, y, paint] cells on the 34x42 avatar grid,
# drawn on a human hero. sprite.js shifts it to fit other races. Paint letters:
# m main color, l light, d dark, a accent, b light accent, e dark accent,
# k ink, w white. Trophies swap the
# main color for their material, so one drawing upgrades from leather to flame.

FORGE_SLOTS = ("head", "body", "weapon", "offhand", "back", "feet", "gloves")
FORGE_W, FORGE_H = 34, 42
FORGE_PAINTS = set("mldabekw")
HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


def note_remix(conn, table: str, design_id: int, data: dict, official: bool = False):
    """Remember the official design a new one was remixed from, because its license
    asks for credit. A remix of a remix credits the same official design."""
    if official:
        credit = data.get("remix_of")
    else:
        try:
            src = conn.execute(f"SELECT * FROM {table} WHERE id=?", (int(data.get("remix_id")),)).fetchone()
        except (TypeError, ValueError):
            return
        if not src:
            return
        credit = f"{src['name']} by {src['artist'] or 'Unknown artist'}" if src["official"] else src["remix_of"]
    if credit:
        conn.execute(f"UPDATE {table} SET remix_of=? WHERE id=?", (str(credit)[:120], design_id))


def custom_art(key: str) -> dict | None:
    try:
        item_id = int(key.split(":")[1])
    except (IndexError, ValueError):
        return None
    with _conn() as conn:
        row = conn.execute("SELECT color, accent, pixels FROM custom_items WHERE id=?", (item_id,)).fetchone()
    if not row:
        return None
    return {"color": row["color"], "accent": row["accent"], "pixels": json.loads(row["pixels"])}


def custom_item_dict(row) -> dict:
    d = row_to_dict(row)
    d["key"] = f"custom:{row['id']}"
    d["shape"] = "custom"
    d["pixels"] = json.loads(row["pixels"])
    return d


def _clean_pixels(raw) -> str:
    if not isinstance(raw, list) or not raw:
        raise ValueError("Draw the item first")
    if len(raw) > FORGE_W * FORGE_H:
        raise ValueError("Too many pixels")
    seen = {}
    for cell in raw:
        if not (isinstance(cell, list) and len(cell) == 3):
            raise ValueError("Bad pixel")
        x, y, paint = cell
        if not (isinstance(x, int) and isinstance(y, int) and 0 <= x < FORGE_W and 0 <= y < FORGE_H and paint in FORGE_PAINTS):
            raise ValueError("Bad pixel")
        seen[(x, y)] = paint
    return json.dumps([[x, y, c] for (x, y), c in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0]))])


def save_custom_item(conn, data: dict, by_player, official: bool = False,
                     artist: str | None = None, license: str | None = None,
                     credit_url: str | None = None) -> dict:
    """Create or edit a forged item. Official items are inserted from the
    official art library and can't be edited or deleted by game masters."""
    name = (data.get("name") or "").strip()[:40]
    if not name:
        raise ValueError("Give the item a name")
    slot = data.get("slot")
    if slot not in FORGE_SLOTS:
        raise ValueError("Pick where the item is worn")
    rarity = data.get("rarity") or "common"
    if rarity not in loot.RARITIES:
        raise ValueError("Unknown rarity")
    color = data.get("color") or "#a7b1bb"
    accent = data.get("accent") or "#f9c076"
    if not (HEX_COLOR.match(color) and HEX_COLOR.match(accent)):
        raise ValueError("Colors must look like #a1b2c3")
    pixels = _clean_pixels(data.get("pixels"))
    party_id = data.get("party_id")
    party_id = int(party_id) if party_id not in (None, "") else None
    if not by_player["is_gm"]:
        party_id = by_player["party_id"]
    assert_design_rights(conn, by_player, party_id=party_id)
    item_id = data.get("id")
    n = now_iso()
    if item_id:
        item_id = int(item_id)
        old = conn.execute("SELECT * FROM custom_items WHERE id=?", (item_id,)).fetchone()
        if not old:
            raise ValueError("Item not found")
        if old["official"] and not official:
            raise ValueError("Official designs can't be edited. Remix it instead.")
        assert_design_rights(conn, by_player, old)
        conn.execute("""UPDATE custom_items SET name=?, slot=?, rarity=?, color=?, accent=?, pixels=?, party_id=?, updated=?
                        WHERE id=?""", (name, slot, rarity, color, accent, pixels, party_id, n, item_id))
        # Heroes who already own it see the new version.
        conn.execute("UPDATE inventory SET name=?, slot=?, rarity=?, updated=? WHERE item_key=?",
                     (name, slot, rarity, n, f"custom:{item_id}"))
    else:
        item_id = conn.execute(
            """INSERT INTO custom_items (name, slot, rarity, color, accent, pixels, party_id,
                                        official, artist, license, credit_url, created, updated, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, slot, rarity, color, accent, pixels, party_id,
             1 if official else 0,
             (artist or data.get("artist") or ("Habit Hero" if official else None)) if official else None,
             (license or data.get("license") or ("CC-BY-4.0" if official else None)) if official else None,
             (credit_url or data.get("credit_url")) if official else None,
             n, n, None if official else by_player["id"]),
        ).lastrowid
        note_remix(conn, "custom_items", item_id, data, official)
    # Trophies drawn from this item follow its name and slot.
    for h in conn.execute("SELECT * FROM habits WHERE trophy_item=?", (f"custom:{item_id}",)).fetchall():
        for r in conn.execute("SELECT DISTINCT player_id FROM trophy_weeks WHERE habit_id=?", (h["id"],)).fetchall():
            _sync_trophy_item(conn, r["player_id"], h)
    return custom_item_dict(conn.execute("SELECT * FROM custom_items WHERE id=?", (item_id,)).fetchone())


def delete_custom_item(conn, data: dict, by_player) -> dict:
    item_id = int(data["id"])
    row = conn.execute("SELECT * FROM custom_items WHERE id=?", (item_id,)).fetchone()
    if not row:
        raise ValueError("Item not found")
    if row["official"]:
        raise ValueError("Official designs can't be deleted")
    assert_design_rights(conn, by_player, row)
    key = f"custom:{item_id}"
    owned = conn.execute("SELECT COUNT(*) AS c FROM inventory WHERE item_key IN (?, ?)", (key, f"trophy:{key}")).fetchone()["c"]
    used = conn.execute("SELECT COUNT(*) AS c FROM habits WHERE trophy_item=?", (key,)).fetchone()["c"]
    if owned or used:
        raise ValueError("Heroes own this item or a habit uses it as a trophy, so it can't be deleted")
    conn.execute("DELETE FROM armory WHERE item_key=?", (key,))
    conn.execute("DELETE FROM custom_items WHERE id=?", (item_id,))
    return {"deleted": item_id}


# ---------------------------------------------------------------------------
# Character modeler: hair styles, beards and races drawn by a game master
# ---------------------------------------------------------------------------
# Drawn on a bald human (head top at row 7). "front" cells go over the head,
# "back" cells (long hair, tails, wings) go behind the body.
# Hair and beards paint with h (their color), l light, d dark, k ink, w white.
# Races paint with s (skin), l light, d dark, a (the race's accent), b and e (its
# light and dark accent), k, w, and
# carry their own skin swatches, whether they are short, and whether to hide
# the usual human ears.

LOOK_KINDS = {"hair": set("hldkw"), "beard": set("hldkw"), "race": set("sldabekw")}


def custom_look_dict(row) -> dict:
    d = row_to_dict(row)
    d["key"] = f"custom:{row['id']}"
    d["data"] = json.loads(row["data"])
    return d


def _clean_layer(raw, paints: set) -> list:
    if raw in (None, []):
        return []
    if not isinstance(raw, list) or len(raw) > FORGE_W * FORGE_H:
        raise ValueError("Bad drawing")
    seen = {}
    for cell in raw:
        if not (isinstance(cell, list) and len(cell) == 3):
            raise ValueError("Bad pixel")
        x, y, p = cell
        if not (isinstance(x, int) and isinstance(y, int) and 0 <= x < FORGE_W and 0 <= y < FORGE_H and p in paints):
            raise ValueError("Bad pixel")
        seen[(x, y)] = p
    return [[x, y, p] for (x, y), p in sorted(seen.items(), key=lambda kv: (kv[0][1], kv[0][0]))]


def save_custom_look(conn, data: dict, by_player, official: bool = False,
                      artist: str | None = None, license: str | None = None,
                      credit_url: str | None = None) -> dict:
    assert_design_rights(conn, by_player)
    kind = data.get("kind")
    if kind not in LOOK_KINDS:
        raise ValueError("Pick hair style, beard or race")
    name = (data.get("name") or "").strip()[:30]
    if not name:
        raise ValueError("Give it a name")
    raw = data.get("data") or {}
    clean = {"front": _clean_layer(raw.get("front"), LOOK_KINDS[kind]),
             "back": _clean_layer(raw.get("back"), LOOK_KINDS[kind]) if kind != "beard" else []}
    if kind == "race":
        skins = raw.get("skins") or []
        if not (isinstance(skins, list) and 1 <= len(skins) <= 8 and all(isinstance(c, str) and HEX_COLOR.match(c) for c in skins)):
            raise ValueError("A race needs 1 to 8 skin colors")
        accent = raw.get("accent") or "#f9a9c0"
        if not HEX_COLOR.match(accent):
            raise ValueError("Accent must look like #a1b2c3")
        clean.update({"skins": [c.lower() for c in skins], "accent": accent.lower(),
                      "short": bool(raw.get("short")), "noEars": bool(raw.get("noEars"))})
    elif not clean["front"] and not clean["back"]:
        raise ValueError("Draw it first")
    n = now_iso()
    look_id = data.get("id")
    if look_id:
        look_id = int(look_id)
        old = conn.execute("SELECT * FROM custom_looks WHERE id=?", (look_id,)).fetchone()
        if not old:
            raise ValueError("Not found")
        if old["official"] and not official:
            raise ValueError("Official designs can't be edited. Remix it instead.")
        if old["kind"] != kind:
            raise ValueError("Can't change what kind it is")
        assert_design_rights(conn, by_player, old)
        conn.execute("UPDATE custom_looks SET name=?, data=?, updated=? WHERE id=?", (name, json.dumps(clean), n, look_id))
    else:
        look_id = conn.execute(
            """INSERT INTO custom_looks (kind, name, data, official, artist, license, credit_url, created, updated, created_by)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (kind, name, json.dumps(clean), 1 if official else 0,
             (artist or data.get("artist") or ("Habit Hero" if official else None)) if official else None,
             (license or data.get("license") or ("CC-BY-4.0" if official else None)) if official else None,
             (credit_url or data.get("credit_url")) if official else None,
             n, n, None if official else by_player["id"]),
        ).lastrowid
        note_remix(conn, "custom_looks", look_id, data, official)
    return custom_look_dict(conn.execute("SELECT * FROM custom_looks WHERE id=?", (look_id,)).fetchone())


def delete_custom_look(conn, data: dict, by_player) -> dict:
    look_id = int(data["id"])
    row = conn.execute("SELECT * FROM custom_looks WHERE id=?", (look_id,)).fetchone()
    if not row:
        raise ValueError("Not found")
    if row["official"]:
        raise ValueError("Official designs can't be deleted")
    assert_design_rights(conn, by_player, row)
    key = f"custom:{look_id}"
    for p in conn.execute("SELECT name, avatar FROM players"):
        look = player_look(p)
        if key in (look.get("race"), look.get("hairStyle"), look.get("beardStyle")):
            raise ValueError(f"{p['name']} is using it, so it can't be deleted")
    conn.execute("DELETE FROM custom_looks WHERE id=?", (look_id,))
    return {"deleted": look_id}


def item_for_key(conn, key: str | None) -> dict | None:
    """A catalog item, or a library upload as an item dict."""
    if not key:
        return None
    if key.startswith("custom:"):
        row = conn.execute("SELECT * FROM custom_items WHERE id=?", (int(key.split(":")[1]),)).fetchone()
        if not row:
            return None
        return {"key": key, "name": row["name"], "slot": row["slot"], "rarity": row["rarity"],
                "material": None, "price": loot.ARMORY_PRICES.get(row["rarity"], 25)}
    return loot.catalog_item(key)


def give_item(conn, data: dict, by_player) -> dict:
    """A game master hands a hero an item from the catalog or the library."""
    player_id = int(data["player_id"])
    target = conn.execute("SELECT party_id FROM players WHERE id=?", (player_id,)).fetchone()
    if not target:
        raise ValueError("Player not found")
    assert_gm_scope(conn, by_player, target["party_id"])
    item = item_for_key(conn, data.get("item_key"))
    if not item:
        raise ValueError("Unknown item")
    inv_id = grant_item(conn, player_id, item, "gift", source_ref=by_player["id"])
    return {"inventory_id": inv_id}


def _own_design(conn, key, by_player) -> dict:
    """A Workshop design this player may put in their own bag: one they drew,
    or any design a game master manages. Official designs are earned instead."""
    item = item_for_key(conn, key) if str(key or "").startswith("custom:") else None
    if not item:
        raise ValueError("Item not found")
    row = conn.execute("SELECT * FROM custom_items WHERE id=?", (int(key.split(":")[1]),)).fetchone()
    if row["official"]:
        raise ValueError("Official designs are earned, not added. Remix it to make your own.")
    if not by_player["is_gm"] and row["created_by"] != by_player["id"]:
        raise PermissionError("You can only add designs you made")
    assert_design_rights(conn, by_player, row)
    if conn.execute("SELECT 1 FROM inventory WHERE player_id=? AND item_key=?", (by_player["id"], key)).fetchone():
        raise ValueError(f"{row['name']} is already in your inventory")
    return item


def _breakable(conn, inventory_id, by_player) -> sqlite3.Row:
    """An item in the player's own bag that was added or given for free from a
    Workshop design. Loot, trophies and bought gear can't be broken."""
    inv = conn.execute("SELECT * FROM inventory WHERE id=? AND player_id=?", (int(inventory_id), by_player["id"])).fetchone()
    if not inv:
        raise ValueError("Item not found")
    if not can_break(conn, inv):
        raise ValueError("Only gear drawn in the Workshop can be broken")
    return inv


def can_break(conn, inv) -> bool:
    if inv["source"] not in ("workshop", "gift") or not inv["item_key"].startswith("custom:"):
        return False
    row = conn.execute("SELECT official FROM custom_items WHERE id=?", (int(inv["item_key"].split(":")[1]),)).fetchone()
    return bool(row) and not row["official"]


def add_own_item(conn, data: dict, by_player) -> dict:
    """Put one copy of your own design in your bag, for free."""
    item = _own_design(conn, data.get("item_key"), by_player)
    return {"inventory_id": grant_item(conn, by_player["id"], item, "workshop"), "name": item["name"]}


def break_item(conn, data: dict, by_player) -> dict:
    """Take a drawn item out of the bag. The design stays in the Workshop."""
    inv = _breakable(conn, data["inventory_id"], by_player)
    conn.execute("DELETE FROM inventory WHERE id=?", (inv["id"],))
    return {"broken": inv["id"], "name": inv["name"]}


def swap_item(conn, data: dict, by_player) -> dict:
    """Break a drawn item and put another design for the same slot in its place.
    If the old one was worn, the new one is worn."""
    inv = _breakable(conn, data["inventory_id"], by_player)
    item = _own_design(conn, data.get("item_key"), by_player)
    if item["slot"] != inv["slot"]:
        raise ValueError("Pick a design worn in the same place")
    conn.execute("DELETE FROM inventory WHERE id=?", (inv["id"],))
    inv_id = grant_item(conn, by_player["id"], item, "workshop")
    if inv["equipped"]:
        equip_item(conn, {"inventory_id": inv_id, "equip": True}, by_player)
    return {"inventory_id": inv_id, "name": item["name"], "replaced": inv["name"]}


TROPHY_CHOICES = {shape: name for shape, name in loot.TROPHY_SHAPES.values()}


def habit_trophy_item(conn, habit, weeks: int) -> dict | None:
    """The trophy for a habit: its chosen picture (built-in shape or upload),
    named after it, in the material its total weeks have reached."""
    choice = habit["trophy_item"] if "trophy_item" in habit.keys() else None
    if not choice or choice in loot.TROPHY_SHAPES:
        return loot.trophy_item(habit["stat"], weeks, habit["trophy_title"])
    material = loot.trophy_material(weeks)
    if not material:
        return None
    prefix, color, _ = loot.MATERIALS[material]
    if choice.startswith("custom:"):
        row = conn.execute("SELECT * FROM custom_items WHERE id=?", (int(choice.split(":")[1]),)).fetchone()
        if not row:
            return loot.trophy_item(habit["stat"], weeks, habit["trophy_title"])
        base, slot = row["name"], row["slot"]
    elif choice in TROPHY_CHOICES:
        base, slot = TROPHY_CHOICES[choice], loot.TROPHY_SLOTS[choice]
    else:
        return loot.trophy_item(habit["stat"], weeks, habit["trophy_title"])
    title = (habit["trophy_title"] or "").strip() or base
    return {"key": f"trophy:{choice}", "material": material, "name": f"{prefix} {title}", "slot": slot,
            "rarity": loot.TROPHY_RARITY[material], "color": color, "trophy": True}


def save_armory(conn, data: dict, by_player) -> dict:
    """Armory items are catalog gear sold for gold. Title and price default
    from the catalog."""
    key = data.get("item_key")
    item = item_for_key(conn, key)
    if key and not item:
        raise ValueError("Unknown armory item")
    body = dict(data)
    if item:
        if not body.get("title"):
            body["title"] = item["name"]
        if body.get("price") in (None, ""):
            body["price"] = item["price"]
    result = save_reward(conn, body, by_player, "armory")
    if item:
        conn.execute("UPDATE armory SET item_key=? WHERE id=?", (key, result["id"]))
        result["item_key"] = key
    return result


def buy_armory(conn, data: dict, by_player) -> dict:
    a = conn.execute("SELECT * FROM armory WHERE id=?", (int(data["armory_id"]),)).fetchone()
    if not a:
        raise ValueError("Armory item not found")
    player_id = int(data.get("player_id") or by_player["id"])
    _assert_owner_or_gm(conn, by_player, player_id)
    item = item_for_key(conn, a["item_key"])
    if not item:
        raise ValueError("This armory item has no gear attached")
    p = conn.execute("SELECT gold FROM players WHERE id=?", (player_id,)).fetchone()
    if (p["gold"] or 0) < a["price"]:
        raise ValueError("Not enough gold")
    # Cosmetic gear for in-game gold: no approval needed.
    lid = add_ledger(conn, "armory", a["id"], player_id, a["party_id"], 0, -a["price"], clock.today(),
                     by_player["name"], note=f"Bought {item['name']}")
    grant_item(conn, player_id, item, "armory", ledger_id=lid, source_ref=a["id"],
               event={"type": "loot", "from": "the armory"})
    return {"ledger_id": lid}


def _assert_owner_or_gm(conn, by_player, player_id: int):
    if by_player["id"] == player_id:
        return
    target = conn.execute("SELECT party_id FROM players WHERE id=?", (player_id,)).fetchone()
    if not target:
        raise ValueError("Player not found")
    assert_gm_scope(conn, by_player, target["party_id"])


# ---------------------------------------------------------------------------
# Pets
# ---------------------------------------------------------------------------


def add_pet(conn, player_id: int, line: str | None, rare: bool = False, ledger_id: int | None = None,
            name: str | None = None, drawing: str | None = None) -> int:
    n = now_iso()
    has_active = conn.execute("SELECT 1 FROM pets WHERE player_id=? AND active=1", (player_id,)).fetchone()
    stage = "baby" if line else "egg"
    cur = conn.execute(
        """INSERT INTO pets (player_id, line, name, stage, bond, full, happy, last_tick, active, rare, drawing,
               ledger_id, created, updated)
           VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (player_id, line, (name or petrules.line_name(line))[:24], stage, petrules.START_METER,
         petrules.START_METER, n, 0 if has_active else 1, 1 if rare else 0, drawing, ledger_id, n, n),
    )
    return cur.lastrowid


def ensure_egg(conn, player_id: int):
    if not conn.execute("SELECT 1 FROM pets WHERE player_id=?", (player_id,)).fetchone():
        add_pet(conn, player_id, None)
        conn.execute("UPDATE players SET eggs_given=MAX(1, COALESCE(eggs_given,0)) WHERE id=?", (player_id,))


def maybe_new_egg(conn, player_id: int, announce: bool = True):
    """A hero earns one egg to start plus one for every pet that has grown up.
    Give the next one if it's due and they aren't already holding an egg."""
    if conn.execute("SELECT 1 FROM pets WHERE player_id=? AND stage='egg'", (player_id,)).fetchone():
        return
    grown = conn.execute(
        "SELECT COUNT(*) c FROM pets WHERE player_id=? AND stage IN ('grown','elder')", (player_id,)
    ).fetchone()["c"]
    given = conn.execute("SELECT eggs_given FROM players WHERE id=?", (player_id,)).fetchone()
    if not given:
        return
    if (given["eggs_given"] or 1) < 1 + grown:
        pid = add_pet(conn, player_id, None)
        conn.execute("UPDATE players SET eggs_given=COALESCE(eggs_given,1)+1 WHERE id=?", (player_id,))
        if announce:
            emit({"type": "pet", "egg": True, "player_id": player_id, "pet": pet_dict(conn, pid),
                  "message": "Your pet grew up, and a new egg appeared! A week of habit days will hatch it."})


def _egg_days(conn, egg) -> list[str]:
    """Habit days that count toward an egg: all of them for a hero's first
    egg, otherwise only days from when the egg arrived."""
    first = not conn.execute(
        "SELECT 1 FROM pets WHERE player_id=? AND id<>? AND stage<>'egg'", (egg["player_id"], egg["id"])
    ).fetchone()
    since = "" if first else (egg["created"] or "")[:10]
    return [r["log_date"] for r in conn.execute(
        """SELECT DISTINCT log_date FROM ledger WHERE player_id=? AND kind='habit' AND pending=0 AND undone=0
           AND log_date>=? ORDER BY log_date LIMIT ?""",
        (egg["player_id"], since, petrules.HATCH_DAYS),
    )]


def _activate_fallback(conn, player_id: int):
    other = conn.execute("SELECT id FROM pets WHERE player_id=? ORDER BY id LIMIT 1", (player_id,)).fetchone()
    if other:
        conn.execute("UPDATE pets SET active=1, last_tick=? WHERE id=?", (now_iso(), other["id"]))


def maybe_hatch(conn, player_id: int):
    egg = conn.execute("SELECT * FROM pets WHERE player_id=? AND stage='egg'", (player_id,)).fetchone()
    if not egg:
        return
    days = _egg_days(conn, egg)
    if len(days) < petrules.HATCH_DAYS:
        return
    ticks = [(r["log_date"], r["stat"]) for r in conn.execute(
        """SELECT l.log_date, h.stat FROM ledger l JOIN habits h ON h.id=l.ref_id
           WHERE l.player_id=? AND l.kind='habit' AND l.pending=0 AND l.undone=0 AND l.log_date>=? AND l.log_date<=?""",
        (player_id, days[0], days[-1]),
    )]
    owned = {r["line"] for r in conn.execute(
        "SELECT line FROM pets WHERE player_id=? AND line IS NOT NULL", (player_id,))}
    line = petrules.hatch_line(ticks, owned)
    n = now_iso()
    if line is None:
        # Every stat pet is already in the stable: the egg cracks into a Shimmer treat.
        conn.execute("DELETE FROM pets WHERE id=?", (egg["id"],))
        conn.execute("UPDATE players SET shimmers=COALESCE(shimmers,0)+1 WHERE id=?", (player_id,))
        if egg["active"]:
            _activate_fallback(conn, player_id)
        emit({"type": "pet", "shimmer": True, "player_id": player_id,
              "message": "You already have every kind of pet, so your egg cracked open into a Shimmer treat!"})
        return
    conn.execute(
        "UPDATE pets SET line=?, name=?, stage='baby', full=?, happy=?, last_tick=?, updated=? WHERE id=?",
        (line, petrules.line_name(line), petrules.START_METER, petrules.START_METER, n, n, egg["id"]),
    )
    emit({"type": "pet", "hatched": True, "player_id": player_id, "pet": pet_dict(conn, egg["id"]),
          "message": f"A week of habits hatched your egg into a {petrules.line_name(line)}."})


def _pet_now(row) -> tuple[int, int]:
    """Current meters: only the active pet drifts."""
    if not row["active"] or row["stage"] == "egg":
        return row["full"], row["happy"]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return petrules.drift(row["full"], row["last_tick"], now), petrules.drift(row["happy"], row["last_tick"], now)


def pet_tricks(conn, pet_id: int) -> list[dict]:
    """All tricks in catalog order for one pet, with zeros where not practiced yet."""
    rows = {r["trick"]: r for r in conn.execute("SELECT * FROM pet_tricks WHERE pet_id=?", (pet_id,))}
    out = []
    for trick in petrules.TRICKS:
        row = rows.get(trick["id"])
        practices = int(row["practices"]) if row else 0
        out.append({
            "id": trick["id"], "name": trick["name"], "pattern": list(trick["pattern"]),
            "bubble": trick["bubble"], "practices": practices,
            "learned": practices >= petrules.TRICK_STARS,
        })
    return out


def pet_dict(conn, pet_id_or_row) -> dict:
    row = pet_id_or_row
    if not isinstance(row, sqlite3.Row):
        row = conn.execute("SELECT * FROM pets WHERE id=?", (pet_id_or_row,)).fetchone()
    d = row_to_dict(row)
    full, happy = _pet_now(row)
    d["full"], d["happy"] = full, happy
    d["mood"] = "egg" if row["stage"] == "egg" else petrules.mood(full, happy)
    d["color"] = row["color"] or petrules.line_color(row["line"])
    d["line_name"] = petrules.line_name(row["line"])
    today = clock.today()
    d["played_today"] = petrules.played_today(row["last_play"], today)
    d["brushed_today"] = petrules.did_today(row["last_brush"], today)
    d["practiced_today"] = petrules.did_today(row["last_practice"], today)
    d["tricks"] = pet_tricks(conn, row["id"])
    d["next_stage_at"] = {"baby": petrules.GROWN_AT, "grown": petrules.ELDER_AT}.get(row["stage"])
    if row["stage"] == "egg":
        d["hatch_days"] = len(_egg_days(conn, row))
        d["hatch_need"] = petrules.HATCH_DAYS
    return d


def _load_pet(conn, data, by_player):
    pet = conn.execute("SELECT * FROM pets WHERE id=?", (int(data["pet_id"]),)).fetchone()
    if not pet:
        raise ValueError("Pet not found")
    _assert_owner_or_gm(conn, by_player, pet["player_id"])
    return pet


def _care(conn, pet, full_add: int, happy_add: int, bond_add: int, played: bool = False, brushed: bool = False):
    full, happy = _pet_now(pet)
    bond = pet["bond"] + bond_add
    old_stage = pet["stage"]
    stage = petrules.stage_for(bond)
    n = now_iso()
    conn.execute(
        """UPDATE pets SET full=?, happy=?, bond=?, stage=?, last_tick=?,
               last_play=COALESCE(?, last_play), last_brush=COALESCE(?, last_brush), updated=?
           WHERE id=?""",
        (min(petrules.METER_MAX, full + full_add), min(petrules.METER_MAX, happy + happy_add), bond, stage,
         n, n if played else None, n if brushed else None, n, pet["id"]),
    )
    if stage != old_stage:
        emit({"type": "stage", "player_id": pet["player_id"], "pet": pet_dict(conn, pet["id"])})
        maybe_new_egg(conn, pet["player_id"])


def feed_pet(conn, data, by_player) -> dict:
    pet = _load_pet(conn, data, by_player)
    if pet["stage"] == "egg":
        raise ValueError("Eggs don't eat yet. Habit days will hatch it.")
    if not pet["active"]:
        raise ValueError("Bring this pet out of the stable first")
    treats = conn.execute("SELECT treats FROM players WHERE id=?", (pet["player_id"],)).fetchone()["treats"] or 0
    if treats < 1:
        raise ValueError("No treats left. Each habit day earns one, and quests earn one or two.")
    conn.execute("UPDATE players SET treats=treats-1 WHERE id=?", (pet["player_id"],))
    _care(conn, pet, petrules.TREAT_FULL, 0, petrules.TREAT_BOND)
    return pet_dict(conn, pet["id"])


def shimmer_pet(conn, data, by_player) -> dict:
    """Use a Shimmer treat: the pet gets a random new color."""
    pet = _load_pet(conn, data, by_player)
    if pet["stage"] == "egg":
        raise ValueError("Eggs can't eat a Shimmer treat")
    have = conn.execute("SELECT shimmers FROM players WHERE id=?", (pet["player_id"],)).fetchone()["shimmers"] or 0
    if have < 1:
        raise ValueError("No Shimmer treats. An extra egg cracks into one once you have every kind of pet.")
    color = petrules.shimmer_color(LOOT_RNG, pet["color"] or petrules.line_color(pet["line"]))
    conn.execute("UPDATE players SET shimmers=shimmers-1 WHERE id=?", (pet["player_id"],))
    conn.execute("UPDATE pets SET color=?, updated=? WHERE id=?", (color, now_iso(), pet["id"]))
    return pet_dict(conn, pet["id"])


def play_pet(conn, data, by_player) -> dict:
    pet = _load_pet(conn, data, by_player)
    if pet["stage"] == "egg":
        raise ValueError("Eggs can't play yet")
    if not pet["active"]:
        raise ValueError("Bring this pet out of the stable first")
    if petrules.played_today(pet["last_play"], clock.today()):
        raise ValueError("Already played today. Come back tomorrow!")
    _care(conn, pet, 0, petrules.PLAY_HAPPY, petrules.PLAY_BOND, played=True)
    return pet_dict(conn, pet["id"])


def brush_pet(conn, data, by_player) -> dict:
    """Rub off the mud splats: +2 Bond, once per local day. Never costs anything."""
    pet = _load_pet(conn, data, by_player)
    if pet["stage"] == "egg":
        raise ValueError("Eggs don't need brushing yet. Habit days will hatch it.")
    if not pet["active"]:
        raise ValueError("Bring this pet out of the stable first")
    if petrules.did_today(pet["last_brush"], clock.today()):
        raise ValueError("Already brushed today. Come back tomorrow!")
    _care(conn, pet, 0, 0, petrules.BRUSH_BOND, brushed=True)
    return pet_dict(conn, pet["id"])


def practice_pet(conn, data, by_player) -> dict:
    """Spend one treat to practice the current trick, once per local day.
    Every check runs before the treat is spent: a refused practice costs nothing."""
    pet = _load_pet(conn, data, by_player)
    if pet["stage"] == "egg":
        raise ValueError("Eggs can't practice tricks yet")
    if not pet["active"]:
        raise ValueError("Bring this pet out of the stable first")
    trick = data.get("trick")
    if not isinstance(trick, str) or trick not in petrules.TRICK_BY_ID:
        raise ValueError("Unknown trick")
    if petrules.did_today(pet["last_practice"], clock.today()):
        raise ValueError("Already practiced today. Come back tomorrow!")
    rows = {r["trick"]: r for r in conn.execute("SELECT * FROM pet_tricks WHERE pet_id=?", (pet["id"],))}
    counts = {tid: int(rows[tid]["practices"]) if tid in rows else 0 for tid in petrules.TRICK_ORDER}
    current = next((tid for tid in petrules.TRICK_ORDER if counts[tid] < petrules.TRICK_STARS), None)
    if current is None:
        raise ValueError("All tricks are already learned!")
    if trick != current:
        if counts[trick] >= petrules.TRICK_STARS:
            raise ValueError(f"{petrules.TRICK_BY_ID[trick]['name']} is already learned")
        raise ValueError(f"Practice {petrules.TRICK_BY_ID[current]['name']} first")
    treats = conn.execute("SELECT treats FROM players WHERE id=?", (pet["player_id"],)).fetchone()["treats"] or 0
    if treats < 1:
        raise ValueError("No treats left. Each habit day earns one, and quests earn one or two.")
    count = counts[trick] + 1
    learned = 1 if count >= petrules.TRICK_STARS else 0
    n = now_iso()
    conn.execute("UPDATE players SET treats=treats-1 WHERE id=?", (pet["player_id"],))
    if trick in rows:
        conn.execute("UPDATE pet_tricks SET practices=?, learned=?, updated=? WHERE pet_id=? AND trick=?",
                     (count, learned, n, pet["id"], trick))
    else:
        conn.execute(
            """INSERT INTO pet_tricks (pet_id, trick, practices, learned, created, updated)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (pet["id"], trick, count, learned, n, n),
        )
    conn.execute("UPDATE pets SET last_practice=?, updated=? WHERE id=?", (n, n, pet["id"]))
    return pet_dict(conn, pet["id"])


def set_active_pet(conn, data, by_player) -> dict:
    pet = _load_pet(conn, data, by_player)
    now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    for other in conn.execute("SELECT * FROM pets WHERE player_id=? AND active=1", (pet["player_id"],)).fetchall():
        full, happy = _pet_now(other)
        conn.execute("UPDATE pets SET active=0, full=?, happy=?, last_tick=? WHERE id=?",
                     (full, happy, now, other["id"]))
    conn.execute("UPDATE pets SET active=1, last_tick=?, updated=? WHERE id=?", (now, now, pet["id"]))
    return pet_dict(conn, pet["id"])


def rename_pet(conn, data, by_player) -> dict:
    pet = _load_pet(conn, data, by_player)
    name = (data.get("name") or "").strip()[:24]
    if not name:
        raise ValueError("Name required")
    conn.execute("UPDATE pets SET name=?, updated=? WHERE id=?", (name, now_iso(), pet["id"]))
    return pet_dict(conn, pet["id"])


MAX_DRAWING_CHARS = 400_000


def add_drawing_pet(conn, data, by_player) -> dict:
    """GM-only, and only when the pet_drawings setting is on: a kid's
    drawing becomes a pet in their stable, in the line the GM picks."""
    if get_setting(conn, "pet_drawings", "0") not in ("1", "true", "on"):
        raise PermissionError("Drawings as pets are turned off in settings")
    player_id = int(data["player_id"])
    target = conn.execute("SELECT party_id FROM players WHERE id=?", (player_id,)).fetchone()
    if not target:
        raise ValueError("Player not found")
    assert_gm_scope(conn, by_player, target["party_id"])
    line = data.get("line")
    if line not in petrules.LINE_FOR_STAT.values():
        raise ValueError("Pick one of the six pet lines")
    image = data.get("image") or ""
    if not image.startswith(("data:image/png;base64,", "data:image/jpeg;base64,", "data:image/webp;base64,")):
        raise ValueError("The drawing must be a PNG, JPEG or WebP image")
    if len(image) > MAX_DRAWING_CHARS:
        raise ValueError("That picture is too big; try a smaller photo")
    pet_id = add_pet(conn, player_id, line, name=data.get("name") or "Doodle", drawing=image)
    pet = pet_dict(conn, pet_id)
    emit({"type": "pet", "player_id": player_id, "pet": pet, "message": "A drawing came to life!"})
    return pet


# ---------------------------------------------------------------------------
# Backlog helpers
# ---------------------------------------------------------------------------


def backlog_window(conn: sqlite3.Connection) -> date:
    days = get_int_setting(conn, "backlog_days", DEFAULT_BACKLOG_DAYS)
    return clock.today() - timedelta(days=max(0, days))


def validate_backlog_date(conn: sqlite3.Connection, d: date, allow_future: bool = False) -> date:
    today = clock.today()
    if not allow_future and d > today:
        raise ValueError("Cannot log future dates")
    earliest = backlog_window(conn)
    if d < earliest:
        raise ValueError(f"Backlog only allowed back to {earliest.isoformat()}")
    return d


def entry_needs_approval(
    conn: sqlite3.Connection,
    actor: sqlite3.Row,
    player_id: int,
) -> bool:
    """Kid entries go to approval queue if setting enabled."""
    if actor["is_gm"]:
        return False
    if get_setting(conn, "kid_approval", "1") in ("0", "false", "off", ""):
        return False
    target = conn.execute("SELECT is_kid FROM players WHERE id=?", (player_id,)).fetchone()
    if target and not target["is_kid"]:
        return False
    # If actor is a kid logging themselves or another kid, it needs approval
    return actor["is_kid"] or (target and target["is_kid"])


# ---------------------------------------------------------------------------
# Count helpers for daily/weekly rules
# ---------------------------------------------------------------------------


def count_done_on_date(conn: sqlite3.Connection, ref_id: int, player_id: int, kind: str, d: date) -> int:
    row = conn.execute(
        """SELECT COUNT(*) AS c FROM ledger
           WHERE ref_id=? AND player_id=? AND kind=?
           AND log_date=? AND undone=0 AND pending=0""",
        (ref_id, player_id, kind, d.isoformat()),
    ).fetchone()
    return row["c"]


def count_done_this_week(conn: sqlite3.Connection, ref_id: int, player_id: int, kind: str, d: date) -> int:
    start = week_start(d)
    rows = conn.execute(
        """SELECT log_date FROM ledger
           WHERE ref_id=? AND player_id=? AND kind=?
           AND log_date>=? AND log_date<=? AND undone=0 AND pending=0""",
        (ref_id, player_id, kind, start.isoformat(), d.isoformat()),
    ).fetchall()
    return len({r["log_date"] for r in rows})


def fitness_week_minutes(conn: sqlite3.Connection, player_id: int, d: date) -> int:
    habit = active_minutes_habit(conn, player_id)
    if not habit:
        return 0
    return _week_amount(conn, habit["id"], player_id, week_start(d))


def fitness_day_minutes(conn: sqlite3.Connection, player_id: int, d: date) -> int:
    habit = active_minutes_habit(conn, player_id)
    if not habit:
        return 0
    row = conn.execute(
        """SELECT COALESCE(SUM(amount),0) AS total FROM ledger
           WHERE player_id=? AND kind='habit' AND ref_id=? AND undone=0 AND pending=0 AND log_date=?""",
        (player_id, habit["id"], d.isoformat()),
    ).fetchone()
    return int(row["total"] or 0)


# ---------------------------------------------------------------------------
# Quest ops
# ---------------------------------------------------------------------------


def save_quest(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    title = (data.get("title") or "").strip()
    if not title:
        raise ValueError("Quest title required")
    diff = data.get("diff", "easy")
    if diff not in DIFFS:
        raise ValueError(f"Invalid difficulty: {diff}")
    xp, gold = diff_xp_gold(diff)
    if "xp" in data:
        xp = int(data["xp"])
    if "gold" in data:
        gold = int(data["gold"])
    stats = json.dumps(data.get("stats") or [])
    stat = data.get("stat")
    if stat is not None and stat not in STATS:
        raise ValueError(f"Invalid stat: {stat}")
    repeats = int(data.get("repeats", 1))
    bounty = data.get("bounty")
    party_id = data.get("party_id")
    if party_id is not None:
        party_id = int(party_id)
        assert_gm_scope(conn, by_player, party_id)
    assigned = data.get("assigned_to") or []
    due = data.get("due")
    quest_id = data.get("id")
    n = now_iso()
    existing = conn.execute("SELECT * FROM quests WHERE id=?", (int(quest_id),)).fetchone() if quest_id else None
    # A quest with no one assigned is a bounty: one-off, open to anyone, and the
    # first to finish it claims it. Assigned quests go on those heroes' sheets.
    # An unassigned quest marked template is a weekly chore the GM assigns
    # later: it stays off the bounty board and off every hero's sheet.
    want_template = bool(data.get("template"))
    if assigned:
        template = 0
        bounty = 0
    elif want_template:
        template = 1
        bounty = 0
    else:
        template = 0
        bounty = 1
        repeats = 1
    bounty_since = existing["bounty_since"] if existing else None
    if bounty and existing and not existing["bounty"]:
        bounty_since = now_iso()
    # A bounty can reopen by itself some days after it's claimed (blank = never).
    reopen_days = data.get("reopen_days", existing["reopen_days"] if existing else None)
    reopen_days = int(reopen_days) if reopen_days not in (None, "", 0, "0") else None
    if reopen_days is not None and not 1 <= reopen_days <= 365:
        raise ValueError("Reopen after 1 to 365 days, or leave it blank")
    if not bounty:
        reopen_days = None
    if quest_id:
        quest_id = int(quest_id)
        if not existing:
            raise ValueError("Quest not found")
        if existing["party_id"] != party_id:
            assert_gm_scope(conn, by_player, existing["party_id"])
        conn.execute(
            """UPDATE quests SET title=?, diff=?, xp=?, gold=?, stats=?, stat=?,
               repeats=?, party_id=?, assigned_to=?, due=?, bounty=?, bounty_since=?, template=?, reopen_days=?, updated=?
               WHERE id=?""",
            (title, diff, xp, gold, stats, stat, repeats, party_id, json.dumps(assigned), due, bounty, bounty_since, template,
             reopen_days, n, quest_id),
        )
    else:
        cur = conn.execute(
            """INSERT INTO quests (title, diff, xp, gold, stats, stat, repeats, party_id, assigned_to, due, bounty, template,
                                   reopen_days, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, diff, xp, gold, stats, stat, repeats, party_id, json.dumps(assigned), due, bounty, template,
             reopen_days, n, n),
        )
        quest_id = cur.lastrowid
    return quest_with_claim(conn, conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone())


def bounty_claim(conn: sqlite3.Connection, quest_id: int):
    """The ledger row that claimed a one-off bounty, or None while it is open."""
    return conn.execute(
        """SELECT l.*, p.name AS player_name FROM ledger l JOIN players p ON p.id=l.player_id
           WHERE l.kind='quest' AND l.ref_id=? AND l.undone=0
             AND l.created >= COALESCE((SELECT bounty_since FROM quests WHERE id=?), '')
             AND l.id > COALESCE((SELECT bounty_after_id FROM quests WHERE id=?), 0)
           ORDER BY l.id LIMIT 1""",
        (quest_id, quest_id, quest_id),
    ).fetchone()


def reopen_bounty(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """GM: put a claimed bounty back on the board, open for anyone again.
    The old claim keeps its XP and gold; it just no longer holds the bounty."""
    quest_id = int(data["quest_id"])
    quest = conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone()
    if not quest or not quest["bounty"]:
        raise ValueError("Bounty not found")
    assert_gm_scope(conn, by_player, quest["party_id"])
    n = now_iso()
    conn.execute("""UPDATE quests SET bounty_since=?, bounty_after_id=(SELECT COALESCE(MAX(id), 0) FROM ledger),
                    hidden=0, updated=? WHERE id=?""", (n, n, quest_id))
    return quest_with_claim(conn, conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone())


def make_bounty(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """GM: post an unassigned template on the bounty board, open to anyone.
    It stops being a template, the same as when one is assigned to a hero."""
    quest_id = int(data["quest_id"])
    quest = conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone()
    if not quest:
        raise ValueError("Quest not found")
    assert_gm_scope(conn, by_player, quest["party_id"])
    if not quest["template"]:
        raise ValueError("Only a template can be made into a bounty")
    n = now_iso()
    conn.execute("""UPDATE quests SET template=0, bounty=1, repeats=1, hidden=0, bounty_since=?,
                    bounty_after_id=(SELECT COALESCE(MAX(id), 0) FROM ledger), updated=? WHERE id=?""", (n, n, quest_id))
    return quest_with_claim(conn, conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone())


def reopen_due_bounties(conn: sqlite3.Connection, today: date | None = None):
    """Bounties set to reopen N days after a claim come back on their own."""
    today = today or clock.today()
    for q in conn.execute("SELECT id, reopen_days FROM quests WHERE bounty=1 AND reopen_days > 0").fetchall():
        c = bounty_claim(conn, q["id"])
        if c and not c["pending"] and parse_date(c["log_date"]) + timedelta(days=q["reopen_days"]) <= today:
            conn.execute("""UPDATE quests SET bounty_since=?, bounty_after_id=(SELECT COALESCE(MAX(id), 0) FROM ledger),
                            hidden=0 WHERE id=?""", (now_iso(), q["id"]))


def quest_with_claim(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    q = row_to_dict(row)
    if q.get("bounty"):
        c = bounty_claim(conn, q["id"])
        q["claimed_by"] = c["player_name"] if c else None
        q["claimed_by_id"] = c["player_id"] if c else None
        q["claimed_on"] = c["log_date"] if c else None
        q["claim_pending"] = bool(c["pending"]) if c else False
    return q


def do_quest(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    quest_id = int(data["quest_id"])
    player_id = int(data["player_id"])
    quest = conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone()
    if not quest:
        raise ValueError("Quest not found")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to log for this player")
    d = validate_backlog_date(conn, parse_date(data.get("date", clock.today().isoformat())))

    done_this_week = count_done_this_week(conn, quest_id, player_id, "quest", d)
    if quest["hidden"]:
        raise ValueError("That quest is put away for now")
    if quest["template"]:
        raise ValueError("That quest is a template. Assign it to a hero first")
    if quest["bounty"]:
        claim = bounty_claim(conn, quest_id)
        if claim:
            raise ValueError(f"{claim['player_name']} already claimed this bounty")
    elif done_this_week >= quest["repeats"]:
        raise ValueError("Weekly repeats already completed")

    pending = entry_needs_approval(conn, by_player, player_id)
    lid = add_ledger(
        conn,
        "quest",
        quest_id,
        player_id,
        quest["party_id"],
        quest["xp"],
        quest["gold"],
        d,
        by_player["name"],
        pending=pending,
        note=quest["title"],
    )
    return {"ledger_id": lid, "pending": pending, "xp": quest["xp"], "gold": quest["gold"]}


def undo_quest(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    done_id = int(data["done_id"])
    row = conn.execute(
        "SELECT * FROM ledger WHERE id=? AND kind='quest'", (done_id,)
    ).fetchone()
    if not row:
        raise ValueError("Entry not found")
    if not player_visible(conn, by_player, row["player_id"]):
        raise PermissionError("Not allowed to undo this entry")
    return undo_ledger(conn, done_id, actor_is_gm=bool(by_player["is_gm"]))


def delete_quest(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    quest_id = int(data["quest_id"])
    quest = conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone()
    if not quest:
        raise ValueError("Quest not found")
    assert_gm_scope(conn, by_player, quest["party_id"])
    conn.execute("DELETE FROM quests WHERE id=?", (quest_id,))
    return {"deleted": quest_id}


def hide_quest(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """Put a seasonal quest away (hidden=1) or bring it back (hidden=0).

    A hidden quest keeps its settings and history but leaves the bounty board
    and the family dashboard until a game master shows it again.
    """
    quest_id = int(data["quest_id"])
    quest = conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone()
    if not quest:
        raise ValueError("Quest not found")
    assert_gm_scope(conn, by_player, quest["party_id"])
    hidden = 1 if data.get("hidden") else 0
    conn.execute("UPDATE quests SET hidden=?, updated=? WHERE id=?", (hidden, now_iso(), quest_id))
    return row_to_dict(conn.execute("SELECT * FROM quests WHERE id=?", (quest_id,)).fetchone())


# ---------------------------------------------------------------------------
# Habit ops
# ---------------------------------------------------------------------------


def save_habit(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    title = (data.get("title") or "").strip()
    if not title:
        raise ValueError("Habit title required")
    stat = data.get("stat", "STR")
    if stat not in STATS:
        raise ValueError(f"Invalid stat: {stat}")
    count_mode = data.get("count_mode") or "tick"
    if count_mode not in HABIT_COUNT_MODES:
        raise ValueError("Counts must be once a day or an amount")
    week_aim = int(data.get("week_aim", 7))
    if count_mode == "amount":
        unit = (str(data.get("unit") or "minutes")).strip()[:20] or "minutes"
        try:
            target = int(data.get("target") or 0)
        except (TypeError, ValueError):
            target = 0
        if target <= 0:
            raise ValueError("Weekly target must be positive")
    else:
        unit = None
        target = None
    diff = data.get("diff")
    if diff is not None and diff not in HABIT_DIFFS:
        raise ValueError(f"Invalid difficulty: {diff}")
    party_id = data.get("party_id")
    if party_id is not None:
        party_id = int(party_id)
        assert_gm_scope(conn, by_player, party_id)
    assigned = data.get("assigned_to") or []
    # Unassigned habits normally show for everyone; a template is hidden from
    # heroes until the GM assigns it to someone.
    template = 1 if (data.get("template") and not assigned) else 0
    trophy_enabled = 1 if data.get("trophy_enabled", True) else 0
    trophy_title = (data.get("trophy_title") or "").strip()[:40] or None
    trophy_item = data.get("trophy_item") or None
    if trophy_item and not (trophy_item in loot.TROPHY_SHAPES or trophy_item in TROPHY_CHOICES or (
            trophy_item.startswith("custom:") and conn.execute(
                "SELECT 1 FROM custom_items WHERE id=?", (int(trophy_item.split(":")[1]),)).fetchone())):
        raise ValueError("Unknown trophy")
    habit_id = data.get("id")
    n = now_iso()
    if habit_id:
        habit_id = int(habit_id)
        existing = conn.execute("SELECT * FROM habits WHERE id=?", (habit_id,)).fetchone()
        if not existing:
            raise ValueError("Habit not found")
        if existing["party_id"] != party_id:
            assert_gm_scope(conn, by_player, existing["party_id"])
        conn.execute(
            """UPDATE habits SET title=?, stat=?, week_aim=?, party_id=?,
               assigned_to=?, trophy_enabled=?, trophy_title=?, trophy_item=?, template=?,
               count_mode=?, unit=?, target=?, diff=?, updated=? WHERE id=?""",
            (title, stat, week_aim, party_id, json.dumps(assigned), trophy_enabled, trophy_title, trophy_item,
             template, count_mode, unit, target, diff or existing["diff"], n, habit_id),
        )
        # Renamed or switched-off trophies update the items heroes already hold.
        habit_row = conn.execute("SELECT * FROM habits WHERE id=?", (habit_id,)).fetchone()
        for r in conn.execute("SELECT DISTINCT player_id FROM trophy_weeks WHERE habit_id=?", (habit_id,)).fetchall():
            _sync_trophy_item(conn, r["player_id"], habit_row)
    else:
        cur = conn.execute(
            """INSERT INTO habits (title, stat, week_aim, party_id, assigned_to, trophy_enabled, trophy_title,
                                   trophy_item, template, count_mode, unit, target, diff, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, stat, week_aim, party_id, json.dumps(assigned), trophy_enabled, trophy_title, trophy_item,
             template, count_mode, unit, target, diff or "easy", n, n),
        )
        habit_id = cur.lastrowid
    return row_to_dict(conn.execute("SELECT * FROM habits WHERE id=?", (habit_id,)).fetchone())


def tick_habit(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    habit_id = int(data["habit_id"])
    player_id = int(data["player_id"])
    habit = conn.execute("SELECT * FROM habits WHERE id=?", (habit_id,)).fetchone()
    if not habit:
        raise ValueError("Habit not found")
    if habit["template"]:
        raise ValueError("That habit is a template. Assign it to a hero first")
    if (habit["count_mode"] or "tick") == "amount":
        raise ValueError("This habit counts an amount. Log an amount instead")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to log for this player")
    d = validate_backlog_date(conn, parse_date(data.get("date", clock.today().isoformat())))

    if count_done_on_date(conn, habit_id, player_id, "habit", d) > 0:
        raise ValueError("Habit already ticked for this date")

    # Every habit tick pays 5 XP and 1 gold.
    xp, base_gold = HABIT_KID
    pending = entry_needs_approval(conn, by_player, player_id)
    lid = add_ledger(
        conn,
        "habit",
        habit_id,
        player_id,
        habit["party_id"],
        xp,
        base_gold,
        d,
        by_player["name"],
        pending=pending,
        note=habit["title"],
    )
    return {"ledger_id": lid, "pending": pending, "xp": xp, "gold": base_gold}


def log_habit_amount(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """Log an amount (minutes, pages...) toward an amount habit."""
    habit_id = int(data["habit_id"])
    player_id = int(data["player_id"])
    try:
        amount = int(data["amount"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Enter an amount")
    if amount <= 0:
        raise ValueError("Amount must be positive")
    habit = conn.execute("SELECT * FROM habits WHERE id=?", (habit_id,)).fetchone()
    if not habit:
        raise ValueError("Habit not found")
    if habit["template"]:
        raise ValueError("That habit is a template. Assign it to a hero first")
    if (habit["count_mode"] or "tick") != "amount":
        raise ValueError("This habit counts once a day. Tick it instead")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to log for this player")
    d = validate_backlog_date(conn, parse_date(data.get("date", clock.today().isoformat())))
    what = (data.get("what") or "").strip()
    if what and what not in FIT_KINDS:
        raise ValueError("Pick an activity from the list")

    # 1 XP per 3 units, daily cap 60 XP (180 units).
    cap_units = FIT_XP_DAILY_CAP * FIT_MINUTES_PER_XP
    already = _habit_amount_on_date(conn, habit_id, player_id, d.isoformat())
    remaining = max(0, cap_units - already)
    if remaining <= 0:
        raise ValueError("Daily cap reached for this habit")
    credit = min(amount, remaining)
    xp = credit // FIT_MINUTES_PER_XP
    week_s = week_start(d).isoformat()
    had_bonus = conn.execute(
        "SELECT 1 FROM habit_target_weeks WHERE player_id=? AND habit_id=? AND week=?", (player_id, habit_id, week_s)
    ).fetchone() is not None
    pending = entry_needs_approval(conn, by_player, player_id)
    lid = add_ledger(
        conn, "habit", habit_id, player_id, habit["party_id"], xp, 0, d, by_player["name"],
        pending=pending, amount=credit, note=f'{habit["title"]}: {what}' if what else habit["title"],
    )
    has_bonus = conn.execute(
        "SELECT 1 FROM habit_target_weeks WHERE player_id=? AND habit_id=? AND week=?", (player_id, habit_id, week_s)
    ).fetchone() is not None
    return {
        "ledger_id": lid, "pending": pending, "xp": xp, "gold": 0,
        "credited": credit, "amount": credit, "bonus": (not had_bonus) and has_bonus,
    }


def delete_habit(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    habit_id = int(data["habit_id"])
    habit = conn.execute("SELECT * FROM habits WHERE id=?", (habit_id,)).fetchone()
    if not habit:
        raise ValueError("Habit not found")
    assert_gm_scope(conn, by_player, habit["party_id"])
    # A request for a habit that is gone can't be answered, so it goes too.
    conn.execute("DELETE FROM habit_picks WHERE habit_id=? AND status='pending'", (habit_id,))
    conn.execute("DELETE FROM habits WHERE id=?", (habit_id,))
    return {"deleted": habit_id}


# ---------------------------------------------------------------------------
# Picking new habits
# ---------------------------------------------------------------------------
# Players choose from the unassigned habit templates. There is no limit on how
# many habits a hero has, only on how quickly new ones arrive: one request at a
# time, then a wait that depends on the difficulty of the habit just added.


def habit_wait_days(conn: sqlite3.Connection, diff: str) -> int:
    return max(0, get_int_setting(conn, f"habit_wait_{diff}", HABIT_WAIT_DEFAULTS[diff]))


def _has_habit(conn: sqlite3.Connection, player: sqlite3.Row, title: str) -> bool:
    """True if the hero already has a habit with this name (nobody ticked = everyone)."""
    for h in conn.execute("SELECT assigned_to, party_id FROM habits WHERE template=0 AND lower(title)=lower(?)", (title,)):
        ids = _habit_assigned_ids(h["assigned_to"])
        if player["id"] in ids or (not ids and h["party_id"] in (None, player["party_id"])):
            return True
    return False


def habit_ideas(conn: sqlite3.Connection, player: sqlite3.Row) -> list[dict]:
    """The templates this hero could add: open to their party and not theirs yet."""
    return [
        {k: h[k] for k in ("id", "title", "stat", "week_aim", "count_mode", "unit", "target", "diff")}
        for h in conn.execute("SELECT * FROM habits WHERE template=1 ORDER BY title")
        if h["party_id"] in (None, player["party_id"]) and not _has_habit(conn, player, h["title"])
    ]


def habit_pick_status(conn: sqlite3.Connection, player_id: int, today: date | None = None) -> dict:
    """The hero's open request, and the first day they can add another habit."""
    today = today or clock.today()
    waiting = conn.execute(
        "SELECT id, habit_id, title, diff FROM habit_picks WHERE player_id=? AND status='pending' ORDER BY id LIMIT 1",
        (player_id,)).fetchone()
    waits = {d: habit_wait_days(conn, d) for d in HABIT_DIFFS}
    free = [parse_date(r["added_on"]) + timedelta(days=waits[r["diff"]]) for r in conn.execute(
        "SELECT diff, added_on FROM habit_picks WHERE player_id=? AND status='approved'", (player_id,))]
    next_on = max(free, default=today)
    return {
        "waiting": row_to_dict(waiting) if waiting else None,
        "next_on": next_on.isoformat() if next_on > today else None,
        "waits": waits,
    }


def habit_requests(conn: sqlite3.Connection, player: sqlite3.Row, visible: set[int]) -> list[dict]:
    """Game masters: the habits their players are asking to add."""
    if not player["is_gm"]:
        return []
    return [row_to_dict(r) for r in conn.execute(
        """SELECT k.*, p.party_id FROM habit_picks k JOIN players p ON p.id=k.player_id
           WHERE k.status='pending' ORDER BY k.id""") if r["party_id"] in visible]


def pick_habit(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row, today: date | None = None) -> dict:
    """A player asks to add a habit from the list. Kids wait for a game master."""
    today = today or clock.today()
    habit = conn.execute("SELECT * FROM habits WHERE id=? AND template=1", (int(data["habit_id"]),)).fetchone()
    if not habit or habit["party_id"] not in (None, by_player["party_id"]):
        raise ValueError("That habit isn't on the list any more")
    if _has_habit(conn, by_player, habit["title"]):
        raise ValueError("You already have that habit")
    status = habit_pick_status(conn, by_player["id"], today)
    if status["waiting"]:
        raise ValueError(f"You already asked for \"{status['waiting']['title']}\". Wait for an answer first")
    if status["next_on"]:
        raise ValueError(f"You can add another habit on {status['next_on']}")
    n = now_iso()
    pick_id = conn.execute(
        "INSERT INTO habit_picks (player_id, habit_id, title, diff, created, updated) VALUES (?, ?, ?, ?, ?, ?)",
        (by_player["id"], habit["id"], habit["title"], habit["diff"], n, n)).lastrowid
    if by_player["is_kid"]:
        push.queue_habit_pick(conn, pick_id, approver_ids(conn, by_player["id"]))
        return {"pick_id": pick_id, "pending": True}
    return _add_picked_habit(conn, pick_id, today)


def _add_picked_habit(conn: sqlite3.Connection, pick_id: int, today: date) -> dict:
    """Put a picked habit on the hero's sheet. The template stays on the list for
    everyone else, so heroes who pick the same one share a single habit."""
    pick = conn.execute("SELECT * FROM habit_picks WHERE id=?", (pick_id,)).fetchone()
    source = conn.execute("SELECT * FROM habits WHERE id=?", (pick["habit_id"],)).fetchone()
    player = conn.execute("SELECT * FROM players WHERE id=?", (pick["player_id"],)).fetchone()
    if not source:
        raise ValueError("That habit isn't on the list any more")
    n = now_iso()
    if not _has_habit(conn, player, source["title"]):
        shared = conn.execute(
            """SELECT * FROM habits WHERE template=0 AND assigned_to<>'[]' AND lower(title)=lower(?)
               AND count_mode=? AND party_id IS ? ORDER BY id LIMIT 1""",
            (source["title"], source["count_mode"], source["party_id"])).fetchone()
        if shared:
            ids = _habit_assigned_ids(shared["assigned_to"]) + [player["id"]]
            conn.execute("UPDATE habits SET assigned_to=?, updated=? WHERE id=?", (json.dumps(ids), n, shared["id"]))
        else:
            conn.execute(
                """INSERT INTO habits (title, stat, week_aim, party_id, assigned_to, trophy_enabled, trophy_title,
                                       trophy_item, template, count_mode, unit, target, diff, created, updated)
                   SELECT title, stat, week_aim, party_id, ?, trophy_enabled, trophy_title,
                          trophy_item, 0, count_mode, unit, target, diff, ?, ? FROM habits WHERE id=?""",
                (json.dumps([player["id"]]), n, n, source["id"]))
    conn.execute("UPDATE habit_picks SET status='approved', added_on=?, updated=? WHERE id=?", (today.isoformat(), n, pick_id))
    return {"pick_id": pick_id, "pending": False}


def resolve_habit_pick(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row, approved: bool,
                       today: date | None = None) -> dict:
    """Game master: say yes, or not yet. A "not yet" starts no wait."""
    row = conn.execute(
        """SELECT k.id, p.party_id FROM habit_picks k JOIN players p ON p.id=k.player_id
           WHERE k.id=? AND k.status='pending'""", (int(data["pick_id"]),)).fetchone()
    if not row:
        raise ValueError("That request was already answered")
    assert_gm_scope(conn, by_player, row["party_id"])
    if approved:
        return _add_picked_habit(conn, row["id"], today or clock.today())
    conn.execute("UPDATE habit_picks SET status='declined', updated=? WHERE id=?", (now_iso(), row["id"]))
    return {"pick_id": row["id"], "declined": True}


def cancel_habit_pick(conn: sqlite3.Connection, by_player: sqlite3.Row) -> dict:
    """A player changes their mind before a game master answers."""
    n = conn.execute("DELETE FROM habit_picks WHERE player_id=? AND status='pending'", (by_player["id"],)).rowcount
    if not n:
        raise ValueError("Nothing is waiting for an answer")
    return {"cancelled": n}


# ---------------------------------------------------------------------------
# Goal ops
# ---------------------------------------------------------------------------


def save_goal(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    title = (data.get("title") or "").strip()
    if not title:
        raise ValueError("Goal title required")
    size = data.get("size", "small")
    if size not in GOAL_SIZES:
        raise ValueError(f"Invalid goal size: {size}")
    stat = data.get("stat", "STR")
    if stat not in STATS:
        raise ValueError(f"Invalid stat: {stat}")
    player_id = int(data.get("player_id"))
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to set goal for this player")
    goal_id = data.get("id")
    n = now_iso()
    if goal_id:
        goal_id = int(goal_id)
        existing = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
        if not existing:
            raise ValueError("Goal not found")
        conn.execute(
            """UPDATE goals SET title=?, size=?, stat=?, player_id=?, updated=? WHERE id=?""",
            (title, size, stat, player_id, n, goal_id),
        )
    else:
        proposed = 1 if by_player["is_kid"] else 0
        cur = conn.execute(
            """INSERT INTO goals (title, size, stat, player_id, progress, proposed, status, created, updated)
               VALUES (?, ?, ?, ?, 0, ?, 'active', ?, ?)""",
            (title, size, stat, player_id, proposed, n, n),
        )
        goal_id = cur.lastrowid
    return row_to_dict(conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone())


def progress_goal(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    goal_id = int(data["goal_id"])
    amount = int(data.get("amount", 1))
    goal = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    if not goal:
        raise ValueError("Goal not found")
    if not player_visible(conn, by_player, goal["player_id"]):
        raise PermissionError("Not allowed to progress this goal")
    xp, gold = goal_xp_gold(goal["size"])
    # Full completion pays full reward once; partial progress is logged but no payout yet
    progress = min(goal["progress"] + amount, 1)  # binary progress in phase 1
    status = "completed" if progress >= 1 else goal["status"]
    conn.execute(
        "UPDATE goals SET progress=?, status=?, updated=? WHERE id=?",
        (progress, status, now_iso(), goal_id),
    )
    d = clock.today()
    if progress >= 1:
        pending = entry_needs_approval(conn, by_player, goal["player_id"])
        lid = add_ledger(
            conn,
            "goal",
            goal_id,
            goal["player_id"],
            None,
            xp,
            gold,
            d,
            by_player["name"],
            pending=pending,
            note=goal["title"],
        )
        return {"ledger_id": lid, "pending": pending}
    return {"progress": progress}


def resolve_goal(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row, approved: bool) -> dict:
    goal_id = int(data["goal_id"])
    goal = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    if not goal:
        raise ValueError("Goal not found")
    assert_gm_scope(conn, by_player)
    if not approved:
        conn.execute("UPDATE goals SET status='declined', proposed=0, updated=? WHERE id=?", (now_iso(), goal_id))
    else:
        conn.execute("UPDATE goals SET proposed=0, status='active', updated=? WHERE id=?", (now_iso(), goal_id))
    return {"goal_id": goal_id, "approved": approved}


def delete_goal(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    goal_id = int(data["goal_id"])
    goal = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    if not goal:
        raise ValueError("Goal not found")
    if by_player["id"] != goal["player_id"]:
        assert_gm_scope(conn, by_player)
    conn.execute("DELETE FROM goals WHERE id=?", (goal_id,))
    return {"deleted": goal_id}


# ---------------------------------------------------------------------------
# Fitness ops
# ---------------------------------------------------------------------------


def _habit_assigned_ids(raw) -> list[int]:
    try:
        lst = json.loads(raw or "[]")
    except Exception:
        return []
    out = []
    if isinstance(lst, list):
        for x in lst:
            try:
                out.append(int(x))
            except (TypeError, ValueError):
                pass
    return out


def active_minutes_habit(conn: sqlite3.Connection, player_id: int, create: bool = False):
    """The hero's 'Active minutes' amount habit (one per hero)."""
    rows = conn.execute(
        "SELECT * FROM habits WHERE title=? AND count_mode='amount' ORDER BY id", (ACTIVE_MINUTES_TITLE,)
    ).fetchall()
    for h in rows:
        if player_id in _habit_assigned_ids(h["assigned_to"]):
            return h
    if not create:
        return None
    player = conn.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()
    if not player:
        raise ValueError("Player not found")
    tr = conn.execute(
        "SELECT target FROM fitness_targets WHERE player_id=? ORDER BY week DESC, id DESC LIMIT 1", (player_id,)
    ).fetchone()
    target = int(tr["target"]) if tr and tr["target"] else FIT_DEFAULT_TARGET
    if target <= 0:
        target = FIT_DEFAULT_TARGET
    n = now_iso()
    hid = conn.execute(
        """INSERT INTO habits (title, stat, week_aim, party_id, assigned_to, trophy_enabled, trophy_title,
                               trophy_item, template, count_mode, unit, target, created, updated)
           VALUES (?, 'STR', 7, ?, ?, 1, NULL, 'gloves', 0, 'amount', 'minutes', ?, ?, ?)""",
        (ACTIVE_MINUTES_TITLE, player["party_id"], json.dumps([player_id]), target, n, n),
    ).lastrowid
    return conn.execute("SELECT * FROM habits WHERE id=?", (hid,)).fetchone()


def _migrate_fitness_to_habits(conn: sqlite3.Connection):
    """Move older fitness logs and targets into an 'Active minutes' amount habit
    for each hero who has fitness history or targets. Safe to run repeatedly."""
    player_ids = set()
    for sql in (
        "SELECT DISTINCT player_id FROM fitness_log",
        "SELECT DISTINCT player_id FROM fitness_targets",
        "SELECT DISTINCT player_id FROM ledger WHERE kind IN ('fit', 'fitness')",
    ):
        for r in conn.execute(sql):
            if r["player_id"] is not None:
                player_ids.add(r["player_id"])
    if not player_ids:
        return
    n = now_iso()
    for pid in sorted(player_ids):
        player = conn.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone()
        if not player:
            continue
        habit = active_minutes_habit(conn, pid)
        if not habit:
            tr = conn.execute(
                "SELECT target FROM fitness_targets WHERE player_id=? ORDER BY week DESC, id DESC LIMIT 1", (pid,)
            ).fetchone()
            target = int(tr["target"]) if tr and tr["target"] else FIT_DEFAULT_TARGET
            if target <= 0:
                target = FIT_DEFAULT_TARGET
            hid = conn.execute(
                """INSERT INTO habits (title, stat, week_aim, party_id, assigned_to, trophy_enabled, trophy_title,
                                       trophy_item, template, count_mode, unit, target, created, updated)
                   VALUES (?, 'STR', 7, ?, ?, 1, NULL, 'gloves', 0, 'amount', 'minutes', ?, ?, ?)""",
                (ACTIVE_MINUTES_TITLE, player["party_id"], json.dumps([pid]), target, n, n),
            ).lastrowid
            habit = conn.execute("SELECT * FROM habits WHERE id=?", (hid,)).fetchone()
        conn.execute(
            "UPDATE ledger SET kind='habit', ref_id=?, updated=? WHERE kind IN ('fit', 'fitness') AND player_id=?",
            (habit["id"], n, pid),
        )
        # Count past weeks that met the target toward trophies (no extra XP/gold).
        rows = conn.execute(
            """SELECT id, log_date, amount FROM ledger WHERE kind='habit' AND ref_id=? AND player_id=?
               AND pending=0 AND undone=0 AND amount IS NOT NULL ORDER BY id""",
            (habit["id"], pid),
        ).fetchall()
        sums, first = {}, {}
        for r in rows:
            wk = week_start(parse_date(r["log_date"])).isoformat()
            sums[wk] = sums.get(wk, 0) + max(0, int(r["amount"] or 0))
            first.setdefault(wk, r["id"])
        target = habit["target"] or FIT_DEFAULT_TARGET
        for wk, total in sums.items():
            if total >= target and not conn.execute(
                "SELECT 1 FROM trophy_weeks WHERE player_id=? AND habit_id=? AND week=?", (pid, habit["id"], wk)
            ).fetchone():
                conn.execute(
                    """INSERT INTO trophy_weeks (player_id, habit_id, week, trigger_ledger_id, bonus_ledger_id, created)
                       VALUES (?, ?, ?, ?, NULL, ?)""",
                    (pid, habit["id"], wk, first[wk], n),
                )
        _sync_trophy_item(conn, pid, habit)


def _mark_starter_art_official(conn: sqlite3.Connection):
    """Designs inserted by the old starter pack are official too. Mark only
    rows whose drawing still matches the starter art exactly."""
    n = now_iso()
    for item in starter_pack.STARTER_GEAR:
        rows = conn.execute(
            "SELECT id, pixels, color, accent FROM custom_items WHERE name=? AND official=0", (item["name"],)
        ).fetchall()
        for r in rows:
            try:
                pixels = json.loads(r["pixels"] or "[]")
            except Exception:
                continue
            if (pixels == item["pixels"] and (r["color"] or "").lower() == item["color"].lower()
                    and (r["accent"] or "").lower() == item["accent"].lower()):
                conn.execute(
                    """UPDATE custom_items SET official=1, artist=COALESCE(artist, 'Habit Hero'),
                       license=COALESCE(license, 'CC-BY-4.0'), updated=? WHERE id=?""", (n, r["id"])
                )
    for look in starter_pack.starter_looks():
        rows = conn.execute(
            "SELECT id, data FROM custom_looks WHERE kind=? AND name=? AND official=0", (look["kind"], look["name"])
        ).fetchall()
        for r in rows:
            try:
                data = json.loads(r["data"] or "{}")
            except Exception:
                continue
            if data == look["data"]:
                conn.execute(
                    """UPDATE custom_looks SET official=1, artist=COALESCE(artist, 'Habit Hero'),
                       license=COALESCE(license, 'CC-BY-4.0'), updated=? WHERE id=?""", (n, r["id"])
                )


def log_fitness(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """Compatibility endpoint: logs minutes to the hero's Active minutes habit."""
    player_id = int(data["player_id"])
    minutes = int(data["minutes"])
    if minutes <= 0:
        raise ValueError("Minutes must be positive")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to log for this player")
    d = validate_backlog_date(conn, parse_date(data.get("date", clock.today().isoformat())))
    habit = active_minutes_habit(conn, player_id, create=True)
    res = log_habit_amount(
        conn, {"habit_id": habit["id"], "player_id": player_id, "amount": minutes, "date": d.isoformat()}, by_player
    )
    return {
        "ledger_id": res["ledger_id"], "pending": res["pending"], "bonus": res["bonus"],
        "credited_minutes": res["credited"],
    }


def undo_fitness(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    done_id = int(data.get("done_id") or data.get("log_id"))
    row = conn.execute(
        "SELECT * FROM ledger WHERE id=? AND kind IN ('fit', 'habit')", (done_id,)
    ).fetchone()
    if not row:
        raise ValueError("Entry not found")
    if not player_visible(conn, by_player, row["player_id"]):
        raise PermissionError("Not allowed to undo this entry")
    return undo_ledger(conn, done_id, actor_is_gm=bool(by_player["is_gm"]))


def set_fitness_target(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    player_id = int(data["player_id"])
    raw_target = data.get("target")
    if raw_target in (None, ""):
        raw_target = data.get("minutes")
    target = int(raw_target or 0)
    if target <= 0:
        raise ValueError("Target must be positive")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to set target for this player")
    habit = active_minutes_habit(conn, player_id, create=True)
    conn.execute("UPDATE habits SET target=?, updated=? WHERE id=?", (target, now_iso(), habit["id"]))
    week = week_start(clock.today()).isoformat()
    conn.execute(
        """INSERT INTO fitness_targets (player_id, target, week, created, updated)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(player_id, week) DO UPDATE SET target=?, updated=?""",
        (player_id, target, week, now_iso(), now_iso(), target, now_iso()),
    )
    return {"player_id": player_id, "target": target, "week": week, "habit_id": habit["id"]}


# ---------------------------------------------------------------------------
# Reward / armory ops
# ---------------------------------------------------------------------------


def save_reward(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row, table: str) -> dict:
    title = (data.get("title") or "").strip()
    if not title:
        raise ValueError("Title required")
    price = int(data.get("price", 0))
    if price < 0:
        raise ValueError("Price cannot be negative")
    party_id = data.get("party_id")
    if party_id is not None:
        party_id = int(party_id)
        assert_gm_scope(conn, by_player, party_id)
    item_id = data.get("id")
    n = now_iso()
    if item_id:
        item_id = int(item_id)
        existing = conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()
        if not existing:
            raise ValueError("Item not found")
        if existing["party_id"] != party_id:
            assert_gm_scope(conn, by_player, existing["party_id"])
        conn.execute(
            f"UPDATE {table} SET title=?, price=?, party_id=?, updated=? WHERE id=?",
            (title, price, party_id, n, item_id),
        )
    else:
        cur = conn.execute(
            f"INSERT INTO {table} (title, price, party_id, created, updated) VALUES (?, ?, ?, ?, ?)",
            (title, price, party_id, n, n),
        )
        item_id = cur.lastrowid
    return row_to_dict(conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone())


def save_quote(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """GM: add a favorite quote or short passage for the Party page."""
    if not by_player["is_gm"]:
        raise PermissionError("Only a game master can add quotes")
    text = (data.get("text") or "").strip()
    if not text:
        raise ValueError("Write the quote first")
    if len(text) > 600:
        raise ValueError("Keep it under 600 characters: a short passage, not a chapter")
    source = (data.get("source") or "").strip()[:120]
    author = (data.get("author") or "").strip()[:80]
    party_id = data.get("party_id")
    party_id = int(party_id) if party_id not in (None, "") else by_player["party_id"]
    assert_gm_scope(conn, by_player, party_id)
    cur = conn.execute("INSERT INTO quotes (text, source, author, party_id, created) VALUES (?, ?, ?, ?, ?)",
                       (text, source, author, party_id, now_iso()))
    return row_to_dict(conn.execute("SELECT * FROM quotes WHERE id=?", (cur.lastrowid,)).fetchone())


def delete_reward(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row, table: str) -> dict:
    item_id = int(data.get("id") or data.get("reward_id"))
    existing = conn.execute(f"SELECT * FROM {table} WHERE id=?", (item_id,)).fetchone()
    if not existing:
        raise ValueError("Item not found")
    assert_gm_scope(conn, by_player, existing["party_id"])
    conn.execute(f"DELETE FROM {table} WHERE id=?", (item_id,))
    return {"deleted": item_id}


def redeem_reward(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    reward_id = int(data["reward_id"])
    player_id = int(data["player_id"])
    reward = conn.execute("SELECT * FROM rewards WHERE id=?", (reward_id,)).fetchone()
    if not reward:
        raise ValueError("Reward not found")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to redeem for this player")
    player = conn.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()
    if player["gold"] < reward["price"]:
        raise ValueError("Not enough gold")
    pending = entry_needs_approval(conn, by_player, player_id)
    lid = add_ledger(
        conn,
        "reward",
        reward_id,
        player_id,
        reward["party_id"],
        0,
        -reward["price"],
        clock.today(),
        by_player["name"],
        pending=pending,
        note=reward["title"],
    )
    return {"ledger_id": lid, "pending": pending}


def resolve_redeem(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row, approved: bool) -> dict:
    ledger_id = int(data.get("ledger_id") or data.get("done_id"))
    assert_gm_scope(conn, by_player)
    row = conn.execute(
        "SELECT * FROM ledger WHERE id=? AND kind='reward' AND pending=1", (ledger_id,)
    ).fetchone()
    if not row:
        raise ValueError("Pending redeem not found")
    if approved:
        approve_ledger(conn, ledger_id, by_player["name"])
    else:
        reject_ledger(conn, ledger_id)
    return {"ledger_id": ledger_id, "approved": approved}


# ---------------------------------------------------------------------------
# GM actions
# ---------------------------------------------------------------------------


def approve_pending(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    ledger_id = int(data.get("ledger_id"))
    assert_gm_scope(conn, by_player)
    approve_ledger(conn, ledger_id, by_player["name"])
    return {"ledger_id": ledger_id, "approved": True}


def reject_pending(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    ledger_id = int(data.get("ledger_id"))
    assert_gm_scope(conn, by_player)
    reject_ledger(conn, ledger_id)
    return {"ledger_id": ledger_id, "rejected": True}


def give_bonus(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    player_id = int(data["player_id"])
    xp = int(data.get("xp", 0))
    gold = int(data.get("gold", 0))
    reason = data.get("reason", "bonus")
    stat_point = data.get("stat_point") or None
    if stat_point is not None and stat_point not in STATS:
        raise ValueError(f"Unknown stat: {stat_point}")
    if not player_visible(conn, by_player, player_id):
        raise PermissionError("Not allowed to bonus this player")
    assert_gm_scope(conn, by_player)
    if stat_point:
        score = stat_score(player_stat_xp(conn, player_id)[stat_point], player_stat_points(conn, player_id)[stat_point])
        if score >= 30:
            raise ValueError(f"{stat_point} is already at 30, the highest it goes")
    lid = add_ledger(
        conn,
        "bonus",
        None,
        player_id,
        None,
        xp,
        gold,
        clock.today(),
        by_player["name"],
        pending=False,
        note=reason,
    )
    if stat_point:
        conn.execute("UPDATE ledger SET stat_point=? WHERE id=?", (stat_point, lid))
    return {"ledger_id": lid, "stat_point": stat_point}


def gm_undo(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """Undo a ledger entry. GMs can undo any entry in their parties; a player
    can undo their own entries logged for today."""
    done_id = int(data.get("done_id") or data.get("ledger_id"))
    row = conn.execute("SELECT * FROM ledger WHERE id=?", (done_id,)).fetchone()
    if not row:
        raise ValueError("Entry not found")
    if by_player["is_gm"]:
        owner = conn.execute("SELECT party_id FROM players WHERE id=?", (row["player_id"],)).fetchone()
        assert_gm_scope(conn, by_player, owner["party_id"] if owner else None)
        return undo_ledger(conn, done_id, actor_is_gm=True)
    if row["player_id"] != by_player["id"]:
        raise PermissionError("You can only undo your own entries")
    return undo_ledger(conn, done_id, actor_is_gm=False)


def save_settings(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    assert_gm_scope(conn, by_player)
    for key, value in data.items():
        if key not in DEFAULT_SETTINGS:
            continue
        if key == "backlog_days":
            value = str(max(0, min(60, int(value))))
        elif key.startswith("habit_wait_"):
            try:
                value = str(max(0, min(HABIT_WAIT_MAX, int(value))))
            except (TypeError, ValueError):
                raise ValueError("Days to wait must be a whole number")
        elif key == "boss_hp_per_hero":
            try:
                value = str(max(boss.HP_PER_HERO_MIN, min(boss.HP_PER_HERO_MAX, int(value))))
            except (TypeError, ValueError):
                raise ValueError("HP per hero must be a whole number")
        elif key in ("boss_on", "campaign_on"):
            value = "0" if str(value).strip().lower() in ("0", "false", "off", "no", "") else "1"
        elif key == "game_gold":
            value = "0" if str(value).strip().lower() in ("0", "false", "off", "no", "") else "1"
        elif key == "game_plays_per_day":
            try:
                value = str(max(0, min(games.MAX_PLAYS_PER_DAY, int(value))))
            except (TypeError, ValueError):
                raise ValueError("Plays per day must be a whole number")
        elif key in push.DEFAULT_SETTINGS:
            value = push.clean_time(value)
        elif isinstance(value, bool):
            value = "1" if value else "0"
        else:
            value = str(value)
        conn.execute(
            """INSERT INTO settings (key, value, updated) VALUES (?, ?, ?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated""",
            (key, value, now_iso()),
        )
    return {r["key"]: r["value"] for r in conn.execute("SELECT * FROM settings")}


def skip_boss_week(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    """GM action: skip this week's party boss. Nothing is taken from anyone."""
    assert_gm_scope(conn, by_player)
    party_id = data.get("party_id")
    if party_id in (None, ""):
        party_id = by_player["party_id"]
    if party_id in (None, ""):
        visible = sorted(visible_party_ids(conn, by_player))
        party_id = visible[0] if visible else None
    if party_id in (None, ""):
        raise ValueError("Party not found")
    party_id = int(party_id)
    assert_gm_scope(conn, by_player, party_id)
    return boss.skip_week(conn, party_id)


# ---------------------------------------------------------------------------
# Player / party ops
# ---------------------------------------------------------------------------


def save_party(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    assert_gm_scope(conn, by_player)
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("Party name required")
    n = now_iso()
    try:
        cur = conn.execute(
            "INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)",
            (name, n, n),
        )
    except sqlite3.IntegrityError:
        raise ValueError("Party name already exists")
    party_id = cur.lastrowid
    # Auto-assign creating GM to this party
    conn.execute(
        "INSERT OR IGNORE INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
        (by_player["id"], party_id, n),
    )
    return row_to_dict(conn.execute("SELECT * FROM parties WHERE id=?", (party_id,)).fetchone())


def save_player(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    total = conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
    if total > 0:
        assert_gm_scope(conn, by_player)
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("Player name required")
    color = data.get("color")
    pin = data.get("pin")
    pin_hash = _hash_secret(pin) if pin else None
    if not pin:
        raise ValueError("PIN is required to log in")
    n = now_iso()

    player_id = data.get("id")
    if player_id:
        player_id = int(player_id)
        existing = conn.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()
        if not existing:
            raise ValueError("Player not found")
        # Preserve party, flags and other fields when not explicitly supplied, so a PIN-only edit does not move the player out of their party.
        party_id = data.get("party_id")
        if party_id is not None:
            party_id = int(party_id)
            assert_gm_scope(conn, by_player, party_id)
        else:
            party_id = existing["party_id"]
        is_gm = 1 if data.get("is_gm", existing["is_gm"]) else 0
        is_kid = 1 if data.get("is_kid", existing["is_kid"]) else 0
        if total > 1 and existing["id"] == by_player["id"] and not is_gm:
            gms = conn.execute("SELECT COUNT(*) AS c FROM players WHERE is_gm=1").fetchone()["c"]
            if gms <= 1:
                raise ValueError("At least one GM must remain")
        conn.execute(
            """UPDATE players
               SET name=?, party_id=?, color=?, is_gm=?, is_kid=?, pin_hash=?, updated=?
               WHERE id=?""",
            (name, party_id, color, is_gm, is_kid, pin_hash, n, player_id),
        )
        # A GM saving a player (new PIN, rename) also lifts any lockout on that name.
        clear_fails(conn, name)
        clear_fails(conn, existing["name"])
        # Keep gm_parties in sync when a GM has a party.
        if is_gm and party_id:
            conn.execute(
                "INSERT OR IGNORE INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
                (player_id, party_id, n),
            )
    else:
        party_id = data.get("party_id")
        if party_id is not None:
            party_id = int(party_id)
            if total > 0:
                assert_gm_scope(conn, by_player, party_id)
        if total == 0:
            is_gm = 1  # first player is auto GM
        else:
            is_gm = 1 if data.get("is_gm") else 0
        is_kid = 1 if data.get("is_kid", True) else 0
        cur = conn.execute(
            """INSERT INTO players
               (name, party_id, color, is_gm, is_kid, xp, gold, pin_hash, password_hash, created, updated)
               VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?, ?, ?)""",
            (name, party_id, color, is_gm, is_kid, pin_hash, None, n, n),
        )
        player_id = cur.lastrowid
        # Old failed logins under this name (for example typos before the
        # account existed) must not lock out a brand-new player.
        clear_fails(conn, name)
        ensure_egg(conn, player_id)
        rooms.grant_starter_room(conn, player_id)
        if is_gm and party_id:
            conn.execute(
                "INSERT OR IGNORE INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)",
                (player_id, party_id, n),
            )

    return _strip_secrets(row_to_dict(conn.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()))


def _strip_secrets(d: dict) -> dict:
    d.pop("pin_hash", None)
    d.pop("password_hash", None)
    return d


def delete_player(conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
    player_id = int(data.get("id") or data.get("player_id"))
    existing = conn.execute("SELECT * FROM players WHERE id=?", (player_id,)).fetchone()
    if not existing:
        raise ValueError("Player not found")
    # Scope the delete to parties this GM can manage.
    assert_gm_scope(conn, by_player, existing["party_id"])
    # Prevent deleting the last GM.
    if existing["is_gm"]:
        gms = conn.execute("SELECT COUNT(*) AS c FROM players WHERE is_gm=1").fetchone()["c"]
        if gms <= 1:
            raise ValueError("At least one GM must remain")
    # Prevent self-deletion (the GM performing the delete).
    if existing["id"] == by_player["id"]:
        raise ValueError("You cannot delete yourself")
    conn.execute("DELETE FROM players WHERE id=?", (player_id,))
    return {"deleted": player_id}


def list_players(conn: sqlite3.Connection, player: sqlite3.Row) -> list[dict]:
    visible = visible_party_ids(conn, player)
    out = []
    for p in conn.execute("SELECT * FROM players ORDER BY name"):
        if p["id"] == player["id"] or p["party_id"] in visible:
            out.append(public_player(conn, p))
    return out


def list_parties(conn: sqlite3.Connection, player: sqlite3.Row) -> list[dict]:
    if player["is_gm"]:
        visible = gm_party_ids(conn, player["id"])
        if not visible:
            return [row_to_dict(r) for r in conn.execute("SELECT * FROM parties ORDER BY name")]
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM parties WHERE id IN ({}) ORDER BY name".format(",".join(map(str, visible)) or "NULL"))]
    return []


# ---------------------------------------------------------------------------
# Parse helpers
# ---------------------------------------------------------------------------


def parse_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def read_body(handler: SimpleHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", 0))
    if length == 0:
        return {}
    if length > 1_000_000:
        raise ValueError("Request too large")
    raw = handler.rfile.read(length)
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception as e:
        raise ValueError(f"Invalid JSON body: {e}")


# ---------------------------------------------------------------------------
# HTTP handler
# ---------------------------------------------------------------------------


class Handler(SimpleHTTPRequestHandler):
    directory = STATIC_DIR

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def end_headers(self):
        # Always revalidate the app files, so a deploy shows up on the next load.
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        # short request log line
        print(f"{self.command} {self.path} {args[1]}")

    def log_error(self, fmt, *args):
        traceback.print_exc()

    def _send(self, status: int, body: dict):
        data = json.dumps(body, cls=JSONEncoder).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _ok(self, body: dict | None = None):
        self._send(200, body if body is not None else {})

    def _err(self, status: int, message: str):
        self._send(status, {"error": message})

    def _require_player(self) -> sqlite3.Row:
        p = auth_for_request(self)
        if not p:
            raise AuthRequired("Authentication required")
        return p

    def _dashboard_auth(self) -> tuple[sqlite3.Row, bool] | None:
        """If the request carries the shared key, return (first GM player, parent_flag).
        Otherwise return None so normal session auth is used."""
        if not SHARED_KEY:
            return None
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else None
        if not token:
            token = self.headers.get("X-Habit-Hero-Key", "")
        if not token:
            token = self.headers.get("X-Dashboard-Key", "")
        if not token:
            return None
        if not hmac.compare_digest(SHARED_KEY, token):
            return None
        parent = self.headers.get("X-Dashboard-Parent", "").lower() in ("1", "true", "yes")
        actor_name = self.headers.get("X-Dashboard-Actor", "").strip()
        with _db_lock, _conn() as conn:
            if actor_name:
                actor = conn.execute(
                    "SELECT * FROM players WHERE name=? COLLATE NOCASE", (actor_name,)
                ).fetchone()
                if actor and actor["is_gm"]:
                    return (actor, parent)
            gm = conn.execute("SELECT * FROM players WHERE is_gm=1 ORDER BY id LIMIT 1").fetchone()
            if gm is None:
                return None
            return (gm, parent)

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            dash = self._dashboard_auth()
            if path == "/api/rpg":
                with _db_lock, _conn() as conn:
                    if dash:
                        from dashboard_compat import dashboard_rpg_payload
                        self._ok(dashboard_rpg_payload(conn, dash[0]))
                    else:
                        p = self._require_player()
                        self._ok(rpg_payload(conn, p))
                return
            if path == "/api/setup":
                with _db_lock, _conn() as conn:
                    count = conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
                self._ok({"needs_setup": count == 0})
                return
            if path == "/api/payload":
                screen = self.headers.get("X-Screen-Key", "")
                with _db_lock, _conn() as conn:
                    key = get_setting(conn, "screen_key", "")
                    if screen and key and hmac.compare_digest(screen, key) and not auth_for_request(self):
                        # a wall screen: the first GM's view, read only (only this GET honors the key)
                        gm = conn.execute("SELECT * FROM players WHERE is_gm=1 ORDER BY id LIMIT 1").fetchone()
                        if gm is None:
                            raise AuthRequired("Authentication required")
                        out = rpg_payload(conn, gm, screen=True)
                        out["screen_key"] = None
                        self._ok(out)
                        return
                p = self._require_player()
                with _db_lock, _conn() as conn:
                    self._ok(rpg_payload(conn, p))
                return
            if path == "/api/me":
                p = self._require_player()
                with _db_lock, _conn() as conn:
                    fresh = conn.execute("SELECT * FROM players WHERE id=?", (p["id"],)).fetchone()
                    self._ok(public_player(conn, fresh))
                return
            if path == "/api/players":
                p = self._require_player()
                with _db_lock, _conn() as conn:
                    self._ok({"players": list_players(conn, p)})
                return
            if path == "/api/parties":
                p = self._require_player()
                with _db_lock, _conn() as conn:
                    self._ok({"parties": list_parties(conn, p)})
                return
            if path == "/api/storybook":
                p = self._require_player()
                with _db_lock, _conn() as conn:
                    self._ok(campaign.storybook(conn, p))
                return
            # static files for unmatched paths
            self.path = "/index.html" if path == "/" else path
            super().do_GET()
        except AuthRequired as e:
            self._err(401, str(e))
        except PermissionError as e:
            self._err(403, str(e))
        except ValueError as e:
            self._err(400, str(e))
        except Exception as e:
            print("ERROR", self.command, self.path, e)
            traceback.print_exc()
            self._err(500, "Server error")

    def do_POST(self):
        path = self.path.split("?")[0]
        try:
            body = read_body(self)

            # Auth endpoints (no session required)
            if path == "/api/login":
                self._handle_login(body)
                return
            if path == "/api/logout":
                self._handle_logout()
                return

            # Dashboard compatibility layer
            if path == "/api/rpg":
                self._handle_rpg_post(body)
                return

            # Bootstrap: first player can be created without auth and becomes GM.
            # We also log them in immediately and return a token, so the frontend first-run
            # flow never hits the lockout check on a just-created account.
            with _db_lock, _conn() as conn:
                first_player_count = conn.execute("SELECT COUNT(*) AS c FROM players").fetchone()["c"]
            if path == "/api/players" and first_player_count == 0:
                with _db_lock, _conn() as conn:
                    party_name = (body.get("party_name") or "").strip()
                    if party_name and not body.get("party_id"):
                        n = now_iso()
                        cur = conn.execute(
                            "INSERT INTO parties (name, created, updated) VALUES (?, ?, ?)", (party_name, n, n)
                        )
                        body = {**body, "party_id": cur.lastrowid}
                    result = save_player(conn, body, {"id": None, "is_gm": 1, "is_kid": 0, "name": "setup"})
                    clear_fails(conn, result["name"])
                    pack = None
                    if body.get("starter_pack"):
                        pack = starter_pack.add_starter_pack(conn, result)
                    token = create_session(conn, result["id"], body.get("device"))
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Set-Cookie", f"habithero_token={token}; Path=/; HttpOnly; SameSite=Lax")
                    self.end_headers()
                    reply = {
                        "token": token,
                        "player_id": result["id"],
                        "is_gm": bool(result["is_gm"]),
                        "parties": [],
                        "player": result,
                    }
                    if pack is not None:
                        reply["starter_pack"] = pack
                    self.wfile.write(json.dumps(reply).encode("utf-8"))
                return

            p = self._require_player()

            with _db_lock, _conn() as conn:
                start_events()
                result = self._dispatch_api(conn, path, body, p)
                events = drain_events()
                if isinstance(result, dict):
                    result["events"] = events
                self._ok(result)

        except AuthRequired as e:
            self._err(401, str(e))
        except PermissionError as e:
            self._err(403, str(e))
        except ValueError as e:
            self._err(400, str(e))
        except Exception as e:
            print("ERROR", self.command, self.path, e)
            traceback.print_exc()
            self._err(500, "Server error")

    def _handle_login(self, body: dict):
        name = (body.get("name") or "").strip()
        device = body.get("device")
        with _db_lock, _conn() as conn:
            if is_locked(conn, name):
                self._err(429, "Too many failed attempts. Try again in 10 minutes.")
                return
            player = conn.execute(
                "SELECT * FROM players WHERE name=? COLLATE NOCASE", (name,)
            ).fetchone()
            ok = False
            if player:
                if body.get("pin") and player["pin_hash"] and _verify_secret(body["pin"], player["pin_hash"]):
                    ok = True
                elif body.get("password") and player["password_hash"] and _verify_secret(body["password"], player["password_hash"]):
                    ok = True
            if not ok:
                record_fail(conn, name)
                self._err(401, "Invalid credentials")
                return
            clear_fails(conn, name)
            token = create_session(conn, player["id"], device)
            parties = []
            if player["is_gm"]:
                parties = [r["party_id"] for r in conn.execute(
                    "SELECT party_id FROM gm_parties WHERE player_id=?", (player["id"],)
                )]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Set-Cookie", f"habithero_token={token}; Path=/; HttpOnly; SameSite=Lax")
            self.end_headers()
            self.wfile.write(json.dumps({
                "token": token,
                "player_id": player["id"],
                "is_gm": bool(player["is_gm"]),
                "parties": parties,
            }).encode("utf-8"))

    def _handle_logout(self):
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else None
        if not token:
            cookie = self.headers.get("Cookie", "")
            for part in cookie.split(";"):
                k, _, v = part.strip().partition("=")
                if k == "habithero_token":
                    token = v
                    break
        if token:
            with _db_lock, _conn() as conn:
                push.forget_session(conn, _hash_token(token))
                conn.execute("DELETE FROM sessions WHERE token_hash=?", (_hash_token(token),))
        self._ok({"logged_out": True})

    def _handle_rpg_post(self, body: dict):
        """Dashboard compatibility: route legacy op values.

        Two modes:
        - Dashboard proxy sends the shared key. We translate the dashboard payload
          to Habit Hero internals, dispatch, and return a dashboard-shaped payload.
        - Native Habit Hero client sends a session token and uses Habit Hero field
          names directly; we keep the existing behavior.
        """
        dash = self._dashboard_auth()
        if dash:
            from dashboard_compat import translate_dashboard_op, dashboard_rpg_payload, dashboard_party_for_kiosk
            gm_player, parent = dash
            op = body.get("op")
            with _db_lock, _conn() as conn:
                if op == "party_for_kiosk":
                    self._ok(dashboard_party_for_kiosk(conn, gm_player))
                    return
                internal_op, internal_body, actor, target_name, gm_override = translate_dashboard_op(
                    conn, op, body, parent
                )
                # Parent-unlocked dashboard actions act as GM, using the dashboard's
                # named actor when we can map it, otherwise the fallback GM.
                effective = actor if (not gm_override or actor["is_gm"]) else gm_player
                if gm_override and not effective["is_gm"]:
                    effective = gm_player
                # Record who did it as coming through the dashboard (by = "dashboard",
                # or "Mom (dashboard)" when the dashboard names its user).
                acting = dict(effective)
                if gm_override:
                    named = (body.get("by") or "").strip()
                    acting["name"] = f"{effective['name']} (dashboard)" if named and named.lower() == effective["name"].lower() else "dashboard"
                start_events()
                self._dispatch_api(conn, internal_op, internal_body, acting)
                drain_events()
                self._ok(dashboard_rpg_payload(conn, effective))
            return

        # Native Habit Hero mode
        p = self._require_player()
        op = body.get("op")
        with _db_lock, _conn() as conn:
            if op == "quest_done":
                result = do_quest(conn, body, p)
            elif op == "quest_undo":
                result = undo_quest(conn, body, p)
            elif op == "quest_save":
                result = save_quest(conn, body, p)
            elif op == "quest_delete":
                result = delete_quest(conn, body, p)
            elif op == "habit_save":
                result = save_habit(conn, body, p)
            elif op == "habit_delete":
                result = delete_habit(conn, body, p)
            elif op == "habit_tick":
                result = tick_habit(conn, body, p)
            elif op == "goal_save":
                result = save_goal(conn, body, p)
            elif op == "goal_propose":
                result = save_goal(conn, body, p)
            elif op == "goal_progress":
                result = progress_goal(conn, body, p)
            elif op == "goal_ok":
                result = resolve_goal(conn, body, p, approved=True)
            elif op == "goal_notyet":
                result = resolve_goal(conn, body, p, approved=False)
            elif op == "goal_decline":
                result = resolve_goal(conn, body, p, approved=False)
            elif op == "goal_delete":
                result = delete_goal(conn, body, p)
            elif op == "fit_log":
                result = log_fitness(conn, body, p)
            elif op == "fit_undo":
                result = undo_fitness(conn, body, p)
            elif op == "fit_target":
                result = set_fitness_target(conn, body, p)
            elif op == "reward_save":
                result = save_reward(conn, body, p, "rewards")
            elif op == "reward_delete":
                result = delete_reward(conn, body, p, "rewards")
            elif op == "redeem":
                result = redeem_reward(conn, body, p)
            elif op == "redeem_ok":
                result = resolve_redeem(conn, body, p, approved=True)
            elif op == "redeem_deny":
                result = resolve_redeem(conn, body, p, approved=False)
            elif op == "approve":
                result = approve_pending(conn, body, p)
            elif op == "reject":
                result = reject_pending(conn, body, p)
            elif op == "bonus":
                result = give_bonus(conn, body, p)
            elif op == "undo":
                result = gm_undo(conn, body, p)
            elif op == "char_save":
                # Save player color/avatar (GM or self)
                result = self._save_character(conn, body, p)
            elif op == "party_for_kiosk":
                result = {"parties": list_parties(conn, p)}
            else:
                raise ValueError(f"Unknown op: {op}")
            self._ok(result)

    def _save_character(self, conn: sqlite3.Connection, data: dict, by_player: sqlite3.Row) -> dict:
        target_id = int(data.get("player_id", by_player["id"]))
        if by_player["id"] != target_id and not by_player["is_gm"]:
            raise PermissionError("Not allowed to edit this character")
        color = data.get("color")
        avatar = data.get("avatar")
        cls = data.get("cls")
        look = data.get("look")
        updates = []
        vals = []

        if color is not None:
            updates.append("color=?")
            vals.append(color)

        # Class and appearance live inside the `avatar` JSON blob so we don't
        # need to change the schema the dashboard import already populated.
        need_avatar_merge = cls is not None or look is not None
        if need_avatar_merge:
            current = conn.execute("SELECT avatar FROM players WHERE id=?", (target_id,)).fetchone()
            current_avatar = {}
            if current and current["avatar"]:
                try:
                    parsed = json.loads(current["avatar"])
                    if isinstance(parsed, dict):
                        current_avatar = parsed
                    else:
                        current_avatar = {"look": parsed}
                except Exception:
                    current_avatar = {}
            if cls is not None:
                current_avatar["cls"] = (cls or "Adventurer")[:24]
            if look is not None:
                current_avatar["look"] = {**(current_avatar.get("look") or {}), **sanitize_look(look, conn)}
            updates.append("avatar=?")
            vals.append(json.dumps(current_avatar))

        if avatar is not None:
            updates.append("avatar=?")
            vals.append(json.dumps(avatar) if not isinstance(avatar, str) else avatar)
        if not updates:
            return row_to_dict(conn.execute("SELECT * FROM players WHERE id=?", (target_id,)).fetchone())
        vals.append(now_iso())
        vals.append(target_id)
        conn.execute(f"UPDATE players SET {', '.join(updates)}, updated=? WHERE id=?", vals)
        return row_to_dict(conn.execute("SELECT * FROM players WHERE id=?", (target_id,)).fetchone())

    def _dispatch_api(self, conn: sqlite3.Connection, path: str, body: dict, p: sqlite3.Row) -> dict:
        # Players & parties
        if path == "/api/players":
            return save_player(conn, body, p)
        if path == "/api/player/delete":
            return delete_player(conn, body, p)
        if path == "/api/parties":
            return save_party(conn, body, p)
        if path == "/api/character":
            return self._save_character(conn, body, p)

        # Quests
        if path == "/api/quest":
            return save_quest(conn, body, p)
        if path == "/api/quest/done":
            return do_quest(conn, body, p)
        if path == "/api/quest/undo":
            return undo_quest(conn, body, p)
        if path == "/api/quest/delete":
            return delete_quest(conn, body, p)
        if path == "/api/quest/hide":
            return hide_quest(conn, body, p)
        if path == "/api/quest/reopen":
            return reopen_bounty(conn, body, p)
        if path == "/api/quest/bounty":
            return make_bounty(conn, body, p)

        # Item library
        if path == "/api/items":
            return save_custom_item(conn, body, p)
        if path == "/api/items/delete":
            return delete_custom_item(conn, body, p)
        if path == "/api/items/give":
            return give_item(conn, body, p)
        if path == "/api/items/add":
            return add_own_item(conn, body, p)
        if path == "/api/items/break":
            return break_item(conn, body, p)
        if path == "/api/items/swap":
            return swap_item(conn, body, p)

        # Character modeler
        if path == "/api/looks":
            return save_custom_look(conn, body, p)
        if path == "/api/looks/delete":
            return delete_custom_look(conn, body, p)

        # Habits
        if path == "/api/habit":
            return save_habit(conn, body, p)
        if path == "/api/habit/tick":
            return tick_habit(conn, body, p)
        if path == "/api/habit/log":
            return log_habit_amount(conn, body, p)
        if path == "/api/habit/delete":
            return delete_habit(conn, body, p)
        if path == "/api/habit/pick":
            return pick_habit(conn, body, p)
        if path == "/api/habit/pick/cancel":
            return cancel_habit_pick(conn, p)
        if path == "/api/habit/pick/ok":
            return resolve_habit_pick(conn, body, p, approved=True)
        if path == "/api/habit/pick/notyet":
            return resolve_habit_pick(conn, body, p, approved=False)

        # Goals
        if path == "/api/goal":
            return save_goal(conn, body, p)
        if path == "/api/goal/progress":
            return progress_goal(conn, body, p)
        if path == "/api/goal/ok":
            return resolve_goal(conn, body, p, approved=True)
        if path == "/api/goal/notyet":
            return resolve_goal(conn, body, p, approved=False)
        if path == "/api/goal/delete":
            return delete_goal(conn, body, p)

        # Fitness
        if path == "/api/fit/log":
            return log_fitness(conn, body, p)
        if path == "/api/fit/undo":
            return undo_fitness(conn, body, p)
        if path == "/api/fit/target":
            return set_fitness_target(conn, body, p)

        # Rewards
        if path == "/api/reward":
            return save_reward(conn, body, p, "rewards")
        if path == "/api/reward/redeem":
            return redeem_reward(conn, body, p)
        if path == "/api/reward/approve":
            return resolve_redeem(conn, body, p, approved=True)
        if path == "/api/reward/deny":
            return resolve_redeem(conn, body, p, approved=False)

        if path == "/api/reward/delete":
            return delete_reward(conn, body, p, "rewards")
        if path == "/api/quote":
            return save_quote(conn, body, p)
        if path == "/api/quote/delete":
            return delete_reward(conn, body, p, "quotes")
        if path == "/api/message":
            return send_message(conn, body, p)
        if path == "/api/message/delete":
            return delete_message(conn, body, p)
        if path == "/api/messages/read":
            return mark_messages_read(conn, p)

        # Phone alerts
        if path == "/api/push/subscribe":
            return push.subscribe(conn, body, p)
        if path == "/api/push/unsubscribe":
            return push.unsubscribe(conn, body, p)
        if path == "/api/push/prefs":
            return push.save_prefs(conn, body, p)
        if path == "/api/push/test":
            return push.queue_test(conn, p)
        if path == "/api/armory":
            return save_armory(conn, body, p)
        if path == "/api/armory/buy":
            return buy_armory(conn, body, p)
        if path == "/api/equip":
            return equip_item(conn, body, p)
        if path == "/api/pet/feed":
            return feed_pet(conn, body, p)
        if path == "/api/pet/play":
            return play_pet(conn, body, p)
        if path == "/api/pet/brush":
            return brush_pet(conn, body, p)
        if path == "/api/pet/practice":
            return practice_pet(conn, body, p)
        if path == "/api/pet/shimmer":
            return shimmer_pet(conn, body, p)
        if path == "/api/pet/active":
            return set_active_pet(conn, body, p)
        if path == "/api/pet/rename":
            return rename_pet(conn, body, p)
        if path == "/api/pet/drawing":
            return add_drawing_pet(conn, body, p)
        if path == "/api/armory/delete":
            return delete_reward(conn, body, p, "armory")
        if path == "/api/settings":
            return save_settings(conn, body, p)
        if path == "/api/boss/skip":
            return skip_boss_week(conn, body, p)
        if path == "/api/chapter":
            return campaign.save_chapter(conn, body, p)
        if path == "/api/chapter/end":
            return campaign.end_chapter(conn, body, p)
        if path == "/api/chapter/delete":
            return campaign.delete_chapter(conn, body, p)
        if path == "/api/chapter/act":
            return campaign.add_action(conn, body, p)
        if path == "/api/chapter/unact":
            return campaign.delete_action(conn, body, p)
        if path == "/api/game/play":
            return games.record_play(conn, p, body.get("game"), body.get("score"))
        if path == "/api/starter-pack":
            return starter_pack.add_starter_pack(conn, p)

        # Hero rooms and furniture
        if path == "/api/room/colors":
            return rooms.set_room_colors(conn, body, p)
        if path == "/api/room/place":
            return rooms.place_furniture(conn, body, p)
        if path == "/api/room/remove":
            return rooms.remove_furniture(conn, body, p)
        if path == "/api/furniture":
            return rooms.save_custom_furniture(conn, body, p)
        if path == "/api/furniture/delete":
            return rooms.delete_custom_furniture(conn, body, p)
        if path == "/api/furniture/buy":
            return rooms.buy_furniture(conn, body, p)

        # GM actions
        if path == "/api/approve":
            return approve_pending(conn, body, p)
        if path == "/api/reject":
            return reject_pending(conn, body, p)
        if path == "/api/bonus":
            return give_bonus(conn, body, p)
        if path == "/api/undo":
            return gm_undo(conn, body, p)

        raise ValueError(f"Unknown endpoint: {path}")


def serve_static(handler: Handler):
    pass


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def run():
    init_db()
    push.start_worker(_conn, _db_lock)
    server = ThreadingHTTPServer(("", PORT), Handler)
    print(f"Habit Hero serving on http://localhost:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down...")
    finally:
        server.server_close()


# TODO / remaining work (out of Phase 1 scope):
# - Dashboard shared-key hook-up (Phase 5): verify HABIT_HERO_SHARED_KEY on
#   /api/rpg requests and record by="dashboard" in ledger.
# - Picture-password auth option.
# - Pets, loot/items, trophies, armory shop and avatars (Phases 2-4).
# - Multi-date batch "log for the party" endpoint if the front-end needs it
#   beyond repeated single-date calls.

if __name__ == "__main__":
    run()
