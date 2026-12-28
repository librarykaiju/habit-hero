"""Habit Hero campaign: chapters a game master writes and the party answers together.

- One open chapter per party at a time. The game master writes a scene that ends in a
  problem, links real quests and habits to it (each with an optional story line), and
  sets how many deeds fill the party's shared bar.
- Players answer with short actions, and can add to someone else's action.
- A deed is one finished quest, or one habit on one day by one hero, dated on or after
  the day the chapter opened. Entries waiting for approval count once approved. Deeds
  are counted from the ledger, never stored, so an undo takes its deed back.
- The first time the bar fills, filled_on is set and the optional next scene is shown.
  A later undo never hides it again. Until then only game masters are sent its text.
- The game master writes the ending, which closes the chapter and moves it to the
  storybook. They can do that at any time, so a slow week never blocks the story.
- Nothing here pays or costs XP or gold; the linked quests and habits already pay.
- Setting: campaign_on (default off). Off hides everything and deletes nothing.
"""

import re

import clock

TITLE_MAX = 80
TEXT_MAX = 2000
LINE_MAX = 140
ACTION_MAX = 200
ACTIONS_PER_HERO = 20
DEFAULT_GOAL = 10
GOAL_MAX = 500
LINKS_MAX = 60

SCHEMA = """
    CREATE TABLE IF NOT EXISTS chapters (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        party_id INTEGER NOT NULL REFERENCES parties(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        scene TEXT NOT NULL,
        next_scene TEXT,
        ending TEXT,
        goal INTEGER NOT NULL,
        started_on TEXT NOT NULL,
        filled_on TEXT,
        ended_on TEXT,
        deeds INTEGER,
        created TEXT NOT NULL,
        updated TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS chapters_party ON chapters(party_id, ended_on);

    CREATE TABLE IF NOT EXISTS chapter_links (
        chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        ref_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        line TEXT,
        PRIMARY KEY (chapter_id, kind, ref_id)
    );

    CREATE TABLE IF NOT EXISTS chapter_actions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
        player_id INTEGER NOT NULL REFERENCES players(id) ON DELETE CASCADE,
        reply_to INTEGER,
        body TEXT NOT NULL,
        deleted INTEGER NOT NULL DEFAULT 0,
        created TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS chapter_actions_chapter ON chapter_actions(chapter_id);
"""


def enabled(conn) -> bool:
    from heroes import get_setting
    return str(get_setting(conn, "campaign_on", "0")).strip().lower() not in ("0", "false", "off", "no", "")


def _require_on(conn):
    if not enabled(conn):
        raise ValueError("The campaign is turned off")


