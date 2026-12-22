"""Rebuild the logo files from static/logo.js, the logo's only source.

    python tools/build_logo.py          # writes static/favicon.svg and static/apple-touch-icon.png
    python tools/build_logo.py --check  # exits 1 if either file is out of date

Standard library only (the PNG is written with zlib), like the rest of the app.
"""
import re
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
TOUCH_SIZE = 180  # Apple's home-screen icon size


def read_logo(path=STATIC / "logo.js"):
    src = path.read_text(encoding="utf-8")
    rows_block = re.search(r"rows:\s*\[(.*?)\]", src, re.S).group(1)
    rows = re.findall(r'"([^"]*)"', rows_block)
    pal_block = re.search(r"palette:\s*\{(.*?)\}", src, re.S).group(1)
    palette = dict(re.findall(r'(\w)\s*:\s*"(#[0-9a-fA-F]{6})"', pal_block))
    if not rows or len({len(r) for r in rows}) != 1:
        raise ValueError("logo.js rows must all be the same width")
    return rows, palette


def svg(rows, palette):
    """Same output as HH.pixels in static/items.js: one rect per run of a colour."""
    w, h = len(rows[0]), len(rows)
    rects = []
    for y, row in enumerate(rows):
        x = 0
        while x < w:
            c, run = row[x], 1
            while x + run < w and row[x + run] == c:
                run += 1
            if c in palette:
                rects.append(f'<rect x="{x}" y="{y}" width="{run}" height="1" fill="{palette[c]}"/>')
            x += run
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" shape-rendering="crispEdges" '
            f'role="img" aria-label="Habit Hero">{"".join(rects)}</svg>\n')


def png(rows, palette, size=TOUCH_SIZE):
    """Square RGB PNG, nearest-neighbour scaled; leftover pixels padded with the edge colour."""
    w, h = len(rows[0]), len(rows)
    scale = size // max(w, h)
    pad_x, pad_y = (size - w * scale) // 2, (size - h * scale) // 2
    rgb = {k: bytes.fromhex(v[1:]) for k, v in palette.items()}
    edge = rgb.get(rows[0][0], b"\x00\x00\x00")
    raw = bytearray()
    for py in range(size):
        raw.append(0)  # filter: none
        gy = min(max((py - pad_y) // scale, 0), h - 1)
        for px in range(size):
            gx = min(max((px - pad_x) // scale, 0), w - 1)
            inside = 0 <= py - pad_y < h * scale and 0 <= px - pad_x < w * scale
            raw += rgb.get(rows[gy][gx], edge) if inside else edge

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def outputs():
    rows, palette = read_logo()
    return {
        STATIC / "favicon.svg": svg(rows, palette).encode("utf-8"),
        STATIC / "apple-touch-icon.png": png(rows, palette),
    }


def main(argv):
    stale = [p for p, data in outputs().items() if not p.exists() or p.read_bytes() != data]
    if "--check" in argv:
        for p in stale:
            print(f"out of date: {p.relative_to(ROOT)} (run python tools/build_logo.py)")
        return 1 if stale else 0
    for p, data in outputs().items():
        p.write_bytes(data)
        print("wrote", p.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
