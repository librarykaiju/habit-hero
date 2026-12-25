"""Official Workshop art packs.

Approved community designs live as JSON files in the `official_art/` folder.
Each file is one pack:

{
  "pack": "Community pack 1",
  "license": "CC-BY-4.0",
  "items": [
    {"kind": "gear", "name": "...", "artist": "...", "credit_url": "...",
     "slot": "head", "rarity": "common", "color": "#...", "accent": "#...",
     "pixels": [[x, y, "m"], ...]},
    {"kind": "look", "look_kind": "hair", "name": "...", "artist": "...",
     "data": {"front": [...], "back": [...]}},
    {"kind": "look", "look_kind": "race", "name": "...", "artist": "...",
     "data": {"front": [...], "back": [...], "skins": ["#..."],
              "accent": "#...", "short": false, "noEars": false}}
  ]
}

Official items are stored as normal Workshop rows with official=1, artist,
license and credit_url. They can be worn, stocked in the armory, used as
trophies and gifted, but not edited or deleted in the Workshop.
"""

import json
import os

OFFICIAL_ART_DIR = os.path.join(os.path.dirname(__file__), "official_art")
DEFAULT_LICENSE = "CC-BY-4.0"
CATEGORIES = ("gear", "hair", "beards", "races", "furniture")


def load_packs(folder: str | None = None) -> list[dict]:
    folder = folder or OFFICIAL_ART_DIR
    if not os.path.isdir(folder):
        return []
    items = []
    for filename in sorted(os.listdir(folder)):
        if not filename.lower().endswith(".json"):
            continue
        path = os.path.join(folder, filename)
        try:
            with open(path, encoding="utf-8") as f:
                pack = json.load(f)
        except Exception as e:
            raise ValueError(f"Bad official art pack {filename}: {e}")
        if not isinstance(pack, dict) or not isinstance(pack.get("items"), list):
            raise ValueError(f"Bad official art pack {filename}: needs an items list")
        default_artist = pack.get("artist") or "Unknown artist"
        default_license = pack.get("license") or DEFAULT_LICENSE
        for entry in pack["items"]:
            if not isinstance(entry, dict):
                raise ValueError(f"Bad official art item in {filename}")
            item = dict(entry)
            item.setdefault("pack", pack.get("pack") or filename[:-5])
            item.setdefault("artist", default_artist)
            item.setdefault("license", default_license)
            items.append(item)
    return items


def sync_official_packs(conn, by_player, folder: str | None = None) -> dict:
    """Insert official pack designs that aren't in the game yet. Skips any
    design whose name already exists (official or private)."""
    import heroes  # late import: heroes imports starter_pack and official_art lazily

    heroes.assert_gm_scope(conn, by_player, None)
    added = {k: 0 for k in CATEGORIES}
    skipped = {k: 0 for k in CATEGORIES}
    for entry in load_packs(folder):
        kind = entry.get("kind")
        name = (entry.get("name") or "").strip()
        if kind == "gear":
            if not name:
                raise ValueError("Official gear needs a name")
            exists = conn.execute(
                "SELECT 1 FROM custom_items WHERE lower(name)=lower(?) LIMIT 1", (name,)
            ).fetchone()
            if exists:
                skipped["gear"] += 1
                continue
            heroes.save_custom_item(
                conn,
                {"name": name, "slot": entry.get("slot"), "rarity": entry.get("rarity") or "common",
                 "color": entry.get("color"), "accent": entry.get("accent"), "pixels": entry.get("pixels"),
                 "remix_of": entry.get("remix_of")},
                by_player, official=True, artist=entry.get("artist"), license=entry.get("license"),
                credit_url=entry.get("credit_url"),
            )
            added["gear"] += 1
        elif kind == "look":
            look_kind = entry.get("look_kind") or entry.get("look") or ""
            if look_kind not in ("hair", "beard", "race"):
                raise ValueError(f"Official look {name or '?'} needs look_kind hair, beard or race")
            if not name:
                raise ValueError("Official look needs a name")
            exists = conn.execute(
                "SELECT 1 FROM custom_looks WHERE kind=? AND lower(name)=lower(?) LIMIT 1", (look_kind, name)
            ).fetchone()
            bucket = {"hair": "hair", "beard": "beards", "race": "races"}[look_kind]
            if exists:
                skipped[bucket] += 1
                continue
            heroes.save_custom_look(
                conn, {"kind": look_kind, "name": name, "data": entry.get("data") or {}, "remix_of": entry.get("remix_of")},
                by_player, official=True, artist=entry.get("artist"), license=entry.get("license"),
                credit_url=entry.get("credit_url"),
            )
            added[bucket] += 1
        elif kind == "furniture":
            import rooms
            if not name:
                raise ValueError("Official furniture needs a name")
            exists = conn.execute(
                "SELECT 1 FROM custom_furniture WHERE lower(name)=lower(?) LIMIT 1", (name,)
            ).fetchone()
            if exists:
                skipped["furniture"] += 1
                continue
            rooms.save_custom_furniture(
                conn, {"name": name, "slot": entry.get("slot"), "rarity": entry.get("rarity") or "common",
                       "price": entry.get("price"), "color": entry.get("color"), "accent": entry.get("accent"),
                       "pixels": entry.get("pixels"), "remix_of": entry.get("remix_of")},
                by_player, official=True, artist=entry.get("artist"), license=entry.get("license"),
                credit_url=entry.get("credit_url"),
            )
            added["furniture"] += 1
        else:
            raise ValueError(f"Unknown official design kind: {kind}")
    return {"added": added, "skipped": skipped}
