# Hooking a family dashboard up to Habit Hero

Habit Hero can stand in for the RPG part of the family dashboard
(`family.py`). The dashboard keeps its quest screens, but its `/api/rpg`
GET and POST are passed through to Habit Hero, which owns the data. The
dashboard's front end does not change.

## 1. Pick a shared key

Generate a long random key and give it to both apps:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

- Habit Hero: `HABIT_HERO_SHARED_KEY=<key>` in its `.env`.
- Dashboard: `HABIT_HERO_URL=http://<habit-hero-host>:8097` and
  `HABIT_HERO_KEY=<key>` in its `.env`.

Without the key, Habit Hero ignores the dashboard headers and requires a
normal login.

## 2. Import the dashboard's data once

```bash
python import_dashboard.py /path/to/family.db /path/to/settings.json
```

Run it against a copy first, then check every hero's XP, gold and level in
Habit Hero before switching. Level-up chests and eggs are filled in for
every imported hero the next time Habit Hero starts.

## 3. Add the proxy to `family.py`

Put this near the top of `family.py`:

```python
import urllib.request, urllib.error

HABIT_HERO_URL = os.environ.get("HABIT_HERO_URL", "").rstrip("/")
HABIT_HERO_KEY = os.environ.get("HABIT_HERO_KEY", "")


def habit_hero_rpg(method, body=None, parent=False, actor=""):
    """Forward an /api/rpg call to Habit Hero. Returns (status, bytes)."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(HABIT_HERO_URL + "/api/rpg", data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Authorization", "Bearer " + HABIT_HERO_KEY)
    if parent:
        req.add_header("X-Dashboard-Parent", "true")
    if actor:
        req.add_header("X-Dashboard-Actor", actor)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
```

Then, at the start of the existing `/api/rpg` GET and POST branches of the
request handler, hand the request over when the proxy is configured:

```python
if HABIT_HERO_URL and HABIT_HERO_KEY:
    parent = <True when this request carries a valid parent unlock token>
    status, raw = habit_hero_rpg(self.command, body if self.command == "POST" else None,
                                 parent=parent, actor=(body or {}).get("by", ""))
    self.send_response(status)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(raw)))
    self.end_headers()
    self.wfile.write(raw)
    return
```

The kitchen Party panel uses `op: "party_for_kiosk"` on the same endpoint,
so it is covered too.

## What Habit Hero does with these requests

- Every `op` the dashboard sends (`quest_done`, `quest_undo`, `approve`,
  `reject`, `bonus`, `quest_save`, `quest_delete`, `reward_save`,
  `reward_delete`, `redeem`, `redeem_ok`, `redeem_deny`, `char_save`,
  `goal_propose`, `goal_save`, `goal_decline`, `goal_progress`, `goal_ok`,
  `goal_notyet`, `goal_delete`, `habit_save`, `habit_delete`, `habit_tick`,
  `fit_log`, `fit_undo`, `fit_target`, `party_for_kiosk`) is translated to
  Habit Hero's own actions. See `dashboard_compat.py`.
- People are matched by name (`by`, `person`), case-insensitively. A name
  Habit Hero doesn't know is refused, so import first.
- With the parent unlock, the dashboard acts as a game master. The entry's
  "by" is recorded as `Mom (dashboard)` when the dashboard names a game
  master, otherwise `dashboard`.
- Responses come back in the dashboard's own `/api/rpg` payload shape.

## Switching back

Remove `HABIT_HERO_URL` from the dashboard's `.env` and restart it. Its own
RPG tables were never touched, but anything logged while the proxy was on
lives only in Habit Hero.
