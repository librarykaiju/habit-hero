"""Check a community design submission, and add approved ones to an official art pack.

    python tools/submissions.py check  <issue-body.md | design.json>
    python tools/submissions.py add    <issue-body.md | design.json> [--issue N]

Input is either the JSON that "Submit as official" makes in the Workshop, or the
body of a GitHub "Design submission" issue (the JSON is taken from its Design JSON
field). `check` runs the design through the app's own save code in a throwaway
database, so it accepts exactly what the app accepts, and also refuses a name
that the starter pack or an existing official pack already uses. `add` does the
same check, then appends the design to the newest pack in official_art/ (a new
community-NN.json once a pack holds PACK_SIZE designs).

Both print a Markdown report (used as the GitHub comment) and exit 1 on failure.
Used by .github/workflows/design-submissions.yml; works the same by hand.
"""
import json
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import heroes  # noqa: E402
import official_art  # noqa: E402
import starter_pack  # noqa: E402

ART_DIR = ROOT / "official_art"
PACK_SIZE = 25
LICENSE = "CC-BY-4.0"
KEEP = {  # fields copied into the pack, per kind (anything else is dropped)
    "gear": ("kind", "name", "artist", "credit_url", "license", "slot", "rarity", "color", "accent", "pixels", "remix_of"),
    "furniture": ("kind", "name", "artist", "credit_url", "license", "slot", "rarity", "price", "color", "accent", "pixels", "remix_of"),
    "look": ("kind", "look_kind", "name", "artist", "credit_url", "license", "data", "remix_of"),
}
URL = re.compile(r"^https?://[^\s<>\"']{3,200}$")


class Rejected(ValueError):
    pass


# ----------------------------------------------------------------- reading
def _issue_field(body: str, label: str) -> str | None:
    """Text under a '### <label>' heading of an issue-form body."""
    m = re.search(rf"^###\s+{re.escape(label)}\s*$(.*?)(?=^###\s|\Z)", body, re.M | re.S)
    if not m:
        return None
    text = m.group(1).strip()
    return None if text in ("", "_No response_") else text


def parse(text: str) -> tuple[dict, dict]:
    """Returns (design, extra). extra holds what an issue form adds: checkboxes, issue fields."""
    extra = {"from_issue": False}
    raw = text.strip()
    if raw.startswith("###") or "### Design JSON" in raw:
        extra["from_issue"] = True
        field = _issue_field(raw, "Design JSON") or ""
        fence = re.search(r"```(?:json)?\s*(.*?)```", field, re.S)
        raw = (fence.group(1) if fence else field).strip()
        extra["artist"] = _issue_field(text, "Credit name")
        extra["credit_url"] = _issue_field(text, "Artist link (optional)")
        boxes = _issue_field(text, "License and ownership") or ""
        extra["licensed"] = bool(re.search(r"\[[xX]\]\s*I license this design under CC-BY 4\.0", boxes))
        extra["own_work"] = bool(re.search(r"\[[xX]\]\s*This is my own work", boxes))
        if not raw:
            raise Rejected("The Design JSON box is empty. If the file was attached instead, paste its contents into the issue.")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as e:
        raise Rejected(f"The design isn't valid JSON ({e.msg} at line {e.lineno}).")
    if not isinstance(payload, dict):
        raise Rejected("The design JSON should be an object.")
    design = payload.get("design") if payload.get("type") == "habit-hero-design" else payload
    if not isinstance(design, dict):
        raise Rejected("No design found in the JSON.")
    design = dict(design)
    # The issue's own fields win over what's inside the JSON, so a submitter can fix a credit there.
    for key in ("artist", "credit_url"):
        val = extra.get(key) or design.get(key) or payload.get(key)
        design[key] = val.strip() if isinstance(val, str) else val
    return design, extra


