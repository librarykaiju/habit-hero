#!/usr/bin/env python3
"""Gather the Python files the Worker needs into cloudflare/build/src.

The game's own code is copied unchanged from the top folder, so there is one
version of the rules. Run it before every `pywrangler dev` or `pywrangler deploy`.
"""

import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "build" / "src"
GAME = ("heroes", "boss", "campaign", "clock", "dashboard_compat", "games", "loot", "official_art", "pets", "push", "rooms",
        "starter_pack")


def build(extra=()) -> str:
    """Returns the build id. `extra` files are for tests and land beside the Worker's own."""
    files = {f"{name}.py": (ROOT / f"{name}.py").read_bytes() for name in GAME}
    for path in [*sorted((HERE / "worker").glob("*.py")), *map(Path, extra)]:
        if path.name in files:
            raise SystemExit(f"{path.name} is also the name of a game file")
        files[path.name] = path.read_bytes()
    packs = {p.name: p.read_text(encoding="utf-8") for p in sorted((ROOT / "official_art").glob("*.json"))}
    digest = hashlib.sha256()
    for name in sorted(files):
        digest.update(name.encode() + b"\0" + files[name] + b"\0")
    digest.update(repr(packs).encode())
    build_id = digest.hexdigest()[:16]
    files["build_info.py"] = (f'"""Made by cloudflare/build.py."""\nBUILD_ID = {build_id!r}\n'
                              f"OFFICIAL_PACKS = {packs!r}\n").encode("utf-8")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for name, data in files.items():
        (OUT / name).write_bytes(data)
    return build_id


if __name__ == "__main__":
    print(f"Built version {build(sys.argv[1:])} in {OUT}")
