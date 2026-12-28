"""Phone alerts (Web Push) for party messages and game master approvals.

How it works: a player taps "Turn on alerts" on a device, which stores that
device's push address here. New messages and approvals add a row to push_queue,
and one background thread sends them through Apple's, Google's, Mozilla's or
Microsoft's push service. Alerts never contain a message's text or what a kid
logged, only who it is from.

Needs the `pywebpush` package (requirements.txt). Without it the rest of
Habit Hero works as before and alerts are shown as unavailable.
"""

import base64
import json
import os
import sqlite3
import threading
import time
import traceback
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

try:
    import pywebpush
    import requests
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from py_vapid import Vapid
except ImportError:
    pywebpush = None

CATEGORIES = ("messages", "approvals")
# "test" is the alert behind the "Send a test alert" button; it ignores quiet hours.
APPROVAL_BATCH = timedelta(hours=1)
MAX_TTL = 12 * 3600
MIN_TTL = 60
MAX_TRIES = 5
MAX_DEVICES = 10
WORKER_SECONDS = 30
SEND_TIMEOUT = 10
TOKEN_SECONDS = 6 * 3600  # Apple asks servers not to sign a new token more than once an hour

DEFAULT_SETTINGS = {"quiet_start": "21:00", "quiet_end": "07:00"}

# The browser tells us which address to post to, so only known push services are
# accepted. Otherwise a login could make the server call any address on the LAN.
PUSH_HOSTS = ("fcm.googleapis.com",)
PUSH_HOST_SUFFIXES = (".push.apple.com", ".push.services.mozilla.com", ".notify.windows.com")

# Push services want a way to reach whoever runs the server: a mailto: address, or an
# https: address with no path (py_vapid refuses anything after the host name).
CONTACT = os.environ.get("HABIT_HERO_PUSH_CONTACT", "").strip() or "https://librarykaiju.github.io"

SCHEMA = """
    CREATE TABLE IF NOT EXISTS push_keys (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        private_key TEXT NOT NULL,
        public_key TEXT NOT NULL,
        created TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS push_subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
        session_hash TEXT NOT NULL REFERENCES sessions(token_hash) ON DELETE CASCADE,
        endpoint TEXT NOT NULL UNIQUE,
        p256dh TEXT NOT NULL,
        auth TEXT NOT NULL,
        created TEXT NOT NULL,
        last_ok TEXT
    );

    CREATE TABLE IF NOT EXISTS push_prefs (
        player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
        category TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        last_sent TEXT,
        PRIMARY KEY (player_id, category)
    );

    CREATE TABLE IF NOT EXISTS push_queue (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
        category TEXT NOT NULL,
        ref_id INTEGER,
        tries INTEGER NOT NULL DEFAULT 0,
        not_before TEXT,
        created TEXT NOT NULL
    );
"""

_wake = threading.Event()


def _load_zone():
    name = os.environ.get("HABIT_HERO_TZ", "").strip() or "America/Chicago"
    try:
        return ZoneInfo(name)
    except Exception:
        print(f"Time zone {name} not found; quiet hours use this computer's own clock.")
        return None  # astimezone(None) means the system's local time


ZONE = _load_zone()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def available() -> bool:
    return pywebpush is not None


# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _new_pair() -> tuple[str, str]:
    """A fresh (private, public) key pair. On Cloudflare the Worker swaps in its own version."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = _b64(key.private_numbers().private_value.to_bytes(32, "big"))
    public = _b64(key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint))
    return private, public


def keys(conn: sqlite3.Connection) -> sqlite3.Row | None:
    """This server's push key pair, made on first use.

    It lives in its own database table (never in `settings`, which the API
    returns), so every database backup includes it and git never sees it.
    Replacing it would make every device opt in again.
    """
    if not available():
        return None
    row = conn.execute("SELECT * FROM push_keys WHERE id=1").fetchone()
    if row:
        return row
    private, public = _new_pair()
    conn.execute("INSERT INTO push_keys (id, private_key, public_key, created) VALUES (1, ?, ?, ?)",
                 (private, public, _utc_now().isoformat()))
    return conn.execute("SELECT * FROM push_keys WHERE id=1").fetchone()


# ---------------------------------------------------------------------------
# Devices and choices
# ---------------------------------------------------------------------------


def _enabled(conn: sqlite3.Connection, player_id: int, category: str) -> bool:
    row = conn.execute("SELECT enabled FROM push_prefs WHERE player_id=? AND category=?",
                       (player_id, category)).fetchone()
    return bool(row["enabled"]) if row else True


def payload(conn: sqlite3.Connection, player) -> dict:
    """What the Settings page needs. Never includes the private key or device addresses."""
    pair = keys(conn)
    return {
        "available": pair is not None,
        "public_key": pair["public_key"] if pair else None,
        "messages": _enabled(conn, player["id"], "messages"),
        "approvals": _enabled(conn, player["id"], "approvals"),
    }


def _check_endpoint(raw) -> str:
    if not isinstance(raw, str) or len(raw) > 2000:
        raise ValueError("That device can't get alerts.")
    try:
        url = urlparse(raw)
        host, port = (url.hostname or "").lower(), url.port
    except ValueError:
        raise ValueError("That device can't get alerts.")
    known = host in PUSH_HOSTS or host.endswith(PUSH_HOST_SUFFIXES)
    if url.scheme != "https" or not known or port not in (None, 443) or url.username or url.password:
        raise ValueError("This browser uses a push service Habit Hero doesn't know.")
    return raw


def _check_key(raw, size: int) -> str:
    try:
        ok = isinstance(raw, str) and len(raw) < 200 and len(_unb64(raw)) == size
    except ValueError:
        ok = False
    if not ok:
        raise ValueError("That device can't get alerts.")
    return raw


def subscribe(conn: sqlite3.Connection, data: dict, by_player) -> dict:
    """Send this login's alerts to a device. The device follows whoever is logged in on it."""
    if not available():
        raise ValueError("Alerts aren't set up on this server.")
    session = by_player["token_hash"] if "token_hash" in by_player.keys() else None
    if not session:
        raise ValueError("Log in on this device first.")
    endpoint = _check_endpoint(data.get("endpoint"))
    device_keys = data.get("keys") if isinstance(data.get("keys"), dict) else {}
    p256dh, auth = _check_key(device_keys.get("p256dh"), 65), _check_key(device_keys.get("auth"), 16)
    conn.execute(
        """INSERT INTO push_subscriptions (player_id, session_hash, endpoint, p256dh, auth, created)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(endpoint) DO UPDATE SET player_id=excluded.player_id, session_hash=excluded.session_hash,
               p256dh=excluded.p256dh, auth=excluded.auth""",
        (by_player["id"], session, endpoint, p256dh, auth, _utc_now().isoformat()))
    conn.execute(
        """DELETE FROM push_subscriptions WHERE player_id=? AND id NOT IN (
               SELECT id FROM push_subscriptions WHERE player_id=? ORDER BY id DESC LIMIT ?)""",
        (by_player["id"], by_player["id"], MAX_DEVICES))
    return {"subscribed": True}


def unsubscribe(conn: sqlite3.Connection, data: dict, by_player) -> dict:
    conn.execute("DELETE FROM push_subscriptions WHERE endpoint=? AND player_id=?",
                 (str(data.get("endpoint") or ""), by_player["id"]))
    return {"subscribed": False}


def forget_session(conn: sqlite3.Connection, session_hash: str):
    conn.execute("DELETE FROM push_subscriptions WHERE session_hash=?", (session_hash,))


def save_prefs(conn: sqlite3.Connection, data: dict, by_player) -> dict:
    for category in CATEGORIES:
        if category not in data:
            continue
        if not isinstance(data[category], bool):
            raise ValueError("Choose on or off.")
        conn.execute(
            """INSERT INTO push_prefs (player_id, category, enabled) VALUES (?, ?, ?)
               ON CONFLICT(player_id, category) DO UPDATE SET enabled=excluded.enabled""",
            (by_player["id"], category, 1 if data[category] else 0))
        if not data[category]:
            conn.execute("DELETE FROM push_queue WHERE player_id=? AND category=?", (by_player["id"], category))
    return {c: _enabled(conn, by_player["id"], c) for c in CATEGORIES}


# ---------------------------------------------------------------------------
# Quiet hours
# ---------------------------------------------------------------------------


