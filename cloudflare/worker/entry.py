"""Habit Hero on Cloudflare. See docs/CLOUDFLARE.md.

- Default: the front door. Checks the family passcode, then hands the request to that family.
- Family: one per family, holding that family's own database and running heroes.py on it.
- Gate: counts wrong passcode guesses.

Static files are served by Cloudflare directly; only /api/ reaches this code.
"""

import json
import random
import secrets
import time
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

import cfcrypto
import cfdb

cfdb.install()
cfcrypto.install()
# Cloudflare refuses to seed dice while it takes its startup snapshot, because every running
# copy would then roll the same. SystemRandom has no seed: each roll is fresh.
_dice, random.Random = random.Random, random.SystemRandom

import heroes  # noqa: E402  (needs the lines above first)

random.Random = _dice

import cfadmin  # noqa: E402
import cfhttp  # noqa: E402
import cfpush  # noqa: E402
import clock  # noqa: E402
import gate  # noqa: E402
import official_art  # noqa: E402
import push  # noqa: E402
from build_info import BUILD_ID, OFFICIAL_PACKS  # noqa: E402
from workers import DurableObject, Response, WorkerEntrypoint  # noqa: E402

heroes._conn = cfdb.connect
heroes.DATA_DIR = "/tmp"  # nothing is kept there: the database is the family's own
cfpush.install()

MAX_BODY = 1_000_000  # the same as heroes.read_body
MAX_ADMIN_BODY = 8_000_000
FAMILY_HEADER = "X-HH-Family"
# Cloudflare limits (and past a point charges for) every row a query looks at. Without these, one
# page load reads the family's whole history dozens of times. A home server doesn't need them.
INDEXES = (
    "CREATE INDEX IF NOT EXISTS cf_ledger_ref ON ledger(kind, ref_id)",
    "CREATE INDEX IF NOT EXISTS cf_ledger_day ON ledger(player_id, log_date)",
    "CREATE INDEX IF NOT EXISTS cf_ledger_stat ON ledger(player_id, stat_point) WHERE stat_point IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS cf_ledger_new ON ledger(created, id)",
)
# A game that was just copied in. The start-up checks wait until someone opens it, because they
# can touch a row, and the copy gets compared with the original first.
COPIED = "copied"
_ready = False


def _setting(env, name: str) -> str:
    value = getattr(env, name, None)
    return value if isinstance(value, str) else ""


def _prepare(env):
    """Once per running copy: things that can't be done while Cloudflare takes its startup snapshot."""
    global _ready
    if _ready:
        return
    zone = ZoneInfo(_setting(env, "HABIT_HERO_TZ") or "America/Chicago")
    clock.ZONE = zone
    cfpush.configure(zone, _setting(env, "HABIT_HERO_PUSH_CONTACT"))
    if OFFICIAL_PACKS:
        import os
        official_art.OFFICIAL_ART_DIR = "/tmp/official_art"
        os.makedirs(official_art.OFFICIAL_ART_DIR, exist_ok=True)
        for name, text in OFFICIAL_PACKS.items():
            with open(os.path.join(official_art.OFFICIAL_ART_DIR, name), "w", encoding="utf-8") as f:
                f.write(text)
    _ready = True


def _json(status: int, body: dict, headers: dict | None = None):
    return Response(json.dumps(body), status=status, headers={"Content-Type": "application/json", **(headers or {})})


