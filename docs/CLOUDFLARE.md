# Running Habit Hero on Cloudflare

Habit Hero can run on Cloudflare instead of a computer at home. It is the same
game: `cloudflare/build.py` copies the same Python files the home server runs, and
the `cloudflare/` folder only holds what Cloudflare does differently. Running it at
home with Python or Docker doesn't use that folder at all.

- A small Worker answers `/api/`. Cloudflare serves the pages and pictures itself.
- Each family has its own database (a SQLite Durable Object). Families never share one.
- Before anything else, each device enters the **family passcode** once. Players then
  log in with their name and PIN as usual.

## What it costs

The **free plan is enough for a trial**, and maybe for a family that only uses phones.
**With a wall screen that stays on, expect to need the Workers Paid plan, $5 a month,
as your history grows.**

The limit that matters is database rows read: 5 million a day on the free plan. One
page load reads about 2,000 rows for a family of four in its first weeks, and about
11,000 after two months of heavy play. A wall screen refreshes every minute, so left on
all day it goes from about 3 million rows a day to 15 million. Past the limit, the app stops working
until the next day (midnight UTC). Nothing is lost.

The paid plan includes 25 billion rows a month, far more than one family uses. Check
[Cloudflare's prices](https://developers.cloudflare.com/durable-objects/platform/pricing/)
before you sign up.

## Set it up

You need Python 3.12 or newer, [uv](https://docs.astral.sh/uv/), Node.js and a
Cloudflare account. Run everything from the `cloudflare` folder:

```bash
cd cloudflare
uv sync
uv run pywrangler login
```

If Windows says an Application Control policy blocked `pywrangler`, that is Smart
App Control refusing a program made a moment ago on your PC. Deploy from another
computer (or Linux under WSL) rather than turning it off: once off, it may not be
possible to turn it back on without resetting Windows.

### Try it first

Deploy under another name, so the trial has its own address, database and secrets:

```bash
python build.py
uv run pywrangler deploy --name habit-hero-trial
```

It prints an address ending in `workers.dev`. It answers "isn't set up yet" until
it has its secrets. For the first minute or so after a deploy or a new secret, some
requests may still get the old answer or an error. Wait and try again. Add `--name habit-hero-trial` to every `pywrangler` command
that is meant for the trial. Delete it when you are done:
`uv run pywrangler delete --name habit-hero-trial`. That deletes its data too.

### Secrets

Each command asks for the value, so it never lands in a file or your command history:

```bash
uv run pywrangler secret put FAMILIES
uv run pywrangler secret put GATE_SECRET
uv run pywrangler secret put ADMIN_KEY
```

| Secret | What it is |
|---|---|
| `FAMILIES` | Each family's name and passcode, on one line: `{"home": {"passcode": "..."}}` |
| `GATE_SECRET` | A long random value that signs the passcode cookie |
| `ADMIN_KEY` | A long random value for copying, backups and rewinding. Without it those are off |

Make the two random ones with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`. Keep `ADMIN_KEY` in
a password manager: anyone who has it can read and rewind the whole game.

- A passcode needs at least 8 characters. Use a few random words, because it guards
  an address anyone can open.
- The name (`home`) picks the database. **Renaming a family gives it an empty one.**
  The old one is still there under the old name.
- A family dashboard needs its shared key here too:
  `{"home": {"passcode": "...", "shared_key": "24 characters or more"}}`.
- Changing a family's passcode signs every one of its devices out of the passcode
  screen. Player logins are kept.

### Settings

In `cloudflare/wrangler.jsonc`, under `vars`:

| Setting | Default | What it does |
|---|---|---|
| `HABIT_HERO_TZ` | `America/Chicago` | Your time zone: when a day starts, and quiet hours |
| `HABIT_HERO_PUSH_CONTACT` | project address | How a push service can reach you |

### Deploy, and deploy again after an update

```bash
python build.py
uv run pywrangler deploy
```

Always run `build.py` first, or the old version goes out again. Database changes
are made by themselves the next time someone opens the app.

To undo a bad update, run `uv run pywrangler rollback`. That brings back the old
code, not old data.

### Your own address

In the Cloudflare dashboard, open the Worker, then **Settings**, then **Domains &
Routes**, and add a custom domain such as `hero.example.com`.

## Copy, back up and rewind

`data_tool.py` runs on your computer, needs only Python, and asks for `ADMIN_KEY`.

**Back up.** Saves the whole game as a normal Habit Hero database and checks every
row. Do it on a schedule: this is the copy you hold yourself.

```bash
python data_tool.py backup --url https://hero.example.com --family home --out home-2027-01-05.db
```

A backup holds everything, including PIN hashes and the key that signs phone
alerts. Keep it private and out of git.

**Copy in.** Puts a database file into a family that has no game yet. It refuses if
there is already one, and only ever reads your file. Then it compares every row,
and each hero's XP, gold and items.

```bash
python data_tool.py copy --url https://hero.example.com --family home --db ../data/habithero.db
```

`compare` does only the checking. Differences are normal once anyone has opened the
app: even its own start-up checks can update the time on a row.

**Rewind.** Cloudflare can put a family's database back to any moment in the last
30 days. Everything after that moment is undone. It prints a code that undoes the
rewind, so keep it.

```bash
python data_tool.py rewind --url https://hero.example.com --family home --to "2027-01-05 18:30"
```

This only works once deployed, not on your own computer. Practise on the trial
before you need it.

**Restore a backup file.** Add a new family name with a new passcode to `FAMILIES`
(two families can't share a passcode), `copy` the backup into it, and check it.
Then take the old name out and give the new one the family's usual passcode.

## Move from a home server

Try the whole thing with the trial first. Then pick a quiet half hour:

1. Make sure the home server runs the same version of Habit Hero as you deploy.
2. Deploy, and set the secrets. Don't open the app and set up a party: the copy needs
   an empty family.
3. **Stop the home server**, so nothing changes during the copy. Stopping it also
   finishes writing its database file.
4. Keep an untouched copy of its `data` folder.
5. Run `copy`. Go on only if it says every table and row matches.
6. Open the `workers.dev` address, enter the passcode, log in, and look at a few heroes.
7. Move your domain to the Worker (see *Your own address*). If a tunnel or another
   DNS record has that name, remove that one first.
8. On each device, enter the passcode once. Logins and phone alerts keep working if
   the address stayed the same. With a new address, everyone logs in and turns
   alerts on again.
9. On the wall screen, open the same Party link as before. It has its own key and
   never needs the passcode.
10. If you have a family dashboard, put the same key in `shared_key`, point the
    dashboard's `HABIT_HERO_URL` at the new address, and have it send its own
    `User-Agent` header (`req.add_header("User-Agent", "family-dashboard")`).
    Cloudflare may refuse Python's default one.

Leave the home server stopped but in place for a few weeks.

### Go back to the home server

1. `backup` the family to a file.
2. Set the home server's old `data/habithero.db` aside, along with any
   `habithero.db-wal` and `habithero.db-shm` beside it. Put the backup there as
   `habithero.db`.
3. Start the home server and check it.
4. Point the domain back at it.

Nothing played on Cloudflare is lost, because the backup is a normal database.
Never run both for the same family at once: they don't sync.

## Try it on your own computer

Put made-up secrets in `cloudflare/.dev.vars` (git ignores it):

```
FAMILIES={"home": {"passcode": "dragon-lamp-42"}}
GATE_SECRET=any-long-made-up-value-for-testing
ADMIN_KEY=another-long-made-up-value-for-testing
```

```bash
python build.py
uv run pywrangler dev
```

Open http://localhost:8787. Use `localhost`, because the passcode cookie needs a
secure address and browsers count that as one. After changing any code, stop it,
build and start again.

`tests/test_cloudflare.py` runs with the other tests. `cloudflare/tests/` has two
slower checks against a local Worker: one sends the same requests to the home server
and the Worker and compares every answer, the other checks phone alerts end to end.
Each file explains how to run it.

## What is different from the home server

- The passcode screen.
- Wrong passcodes: ten in 15 minutes and that internet address waits, even with the
  right one. Devices that are already in aren't affected.
- The Worker adds a few database indexes, because Cloudflare counts every row read.
- Alerts go out when they are due instead of being checked for on a timer.
- `import_dashboard.py` works on a file. Run it at home, then `copy`.
