"""Habit Hero pet mini games: short arcade rounds starring the player's own pet.

Rules (see the handoff section "Next feature: pet mini games"):
- Snack trail (snake style): the pet eats treats that appear one at a time in a garden, and
  each treat adds a buddy heart to the line following it. It speeds up a little every 5
  treats. Hitting a wall, a flowerpot or the line ends the round.
- Castle crossing (id road_crossing, frogger style): the pet hops from the forest to a royal
  bed past coaches, hay wagons, baby dragons and wisps, and rides flying carpets over a moat.
  Three tries a round, and everything speeds up a little with each bed.
- Paddle play (pong style): the pet and a sleepy wizard cat bat magic yarn. First to 3 points
  wins the match. Each win wakes the cat up more; losing a match ends the round, and from 3
  wins on the player may stop and keep them.
- Every round ends with a friendly "Nap time!" card.
- No punishment: a bad score never takes anything away. A round's
  tries cost nothing.
- A recorded round counts as the pet's daily play (pets._care with PLAY_HAPPY / PLAY_BOND,
  the same once-a-day rule as the Pat / Play button).
- Small gold reward: reaching a game's goal score earns +2 gold, at most once a day across
  all the games together (setting game_gold, default on).
- Setting game_plays_per_day (default 5) caps rounds of each game per player per day. When
  one game's rounds run out the pet is tired of that game, and the note points to another
  game with rounds left. 0 turns games off (the pet page hides Play and the API refuses
  plays).
- Rounds do not need GM approval. Every round writes a ledger row of kind 'game' with a
  note like "Snack trail: 12 treats" (and the gold when it was paid) so it shows in the
  history and a GM can undo it.
- The server trusts the reported score but validates it (whole number, 0..max_score)
  and enforces the caps. Players only see their own plays and best scores.
"""

import re
from datetime import date

import clock

DEFAULT_PLAYS_PER_DAY = 5
MAX_PLAYS_PER_DAY = 50
GOLD_REWARD = 2

GAMES = [
    {
        "id": "snack_trail", "name": "Snack trail", "blurb": "Eat treats and grow a buddy line.",
        "goal": 10, "goal_text": "10 treats", "unit": "treat", "max_score": 200, "built": True,
    },
    {
        "id": "road_crossing", "name": "Castle crossing", "blurb": "Hop past dragons to the royal bed.",
        "goal": 3, "goal_text": "3 beds", "unit": "bed", "max_score": 999, "built": True,
    },
    {
        "id": "paddle_play", "name": "Paddle play", "blurb": "Bat magic yarn with a sleepy cat.",
        "goal": 3, "goal_text": "3 wins in a row", "unit": "win", "max_score": 99, "built": True,
    },
]
GAME_BY_ID = {g["id"]: g for g in GAMES}


def plays_per_day(conn) -> int:
    from heroes import get_int_setting
    value = get_int_setting(conn, "game_plays_per_day", DEFAULT_PLAYS_PER_DAY)
    return max(0, min(MAX_PLAYS_PER_DAY, value))


def gold_enabled(conn) -> bool:
    from heroes import get_setting
    return str(get_setting(conn, "game_gold", "1")).strip().lower() not in ("0", "false", "off", "no", "")


def clean_score(game: dict, score) -> int:
    """Validate a reported score: a whole number from 0 to the game's sane maximum."""
    if isinstance(score, bool) or score is None:
        raise ValueError("Score must be a whole number")
    if isinstance(score, float):
        if not score.is_integer():
            raise ValueError("Score must be a whole number")
        score = int(score)
    elif isinstance(score, str):
        text = score.strip()
        if not re.fullmatch(r"-?\d+", text):
            raise ValueError("Score must be a whole number")
        score = int(text)
    elif not isinstance(score, int):
        raise ValueError("Score must be a whole number")
    if score < 0:
        raise ValueError("Score can't be negative")
    if score > game["max_score"]:
        raise ValueError("That score is too high")
    return score


def _plays_on(conn, player_id: int, day: str) -> dict:
    """Rounds played that day, counted per game."""
    rows = conn.execute(
        "SELECT game, COUNT(*) AS c FROM game_plays WHERE player_id=? AND played_on=? GROUP BY game",
        (player_id, day),
    ).fetchall()
    return {r["game"]: r["c"] for r in rows}


def _best_scores(conn, player_id: int) -> dict:
    rows = conn.execute(
        "SELECT game, MAX(score) AS best FROM game_plays WHERE player_id=? GROUP BY game",
        (player_id,),
    ).fetchall()
    return {r["game"]: r["best"] or 0 for r in rows}


def _rewarded_today(conn, player_id: int, day: str) -> bool:
    """True once any game has paid its goal gold that day."""
    return conn.execute(
        "SELECT 1 FROM game_plays WHERE player_id=? AND played_on=? AND rewarded=1 LIMIT 1",
        (player_id, day),
    ).fetchone() is not None