async def _body(request, limit: int) -> bytes | None:
    """The request's body, or None if it is too big."""
    if int(request.headers.get("Content-Length") or 0) > limit:
        return None
    raw = await request.bytes()
    return None if len(raw) > limit else bytes(raw)


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        url = urlsplit(request.url)
        if not url.path.startswith("/api/"):
            return await self.env.ASSETS.fetch(request)
        try:
            families = gate.load_families(_setting(self.env, "FAMILIES"))
            secret = gate.check_secret(_setting(self.env, "GATE_SECRET"), "GATE_SECRET")
        except gate.SetupError as e:
            print("Setup problem:", e)
            return _json(500, {"error": "Habit Hero isn't set up yet. See docs/CLOUDFLARE.md."})
        header = request.headers.get

        if url.path.startswith("/api/admin/"):
            return await self._admin(request, url, families, secret)
        if url.path == "/api/gate":
            return await self._passcode(request, families, secret)

        family, extra, drop = gate.family_from_cookie(families, secret, header("Cookie")), {}, ()
        if family and url.path == "/api/setup":
            extra = {"Set-Cookie": gate.set_cookie(gate.cookie_value(families, secret, family))}
        if not family and url.path == "/api/rpg":
            family = gate.family_from_shared_key(families, header)
        if not family and url.path == "/api/payload" and request.method == "GET" and header("X-Screen-Key"):
            # The wall screen. Its key is in the family's own database, so ask each family. Logins are
            # left out, or any made-up key would let a login skip the passcode.
            body = b""
            for name in families:
                response = await self._ask(name, "GET", "/api/payload", request, body, ("authorization", "cookie"))
                if response.status == 200:
                    return response
            family = None
        if not family:
            return _json(401, {"error": "Enter the family passcode.", "passcode": True})

        body = await _body(request, MAX_BODY)
        if body is None:
            return _json(400, {"error": "Request too large"})
        path = url.path + (f"?{url.query}" if url.query else "")
        response = await self._ask(family, request.method, path, request, body, drop)
        for name, value in extra.items():
            response = _with_header(response, name, value)
        return response

    async def _ask(self, family: str, method: str, path: str, request, body: bytes, drop=()):
        headers = [[k, v] for k, v in request.headers.items()
                   if k.lower() not in (*drop, FAMILY_HEADER.lower(), "content-length", "accept-encoding")]
        headers.append([FAMILY_HEADER, family])
        space = self.env.FAMILY
        stub = space.get(space.idFromName(family))
        options = {"method": method, "headers": headers}
        if body and method not in ("GET", "HEAD"):
            options["body"] = body
        return await stub.fetch("https://family" + path, **options)

    async def _guess(self, request, secret: str, right: bool) -> bool:
        who = gate.visitor(request.headers.get("CF-Connecting-IP"), secret)
        space = self.env.GATE
        reply = await space.get(space.idFromName("gate")).fetch(
            "https://gate/", method="POST", body=json.dumps({"who": who, "right": right}))
        return (await reply.json())["allowed"]

    async def _passcode(self, request, families: dict, secret: str):
        if request.method != "POST":
            return _json(405, {"error": "Method not allowed"})
        raw = await _body(request, 2000)
        try:
            passcode = json.loads(raw or b"{}").get("passcode")
        except (ValueError, AttributeError):
            passcode = None
        family = gate.family_from_passcode(families, passcode)
        if not await self._guess(request, secret, family is not None):
            return _json(429, {"error": "Too many wrong tries. Wait 15 minutes and try again."})
        if not family:
            return _json(403, {"error": "That passcode isn't right."})
        return _json(200, {"ok": True}, {"Set-Cookie": gate.set_cookie(gate.cookie_value(families, secret, family))})

    async def _admin(self, request, url, families: dict, secret: str):
        try:
            key = gate.check_secret(_setting(self.env, "ADMIN_KEY"), "ADMIN_KEY")
        except gate.SetupError:
            return _json(404, {"error": "Not found"})  # copying is switched off
        right = gate.same(request.headers.get("X-Admin-Key") or "", key)
        if not right:
            allowed = await self._guess(request, secret, False)
            return _json(403 if allowed else 429, {"error": "Not allowed"})
        family = request.headers.get("X-Admin-Family")
        if family not in families:
            return _json(404, {"error": "No family with that name in FAMILIES"})
        body = await _body(request, MAX_ADMIN_BODY)
        if body is None:
            return _json(400, {"error": "Request too large"})
        path = "/_admin/" + url.path[len("/api/admin/"):] + (f"?{url.query}" if url.query else "")
        return await self._ask(family, request.method, path, request, body)


def _with_header(response, name: str, value: str):
    import js
    changed = js.Response.new(response.body, getattr(response, "js_object", response))
    changed.headers.append(name, value)
    return changed


