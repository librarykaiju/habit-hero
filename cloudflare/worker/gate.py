"""The family passcode: which family a request belongs to, before any game code runs.

The FAMILIES secret maps each family to its passcode (and, if it has a family
dashboard, that dashboard's shared key):

    {"home": {"passcode": "at least 8 characters", "shared_key": "optional, 24+ characters"}}

Only names listed there ever reach a database.
"""

import hashlib
import hmac
import ipaddress
import json
import re

COOKIE = "habithero_family"
COOKIE_DAYS = 400  # the longest browsers allow; renewed each time the app opens
MIN_PASSCODE = 8
MIN_KEY = 24
MAX_WRONG = 10
WINDOW = 15 * 60
NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


class SetupError(Exception):
    """The Worker's secrets are missing or unsafe. The message never contains a secret."""


def same(a: str, b: str) -> bool:
    return hmac.compare_digest(str(a).encode("utf-8", "replace"), str(b).encode("utf-8", "replace"))


def load_families(raw: str | None) -> dict:
    try:
        data = json.loads(raw or "")
    except ValueError:
        raise SetupError("FAMILIES is missing or isn't valid JSON")
    if not isinstance(data, dict) or not data:
        raise SetupError("FAMILIES needs at least one family")
    out, passcodes, keys = {}, set(), set()
    for name, entry in data.items():
        if isinstance(entry, str):
            entry = {"passcode": entry}
        if not NAME.match(name):
            raise SetupError("Family names use small letters, numbers and dashes")
        passcode = entry.get("passcode") if isinstance(entry, dict) else None
        if not isinstance(passcode, str) or len(passcode.strip()) < MIN_PASSCODE:
            raise SetupError(f"The passcode for {name} needs at least {MIN_PASSCODE} characters")
        passcode, shared = passcode.strip(), entry.get("shared_key") or ""
        if passcode in passcodes:
            raise SetupError("Two families have the same passcode")
        if shared and (not isinstance(shared, str) or len(shared) < MIN_KEY or shared in keys):
            raise SetupError(f"The shared key for {name} needs at least {MIN_KEY} characters and must be its own")
        passcodes.add(passcode)
        keys.add(shared)
        out[name] = {"passcode": passcode, "shared_key": shared}
    return out


def check_secret(value: str | None, name: str) -> str:
    if not value or len(value) < MIN_KEY:
        raise SetupError(f"{name} is missing or shorter than {MIN_KEY} characters")
    return value


def cookie_value(families: dict, secret: str, family: str) -> str:
    """Made from the passcode, so a new passcode signs every device out."""
    text = f"family-cookie\0{family}\0{families[family]['passcode']}"
    return f"{family}.{hmac.new(secret.encode(), text.encode(), hashlib.sha256).hexdigest()}"


def set_cookie(value: str) -> str:
    return f"{COOKIE}={value}; Path=/; Max-Age={COOKIE_DAYS * 86400}; HttpOnly; Secure; SameSite=Lax"


def family_from_cookie(families: dict, secret: str, header: str | None) -> str | None:
    for part in (header or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name != COOKIE:
            continue
        family = value.partition(".")[0]
        if family in families and same(value, cookie_value(families, secret, family)):
            return family
    return None


def family_from_passcode(families: dict, passcode) -> str | None:
    if not isinstance(passcode, str):
        return None
    found = None
    for family, entry in families.items():  # always look at all of them
        if same(passcode.strip(), entry["passcode"]):
            found = family
    return found


def family_from_shared_key(families: dict, get_header) -> str | None:
    """The family dashboard's key, in any of the places heroes.py accepts it."""
    auth = get_header("Authorization") or ""
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    token = token or get_header("X-Habit-Hero-Key") or get_header("X-Dashboard-Key") or ""
    found = None
    for family, entry in families.items():
        if token and entry["shared_key"] and same(token, entry["shared_key"]):
            found = family
    return found


def visitor(ip: str | None, secret: str) -> str:
    """Who is guessing, without storing the address. IPv6 homes own a whole /64, so that counts as one."""
    try:
        addr = ipaddress.ip_address(ip or "")
        text = str(ipaddress.ip_network(f"{addr}/64", strict=False)) if addr.version == 6 else str(addr)
    except ValueError:
        text = "unknown"
    return hmac.new(secret.encode(), f"visitor\0{text}".encode(), hashlib.sha256).hexdigest()


SCHEMA = "CREATE TABLE IF NOT EXISTS guesses (who TEXT PRIMARY KEY, wrong INTEGER NOT NULL, since REAL NOT NULL)"


def attempt(conn, who: str, right: bool, now: float) -> bool:
    """Count a guess. False means this visitor has to wait, even with the right passcode."""
    conn.execute("DELETE FROM guesses WHERE since<?", (float(now - WINDOW),))
    row = conn.execute("SELECT wrong FROM guesses WHERE who=?", (who,)).fetchone()
    if row and row["wrong"] >= MAX_WRONG:
        return False
    if not right:
        conn.execute("INSERT INTO guesses (who, wrong, since) VALUES (?, 1, ?) "
                     "ON CONFLICT(who) DO UPDATE SET wrong=wrong+1", (who, float(now)))
    return True