# ---------------------------------------------------------------- checking
def _fresh_game():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    heroes._init_schema(conn)
    n = heroes.now_iso()
    party = conn.execute("INSERT INTO parties (name, created, updated) VALUES ('P', ?, ?)", (n, n)).lastrowid
    gm_id = conn.execute("INSERT INTO players (name, party_id, is_gm, is_kid, created, updated) "
                         "VALUES ('GM', ?, 1, 0, ?, ?)", (party, n, n)).lastrowid
    conn.execute("INSERT INTO gm_parties (player_id, party_id, created) VALUES (?, ?, ?)", (gm_id, party, n))
    heroes.backfill_player_extras(conn)
    gm = conn.execute("SELECT * FROM players WHERE id=?", (gm_id,)).fetchone()
    starter_pack.add_starter_pack(conn, gm)  # the starter art plus every official pack already in the repo
    return conn, gm


def clean(design: dict) -> dict:
    kind = design.get("kind")
    if kind not in KEEP:
        raise Rejected("`kind` must be gear, furniture or look.")
    artist = design.get("artist")
    if not (isinstance(artist, str) and 1 <= len(artist) <= 60):
        raise Rejected("Add a credit name (up to 60 characters).")
    url = design.get("credit_url")
    if url and not (isinstance(url, str) and URL.match(url)):
        raise Rejected("The artist link should be a plain http(s) address.")
    remix = design.get("remix_of")
    if remix and not (isinstance(remix, str) and len(remix) <= 120 and "\n" not in remix):
        raise Rejected("`remix_of` should be one short line naming the design and its artist.")
    out = {k: design[k] for k in KEEP[kind] if design.get(k) not in (None, "")}
    out["license"] = LICENSE
    return out


def check(design: dict) -> dict:
    """Validate with the app's own code. Returns the cleaned design, or raises Rejected."""
    entry = clean(design)
    conn, gm = _fresh_game()
    try:
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "candidate.json"), "w", encoding="utf-8") as f:
                json.dump({"pack": "candidate", "license": LICENSE, "items": [entry]}, f)
            try:
                res = official_art.sync_official_packs(conn, gm, folder=folder)
            except ValueError as e:
                raise Rejected(f"The app would refuse this design: {e}.")
        if sum(res["added"].values()) != 1:
            raise Rejected(f"The name \"{entry.get('name')}\" is already used by the starter pack or an official design. Pick another name.")
    finally:
        conn.close()
    return entry


# ------------------------------------------------------------------ adding
def add(entry: dict) -> Path:
    ART_DIR.mkdir(exist_ok=True)
    packs = sorted(ART_DIR.glob("community-*.json"))
    path = packs[-1] if packs else None
    pack = json.loads(path.read_text(encoding="utf-8")) if path else None
    if not pack or len(pack.get("items", [])) >= PACK_SIZE:
        num = len(packs) + 1
        path = ART_DIR / f"community-{num:02d}.json"
        pack = {"pack": f"Community pack {num}", "license": LICENSE, "items": []}
    pack["items"].append(entry)
    path.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


# ------------------------------------------------------------------- report
def describe(entry: dict) -> str:
    what = entry["look_kind"] if entry["kind"] == "look" else f"{entry['kind']} ({entry.get('slot', '?')})"
    credit = entry["artist"] + (f" ({entry['credit_url']})" if entry.get("credit_url") else "")
    remix = f", a remix of {entry['remix_of']}" if entry.get("remix_of") else ""
    return f"**{entry.get('name')}**, {what}, by {credit}{remix}"


def main(argv) -> int:
    if len(argv) < 2 or argv[0] not in ("check", "add"):
        print(__doc__)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # the reports use ✅ / ❌, also on Windows consoles
    mode, src = argv[0], Path(argv[1])
    issue = argv[argv.index("--issue") + 1] if "--issue" in argv else None
    try:
        design, extra = parse(src.read_text(encoding="utf-8"))
        if extra["from_issue"] and not (extra["licensed"] and extra["own_work"]):
            raise Rejected("Both boxes under **License and ownership** need to be ticked.")
        entry = check(design)
    except Rejected as e:
        print(f"❌ **This submission can't be added yet.** {e}\n\nEdit the issue to fix it and the check runs again.")
        return 1
    if mode == "check":
        print(f"✅ **Passed the automatic check:** {describe(entry)}.\n\n"
              "A person still reviews it against the checklist in docs/SUBMISSIONS.md before it's approved.")
        return 0
    path = add(entry)
    ref = f" from #{issue}" if issue else ""
    print(f"Added {describe(entry)}{ref} to `{path.relative_to(ROOT).as_posix()}`.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
