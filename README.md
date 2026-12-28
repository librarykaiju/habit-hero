# Habit Hero

A small, self-hosted RPG for families. Kids (and grown-ups) earn XP and gold
for quests, habits, goals and workouts, level up six stats, find pixel-art
gear, earn habit trophies and raise a pet. A parent runs the game as the game
master.

It runs on Python's standard library (phone alerts need one extra package),
stores everything in SQLite, and the web app is plain HTML, CSS and JS with no
build step.

![Character sheet](docs/screenshots/character-sheet.png)

## Features

- **Quests** with four difficulties, a stat, a weekly repeat count, and who they are for.
- **Habits** ticked by day, with a weekly aim. Missed days never cost anything. Players can pick new ones from a list, with a short wait after each so they add them slowly.
- **Goals** a player proposes, or picks from a list of ideas, and the game master signs off.
- **Fitness** minutes with a weekly target.
- **Pixel avatars.** Pick a race (human, elf, halfling or cat-folk), a body (he, she or they), hair, beard, outfit and colors. Equipped gear shows on the hero. Looks are cosmetic only.
- **Six stats** (STR, CON, DEX, INT, WIS, CHA) that grow from what each player actually does.
- **Loot.** Quests, habit days, workouts and goals can drop gear, from common to legendary. Level-ups open a chest.
- **Habit trophies** for every week a habit's aim is met. They upgrade from leather to iron, gold, crystal and ember.
- **Pets.** Every hero starts with an egg that hatches after a week of habit days, into a creature that matches the stat they used most. Treats come from habit days. Brush off mud splats for Bond, practice tricks, and play mini games. Pets never get sick or run away.
- **Rewards and an armory** where gold buys real-life treats (approved by the game master) or gear.
- **Game master tools**: approval queue, logging for several kids and days at once, bonuses (XP, gold or a stat point), undo, and settings for backlog days and kid approval.
- **Party view** for a wall tablet or TV, refreshing every 30 seconds.
- **Campaign** (off until you turn it on in Settings). The game master writes a chapter and links real quests and habits to it. Players answer with what their heroes do, everyone's deeds fill one shared bar, and finished chapters go in a storybook.
- **Party messages** between family members: messages to the whole party show on the kitchen screen; private messages stay only between the sender and recipient.
- **Phone alerts** for new messages and, for game masters, things to approve. Each player turns them on per device under Settings and picks which ones they want. Alerts name the sender, never the message, and wait during quiet hours.
- Works on phones.

| Bounty board | Inventory | Pet |
|---|---|---|
| ![Bounty board](docs/screenshots/bounty-board.png) | ![Inventory](docs/screenshots/inventory.png) | ![Pet](docs/screenshots/pet.png) |

![Avatar gallery](docs/screenshots/avatars.png)

| Game master | Party view | New item |
|---|---|---|
| ![Game master](docs/screenshots/game-master.png) | ![Party view](docs/screenshots/party-view.png) | ![New item](docs/screenshots/new-item.png) |

## Run it

You need Python 3.10 or newer.

```bash
git clone https://github.com/librarykaiju/habit-hero.git
cd habit-hero
python heroes.py
```

Open http://localhost:8097.

For phone alerts, also run `pip install -r requirements.txt` first. The Docker
image already includes it.

### With Docker

```bash
cp env.example .env
docker compose up -d
```

`compose.yaml` publishes the app on port 8082 and keeps the database in `./data`.
Change the port mapping to suit your network.

### On Cloudflare

Habit Hero can also run on Cloudflare, with nothing at home to look after.
[docs/CLOUDFLARE.md](docs/CLOUDFLARE.md) covers cost, setup, backups, moving an
existing game there, and moving it back.

### Settings

| Variable | Default | What it does |
|---|---|---|
| `HABIT_HERO_PORT` | `8097` | Port the server listens on |
| `HABIT_HERO_DATA_DIR` | `./data` | Where the SQLite database lives |
| `HABIT_HERO_TZ` | `America/Chicago` | Time zone for quiet hours |
| `HABIT_HERO_PUSH_CONTACT` | project address | How a push service can reach you: `mailto:you@example.com` or `https://your.site` (no path) |
| `HABIT_HERO_SHARED_KEY` | empty | Only needed if a family dashboard proxies to Habit Hero |

Back up the `data` folder to back up everything. The database also holds the key
that signs phone alerts; if it is lost, everyone has to turn alerts on again.

### Phone alerts

Alerts need the app on an `https` address with a certificate the phone trusts.
On iPhone and iPad they only work from the Home Screen app (iOS 16.4 or later).
The server sends them out through Apple, Google, Mozilla or Microsoft, so it needs
internet access, but it doesn't have to be reachable from the internet. Game
masters set quiet hours under **Game master**, then **Settings**.

## First run

1. Open the app. It asks for a party name and the first game master.
2. Sign in, build your hero in the character creator, then open **Game master** and add the rest of the family. Kids get a PIN, and each player builds their own hero the first time they sign in. Looks can be changed later under **Settings**.
3. Post a few quests and habits, and put a couple of rewards in the shop.
4. Open **Party view** on a spare screen.

Kids sign in with their name and PIN. Five wrong tries lock a name for ten
minutes; a game master resetting the PIN lifts the lock right away.

## Tests

```bash
python -m unittest discover -s tests
```

## More

- [API_SPEC.md](API_SPEC.md) lists every endpoint.
- [docs/dashboard-proxy.md](docs/dashboard-proxy.md) covers running Habit Hero behind an existing family dashboard.

## License

MIT for the code. Space Mono is under the SIL Open Font License
(`static/fonts/OFL-SpaceMono.txt`).