def clean_time(raw) -> str:
    try:
        return datetime.strptime(str(raw).strip(), "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("Quiet hours need a time like 21:00")


def _quiet_setting(conn: sqlite3.Connection) -> tuple[int, int]:
    """Quiet hours as minutes after midnight. The same start and end means no quiet hours."""
    out = []
    for key in ("quiet_start", "quiet_end"):
        row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        try:
            text = clean_time(row["value"] if row else DEFAULT_SETTINGS[key])
        except ValueError:
            text = DEFAULT_SETTINGS[key]
        out.append(int(text[:2]) * 60 + int(text[3:]))
    return out[0], out[1]


def quiet_state(conn: sqlite3.Connection, now: datetime) -> tuple[bool, int]:
    """(is it quiet now, how many seconds a push may wait for a phone that is off).

    The wait stops at the next quiet start, so a phone switched back on at
    midnight doesn't buzz with an alert from the evening.
    """
    start, end = _quiet_setting(conn)
    if start == end:
        return False, MAX_TTL
    local = now.replace(tzinfo=timezone.utc).astimezone(ZONE)
    minute = local.hour * 60 + local.minute
    quiet = start <= minute < end if start < end else (minute >= start or minute < end)
    until = ((start - minute) % 1440) * 60 - local.second
    return quiet, max(MIN_TTL, min(MAX_TTL, until))


# ---------------------------------------------------------------------------
# Queue
# ---------------------------------------------------------------------------


def _queue(conn: sqlite3.Connection, player_ids, category: str, ref_id: int | None):
    if not available():
        return
    for pid in player_ids:
        if category in CATEGORIES and not _enabled(conn, pid, category):
            continue
        if not conn.execute("SELECT 1 FROM push_subscriptions WHERE player_id=?", (pid,)).fetchone():
            continue
        conn.execute("INSERT INTO push_queue (player_id, category, ref_id, created) VALUES (?, ?, ?, ?)",
                     (pid, category, ref_id, _utc_now().isoformat()))
    # The caller holds the database lock, so the worker reads this only after it is saved.
    _wake.set()


def queue_message(conn: sqlite3.Connection, message_id: int, player_ids):
    _queue(conn, player_ids, "messages", message_id)


def queue_approval(conn: sqlite3.Connection, ledger_id: int, gm_ids):
    _queue(conn, gm_ids, "approvals", ledger_id)


def queue_habit_pick(conn: sqlite3.Connection, pick_id: int, gm_ids):
    """A habit request shares the approvals alert; a negative ref_id marks it as one."""
    _queue(conn, gm_ids, "approvals", -pick_id)


def queue_test(conn: sqlite3.Connection, by_player) -> dict:
    if not conn.execute("SELECT 1 FROM push_subscriptions WHERE player_id=?", (by_player["id"],)).fetchone():
        raise ValueError("Turn on alerts on this device first.")
    if not conn.execute("SELECT 1 FROM push_queue WHERE player_id=? AND category='test'", (by_player["id"],)).fetchone():
        _queue(conn, [by_player["id"]], "test", None)
    return {"queued": True}


def _names(names: list[str]) -> str:
    names = list(dict.fromkeys(names))
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _message_alert(conn, player_id: int, rows) -> dict | None:
    """Who wrote, never what. Skips messages already read or deleted."""
    found = []
    for r in rows:
        m = conn.execute(
            """SELECT m.from_player, p.name FROM messages m JOIN players p ON p.id=m.from_player
               WHERE m.id=? AND m.deleted=0
                 AND NOT EXISTS (SELECT 1 FROM message_reads r WHERE r.message_id=m.id AND r.player_id=?)""",
            (r["ref_id"], player_id)).fetchone()
        if m:
            found.append(m)
    if not found:
        return None
    who = _names([m["name"] for m in found])
    senders = {m["from_player"] for m in found}
    return {
        "title": f"New message from {who}" if len(found) == 1 else f"{len(found)} new messages from {who}",
        "body": "Open Habit Hero to read it." if len(found) == 1 else "Open Habit Hero to read them.",
        "tag": f"message-{senders.pop()}" if len(senders) == 1 else "messages",
        "open": "messages",
    }


def _approval_alert(conn, player_id: int, rows) -> dict | None:
    """Skips entries a game master already handled."""
    found = []
    for r in rows:
        entry = conn.execute(
            """SELECT p.name FROM habit_picks k JOIN players p ON p.id=k.player_id
               WHERE k.id=? AND k.status='pending'""", (-r["ref_id"],)).fetchone() if r["ref_id"] < 0 else conn.execute(
            """SELECT p.name FROM ledger l JOIN players p ON p.id=l.player_id
               WHERE l.id=? AND l.pending=1 AND l.undone=0""", (r["ref_id"],)).fetchone()
        if entry:
            found.append(entry["name"])
    if not found:
        return None
    who = _names(found)
    if len(found) == 1:
        title = f"{who} has something waiting for approval"
    elif len(set(found)) == 1:
        title = f"{who} has {len(found)} things waiting for approval"
    else:
        title = f"{who} have {len(found)} things waiting for approval"
    return {"title": title, "body": "Open Habit Hero to take a look.", "tag": "approvals", "open": "gm"}


def _test_alert(conn, player_id: int, rows) -> dict:
    return {"title": "Alerts are working", "body": "Habit Hero can reach this device.", "tag": "test", "open": "settings"}


ALERTS = {"messages": _message_alert, "approvals": _approval_alert, "test": _test_alert}


def due_jobs(conn: sqlite3.Connection, now: datetime) -> list[dict]:
    """Queued alerts that may go out now, one per player and category."""
    groups: dict = {}
    for r in conn.execute("SELECT * FROM push_queue ORDER BY id"):
        groups.setdefault((r["player_id"], r["category"]), []).append(r)
    if not groups:
        return []
    quiet, ttl = quiet_state(conn, now)
    stamp = now.isoformat()
    jobs = []
    for (player_id, category), rows in groups.items():
        if quiet and category != "test":
            continue
        if any(r["not_before"] and r["not_before"] > stamp for r in rows):
            continue
        if category == "approvals":
            # The first alert goes right away; the rest of that hour's go out together.
            last = conn.execute("SELECT last_sent FROM push_prefs WHERE player_id=? AND category=?",
                                (player_id, category)).fetchone()
            if last and last["last_sent"] and now < datetime.fromisoformat(last["last_sent"]) + APPROVAL_BATCH:
                continue
        queue_ids = [r["id"] for r in rows]
        # Only devices whose login still exists.
        devices = conn.execute(
            """SELECT s.* FROM push_subscriptions s JOIN sessions x
               ON x.token_hash=s.session_hash AND x.player_id=s.player_id WHERE s.player_id=?""",
            (player_id,)).fetchall()
        alert = ALERTS[category](conn, player_id, rows) if devices else None
        if not alert:
            _drop(conn, queue_ids)
            continue
        jobs.append({"player_id": player_id, "category": category, "queue_ids": queue_ids, "alert": alert,
                     "ttl": ttl if category != "test" else MIN_TTL, "tries": max(r["tries"] for r in rows),
                     "devices": [dict(d) for d in devices]})
    return jobs


def next_due(conn: sqlite3.Connection, now: datetime) -> datetime | None:
    """When the next queued alert may go out, or None when nothing is queued.

    The home server just looks every WORKER_SECONDS. Cloudflare uses this to
    sleep until there is something to send.
    """
    groups: dict = {}
    for r in conn.execute("SELECT player_id, category, not_before FROM push_queue"):
        groups.setdefault((r["player_id"], r["category"]), []).append(r["not_before"])
    times = []
    for (player_id, category), waits in groups.items():
        when = max([now] + [datetime.fromisoformat(w) for w in waits if w])
        if category == "approvals":
            last = conn.execute("SELECT last_sent FROM push_prefs WHERE player_id=? AND category=?",
                                (player_id, category)).fetchone()
            if last and last["last_sent"]:
                when = max(when, datetime.fromisoformat(last["last_sent"]) + APPROVAL_BATCH)
        if category != "test":
            when = _after_quiet(conn, when)
        times.append(when)
    return min(times) if times else None


def _after_quiet(conn: sqlite3.Connection, when: datetime) -> datetime:
    """`when`, or the end of quiet hours if it falls inside them."""
    if not quiet_state(conn, when)[0]:
        return when
    end = _quiet_setting(conn)[1]
    local = when.replace(tzinfo=timezone.utc).astimezone(ZONE)
    minutes = (end - (local.hour * 60 + local.minute)) % 1440
    return when.replace(second=0, microsecond=0) + timedelta(minutes=minutes)


def _drop(conn: sqlite3.Connection, queue_ids):
    conn.executemany("DELETE FROM push_queue WHERE id=?", [(i,) for i in queue_ids])


def finish_job(conn: sqlite3.Connection, job: dict, results: dict, now: datetime):
    """Record how each device went: 'ok', 'gone' (forget it), 'retry' or 'failed'."""
    for device_id, result in results.items():
        if result == "gone":
            conn.execute("DELETE FROM push_subscriptions WHERE id=?", (device_id,))
        elif result == "ok":
            conn.execute("UPDATE push_subscriptions SET last_ok=? WHERE id=?", (now.isoformat(), device_id))
    outcomes = set(results.values())
    if "ok" not in outcomes and "retry" in outcomes and job["tries"] + 1 < MAX_TRIES:
        later = (now + timedelta(minutes=2 ** job["tries"])).isoformat()
        conn.executemany("UPDATE push_queue SET tries=?, not_before=? WHERE id=?",
                         [(job["tries"] + 1, later, i) for i in job["queue_ids"]])
        return
    _drop(conn, job["queue_ids"])
    if "ok" in outcomes and job["category"] in CATEGORIES:
        conn.execute(
            """INSERT INTO push_prefs (player_id, category, last_sent) SELECT id, ?, ? FROM players WHERE id=?
               ON CONFLICT(player_id, category) DO UPDATE SET last_sent=excluded.last_sent""",
            (job["category"], now.isoformat(), job["player_id"]))


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------

_tokens: dict = {}


def _auth_headers(private_key: str, endpoint: str) -> dict:
    """The signed header that proves alerts come from this server, reused for a few hours."""
    url = urlparse(endpoint)
    aud = f"{url.scheme}://{url.netloc}"
    now = time.time()
    cached = _tokens.get((private_key, aud))
    if not cached or cached[0] < now:
        signed = Vapid.from_string(private_key).sign({"sub": CONTACT, "aud": aud, "exp": int(now) + 2 * TOKEN_SECONDS})
        cached = _tokens[(private_key, aud)] = (now + TOKEN_SECONDS, signed)
    return dict(cached[1])


def send(device: dict, alert: dict, private_key: str, ttl: int) -> str:
    host = urlparse(device["endpoint"]).hostname
    try:
        with requests.Session() as session:
            session.max_redirects = 0  # push services never redirect; don't follow one elsewhere
            pywebpush.webpush(
                {"endpoint": device["endpoint"], "keys": {"p256dh": device["p256dh"], "auth": device["auth"]}},
                data=json.dumps(alert), headers=_auth_headers(private_key, device["endpoint"]),
                ttl=ttl, timeout=SEND_TIMEOUT, requests_session=session)
        return "ok"
    except pywebpush.WebPushException as e:
        status = e.response.status_code if e.response is not None else None
        if status in (404, 410):
            return "gone"
        # The device address is private to its owner, so only the service's name is logged.
        print(f"Push to {host} failed with status {status}")
        return "retry" if status == 429 or (status or 0) >= 500 else "failed"
    except requests.TooManyRedirects:
        return "failed"
    except requests.RequestException as e:
        print(f"Push to {host} failed: {type(e).__name__}")
        return "retry"
    except Exception as e:
        # Such as HABIT_HERO_PUSH_CONTACT not being a mailto: or https: address.
        print(f"Push to {host} failed: {type(e).__name__}: {e}")
        return "failed"


def run_once(connect, lock, now: datetime | None = None, sender=None):
    """Send everything due. The database lock is never held while talking to a push service."""
    now = now or _utc_now()
    with lock, connect() as conn:
        jobs = due_jobs(conn, now)
        private_key = keys(conn)["private_key"] if jobs else None
    for job in jobs:
        results = {d["id"]: (sender or send)(d, job["alert"], private_key, job["ttl"]) for d in job["devices"]}
        with lock, connect() as conn:
            finish_job(conn, job, results, now)


def start_worker(connect, lock) -> threading.Thread | None:
    if not available():
        print("Phone alerts are off: install the packages in requirements.txt to use them.")
        return None

    def loop():
        while True:
            _wake.wait(WORKER_SECONDS)
            _wake.clear()
            try:
                run_once(connect, lock)
            except Exception:
                traceback.print_exc()

    worker = threading.Thread(target=loop, name="push", daemon=True)
    worker.start()
    return worker
