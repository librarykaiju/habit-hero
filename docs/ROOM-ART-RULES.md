# Hero rooms: art and layout rules

These rules settle how a hero room looks. Read them before touching `rooms.py`,
`static/rooms.js` or any furniture art. If a request seems to break one of them,
say so and ask Brandon before building it.

Before showing any new art, run through `docs/ART-POLISH.md`.

Reference feel: classic cozy rooms like Stardew Valley or the Pokémon games.
One room, seen from the front and a little above, with everything drawn the same way.

## Rule 1: one continuous room

- The room is **one picture**, not a wall box and a floor box.
- The back wall fills the top **4 tile rows**. The floor fills the rows below it.
  There is no border, gap or panel line between them, only a baseboard: a 2-pixel
  strip in a darker wallpaper shade where the wall meets the floor.
- The outer frame of the room is the only hard border.
- The trophy shelf is a wall item like any other, not a fixed label in the middle of the wall.

## Rule 2: one viewpoint for everything

Every piece is drawn in **3/4 front view**: you see its front face, plus a thin
strip of its top. No piece is drawn straight from above, and none uses tapering
perspective.

| Piece | How it's drawn |
|---|---|
| Bed | Headboard at the top of the sprite, mattress and blanket seen from the front and a little above, footboard at the bottom. Rectangular, not tapered |
| Desk, dresser, shelf | Front face with drawers, thin top surface above it, legs at the bottom |
| Plant, lamp, tree | Upright, front view |
| Rug | Flat on the floor: a plain rectangle or oval, wider than it is tall (about 2:1), no perspective |
| Wall items (window, picture, clock, banner, shelf) | Straight front view, flat on the wall, **no taper** |

## Rule 3: one pixel size, and canvases sized to the piece

- **1 tile = 16 × 16 art pixels.** Every piece, the hero (34 × 42) and the pet
  (16 × 18) use the same pixel size on screen. Nothing is ever stretched:
  render with a whole-number scale and `preserveAspectRatio="xMidYMax meet"`,
  never `"none"`.
- Each piece has a **footprint** (the floor or wall tiles it covers) and a
  **canvas**. The canvas width is footprint columns × 16. The canvas height is
  footprint rows × 16, **plus up to 32 pixels of overhang** for tall pieces.
- A floor piece is **anchored by the bottom of its canvas** to the bottom of its
  footprint, and the overhang rises above the footprint. A bed or wardrobe on the
  back floor row therefore overlaps the bottom of the wall. That overlap is what
  makes furniture look pushed against the wall. Do not fake it by moving pieces
  up or hiding the baseboard.
- Starter sizes (footprint in tiles, then canvas in pixels):

| Piece | Footprint | Canvas |
|---|---|---|
| Bed | 3 × 3 | 48 × 64 (16 overhang). Wider than the chibi hero, who is 34 pixels wide |
| Desk | 3 × 1 | 48 × 40 (24 overhang) |
| Wardrobe or bookshelf | 2 × 1 | 32 × 48 (32 overhang) |
| Plant, lamp | 1 × 1 | 16 × 32 (16 overhang) |
| Small tree | 1 × 1 | 16 × 48 (32 overhang) |
| Suit of armor, or anything a hero could wear | 2 × 1 | 32 × 48. Match the hero's own body: 18 pixel head, 20 pixel body, 34 pixels tall |
| Big rug | 4 × 2 | 64 × 32 (no overhang) |
| Small rug | 2 × 1 | 32 × 16 (no overhang) |
| Window | 2 × 2 on the wall | 32 × 32 |
| Picture, clock, poster | 1 × 1 on the wall | 16 × 16 |
| Banner, shelf | 2 × 1 on the wall | 32 × 16 |

- The Workshop's Furniture tab shows a canvas of the piece's size, with the
  footprint area marked and the overhang area shaded, instead of a fixed 24 × 24 grid.

## Drawing order

1. Wallpaper and floor
2. Rugs
3. Wall items
4. Floor pieces and the pet, sorted by the **bottom row of their footprint**
   (further back first), then left to right

A piece further forward covers the overhang of the piece behind it.

## Colors and outlines

- Keep the eight paints (main, light, dark, accent, light accent, dark accent, ink, white).
- No black outlines on furniture. The outline is the piece's own dark shade, and
  the renderer does not add an ink outline to furniture.
- Every floor piece except rugs gets a soft contact shadow: one row of a darker floor shade under its base, so it sits on the floor instead of hovering.
- Light comes from the top left: light shade on top and left edges, dark shade on
  the bottom and right.

## How to work on rooms

- **Mockup first.** For any change to how the room looks, make a static mockup
  (`docs/mockups/room-*.html`, not wired into the app) and get Brandon's OK on the
  picture before changing app code.
- Show a whole room, not single pieces: the problems are in how pieces sit together.
- Change one thing per round and say which rule it follows.
- Placement (free grid, ghost footprint, put away) already works. Keep it.