def tired_note(game: dict, played: dict, limit: int, pet_name: str) -> str:
    """What to say when a game's rounds are used up today, or "" while some are left."""
    if limit <= 0 or played.get(game["id"], 0) < limit:
        return ""
    others = [g["name"] for g in GAMES if g["built"] and played.get(g["id"], 0) < limit]
    if others:
        return f"{pet_name} is tired of {game['name']} today. Try {others[0]}!"
    if sum(g["built"] for g in GAMES) > 1:
        return f"{pet_name} is tired of games today. Play again tomorrow."
    return f"{pet_name} is tired of {game['name']} today. Play again tomorrow."


def _active_pet(conn, player_id: int):
    return conn.execute(
        "SELECT * FROM pets WHERE player_id=? AND active=1 ORDER BY id LIMIT 1", (player_id,)
    ).fetchone()


def _pet_name(pet) -> str:
    return (pet["name"] if pet else None) or "Your pet"


def note_for(game: dict, score: int) -> str:
    unit = game["unit"]
    return f"{game['name']}: {score} {unit}{'' if score == 1 else 's'}"


def player_games(conn, player, today: date | None = None) -> dict:
    """The payload's `games` block for one player: plays left today per game and best scores.

    The top-level plays_left and played_today add up all the built games.
    """
    today = today or clock.today()
    day = today.isoformat()
    limit = plays_per_day(conn)
    played = _plays_on(conn, player["id"], day)
    best = _best_scores(conn, player["id"])
    rewarded = _rewarded_today(conn, player["id"], day)
    pet_name = _pet_name(_active_pet(conn, player["id"]))
    left = {g["id"]: max(0, limit - played.get(g["id"], 0)) if g["built"] else 0 for g in GAMES}
    items = [{
        "id": g["id"], "name": g["name"], "blurb": g["blurb"], "goal": g["goal"],
        "goal_text": g["goal_text"], "unit": g["unit"], "max_score": g["max_score"],
        "built": g["built"], "best": best.get(g["id"], 0), "gold_today": rewarded,
        "plays_left": left[g["id"]],
        "tired": tired_note(g, played, limit, pet_name) if g["built"] else "",
    } for g in GAMES]
    return {
        "enabled": limit > 0,
        "plays_per_day": limit,
        "plays_left": sum(left.values()),
        "played_today": sum(played.values()),
        "gold_today": rewarded,
        "gold_on": gold_enabled(conn),
        "gold_reward": GOLD_REWARD,
        "list": items,
    }


def record_play(conn, player, game, score, today: date | None = None) -> dict:
    """Record one finished round: cap check, ledger row, optional gold, pet daily play."""
    from heroes import add_ledger, petrules, now_iso, _care
    if not isinstance(game, str) or game not in GAME_BY_ID:
        raise ValueError("Unknown game")
    meta = GAME_BY_ID[game]
    if not meta["built"]:
        raise ValueError(f"{meta['name']} is coming soon")
    score = clean_score(meta, score)
    limit = plays_per_day(conn)
    if limit <= 0:
        raise ValueError("Games are turned off")
    today = today or clock.today()
    day = today.isoformat()
    played = _plays_on(conn, player["id"], day)
    pet = _active_pet(conn, player["id"])
    tired = tired_note(meta, played, limit, _pet_name(pet))
    if tired:
        raise ValueError(tired)
    if pet is None:
        raise ValueError("No pet yet")
    if pet["stage"] == "egg":
        raise ValueError("Eggs can't play yet")
    goal_met = score >= meta["goal"]
    already_rewarded = _rewarded_today(conn, player["id"], day)
    gold = GOLD_REWARD if (goal_met and gold_enabled(conn) and not already_rewarded) else 0
    lid = add_ledger(
        conn, "game", None, player["id"], player["party_id"], 0, gold, today, player["name"],
        pending=False, note=note_for(meta, score),
    )
    conn.execute(
        """INSERT INTO game_plays (player_id, game, score, played_on, rewarded, ledger_id, created)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (player["id"], game, score, day, 1 if gold else 0, lid, now_iso()),
    )
    played_daily = False
    if not petrules.played_today(pet["last_play"], today):
        _care(conn, pet, 0, petrules.PLAY_HAPPY, petrules.PLAY_BOND, played=True)
        played_daily = True
    played[game] = played.get(game, 0) + 1
    best = max(_best_scores(conn, player["id"]).get(game, 0), score)
    return {
        "game": game, "name": meta["name"], "score": score, "goal": meta["goal"],
        "goal_met": goal_met, "gold": gold, "ledger_id": lid,
        "plays_left": max(0, limit - played[game]), "tired": tired_note(meta, played, limit, _pet_name(pet)), "best": best, "played_daily": played_daily,
    }