def _text(raw, most: int, what: str, required: bool = True) -> str:
    """Plain text, trimmed, with runs of blank lines collapsed."""
    if raw is not None and not isinstance(raw, str):
        raise ValueError(f"{what} must be text")
    text = (raw or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", text)
    if required and not text:
        raise ValueError(f"{what} is empty")
    if len(text) > most:
        raise ValueError(f"{what} can be up to {most} characters")
    return text


def _one_line(raw, most: int, what: str, required: bool = True) -> str:
    return re.sub(r"\s+", " ", _text(raw, most, what, required))


def _chapter(conn, data: dict, key: str = "chapter_id"):
    row = conn.execute("SELECT * FROM chapters WHERE id=?", (int(data[key]),)).fetchone()
    if not row:
        raise ValueError("Chapter not found")
    return row


def open_chapter(conn, party_id):
    return conn.execute("SELECT * FROM chapters WHERE party_id=? AND ended_on IS NULL ORDER BY id DESC LIMIT 1",
                        (party_id,)).fetchone()


# ------------------------------------------------------------------ deeds

def count_deeds(conn, chapter) -> dict:
    """Counted deeds since the chapter opened: {"total": n, "links": {(kind, ref_id): n}}."""
    links = {}
    for link in conn.execute("SELECT kind, ref_id FROM chapter_links WHERE chapter_id=?", (chapter["id"],)).fetchall():
        # A habit counts once per hero per day, however many times an amount is logged.
        what = "DISTINCT l.player_id || ' ' || l.log_date" if link["kind"] == "habit" else "*"
        links[(link["kind"], link["ref_id"])] = conn.execute(
            f"""SELECT COUNT({what}) AS c FROM ledger l JOIN players p ON p.id=l.player_id
                WHERE l.kind=? AND l.ref_id=? AND l.undone=0 AND l.pending=0 AND l.log_date>=? AND p.party_id=?""",
            (link["kind"], link["ref_id"], chapter["started_on"], chapter["party_id"])).fetchone()["c"]
    return {"total": sum(links.values()), "links": links}


# ------------------------------------------------------------------ what the app is sent

def _actions(conn, chapter, viewer, screen: bool, can_run: bool) -> list[dict]:
    rows = conn.execute(
        """SELECT a.id, a.player_id, a.reply_to, a.body, a.created, p.name FROM chapter_actions a
           JOIN players p ON p.id=a.player_id WHERE a.chapter_id=? AND a.deleted=0 ORDER BY a.id""",
        (chapter["id"],)).fetchall()
    shown = {r["id"] for r in rows}
    return [{
        "id": r["id"], "player_id": r["player_id"], "name": r["name"], "body": r["body"], "created": r["created"],
        # An addition whose first action was deleted stands on its own.
        "reply_to": r["reply_to"] if r["reply_to"] in shown else None,
        "can_delete": not screen and not chapter["ended_on"] and (can_run or r["player_id"] == viewer["id"]),
    } for r in rows]


def chapter_dict(conn, chapter, viewer, screen: bool = False) -> dict:
    from heroes import is_gm_for
    can_run = not screen and is_gm_for(conn, viewer["id"], chapter["party_id"])
    ended = bool(chapter["ended_on"])
    counts = {} if ended else count_deeds(conn, chapter)
    deeds = chapter["deeds"] or 0 if ended else counts["total"]
    filled_on = chapter["filled_on"]
    if not ended and not filled_on and deeds >= chapter["goal"]:
        filled_on = clock.today().isoformat()
        conn.execute("UPDATE chapters SET filled_on=? WHERE id=?", (filled_on, chapter["id"]))
    out = {
        "id": chapter["id"], "party_id": chapter["party_id"], "title": chapter["title"], "scene": chapter["scene"],
        "goal": chapter["goal"], "deeds": deeds, "filled": bool(filled_on),
        "next_scene": (chapter["next_scene"] or "") if filled_on or ended else "",
        "ending": chapter["ending"] or "", "started_on": chapter["started_on"], "ended_on": chapter["ended_on"],
        "links": [{"kind": r["kind"], "id": r["ref_id"], "title": r["title"], "line": r["line"] or "",
                   "deeds": counts.get("links", {}).get((r["kind"], r["ref_id"]), 0)}
                  for r in conn.execute("SELECT * FROM chapter_links WHERE chapter_id=? ORDER BY kind DESC, title, ref_id",
                                        (chapter["id"],))],
        "actions": _actions(conn, chapter, viewer, screen, can_run),
    }
    if can_run:
        out["next_scene_draft"] = chapter["next_scene"] or ""
    return out


def payload(conn, party_id, viewer, screen: bool = False):
    """The open chapter and how many are finished, or None while the campaign is off."""
    if party_id is None or not enabled(conn):
        return None
    chapter = open_chapter(conn, party_id)
    finished = conn.execute("SELECT COUNT(*) AS c FROM chapters WHERE party_id=? AND ended_on IS NOT NULL",
                            (party_id,)).fetchone()["c"]
    return {"party_id": party_id, "finished": finished,
            "chapter": chapter_dict(conn, chapter, viewer, screen) if chapter else None}


def storybook(conn, viewer) -> dict:
    """Finished chapters, newest first. Asked for only when someone opens the storybook."""
    _require_on(conn)
    party_id = home_party(conn, viewer)
    rows = conn.execute("SELECT * FROM chapters WHERE party_id=? AND ended_on IS NOT NULL ORDER BY id DESC",
                        (party_id,)).fetchall()
    return {"chapters": [chapter_dict(conn, r, viewer) for r in rows]}


def home_party(conn, player):
    from heroes import visible_party_ids
    return player["party_id"] or min(visible_party_ids(conn, player), default=None)


# ------------------------------------------------------------------ game master

def _clean_links(conn, raw, party_id: int) -> list[tuple]:
    if not isinstance(raw, list) or len(raw) > LINKS_MAX:
        raise ValueError(f"Link up to {LINKS_MAX} quests and habits")
    out = {}
    for item in raw:
        kind = item.get("kind") if isinstance(item, dict) else None
        if kind not in ("quest", "habit"):
            raise ValueError("Only quests and habits can be linked")
        ref_id = int(item["id"])
        row = conn.execute(f"SELECT title, party_id FROM {kind}s WHERE id=?", (ref_id,)).fetchone()
        if not row or row["party_id"] not in (None, party_id):
            raise ValueError("That quest or habit is gone")
        out[(kind, ref_id)] = (kind, ref_id, row["title"], _one_line(item.get("line"), LINE_MAX, "A story line", False))
    return list(out.values())


def save_chapter(conn, data: dict, by_player) -> dict:
    """GM: open a chapter, or change one. The deed goal is fixed once the bar has filled."""
    from heroes import assert_gm_scope, now_iso
    assert_gm_scope(conn, by_player)
    _require_on(conn)
    old = _chapter(conn, data, "id") if data.get("id") else None
    party_id = old["party_id"] if old else int(data.get("party_id") or home_party(conn, by_player) or 0)
    if not conn.execute("SELECT 1 FROM parties WHERE id=?", (party_id,)).fetchone():
        raise ValueError("Party not found")
    assert_gm_scope(conn, by_player, party_id)
    if not old and open_chapter(conn, party_id):
        raise ValueError("Finish the open chapter before starting another")
    title = _one_line(data.get("title"), TITLE_MAX, "The title")
    scene = _text(data.get("scene"), TEXT_MAX, "The scene")
    next_scene = _text(data.get("next_scene"), TEXT_MAX, "The next scene", False)
    n = now_iso()
    if old and old["ended_on"]:
        # The storybook: only the words can change.
        ending = _text(data.get("ending"), TEXT_MAX, "The ending")
        conn.execute("UPDATE chapters SET title=?, scene=?, next_scene=?, ending=?, updated=? WHERE id=?",
                     (title, scene, next_scene, ending, n, old["id"]))
        return chapter_dict(conn, _chapter(conn, data, "id"), by_player)
    try:
        goal = int(data.get("goal") or DEFAULT_GOAL)
    except (TypeError, ValueError):
        raise ValueError("Deeds needed must be a whole number")
    if not 1 <= goal <= GOAL_MAX:
        raise ValueError(f"Deeds needed must be 1 to {GOAL_MAX}")
    links = _clean_links(conn, data.get("links") or [], party_id)
    if not links:
        raise ValueError("Link at least one quest or habit, so the party can fill the bar")
    if old:
        chapter_id = old["id"]
        conn.execute("UPDATE chapters SET title=?, scene=?, next_scene=?, goal=?, updated=? WHERE id=?",
                     (title, scene, next_scene, old["goal"] if old["filled_on"] else goal, n, chapter_id))
        conn.execute("DELETE FROM chapter_links WHERE chapter_id=?", (chapter_id,))
    else:
        chapter_id = conn.execute(
            """INSERT INTO chapters (party_id, title, scene, next_scene, goal, started_on, created, updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (party_id, title, scene, next_scene, goal, clock.today().isoformat(), n, n)).lastrowid
    for link in links:
        conn.execute("INSERT INTO chapter_links (chapter_id, kind, ref_id, title, line) VALUES (?, ?, ?, ?, ?)",
                     (chapter_id, *link))
    return chapter_dict(conn, _chapter(conn, {"id": chapter_id}, "id"), by_player)


def end_chapter(conn, data: dict, by_player) -> dict:
    """GM: write the ending. The chapter moves to the storybook."""
    from heroes import assert_gm_scope, now_iso
    assert_gm_scope(conn, by_player)
    _require_on(conn)
    chapter = _chapter(conn, data)
    assert_gm_scope(conn, by_player, chapter["party_id"])
    if chapter["ended_on"]:
        raise ValueError("That chapter is already finished")
    ending = _text(data.get("ending"), TEXT_MAX, "The ending")
    conn.execute("UPDATE chapters SET ending=?, ended_on=?, deeds=?, updated=? WHERE id=?",
                 (ending, clock.today().isoformat(), count_deeds(conn, chapter)["total"], now_iso(), chapter["id"]))
    return chapter_dict(conn, _chapter(conn, data), by_player)


def delete_chapter(conn, data: dict, by_player) -> dict:
    from heroes import assert_gm_scope
    assert_gm_scope(conn, by_player)
    _require_on(conn)
    chapter = _chapter(conn, data)
    assert_gm_scope(conn, by_player, chapter["party_id"])
    for table in ("chapter_links", "chapter_actions"):
        conn.execute(f"DELETE FROM {table} WHERE chapter_id=?", (chapter["id"],))
    conn.execute("DELETE FROM chapters WHERE id=?", (chapter["id"],))
    return {"deleted": chapter["id"]}


# ------------------------------------------------------------------ players

def add_action(conn, data: dict, by_player) -> dict:
    """Say what your hero does, or add to someone else's action."""
    from heroes import is_gm_for, now_iso
    _require_on(conn)
    chapter = _chapter(conn, data)
    if by_player["party_id"] != chapter["party_id"] and not is_gm_for(conn, by_player["id"], chapter["party_id"]):
        raise PermissionError("That chapter belongs to another party")
    if chapter["ended_on"]:
        raise ValueError("That chapter is finished")
    body = _one_line(data.get("body"), ACTION_MAX, "Your action")
    reply_to = None
    if data.get("reply_to"):
        first = conn.execute("SELECT * FROM chapter_actions WHERE id=? AND chapter_id=? AND deleted=0",
                             (int(data["reply_to"]), chapter["id"])).fetchone()
        if not first:
            raise ValueError("That action was deleted")
        reply_to = first["reply_to"] or first["id"]  # additions stay one level deep
    # Deleted actions count too, so the limit can't be dodged.
    mine = conn.execute("SELECT COUNT(*) AS c FROM chapter_actions WHERE chapter_id=? AND player_id=?",
                        (chapter["id"], by_player["id"])).fetchone()["c"]
    if mine >= ACTIONS_PER_HERO:
        raise ValueError("Your hero has done plenty in this chapter. Let the others have a turn!")
    action_id = conn.execute(
        "INSERT INTO chapter_actions (chapter_id, player_id, reply_to, body, created) VALUES (?, ?, ?, ?, ?)",
        (chapter["id"], by_player["id"], reply_to, body, now_iso())).lastrowid
    return {"id": action_id, "chapter_id": chapter["id"], "reply_to": reply_to, "body": body}


def delete_action(conn, data: dict, by_player) -> dict:
    """Your own action, or any action for a game master, while the chapter is open."""
    from heroes import is_gm_for
    _require_on(conn)
    action = conn.execute("SELECT * FROM chapter_actions WHERE id=? AND deleted=0", (int(data["action_id"]),)).fetchone()
    if not action:
        raise ValueError("Action not found")
    chapter = _chapter(conn, {"chapter_id": action["chapter_id"]})
    if action["player_id"] != by_player["id"] and not is_gm_for(conn, by_player["id"], chapter["party_id"]):
        raise PermissionError("You can only delete your own actions")
    if chapter["ended_on"]:
        raise ValueError("That chapter is finished")
    conn.execute("UPDATE chapter_actions SET deleted=1 WHERE id=?", (action["id"],))
    return {"deleted": action["id"]}
