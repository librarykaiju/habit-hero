# Art polish checklist

Polish for the art we already have, not a new style. Use it for anything drawn by hand
or generated: heroes and gear, pets, furniture, bosses, the logo. The style rules still
come from `docs/ROOM-ART-RULES.md` and the visual spec in the handoff; this list only
catches the small things that make a sprite look unfinished.

Adapted from the review checklist in Pixel Art Studio
(https://github.com/Gamezxz/pixel-art-studio, MIT).

## How to use it

1. Draw at true size on the real grid (hero 34 x 42, pet 16 x 18, furniture per its
   canvas, tiles 16 x 16). Never scale or rotate a part.
2. Look at it twice: zoomed in (8x) to check pixels, and at the size it will really be
   shown (the character sheet, a phone, the kitchen screen) to check it reads.
3. Go through the list below and write down each failure. Fix, then look again.
   Do at least two rounds before showing Brandon.
4. Show the art at real size next to the existing art it will sit beside, not alone.

## Reads at a glance

- The silhouette alone (fill it with one color) says what it is.
- It still reads at real size on a phone and on the kitchen screen.
- It stands out from what's behind it: the room floor, the wallpaper, the panel color.
- Inner shapes are clumps of 3 or more pixels, not speckles.
- Both eyes, hands and feet are visible, or clearly hidden by the pose, never just missing.

## Light and color

- Light comes from the top left, the same on every part (the auto-shader assumes this;
  hand-placed light and dark paints must agree with it).
- No "pillow shading": the darkest shade must not hug the whole outline. Shade the side
  away from the light.
- No banding: shade bands aren't 1-pixel stripes running parallel to the outline.
- Use the existing paints and palettes. Don't add near-duplicate colors; every color
  must be visibly different from its neighbors.

## Clean pixels

- No stray single pixels, unless it's a deliberate glint (eye shine, sparkle).
- Curves step evenly (1, 2, 3 or 3, 2, 1), not 1, 3, 1, and corners aren't doubled
  into a thick knot.
- Outlines follow one rule per kind of art: heroes, pets and gear get the renderer's
  ink outline; furniture uses its own dark shade with no black outline. One pixel wide.
- Everything is on the same pixel grid: nothing pasted in at another scale.
- Dither only for a texture that needs it, never on small or moving parts (it flickers).

## Animation (rooms, pets, bosses)

- Bob and bounce stay within 2 pixels; nothing pops or slides between frames.
- Watch the loop at least three times; the last frame flows back into the first.
- Keep motion slow and calm (Brandon's room timings: a walk step about 400 ms).

## Before handing over

- Displayed only at whole-number scales (2x, 3x), never 1.5x.
- Screenshot the real page with the new art in place, at desktop and phone width (and
  `party.html?kiosk` at 960 x 540 if it shows on the kitchen screen).
- Say which checks it passed and anything you chose to leave.