class Family(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        self.ctx, self.env = ctx, env
        self.conn = cfdb.Connection(ctx.storage.sql)
        self.started = False
        self.stamp = None

    def _run(self, work):
        return cfdb.transaction(self.ctx.storage, self.conn, work)

    def _start(self, copying=False):
        """Bring the database up to date, once per new version rather than each time this wakes."""
        _prepare(self.env)
        if self.started:
            return
        build = self.ctx.storage.kv.get("build")
        if copying and build == COPIED:
            return
        if build != BUILD_ID:
            def work():
                heroes.init_db()
                for sql in INDEXES:
                    self.conn.execute(sql)
                self.ctx.storage.kv.put("build", BUILD_ID)
            self._run(work)
        self.started = True

    async def fetch(self, request):
        url = urlsplit(request.url)
        path = url.path + (f"?{url.query}" if url.query else "")
        family = request.headers.get(FAMILY_HEADER)
        headers = [(k, v) for k, v in request.headers.items() if k.lower() != FAMILY_HEADER.lower()]
        raw = bytes(await request.bytes()) if request.method not in ("GET", "HEAD") else b""
        families = gate.load_families(_setting(self.env, "FAMILIES"))
        self._start(copying=url.path.startswith("/_admin/"))
        if url.path.startswith("/_admin/"):
            return await self._admin(url.path[len("/_admin/"):], dict(parse_qsl(url.query)), raw)

        def work():
            # Shared by every family in this copy of the code, so set it for each request.
            heroes.SHARED_KEY = families[family]["shared_key"]
            return cfhttp.run(request.method, path, headers, raw)

        status, out_headers, data = self._run(work)
        if request.method == "POST":
            await self._plan_alerts()
        return Response(data, status=status, headers=out_headers)

    # ----- alerts

    async def _plan_alerts(self):
        """Wake up when the next queued alert is due. No alerts waiting means no wake-ups."""
        now = push._utc_now()
        due = self._run(lambda: push.next_due(self.conn, now))
        if due is None:
            return
        at = max(due, now).replace(tzinfo=timezone.utc).timestamp() * 1000
        await self.ctx.storage.setAlarm(int(at) + 1000)

    async def alarm(self, alarm_info=None):
        self._start()
        now = push._utc_now()

        def pick():
            jobs = push.due_jobs(self.conn, now)
            return jobs, dict(push.keys(self.conn)) if jobs else None

        jobs, pair = self._run(pick)
        for job in jobs:
            results = {d["id"]: await cfpush.send(d, job["alert"], pair, job["ttl"]) for d in job["devices"]}
            self._run(lambda: push.finish_job(self.conn, job, results, now))
        await self._plan_alerts()

    # ----- copying data in and out

    async def _admin(self, action: str, query: dict, raw: bytes):
        storage = self.ctx.storage
        try:
            if action == "rewind":
                return await self._rewind(json.loads(raw))
            result = self._run(lambda: cfadmin.run(self.conn, action, query, raw))
        except (ValueError, KeyError) as e:
            return _json(400, {"error": str(e)})
        except heroes.sqlite3.Error as e:
            return _json(400, {"error": f"The database refused that: {e}. Nothing was changed."})
        if action == "import/finish":
            storage.kv.put("build", COPIED)
            self.started = False
            await self._plan_alerts()
        # Changes whenever anything is written, so an export can tell if the game moved under it.
        self.stamp = self.stamp or secrets.token_hex(8)
        writes = self.conn.execute("SELECT total_changes() c").fetchone()["c"]
        return _json(200, {**result, "stamp": f"{self.stamp}-{writes}"})

    async def _rewind(self, body: dict):
        """Put the whole database back to how it was at a time in the last 30 days."""
        storage = self.ctx.storage
        bookmark, at = body.get("bookmark"), None
        if not bookmark:
            when = datetime.fromisoformat(body["to"])
            if when.tzinfo is None:
                when = when.replace(tzinfo=clock.ZONE)
            if not 0 < time.time() - when.timestamp() < 30 * 86400:
                raise ValueError("Pick a time in the last 30 days")
            at = int(when.timestamp() * 1000)
        try:
            undo = await storage.onNextSessionRestoreBookmark(bookmark or await storage.getBookmarkForTime(at))
        except Exception as e:
            raise ValueError(f"Cloudflare could not rewind, and nothing was changed: {str(e).strip().splitlines()[-1]}") from e
        import js
        from pyodide.ffi import create_once_callable
        js.setTimeout(create_once_callable(lambda: self.ctx.abort("Rewinding")), 1000)  # after this answer is sent
        return _json(200, {"undo": str(undo)})


class Gate(DurableObject):
    def __init__(self, ctx, env):
        super().__init__(ctx, env)
        self.ctx = ctx
        self.conn = cfdb.Connection(ctx.storage.sql)
        self.conn.execute(gate.SCHEMA)

    async def fetch(self, request):
        data = await request.json()
        allowed = cfdb.transaction(self.ctx.storage, self.conn,
                                   lambda: gate.attempt(self.conn, data["who"], bool(data["right"]), time.time()))
        return _json(200, {"allowed": allowed})
