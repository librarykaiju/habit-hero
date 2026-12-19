# Habit Hero

A self-hosted, family RPG tracker for quests, habits, goals, fitness, loot, gear and pets.

Formerly called Habit Quest. See `HANDOFF.md` for the full engineering spec.

## Run locally

```bash
cd habit-hero
python heroes.py
```

Open http://localhost:8097.

## Run with Docker

```bash
cp env.example .env
# edit .env as needed
docker compose up
```

## First run

The first account created is automatically a game master. Go to the Game Master tab, add your family as players, and start handing out quests.

## License

MIT for code. Fonts are licensed under the SIL Open Font License.
