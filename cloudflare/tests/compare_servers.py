#!/usr/bin/env python3
"""Send the same requests to the normal server and a local Worker, and compare every answer.

    python cloudflare/build.py cloudflare/tests/test_entry.py cloudflare/tests/dice.py
    cd cloudflare && pywrangler dev build/src/test_entry.py --port 8794 --var PUSH_SINK:http://127.0.0.1:8795/
    python cloudflare/tests/compare_servers.py http://127.0.0.1:8794 --family compare1

The family must be listed in cloudflare/.dev.vars and still be empty. The normal server runs
inside this script with a throwaway database. At the end every table is compared too.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import timedelta
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "cloudflare" / "tests"), str(ROOT / "cloudflare")]
SHARED = ""  # the family's own shared key, read from .dev.vars
os.environ["HABIT_HERO_DATA_DIR"] = tempfile.mkdtemp(prefix="habithero_compare_")

import dice  # noqa: E402
import heroes  # noqa: E402
import data_tool  # noqa: E402

STAMP = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(\.\d+)?")
PRIVATE = {"token", "screen_key", "public_key", "now", "token_hash", "session_hash", "pin_hash", "password_hash",
           "private_key"}


def mask(value, key=""):
    if key in PRIVATE:
        return bool(value)
    if isinstance(value, dict):
        return {k: mask(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return STAMP.sub("<time>", value) if isinstance(value, str) else value


def tidy(out):
    """Leave out what differs for good reason: made-up keys, and Python's own "not found" page."""
    if isinstance(out, str) and "Error response" in out:
        return "not found page"
    return mask(out)


def differences(a, b, at=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                yield f"{at}.{k} only on {'worker' if k not in a else 'server'}"
            else:
                yield from differences(a[k], b[k], f"{at}.{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from differences(x, y, f"{at}[{i}]")
    elif a != b or isinstance(a, bool) != isinstance(b, bool):
        yield f"{at}: server {str(a)[:120]!r}, worker {str(b)[:120]!r}"


class Site:
    def __init__(self, base, extra=None):
        parts = urlsplit(base)
        self.conn = HTTPConnection(parts.hostname, parts.port, timeout=60)
        self.extra, self.tokens = extra or {}, {}

    def send(self, method, path, body, who, headers):
        h = {"Content-Type": "application/json", **self.extra, **(headers or {})}
        if who:
            h["Authorization"] = "Bearer " + self.tokens.get(who, "wrong")
        data = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
        self.conn.request(method, path, data, h)
        r = self.conn.getresponse()
        raw = r.read()
        try:
            out = json.loads(raw)
        except ValueError:
            out = raw.decode("utf-8", "replace")
        cookie = r.getheader("Set-Cookie") or ""
        kept = {"type": r.getheader("Content-Type"),
                "cookie": re.sub(r"=[^;]+", "=x", cookie.split("; Secure")[0], count=1) if "habithero_token" in cookie else ""}
        return r.status, out, kept


class Compare:
    def __init__(self, server, worker):
        self.sites, self.count, self.bad = (server, worker), 0, 0

    def __call__(self, method, path, body=None, who="gm", headers=None, expect=None, login=None):
        got = [s.send(method, path, body, who, headers) for s in self.sites]
        self.count += 1
        if login:
            for site, (_, out, _) in zip(self.sites, got):
                site.tokens[login] = out["token"]
        found = list(differences({"status": got[0][0], "body": tidy(got[0][1]), "headers": got[0][2]},
                                 {"status": got[1][0], "body": tidy(got[1][1]), "headers": got[1][2]}))
        if expect and got[0][0] != expect:
            found.append(f"script problem: expected {expect}, normal server said {got[0][0]} {str(got[0][1])[:200]}")
        if os.environ.get("SHOW"):
            print(f"  {got[0][0]} {method} {path} {who} {str(got[0][1])[:110] if got[0][0] != 200 else str()}")
        if found:
            self.bad += 1
            print(f"DIFFERENT {method} {path} {str(body)[:100]} as {who}")
            for line in found[:6]:
                print("   ", line)
        return got[0][1]


def story(do):
    """A made-up family uses every part of the game."""
    day = heroes.clock.today()
    iso = lambda back: (day - timedelta(days=back)).isoformat()  # noqa: E731
    P = lambda path, body=None, who="gm", ok=200, **kw: do("POST", "/api" + path, body or {}, who, expect=ok, **kw)  # noqa: E731
    G = lambda path, who="gm", ok=200, **kw: do("GET", "/api" + path, None, who, expect=ok, **kw)  # noqa: E731

    G("/setup", None)
    G("/payload", None, 401)
    P("/quest", {"title": "x"}, None, 401)
    P("/players", {"name": "Ada", "pin": "4321", "party_name": "Testers", "starter_pack": True, "color": "#76d4f9"}, None, login="gm")
    G("/setup", None)
    first = G("/payload")
    party = first["me"]["party_id"]
    kid = P("/players", {"name": "Bo", "pin": "1111", "is_kid": True, "party_id": party})["id"]
    cy = P("/players", {"name": "Cy \u2728 \u00e9", "pin": "2222", "is_kid": True, "party_id": party})["id"]
    P("/login", {"name": "bo", "pin": "0000"}, None, 401)
    P("/login", {"name": "bo", "pin": "1111"}, None, login="kid")
    P("/login", {"name": "Cy \u2728 \u00e9", "pin": "2222"}, None, login="cy")
    for _ in range(5):
        P("/login", {"name": "nobody", "pin": "0000"}, None, 401)
    P("/login", {"name": "nobody", "pin": "0000"}, None, 429)
    P("/parties", {"name": "Second"})
    P("/parties", {"name": "Second"}, ok=400)
    for path in ("/players", "/parties", "/me", "/rpg"):
        G(path)
        G(path, "kid")
        G(path, None, 401)
    P("/character", {"cls": "Wizard", "color": "#f976e4", "look": {"hair": "#112233"}}, "kid")

    me = first["me"]["id"]
    quest = P("/quest", {"title": "Dishes; it's \"fun\"?", "diff": "hard", "stat": "DEX", "party_id": party, "assigned_to": [kid], "repeats": 3})
    for back in (0, 1, 2):
        done = P("/quest/done", {"quest_id": quest["id"], "player_id": kid, "date": iso(back)}, "kid")
    P("/quest/done", {"quest_id": quest["id"], "player_id": kid, "date": iso(400)}, "kid", 400)
    bounty = P("/quest", {"title": "Rake", "diff": "epic", "party_id": party, "reopen_days": 3})
    P("/quest/done", {"quest_id": bounty["id"], "player_id": cy}, "cy")
    P("/quest/reopen", {"quest_id": bounty["id"]})
    P("/quest/hide", {"quest_id": bounty["id"], "hidden": True})
    template = P("/quest", {"title": "Mow", "template": True, "party_id": party})
    P("/quest/bounty", {"quest_id": template["id"]})
    P("/quest/delete", {"quest_id": template["id"]})
    waiting = G("/payload")["pending"]
    assert len(waiting) >= 3, waiting
    P("/approve", {"ledger_id": waiting[0]["ledger_id"]})
    P("/approve", {"ledger_id": waiting[1]["ledger_id"]})
    P("/reject", {"ledger_id": waiting[2]["ledger_id"]})
    P("/undo", {"ledger_id": waiting[0]["ledger_id"]})
    P("/quest/undo", {"done_id": waiting[1]["ledger_id"]}, "gm", None)
    P("/settings", {"quiet_start": "22:00", "quiet_end": "06:30", "kid_approval": False, "game_plays_per_day": 4, "backlog_days": 14})
    for back in (1, 2):
        P("/quest/done", {"quest_id": quest["id"], "player_id": kid, "date": iso(back)}, "kid", None)

    habit = P("/habit", {"title": "Floss", "stat": "CON", "week_aim": 2, "assigned_to": [], "trophy_enabled": True, "trophy_title": "Floss boss"})
    for back in range(12):
        for who, pid in (("gm", me), ("kid", kid), ("cy", cy)):
            P("/habit/tick", {"habit_id": habit["id"], "player_id": pid, "date": iso(back)}, who)
    P("/habit/tick", {"habit_id": habit["id"], "player_id": kid}, "kid", None)
    amount = P("/habit", {"title": "Reading", "stat": "INT", "week_aim": 5, "count_mode": "amount", "unit": "minutes", "target": 60, "assigned_to": []})
    P("/habit/log", {"habit_id": amount["id"], "player_id": kid, "amount": 45, "what": "Walk"}, "kid")
    P("/habit/log", {"habit_id": amount["id"], "player_id": kid, "amount": 200, "date": iso(1)}, "kid")
    extra = P("/habit", {"title": "Stretch", "template": True, "stat": "CON", "diff": "medium"})
    ideas = G("/payload", "kid")["habit_ideas"]
    assert ideas
    for ok in ("notyet", "ok"):
        P("/habit/pick", {"habit_id": ideas[0]["id"]}, "kid")
        wish = G("/payload")["habit_requests"]
        P(f"/habit/pick/{ok}", {"pick_id": wish[0]["id"]})
    P("/habit/pick", {"habit_id": ideas[1]["id"]}, "cy")
    P("/habit/pick/cancel", {}, "cy")
    P("/habit/delete", {"habit_id": extra["id"]})
    for size in ("big", "legendary"):
        goal = P("/goal", {"title": f"Read {size}", "size": size, "stat": "INT", "player_id": kid}, "kid")
        P("/goal/ok", {"goal_id": goal["id"]}, "gm", None)
        for step in (50, 50):
            P("/goal/progress", {"goal_id": goal["id"], "amount": step}, "kid", None)
        P("/goal/ok", {"goal_id": goal["id"]}, "gm", None)
    P("/goal/delete", {"goal_id": goal["id"]}, "gm", None)
    P("/fit/target", {"player_id": kid, "minutes": 100, "target": 100})
    fit = P("/fit/log", {"player_id": kid, "minutes": 90, "kind": "Bike"}, "kid")
    P("/fit/undo", {"done_id": fit.get("ledger_id") or fit.get("id"), "log_id": fit.get("ledger_id") or fit.get("id")}, "kid", None)
    P("/bonus", {"player_id": kid, "xp": 2500, "gold": 900, "reason": "party", "stat_point": "WIS"})
    P("/bonus", {"player_id": me, "xp": 9000, "gold": 900, "reason": "x"})
    reward = P("/reward", {"title": "Movie", "price": 20, "party_id": party})
    for ok in ("approve", "deny"):
        P("/reward/redeem", {"reward_id": reward["id"], "player_id": kid}, "kid")
        P(f"/reward/{ok}", {"ledger_id": G("/payload")["ledger"][0]["id"]}, "gm", None)
    P("/reward/redeem", {"reward_id": reward["id"], "player_id": cy}, "cy", None)
    P("/reward/delete", {"reward_id": reward["id"]})
    said = P("/quote", {"text": "Be kind", "author": "Me"})
    P("/quote/delete", {"id": said["id"]})
    note = P("/message", {"body": "hi \u2728 there"}, "kid")
    P("/message", {"body": "secret", "to_player": kid})
    P("/message", {"body": "x" * 500}, "gm", 400)
    P("/messages/read", {}, "kid")
    P("/message/delete", {"id": note["id"]}, "kid", None)

    pixels = "\n".join(["m" * 24] * 24)
    lute = P("/items", {"name": "Lute", "slot": "weapon", "rarity": "rare", "color": "#112233", "accent": "#445566", "pixels": json.dumps(["m" * 24] * 24)}, "kid", None)
    lute = P("/items", {"name": "Lute", "slot": "weapon", "rarity": "rare", "color": "#112233", "accent": "#445566", "pixels": [[x, y, "m"] for x in range(8) for y in range(8)]}, "kid", None)
    P("/items", {"name": "Lute", "slot": "weapon", "color": "#112233", "pixels": pixels}, "kid", None)
    now = G("/payload")
    for item in now["custom_items"][:3]:
        key = item.get("key") or f"custom:{item['id']}"
        P("/items/give", {"item_key": key, "player_id": kid})
        P("/items/add", {"item_key": key}, "gm", None)
    for item in now["armory"][:3]:
        P("/armory/buy", {"armory_id": item["id"], "player_id": kid}, "kid", None)
    P("/armory", {"title": "Bread", "price": 3}, "gm", None)
    bag = [i for i in G("/payload", "kid")["inventory"] if i["player_id"] == kid]
    assert bag
    for item in bag:
        P("/equip", {"inventory_id": item["id"], "equip": True}, "kid", None)
    P("/equip", {"inventory_id": bag[0]["id"], "equip": False}, "kid", None)
    P("/items/break", {"inventory_id": bag[0]["id"]}, "kid", None)
    P("/items/break", {"inventory_id": bag[-1]["id"]}, "kid", None)
    pets = [p for p in G("/payload", "kid")["pets"] if p["player_id"] == kid]
    assert pets
    for pet in pets[:4]:
        for step in ("active", "feed", "feed", "play", "brush", "practice", "shimmer", "rename"):
            P(f"/pet/{step}", {"pet_id": pet["id"], "name": "Pip", "trick": heroes.petrules.TRICK_ORDER[0]}, "kid", None)
    P("/pet/drawing", {"image": "data:image/png;base64,iVBORw0KGgo=", "name": "Doodle", "player_id": kid}, "kid", 403)
    P("/settings", {"pet_drawings": True, "backlog_days": 14})
    P("/pet/drawing", {"image": "data:image/png;base64,iVBORw0KGgo=", "name": "Doodle", "line": now["pet_lines"][0]["id"] if isinstance(now["pet_lines"], list) else sorted(now["pet_lines"])[0], "player_id": kid}, "gm", None)
    for thing in now["furniture"][:4]:
        P("/furniture/buy", {"furniture_id": thing["id"], "player_id": kid}, "kid", None)
    owned = [f for f in G("/payload", "kid")["player_furniture"] if f["player_id"] == kid]
    assert owned
    for i, thing in enumerate(owned[:6]):
        P("/room/place", {"owned_id": thing["id"], "x": i, "y": 3}, "kid", None)
    P("/room/remove", {"owned_id": owned[0]["id"]}, "kid", None)
    P("/room/colors", {"player_id": kid, "wallpaper": "#76d4f9", "floor": "#8f5a2f"}, "kid", None)
    for game in [g["id"] for g in now["games"]["list"]] + ["nope"]:
        for score in (0, 12, 100000, "x", 2.5, 3, 4, 5, 6):
            P("/game/play", {"game": game, "score": score}, "kid", None)
    P("/chapter", {"title": "Off", "scene": "x"}, "gm", 400)
    P("/settings", {"campaign_on": True})
    links = [{"kind": "quest", "id": quest["id"], "line": "Save the silver \u2728"}, {"kind": "habit", "id": habit["id"]}]
    chapter = P("/chapter", {"title": "The bridge", "scene": "It is blocked.", "next_scene": "It lowers.", "goal": 2, "links": links})
    P("/chapter", {"title": "Two", "scene": "x", "links": links}, "gm", 400)
    said = P("/chapter/act", {"chapter_id": chapter["id"], "body": "I bow \u2728"}, "kid")
    P("/chapter/act", {"chapter_id": chapter["id"], "body": "I bow too", "reply_to": said["id"]}, "cy")
    oops = P("/chapter/act", {"chapter_id": chapter["id"], "body": "Oops"}, "cy")
    P("/chapter/unact", {"action_id": oops["id"]}, "cy")
    G("/payload", "kid")
    P("/chapter/end", {"chapter_id": chapter["id"], "ending": "They cross."})
    G("/storybook", "kid")
    P("/boss/skip", {}, "kid", 403)
    P("/boss/skip", {}, "gm", None)
    P("/starter-pack")

    # The family dashboard's page fails on the normal server too while any goal exists, so clear them.
    for g in G("/payload")["goals"]:
        P("/goal/delete", {"goal_id": g["id"]})

    # The kitchen TV and the family dashboard.
    keys = [s.send("GET", "/api/payload", None, "gm", None)[1]["screen_key"] for s in do.sites]
    dash = {"X-Habit-Hero-Key": SHARED, "X-Dashboard-Parent": "true", "X-Dashboard-Actor": "Ada"}
    views = [s.send("GET", "/api/payload", None, None, {"X-Screen-Key": k}) for s, k in zip(do.sites, keys)]
    for line in list(differences(mask(list(views[0])), mask(list(views[1]))))[:6]:
        do.bad += 1
        print("DIFFERENT wall screen", line)
    assert views[0][0] == 200, views[0]
    G("/rpg", None, 200, headers=dash)
    for body in ({"op": "party_for_kiosk"}, {"op": "quest_done", "id": quest["id"], "who": "Bo", "person": "Bo", "target": "Bo"},
                 {"op": "bonus", "who": "Bo", "person": "Bo", "xp": 5, "gold": 1, "note": "n"}, {"op": "nope"},
                 {"op": "fit_log", "who": "Bo", "person": "Bo", "minutes": 20, "kind": "Walk", "target": "Bo"},
                 {"op": "habit_tick", "who": "Bo", "person": "Bo", "habit_id": habit["id"], "id": habit["id"]}):
        do("POST", "/api/rpg", body, None, headers=dash)

    for who in ("gm", "kid", "cy"):
        for path in ("/payload", "/rpg", "/players", "/parties", "/me"):
            do("GET", "/api" + path, None, who)
    P("/logout", {}, "kid")
    G("/me", "kid", 401)


def odd_requests(do, half):
    """Every route with missing, wrong and made-up values. Two halves, so they can run side by side."""
    first = do("POST", "/api/players", {"name": "Ada", "pin": "4321", "party_name": "Testers", "starter_pack": True}, None, login="gm")
    do("POST", "/api/players", {"name": "Bo", "pin": "1111", "is_kid": True, "party_id": first["player"]["party_id"]})
    do("POST", "/api/login", {"name": "Bo", "pin": "1111"}, None, login="kid")
    do("POST", "/api/players", {"name": "Cy", "pin": "1111", "is_kid": True, "party_id": first["player"]["party_id"]})
    source = (ROOT / "heroes.py").read_text(encoding="utf-8")
    routes = sorted(set(re.findall(r'if path == "(/api/[a-z/-]+)"', source)) - {"/api/login", "/api/logout"})
    ops = sorted(set(re.findall(r'op == "([a-z_]+)"', source)))
    ids = sorted(set(re.findall(r'"(\w*_?id)"', source)))
    every = lambda v: {k: v for k in ids}  # noqa: E731
    bodies = ({}, {**every(1), "player_id": 2}, every(999999), every("x"), {**every(3), "title": "T" * 300, "name": "N", "player_id": 2})
    for body in bodies[:2] if half == 1 else bodies[2:]:
        for who in ("kid", "gm"):
            for route in routes:
                if route != "/api/player/delete":
                    do("POST", route, body, who)
            for op in ops:
                do("POST", "/api/rpg", {**body, "op": op}, who)
    for route in ("/api/nothing", "/api/", "/api/heroes.py"):
        do("GET", route)
        do("POST", route, {})
    do("POST", "/api/quest", b"{not json")
    do("POST", "/api/quest", b"[1]")
    do("POST", "/api/player/delete", {"id": 3}, "gm")
    for who in ("gm", "kid"):
        for path in ("/payload", "/rpg", "/players", "/parties", "/me"):
            do("GET", "/api" + path, None, who)


def _print():
    import traceback
    return traceback.format_exc()


def main():
    a = argparse.ArgumentParser()
    a.add_argument("worker")
    a.add_argument("--family", required=True)
    a.add_argument("--part", choices=("story", "odd1", "odd2"), default="story")
    args = a.parse_args()
    vars_ = dict(line.split("=", 1) for line in (ROOT / "cloudflare" / ".dev.vars").read_text().splitlines() if "=" in line)
    entry = json.loads(vars_["FAMILIES"].strip("'"))[args.family]

    global SHARED
    SHARED = entry["shared_key"]
    heroes.LOOT_RNG = dice.Dice()
    heroes.SHARED_KEY = SHARED
    heroes.init_db()
    server = heroes.ThreadingHTTPServer(("127.0.0.1", 0), heroes.Handler)
    heroes.Handler.log_message = lambda *_: None
    heroes.Handler.log_error = lambda *_: None
    heroes.traceback.print_exc = lambda *_: None if not os.environ.get("SHOW") else sys.stderr.write(_print())
    heroes.print = lambda *_: None
    threading.Thread(target=server.serve_forever, daemon=True).start()

    request = urllib.request.Request(args.worker + "/api/gate", json.dumps({"passcode": entry["passcode"]}).encode(), method="POST")
    with urllib.request.urlopen(request) as r:
        cookie = r.headers["Set-Cookie"].split(";")[0]
    do = Compare(Site(f"http://127.0.0.1:{server.server_port}"), Site(args.worker, {"Cookie": cookie}))
    if args.part == "story":
        story(do)
    else:
        odd_requests(do, int(args.part[-1]))
    print(f"{args.part}: {do.count} requests, {do.bad} different")

    remote = data_tool.Remote(args.worker, args.family, vars_["ADMIN_KEY"]).download()
    with heroes._conn() as conn:
        local = data_tool.read_sqlite(conn)
    bad_tables = 0
    for name in sorted(set(local["tables"]) | set(remote["tables"])):
        x, y = local["tables"].get(name), remote["tables"].get(name)
        found = list(differences(mask(data_tool.by_id(x)), mask(data_tool.by_id(y)))) if x and y else ["missing on one side"]
        if name == "settings":  # the wall screen's key is random
            found = [f for f in found if x["rows"][int(f.split(".")[1]) - 1][1] != "screen_key"]
        if found:
            bad_tables += 1
            print("DIFFERENT TABLE", name, found[:4])
    rows = sum(len(t["rows"]) for t in local["tables"].values())
    print(f"{len(local['tables'])} tables with {rows} rows, {bad_tables} different")
    return 1 if do.bad or bad_tables else 0


if __name__ == "__main__":
    sys.exit(main())
