// Habit Hero: Hero rooms tab (free-placement grid room, furniture shop, colors).
// Art/layout rules: docs/ROOM-ART-RULES.md. 1 tile = 16 art px, 13 cols,
// 4 wall rows + 6 floor rows, canvases sized to each piece + overhang.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  const TILE = 16, COLS = 13, WALL_ROWS = 4, FLOOR_ROWS = 6;
  const ROOM_W = COLS * TILE, FLOOR_Y = WALL_ROWS * TILE, ROOM_H = (WALL_ROWS + FLOOR_ROWS) * TILE;
  const FRAME = 2;
  const VIEW_X = -FRAME, VIEW_Y = -FRAME, VIEW_W = ROOM_W + FRAME * 2, VIEW_H = ROOM_H + FRAME * 2;

  const FURN_TYPES = {
    bed: { label: "Bed", fw: 3, fh: 3, overhang: 16 },
    desk: { label: "Desk or other wide piece", fw: 3, fh: 1, overhang: 24 },
    bookshelf: { label: "Bookshelf, chair or chest", fw: 2, fh: 1, overhang: 32 },
    plant: { label: "Plant, lamp or small table", fw: 1, fh: 1, overhang: 16 },
    tree: { label: "Small tree or tall clock", fw: 1, fh: 1, overhang: 32 },
    rug: { label: "Big rug", fw: 4, fh: 2, overhang: 0 },
    rug_small: { label: "Small rug", fw: 2, fh: 1, overhang: 0 },
    window: { label: "Window", fw: 2, fh: 2, overhang: 0 },
    picture: { label: "Picture, clock or poster", fw: 1, fh: 1, overhang: 0 },
    banner: { label: "Banner, map or shelf", fw: 2, fh: 1, overhang: 0 },
  };
  const WALL_SLOTS = new Set(["window", "picture", "banner"]);
  const RUG_SLOTS = new Set(["rug", "rug_small"]);
  const SLOT_LABELS = Object.fromEntries(Object.entries(FURN_TYPES).map(([k, v]) => [k, v.label]));
  const WALLPAPERS = ["#fbf3e6", "#fde7d6", "#f9d6e0", "#d7eefc", "#d9f5e0", "#e9dcfb", "#fbf0bf", "#e6e3dd"];
  const FLOORS = ["#f0e6d8", "#e8d4bd", "#d9b98c", "#b98a5e", "#d9e4ef", "#cfe8dd", "#eddcda", "#cfc9c2", "#6d6a86"];
  const DEFAULT_WALL = "#fbf3e6", DEFAULT_FLOOR = "#f0e6d8";

  // The owned furniture id currently picked up for placing/moving (null = none).
  let selId = null;

  function mix(a, b, t) {
    if (HH.mix) return HH.mix(a, b, t);
    return a || b;
  }

  function palette(f) {
    const m = f.color || "#8f5a2f", a = f.accent || "#f9c076";
    return { m, l: mix(m, "#ffffff", 0.4), d: mix(m, "#232136", 0.35), a, b: mix(a, "#ffffff", 0.4), e: mix(a, "#232136", 0.35), k: INK, w: "#fffcf6" };
  }

  function typeOf(slot) {
    return FURN_TYPES[slot] || { label: slot || "Furniture", fw: 1, fh: 1, overhang: 0 };
  }

  function meta(o) {
    const t = typeOf(o.slot);
    const fw = o.fw != null ? +o.fw : t.fw;
    const fh = o.fh != null ? +o.fh : t.fh;
    const overhang = o.overhang != null ? +o.overhang : t.overhang;
    const wall = WALL_SLOTS.has(o.slot);
    const rug = RUG_SLOTS.has(o.slot);
    return {
      fw, fh, overhang: wall ? 0 : overhang,
      cw: fw * TILE, ch: fh * TILE + (wall ? 0 : overhang),
      wall, rug, label: t.label,
    };
  }

  function pixelRects(f, pal) {
    return (f.pixels || []).map(([x, y, p]) =>
      `<rect x="${x}" y="${y}" width="1" height="1" fill="${pal[p] || pal.m}"/>`).join("");
  }

  // A piece drawn inside the room SVG at 1 art px per scene unit, anchored by the
  // bottom of its canvas. No stretching; keep the aspect ratio and never use "none".
  function furnSprite(f, x, y) {
    const m = meta(f), pal = palette(f);
    return `<svg x="${x}" y="${y}" width="${m.cw}" height="${m.ch}" viewBox="0 0 ${m.cw} ${m.ch}" preserveAspectRatio="xMidYMax meet" shape-rendering="crispEdges" overflow="visible">${pixelRects(f, pal)}</svg>`;
  }

  function furnIcon(f) {
    const m = meta(f), pal = palette(f);
    return `<svg viewBox="0 0 ${m.cw} ${m.ch}" preserveAspectRatio="xMidYMax meet" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(f.name || "furniture")}" xmlns="http://www.w3.org/2000/svg">${pixelRects(f, pal)}</svg>`;
  }
  HH.furnIcon = furnIcon;

  function roomFor(state, playerId) {
    return (state.payload.rooms || []).find((r) => r.player_id === playerId) || { wallpaper: DEFAULT_WALL, floor: DEFAULT_FLOOR };
  }

  function isWall(slot) { return WALL_SLOTS.has(slot); }
  function isRug(slot) { return RUG_SLOTS.has(slot); }
  function zoneRows(slot) { return isWall(slot) ? WALL_ROWS : FLOOR_ROWS; }
  function isPlaced(o) { return o.x != null && o.y != null; }

  function wallBox(o) {
    const m = meta(o), x = o.x * TILE, y = o.y * TILE;
    const box = { x, y, w: m.cw, h: m.ch, bottom: y + m.ch, foot: { x, y, w: m.cw, h: m.ch }, overhang: 0 };
    return box;
  }
  function floorBox(o) {
    const m = meta(o), x = o.x * TILE;
    const footTop = FLOOR_Y + o.y * TILE, footH = m.fh * TILE, bottom = footTop + footH;
    return {
      x, y: bottom - m.ch, w: m.cw, h: m.ch, bottom,
      foot: { x, y: footTop, w: m.cw, h: footH }, overhang: m.overhang,
    };
  }
  function boxFor(o) { return isWall(o.slot) ? wallBox(o) : floorBox(o); }

  // The same geometry for a piece at a candidate grid cell (used by the ghost).
  function candidate(o, x, y) {
    return boxFor({ ...o, x, y });
  }

  function validPlace(owned, item, x, y) {
    const m = meta(item);
    if (x < 0 || y < 0 || x + m.fw > COLS || y + m.fh > zoneRows(item.slot)) return false;
    if (m.rug) return true; // rugs are underlays and can overlap anything
    for (const p of owned) {
      if (p.id === item.id || !isPlaced(p)) continue;
      const pm = meta(p);
      if (pm.wall !== m.wall || pm.rug) continue;
      if (x < p.x + pm.fw && p.x < x + m.fw && y < p.y + pm.fh && p.y < y + m.fh) return false;
    }
    return true;
  }

  // Nearest valid tile around the tapped cell (makes small taps forgiving on phones).
  function bestCell(owned, item, cell) {
    const m = meta(item);
    const maxX = COLS - m.fw, maxY = zoneRows(item.slot) - m.fh;
    let best = null, bestD = Infinity;
    for (let dy = -2; dy <= 2; dy++) {
      for (let dx = -2; dx <= 2; dx++) {
        const x = cell.x + dx, y = cell.y + dy;
        if (x < 0 || y < 0 || x > maxX || y > maxY) continue;
        if (!validPlace(owned, item, x, y)) continue;
        const d = dx * dx + dy * dy;
        if (d < bestD) { best = { x, y }; bestD = d; }
      }
    }
    return best;
  }

  // ---------------------------------------------------------------- hero in the room
  // Where the hero stands comes from the time of day; what they are doing comes from
  // the stat of the last habit or quest point they earned.
  const ACTIVITIES = {
    STR: { verb: "doing dumbbell curls", pose: "curl", ms: 2800 },
    CON: { verb: "having a healthy snack", pose: "bite", ms: 4800 },
    DEX: { verb: "sweeping up", pose: "sweep", ms: 1600, pace: true },
    INT: { verb: "pacing with a book", pose: "read", ms: 1600, pace: true },
    WIS: { verb: "meditating", pose: "meditate", ms: 2000, cls: "act-float" },
    CHA: { verb: "waving hello", pose: "wave", ms: 1400, cls: "act-wave" },
  };
  const IDLE = { pose: "idle", ms: 1000 };

  function lastStat(payload, playerId) {
    const habits = new Map((payload.habits || []).map((h) => [h.id, h.stat]));
    const quests = new Map((payload.quests || []).map((q) => [q.id, q.stat]));
    for (const l of payload.ledger || []) {  // newest first
      if (l.player_id !== playerId || l.undone || !(l.xp > 0)) continue;
      const stat = l.kind === "habit" ? habits.get(l.ref_id) : l.kind === "quest" ? quests.get(l.ref_id) : null;
      if (stat && ACTIVITIES[stat]) return stat;
    }
    return null;
  }

  function dayPart(hour) {
    if (hour >= 22 || hour < 7) return "night";
    if (hour >= 21) return "bedtime";
    if (hour < 12) return "morning";
    if (hour < 18) return "day";
    return "evening";
  }

  function blockedCells(placed) {
    const blocked = new Set();
    for (const o of placed) {
      const m = meta(o);
      if (m.wall || m.rug) continue;
      for (let dy = 0; dy < m.fh; dy++) for (let dx = 0; dx < m.fw; dx++) blocked.add(`${o.x + dx},${o.y + dy}`);
    }
    return blocked;
  }

  // Nearest open spot for a 2-tile-wide hero to a target cell.
  function nearestOpen(blocked, tx, ty) {
    let best = null, bestD = Infinity;
    for (let y = 0; y < FLOOR_ROWS; y++) for (let x = 0; x < COLS - 1; x++) {
      if (blocked.has(`${x},${y}`) || blocked.has(`${x + 1},${y}`)) continue;
      const d = Math.abs(x - tx) + Math.abs(y - ty) * 1.5;
      if (d < bestD) { best = { x, y }; bestD = d; }
    }
    return best;
  }

  // Starter pieces that share the desk's size but aren't desks. A real desk comes first.
  const WIDE_SPOTS = { "Stone Fireplace": "by the fire", "Upright Piano": "at the piano", "Fish Tank": "by the fish tank" };

  function heroPlan(payload, me, placed, now) {
    const part = dayPart((now || new Date()).getHours());
    const find = (slots) => placed.find((o) => slots.includes(o.slot));
    const bed = find(["bed"]);
    if (part === "night" && bed) return { part, sleeping: true, bed };
    if (part === "bedtime" && bed) return { part, inBed: true, bed };
    const blocked = blockedCells(placed);
    let target = { x: 6, y: 3 }, where = "in the middle of the room";
    const win = find(["window"]),
      desk = placed.find((o) => o.slot === "desk" && !WIDE_SPOTS[o.name]) || find(["desk"]), rug = find(["rug"]) || find(["rug_small"]);
    if (part === "morning" && win) { target = { x: win.x, y: 0 }; where = "by the window"; }
    else if (part === "day" && desk) { target = { x: desk.x + 1, y: desk.y + 1 }; where = WIDE_SPOTS[desk.name] || "at the desk"; }
    else if (part === "evening" && rug) {
      const m = meta(rug);
      target = { x: rug.x + Math.max(0, Math.floor(m.fw / 2) - 1), y: rug.y + m.fh - 1 }; where = "on the rug";
    }
    const cell = nearestOpen(blocked, target.x, target.y);
    const stat = lastStat(payload, me.id);
    // Pacing activities walk one tile back and forth when there is room beside the hero.
    let pace = 0;
    if (cell && stat && ACTIVITIES[stat].pace) {
      const free = (x) => x >= 0 && x < COLS && !blocked.has(`${x},${cell.y}`);
      if (free(cell.x + 2)) pace = TILE;
      else if (free(cell.x - 1)) pace = -TILE;
    }
    return { part, sleeping: part === "night", cell, where, stat, pace };
  }

  // Tiny pixel props, drawn in hero-sprite coordinates (34 x 42) at the hands
  // of each pose frame. hands.l / hands.r are the lower-right pixel of each 2x2 hand.
  function propSvg(stat, hands) {
    const r = (x, y, w, h, c) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}"/>`;
    const ink = INK, [rx, ry] = hands.r, [lx, ly] = hands.l;
    switch (stat) {
      case "STR": // dumbbell in the right hand
        return r(rx - 4, ry - 1, 7, 2, "#5d5878") + r(rx - 5, ry - 3, 2, 6, ink) + r(rx + 2, ry - 3, 2, 6, ink) +
          r(rx - 5, ry - 2, 1, 3, "#8c87a8") + r(rx + 2, ry - 2, 1, 3, "#8c87a8");
      case "CON": // apple
        return r(rx - 2, ry - 3, 4, 4, "#e2574c") + r(rx - 1, ry - 4, 2, 1, "#e2574c") + r(rx - 2, ry - 3, 1, 1, "#f59a90") +
          r(rx, ry - 6, 1, 2, "#6b4226") + r(rx + 1, ry - 6, 2, 1, "#4caf6a");
      case "DEX": // broom held in the right hand
        return r(rx - 1, ry - 11, 1, 16, "#a8743e") + r(rx - 3, ry + 5, 5, 5, "#e9b82f") + r(rx - 3, ry + 5, 5, 1, "#c98a52") +
          r(rx - 2, ry + 9, 1, 1, "#c98a52") + r(rx, ry + 9, 1, 1, "#c98a52");
      case "INT": { // open book held in both hands
        const x = lx - 2, y = ly - 4, w = rx - lx + 4;
        const half = Math.floor(w / 2);
        return r(x, y, w, 8, "#4f64ae") + r(x + 1, y, half - 1, 7, "#fffcf6") + r(x + half, y, w - half - 1, 7, "#fffcf6") +
          r(x + half, y, 1, 7, "#b8c8fb") + r(x + 2, y + 2, half - 3, 1, "#b8c8fb") + r(x + 2, y + 4, half - 4, 1, "#b8c8fb") +
          r(x + half + 2, y + 2, half - 4, 1, "#b8c8fb") + r(x + half + 2, y + 4, half - 3, 1, "#b8c8fb");
      }
      case "WIS": // sparkles
        return `<g class="prop">${r(2, 8, 1, 3, "#f9c076")}${r(1, 9, 3, 1, "#f9c076")}${r(31, 14, 1, 3, "#76d4f9")}${r(30, 15, 3, 1, "#76d4f9")}${r(16, 0, 1, 1, "#fffcf6")}</g>`;
      case "CHA": { // heart rising from the waving hand
        const x = rx - 4, y = ry - 12;
        return `<g class="prop">${r(x + 1, y, 2, 1, "#f976a0")}${r(x + 4, y, 2, 1, "#f976a0")}${r(x, y + 1, 7, 2, "#f976a0")}${r(x + 1, y + 3, 5, 1, "#f976a0")}${r(x + 2, y + 4, 3, 1, "#f976a0")}${r(x + 3, y + 5, 1, 1, "#f976a0")}${r(x + 1, y + 1, 1, 1, "#fffcf6")}</g>`;
      }
      default:
        return "";
    }
  }

  function heroSprite(me, cell, stat, pace) {
    const act = (stat && ACTIVITIES[stat]) || IDLE;
    const frames = HH.heroFrames ? HH.heroFrames(me, act.pose) : [];
    if (!frames.length) return "";
    const n = frames.length, step = act.ms / n;
    const inner = frames.map((fr, i) => {
      const body = fr.svg.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "");
      const anim = n > 1 ? ` style="animation-duration:${act.ms}ms;animation-delay:-${Math.round((n - i) * step)}ms"` : "";
      return `<g class="fr fr${i} fr-n${n}"${anim}>${body}${propSvg(stat, fr.hands)}</g>`;
    }).join("");
    const bottom = FLOOR_Y + (cell.y + 1) * TILE;
    const x = cell.x * TILE - 1, y = bottom - 42;
    return `<g class="room-hero ${act.cls || ""}${pace ? " pacing" : ""}" pointer-events="none" transform="translate(${x} ${y})">
      <g class="hero-move" style="--pace:${pace || 0}px">
        <rect class="hero-shadow" x="9" y="40" width="16" height="2" fill="rgba(35,33,54,.18)"/>
        <g class="hero-body">${inner}</g>
      </g>
    </g>`;
  }

  function sleepSvg(bed) {
    const b = floorBox(bed), x = b.x + 30, y = b.y + 4;
    return `<g class="room-zzz" pointer-events="none" fill="#4f64ae">
      <g class="z z1"><rect x="${x}" y="${y}" width="4" height="1"/><rect x="${x + 2}" y="${y + 1}" width="1" height="1"/><rect x="${x + 1}" y="${y + 2}" width="1" height="1"/><rect x="${x}" y="${y + 3}" width="4" height="1"/></g>
      <g class="z z2"><rect x="${x + 6}" y="${y - 6}" width="5" height="1"/><rect x="${x + 9}" y="${y - 5}" width="1" height="1"/><rect x="${x + 8}" y="${y - 4}" width="1" height="1"/><rect x="${x + 7}" y="${y - 3}" width="1" height="1"/><rect x="${x + 6}" y="${y - 2}" width="5" height="1"/></g>
    </g>`;
  }

  // A body-shaped lump under the blanket: torso, then legs, then two feet at the
  // foot end. Colored from the bed's main color, so custom beds match too.
  function blanketLump(bed, b, asleep) {
    // Shading only, so the blanket's own pattern still shows through: a faint
    // raised tint, a lit left/top edge and a shaded right edge.
    const pal = palette(bed);
    const base = "rgba(255,255,255,.14)";
    const light = mix(pal.m, "#ffffff", 0.45), dark = mix(pal.m, INK, 0.4);
    const cx = 24;
    if (!asleep) {
      // Sitting up: only the two legs show, short, running from the lap to the feet.
      let legs = "";
      for (const lx of [cx - 6, cx + 1]) {
        legs += `<rect x="${lx}" y="34" width="5" height="9" fill="${base}"/>`;
        legs += `<rect x="${lx}" y="34" width="5" height="1" fill="${light}"/><rect x="${lx}" y="35" width="1" height="8" fill="${light}"/>`;
        legs += `<rect x="${lx + 4}" y="35" width="1" height="8" fill="${dark}"/>`;
        legs += `<rect x="${lx}" y="43" width="5" height="3" fill="rgba(255,255,255,.2)"/><rect x="${lx}" y="43" width="5" height="1" fill="${light}"/><rect x="${lx + 4}" y="44" width="1" height="2" fill="${dark}"/>`;
      }
      legs += `<rect x="${cx - 6}" y="46" width="12" height="1" fill="${dark}"/>`;
      return `<g class="blanket-lump" pointer-events="none" transform="translate(${b.x} ${b.y})">${legs}</g>`;
    }
    const top = 31;
    // [y, half-width] rows of the shape, in bed-canvas pixels
    const rows = [];
    for (let y = top; y <= 51; y++) {
      let hw;
      if (y < top + 2) hw = asleep ? 6 : 8;       // shoulders under the covers / lap
      else if (y < 41) hw = asleep ? 8 : 8;       // torso
      else if (y < 48) hw = 6;                    // legs
      else hw = 0;
      rows.push([y, hw]);
    }
    let out = "";
    for (const [y, hw] of rows) {
      if (!hw) continue;
      out += `<rect x="${cx - hw}" y="${y}" width="${hw * 2}" height="1" fill="${base}"/>`;
      out += `<rect x="${cx - hw}" y="${y}" width="1" height="1" fill="${light}"/>`;
      out += `<rect x="${cx + hw - 1}" y="${y}" width="1" height="1" fill="${dark}"/>`;
    }
    out += `<rect x="${cx - 7}" y="${top}" width="${14}" height="1" fill="${light}"/>`;
    out += `<rect x="${cx - 1}" y="${top + 9}" width="2" height="1" fill="${dark}"/>`;   // fold between the legs
    out += `<rect x="${cx}" y="41" width="1" height="7" fill="${dark}"/>`;
    // feet: two bumps
    for (const fx of [cx - 5, cx + 1]) {
      out += `<rect x="${fx}" y="48" width="4" height="3" fill="rgba(255,255,255,.2)"/><rect x="${fx}" y="48" width="4" height="1" fill="${light}"/><rect x="${fx + 3}" y="49" width="1" height="2" fill="${dark}"/>`;
    }
    out += `<rect x="${cx - 8}" y="52" width="16" height="1" fill="${dark}"/>`;          // shadow line under the feet
    return `<g class="blanket-lump" pointer-events="none" transform="translate(${b.x} ${b.y})">${out}</g>`;
  }

  // The hero in bed: sitting up with a book at bedtime, or asleep on the pillow.
  // The posed sprite is clipped at the blanket line so the bed's own blanket
  // covers the rest of them.
  function inBedSvg(me, bed, asleep) {
    const frames = HH.heroFrames ? HH.heroFrames(me, asleep ? "idle" : "meditate") : [];
    if (!frames.length) return "";
    const fr = frames[0], b = floorBox(bed);
    const body = fr.svg.replace(/^<svg[^>]*>/, "").replace(/<\/svg>$/, "");
    const cut = asleep ? 22 : 29;                 // sprite rows kept: head only, or down to the waist
    const x = b.x + Math.round((b.w - 34) / 2), y = b.y + 31 - cut;
    const cid = `hero-bed-clip-${me.id}`;
    const lump = blanketLump(bed, b, asleep);
    let extra = "";
    if (asleep) {
      const look = HH.normalizeLook ? HH.normalizeLook(me.look) : { skin: "#f5d0a9" };
      const lid = mix(look.skin || "#f5d0a9", INK, 0.45);
      for (const ex of [12, 20]) extra += `<rect x="${ex}" y="14" width="2" height="2" fill="${HH.esc(look.skin || "#f5d0a9")}"/><rect x="${ex}" y="15" width="2" height="1" fill="${lid}"/>`;
    } else {
      extra = propSvg("INT", fr.hands);
    }
    return `${lump}<g class="room-hero in-bed" pointer-events="none" transform="translate(${x} ${y})">
      <clipPath id="${cid}"><rect x="0" y="0" width="34" height="${cut}"/></clipPath>
      <g clip-path="url(#${cid})">${body}</g>${asleep ? `<g clip-path="url(#${cid})">${extra}</g>` : extra}
    </g>`;
  }

  function heroCaption(me, plan) {
    if (!plan) return "";
    const name = HH.esc(me.name);
    if (plan.sleeping && plan.bed) return `${name} is asleep. Good night!`;
    if (plan.inBed) return `${name} is reading in bed before lights out.`;
    const act = plan.stat ? ACTIVITIES[plan.stat].verb : "hanging out";
    const why = plan.stat ? ` (last point earned: ${HH.esc(STAT_LABELS[plan.stat] || plan.stat)})` : "";
    return `${name} is ${act} ${plan.where}${why}.`;
  }
  const STAT_LABELS = {
    STR: "Fitness", CON: "Healthy habits", DEX: "Chores", INT: "Reading and learning", WIS: "Self-care", CHA: "Kindness and helping",
  };

  // Floor cell for the pet: prefer the open spot near the middle of the room,
  // never inside a solid floor piece (rugs are fine to stand on).
  function petBlocked(placed, avoid) {
    const blocked = new Set(avoid || []);
    for (const o of placed) {
      const m = meta(o);
      if (m.wall || m.rug) continue;
      for (let dy = 0; dy < m.fh; dy++) for (let dx = 0; dx < m.fw; dx++) blocked.add(`${o.x + dx},${o.y + dy}`);
    }
    return blocked;
  }
  function petCellFor(placed, avoid) {
    const blocked = petBlocked(placed, avoid);
    const cells = [];
    for (let y = 0; y < FLOOR_ROWS; y++) for (let x = 0; x < COLS; x++) {
      if (!blocked.has(`${x},${y}`)) cells.push({ x, y });
    }
    cells.sort((a, b) =>
      (Math.abs(a.x - 7) + Math.abs(a.y - 4) * 1.5) - (Math.abs(b.x - 7) + Math.abs(b.y - 4) * 1.5)
      || b.y - a.y || a.x - b.x);
    return cells[0] || null;
  }

  // How the pet moves: it naps when it's hungry or sleepy and whenever the hero
  // is in bed; otherwise it wanders a few open tiles and now and then trots over
  // to sit beside the hero. anim = {nap} or {wl, wr, vx, vy} in pixels.
  function petAnim(pet, cell, placed, heroCells, plan) {
    if (plan.sleeping || plan.inBed || pet.mood === "napping" || pet.mood === "hungry") return { nap: true };
    const blocked = petBlocked(placed, heroCells);
    const free = (x, y) => x >= 0 && x < COLS && y >= 0 && y < FLOOR_ROWS && !blocked.has(`${x},${y}`);
    let l = 0, r = 0;
    while (l < 3 && free(cell.x - l - 1, cell.y)) l++;
    while (r < 3 && free(cell.x + r + 1, cell.y)) r++;
    let vx = 0, vy = 0;
    if (plan.cell) {
      const spots = [[plan.cell.x - 1, plan.cell.y], [plan.cell.x + 2, plan.cell.y], [plan.cell.x, plan.cell.y + 1]];
      const spot = spots.find(([x, y]) => free(x, y));
      if (spot) { vx = (spot[0] - cell.x) * TILE; vy = (spot[1] - cell.y) * TILE; }
    }
    return { wl: -l * TILE, wr: r * TILE, vx, vy };
  }

  function petSprite(pet, x, y, anim) {
    if (!pet || !HH.creatureSvg) return "";
    anim = anim || {};
    const napping = !!anim.nap;
    const inner = HH.creatureSvg(pet, { mood: napping ? "napping" : pet.mood });
    if (!inner.startsWith("<img")) {
      const sprite = `<svg x="${x}" y="${y}" width="16" height="18" viewBox="0 0 16 18" preserveAspectRatio="xMidYMax meet">${inner}</svg>`;
      if (napping) {
        return `<g class="room-pet pet-nap" pointer-events="none"><g class="pet-breathe" style="transform-origin:${x + 8}px ${y + 18}px">${sprite}</g>
          <g class="room-zzz pet-zzz" font-family="Space Mono, monospace" font-weight="700" fill="#5a5778"><text class="z" x="${x + 13}" y="${y + 6}" font-size="5">z</text><text class="z z2" x="${x + 15}" y="${y + 3}" font-size="6">Z</text></g></g>`;
      }
      const heart = anim.vx || anim.vy ? `<text class="pet-heart" x="${x + 5}" y="${y + 1}" font-size="6" fill="#f9769b">&#9829;</text>` : "";
      return `<g class="room-pet pet-roam" pointer-events="none" style="--wl:${anim.wl || 0}px;--wr:${anim.wr || 0}px;--vx:${anim.vx || 0}px;--vy:${anim.vy || 0}px"><g class="pet-bob">${sprite}</g>${heart}</g>`;
    }
    if (inner.startsWith("<img")) {
      const m = /src="([^"]*)"/.exec(inner);
      const src = m ? m[1] : "";
      return `<g class="room-pet" pointer-events="none"><svg x="${x}" y="${y}" width="16" height="18" viewBox="0 0 16 18" preserveAspectRatio="xMidYMax meet"><image href="${src}" x="1" y="0" width="14" height="18" preserveAspectRatio="xMidYMax meet"/></svg></g>`;
    }
    return `<g class="room-pet" pointer-events="none"><svg x="${x}" y="${y}" width="16" height="18" viewBox="0 0 16 18" preserveAspectRatio="xMidYMax meet">${inner}</svg></g>`;
  }

  // Wood floor: horizontal planks, 8 px tall and 48 px long, staggered row to row.
  // Colors come from the chosen floor color so every swatch becomes its own wood.
  function woodFloor(floor) {
    const base = HH.esc(floor);
    const seam = mix(floor, INK, 0.28), edge = mix(floor, "#ffffff", 0.22);
    const tints = [floor, mix(floor, "#ffffff", 0.07), mix(floor, INK, 0.06), mix(floor, "#ffffff", 0.03)];
    const grain = mix(floor, INK, 0.13);
    // Offsets differ mod 48 (the plank length), so every row is staggered from the one above.
    const offsets = [0, 24, 40, 16];
    let out = `<rect width="96" height="32" fill="${base}"/>`;
    offsets.forEach((off, row) => {
      const y = row * 8;
      for (let k = -1; k < 2; k++) {
        const x0 = off + k * 48;
        const fill = tints[(row * 2 + k + 4) % tints.length];
        const xa = Math.max(0, x0), xb = Math.min(96, x0 + 48);
        if (xb <= xa) continue;
        out += `<rect x="${xa}" y="${y}" width="${xb - xa}" height="7" fill="${fill}"/>`;
        out += `<rect x="${xa}" y="${y}" width="${xb - xa}" height="1" fill="${edge}" opacity=".6"/>`;
        // a little grain: two short streaks per plank
        for (const [gx, gy, gw] of [[8, 3, 6], [27, 5, 9]]) {
          const sx = x0 + gx;
          if (sx >= 0 && sx + gw <= 96) out += `<rect x="${sx}" y="${y + gy}" width="${gw}" height="1" fill="${grain}"/>`;
        }
        if (x0 >= 0 && x0 < 96) out += `<rect x="${x0}" y="${y}" width="1" height="7" fill="${seam}"/>`;
      }
      out += `<rect x="0" y="${y + 7}" width="96" height="1" fill="${seam}"/>`;
    });
    return out;
  }

  // Lights that glow once the room goes dark. glow = [x, y, across, down] in the
  // piece's own art pixels; lit says which of its pixels stay fully bright.
  const LIGHTS = {
    "Floor Lamp": { glow: [8, 9, 46, 42], lit: (x, y) => y <= 14 },
    "Fairy Lights": { glow: [16, 7, 42, 28], lit: (x, y, p) => p !== "d" },
    "Stone Fireplace": { glow: [24, 29, 62, 46], lit: (x, y, p) => p !== "k" && p !== "d" && ((y >= 22 && y <= 35 && x >= 16 && x <= 31) || (y <= 2 && (x === 7 || x === 40))) },
  };
  // [size, how much of the dark stays, share of the warm tint]: many fine steps, brightest in the middle.
  const GLOW_RINGS = Array.from({ length: 14 }, (_, i) => {
    const t = (i + 1) / 14, ease = t * t * (3 - 2 * t);
    return [1.15 - 1.05 * (i / 13), 1 - 0.6 * ease, t];
  });

  function nightSvg(placed, id) {
    const lights = placed.filter((o) => LIGHTS[o.name] && o.official !== 0);
    const dim = (extra) => `<rect class="room-dim" x="0" y="0" width="${ROOM_W}" height="${ROOM_H}" fill="rgba(20,22,58,.45)" pointer-events="none"${extra}/>`;
    if (!lights.length) return dim("");
    // One path per ring for all lights, so overlapping glows join up instead of stacking.
    const rings = GLOW_RINGS.map(([size]) => lights.map((o) => {
      const b = boxFor(o), [gx, gy, w, h] = LIGHTS[o.name].glow, cx = b.x + gx, cy = b.y + gy, rx = w * size, ry = h * size;
      let d = "";
      for (let y = -Math.ceil(ry); y < ry; y++) {
        const half = Math.round(rx * Math.sqrt(Math.max(0, 1 - ((y + 0.5) / ry) ** 2)));
        if (half) d += `M${cx - half} ${cy + y}h${half * 2}v1h${-half * 2}z`;
      }
      return d;
    }).join(""));
    // The bulbs and flames themselves, minus anything standing in front of them.
    let lit = "";
    for (const o of lights) {
      const b = boxFor(o), hidden = new Set();
      for (const p of placed) {
        if (p === o || isWall(p.slot) || isRug(p.slot)) continue;
        const pb = floorBox(p);
        if (!isWall(o.slot) && pb.bottom <= b.bottom) continue;
        for (const [x, y] of p.pixels || []) hidden.add(`${pb.x + x},${pb.y + y}`);
      }
      for (const [x, y, p] of o.pixels || []) {
        if (LIGHTS[o.name].lit(x, y, p) && !hidden.has(`${b.x + x},${b.y + y}`)) lit += `M${b.x + x} ${b.y + y}h1v1h-1z`;
      }
    }
    const grey = (v) => { const c = Math.round(v * 255); return `rgb(${c},${c},${c})`; };
    const mask = (mid, back, col, more) => `<mask id="${mid}" maskUnits="userSpaceOnUse" x="0" y="0" width="${ROOM_W}" height="${ROOM_H}" style="color-interpolation:sRGB">
        <rect width="${ROOM_W}" height="${ROOM_H}" fill="${back}"/>${rings.map((d, i) => `<path d="${d}" fill="${grey(GLOW_RINGS[i][col])}"/>`).join("")}${more}</mask>`;
    // The warm tint is one layer with its own mask: stacking faint layers rounds off into odd colored bands.
    return mask(id, "#fff", 1, `<path d="${lit}" fill="#000"/>`) + mask(id + "-warm", "#000", 2, "") + dim(` mask="url(#${id})"`) +
      `<rect class="room-glow" width="${ROOM_W}" height="${ROOM_H}" fill="#ffc45e" opacity=".17" mask="url(#${id}-warm)" pointer-events="none"/>`;
  }

  function sceneSvg(state, me, room, owned, pet, selItem) {
    const wall = room.wallpaper || DEFAULT_WALL;
    const floor = room.floor || DEFAULT_FLOOR;
    const pid = "room-wall-" + me.id, fid = "room-floor-" + me.id, cid = "room-clip-" + me.id;
    const wallDot = mix(wall, INK, 0.10), wallDark = mix(wall, INK, 0.18);
    const shadowFill = mix(floor, INK, 0.2);
    let out = `<defs>
      <pattern id="${pid}" width="16" height="16" patternUnits="userSpaceOnUse">
        <rect width="16" height="16" fill="${HH.esc(wall)}"/>
        <rect x="7" y="7" width="2" height="2" fill="${wallDot}"/>
        <rect x="15" y="15" width="1" height="1" fill="rgba(255,255,255,.6)"/>
      </pattern>
      <pattern id="${fid}" width="96" height="32" patternUnits="userSpaceOnUse">${woodFloor(floor)}</pattern>
      <clipPath id="${cid}"><rect x="0" y="0" width="${ROOM_W}" height="${ROOM_H}"/></clipPath>
    </defs>`;

    out += `<g clip-path="url(#${cid})">`;
    // Rule 1: one continuous room; wall = top 4 tile rows, floor = 6 rows below.
    out += `<rect x="0" y="0" width="${ROOM_W}" height="${FLOOR_Y}" fill="url(#${pid})"/>`;
    out += `<rect x="0" y="${FLOOR_Y}" width="${ROOM_W}" height="${ROOM_H - FLOOR_Y}" fill="url(#${fid})"/>`;
    out += `<rect x="0" y="0" width="${ROOM_W}" height="3" fill="rgba(255,255,255,.4)"/>`;
    out += `<rect x="0" y="0" width="3" height="${ROOM_H}" fill="rgba(255,255,255,.3)"/>`;
    out += `<rect x="0" y="${FLOOR_Y - 2}" width="${ROOM_W}" height="2" fill="${wallDark}"/>`;

    const placed = owned.filter(isPlaced);
    const rugs = placed.filter((o) => isRug(o.slot))
      .sort((a, b) => boxFor(a).bottom - boxFor(b).bottom || a.x - b.x || a.id - b.id);
    const wallItems = placed.filter((o) => isWall(o.slot)).sort((a, b) => a.id - b.id);
    const solids = placed.filter((o) => !isWall(o.slot) && !isRug(o.slot));

    const itemSvg = (o, box) => {
      const sel = selItem && selItem.id === o.id;
      const f = box.foot;
      const ring = sel
        ? `<rect class="sel-ring" x="${f.x + 0.5}" y="${f.y + 0.5}" width="${f.w - 1}" height="${f.h - 1}" fill="rgba(118,249,175,.12)" stroke="#76f9af" stroke-width="1.5" stroke-dasharray="4 2.5"/>`
        : "";
      return `<g class="room-item${sel ? " selected" : ""}" data-act="room-item" data-id="${o.id}" role="button" tabindex="0">
        <title>${HH.esc(o.name)}</title>
        <rect x="${box.x}" y="${box.y}" width="${box.w}" height="${box.h}" fill="transparent"/>
        ${furnSprite(o, box.x, box.y)}${ring}
      </g>`;
    };

    // 2. rugs (underlays)
    for (const o of rugs) out += itemSvg(o, floorBox(o));

    // Soft contact shadow: 2 rows of a darker floor shade along the bottom of each
    // floor piece except rugs (Rule: colors and outlines).
    for (const o of solids) {
      const box = floorBox(o), sy = box.foot.y + box.foot.h;
      if (box.foot.w > 4) {
        out += `<rect x="${box.foot.x + 2}" y="${sy - 1}" width="${box.foot.w - 4}" height="2" fill="${shadowFill}"/>`;
        out += `<rect x="${box.foot.x + 1}" y="${sy}" width="${box.foot.w - 2}" height="1" fill="${shadowFill}" opacity=".5"/>`;
      }
    }

    // 3. wall items
    for (const o of wallItems) out += itemSvg(o, wallBox(o));

    // 4. floor pieces + pet, sorted by the bottom row of the footprint, then left to right
    const stage = solids.map((o) => {
      const box = floorBox(o);
      return { kind: "item", o, box, sortBottom: box.foot.y + box.foot.h, sortX: box.x, id: o.id };
    });
    const plan = heroPlan(state.payload, me, placed);
    const heroCells = [];
    if (plan.bed && (plan.sleeping || plan.inBed)) {
      const html = inBedSvg(me, plan.bed, !!plan.sleeping) + (plan.sleeping ? sleepSvg(plan.bed) : "");
      stage.push({ kind: "html", html, sortBottom: floorBox(plan.bed).bottom + 0.5, sortX: 0, id: -3 });
    } else if (plan.cell) {
      const bottom = FLOOR_Y + (plan.cell.y + 1) * TILE;
      heroCells.push(`${plan.cell.x},${plan.cell.y}`, `${plan.cell.x + 1},${plan.cell.y}`);
      if (plan.pace) heroCells.push(`${plan.cell.x + (plan.pace > 0 ? 2 : -1)},${plan.cell.y}`);
      stage.push({ kind: "html", html: heroSprite(me, plan.cell, plan.stat, plan.pace), sortBottom: bottom, sortX: plan.cell.x * TILE, id: -2 });
    }
    sceneSvg.lastCaption = heroCaption(me, plan);
    if (pet) {
      const cell = petCellFor(placed, heroCells);
      if (cell) {
        const bottom = FLOOR_Y + (cell.y + 1) * TILE;
        stage.push({
          kind: "html", html: petSprite(pet, cell.x * TILE, bottom - 18, petAnim(pet, cell, placed, heroCells, plan)),
          sortBottom: bottom, sortX: cell.x * TILE, id: -1,
        });
      }
    }
    stage.sort((a, b) => (a.sortBottom - b.sortBottom) || (a.sortX - b.sortX) || (a.id - b.id));
    for (const ent of stage) {
      out += ent.kind === "item" ? itemSvg(ent.o, ent.box) : ent.html;
    }

    // placement grid + ghost preview while a piece is picked up
    if (selItem) {
      const wallMode = isWall(selItem.slot);
      const x0 = 0, y0 = wallMode ? 0 : FLOOR_Y, rows = wallMode ? WALL_ROWS : FLOOR_ROWS;
      out += `<g class="room-grid-guide" stroke="rgba(35,33,54,.20)" stroke-width="0.75" aria-hidden="true">`;
      for (let k = 0; k <= COLS; k++) out += `<path d="M${x0 + k * TILE} ${y0}V${y0 + rows * TILE}"/>`;
      for (let k = 0; k <= rows; k++) out += `<path d="M${x0} ${y0 + k * TILE}H${x0 + COLS * TILE}"/>`;
      out += `</g>`;
    }
    // Lights out: dim the whole room at night.
    if (plan.part === "night") out += nightSvg(placed, "room-night-" + me.id);
    out += `<g id="room-ghost" class="room-ghost" pointer-events="none"></g>`;
    out += `</g>`;

    // Outer frame: the only hard border, drawn outside the room canvas so edge tiles are never clipped.
    out += `<rect x="${-FRAME}" y="${-FRAME}" width="${VIEW_W}" height="${FRAME}" fill="${INK}"/>`;
    out += `<rect x="${-FRAME}" y="${ROOM_H}" width="${VIEW_W}" height="${FRAME}" fill="${INK}"/>`;
    out += `<rect x="${-FRAME}" y="0" width="${FRAME}" height="${ROOM_H}" fill="${INK}"/>`;
    out += `<rect x="${ROOM_W}" y="0" width="${FRAME}" height="${ROOM_H}" fill="${INK}"/>`;

    return `<div class="room-scene"><svg class="room-svg${selId != null ? " placing" : ""}" viewBox="${VIEW_X} ${VIEW_Y} ${VIEW_W} ${VIEW_H}" width="${VIEW_W * 3}" height="${VIEW_H * 3}" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(me.name)}'s room" xmlns="http://www.w3.org/2000/svg">${out}</svg></div>`;
  }

  // Render the room at a whole-number pixel scale that fits its panel.
  function fitRoomScale() {
    const scene = document.querySelector(".room-scene");
    const svg = scene && scene.querySelector(".room-svg");
    if (!svg) return;
    const avail = scene.clientWidth || VIEW_W * 3;
    // Whole-number scale whenever 2x or more fits; on narrow phones, fill the width.
    const scale = avail >= VIEW_W * 2 ? Math.min(4, Math.floor(avail / VIEW_W)) : Math.max(1, avail / VIEW_W);
    svg.style.width = `${Math.floor(VIEW_W * scale)}px`;
    svg.style.height = `${Math.floor(VIEW_H * scale)}px`;
  }
  HH.fitRoomScale = fitRoomScale;

  // Any hero's room, read-only, for the Party page. Returns { svg, caption }.
  HH.roomSceneFor = function (state, player) {
    const owned = (state.payload.player_furniture || []).filter((o) => o.player_id === player.id);
    const pet = (state.payload.pets || []).find((x) => x.player_id === player.id && x.active);
    const svg = sceneSvg(state, player, roomFor(state, player.id), owned, pet, null);
    return { svg, caption: sceneSvg.lastCaption || "" };
  };

  function furnitureTile(c, f, opts) {
    const credit = f.official ? ` · by ${c.esc(f.artist || "Unknown artist")}` : "";
    return `<div class="item-tile rarity-${c.esc(f.rarity)} ${opts && opts.placed ? "equipped" : ""} ${opts && opts.selected ? "selected" : ""}">
      <div class="icon">${furnIcon(f)}</div>
      <div class="nm">${c.esc(f.name)}</div>
      <div class="rar">${c.esc(SLOT_LABELS[f.slot] || f.slot)} · ${c.esc(f.rarity)}${opts && opts.price ? ` · ${opts.price} g` : ""}${credit}</div>
      ${opts && opts.actions ? opts.actions : ""}
    </div>`;
  }

  HH.renderRoom = function (c) {
    const st = c.state, me = st.me;
    const furniture = st.payload.furniture || [];
    const owned = (st.payload.player_furniture || []).filter((o) => o.player_id === me.id);
    if (selId != null && !owned.some((o) => o.id === selId)) selId = null;
    const selItem = selId != null ? owned.find((o) => o.id === selId) : null;
    const room = roomFor(st, me.id);
    const pet = (st.payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const scene = sceneSvg(st, me, room, owned, pet, selItem);

    const colorRow = (label, colors, current, act) => `
      <div class="form-row"><span class="field-label">${label}</span><div class="swatches">
        ${colors.map((col) => `<button type="button" class="swatch-btn ${col === current ? "on" : ""}" data-act="${act}" data-color="${col}" title="${col}" style="background:${col};${col === current ? "outline:3px solid var(--ink);outline-offset:2px" : ""}"></button>`).join("")}
      </div></div>`;

    let selBar;
    if (selItem) {
      const m = meta(selItem);
      const where = m.wall ? "on the wall" : "on the floor";
      selBar = `<div class="room-sel-bar">
        <span>Placing <b>${c.esc(selItem.name)}</b> (${m.fw}×${m.fh}). Tap or drag your finger to a spot ${where}.</span>
        <span class="actions">
          ${isPlaced(selItem) ? `<button class="small ghost" data-act="room-remove" data-id="${selItem.id}">Put away</button>` : ""}
          <button class="small" data-act="room-cancel">Cancel</button>
        </span>
      </div>`;
    } else {
      const caption = sceneSvg.lastCaption ? `<p class="room-caption">${sceneSvg.lastCaption}</p>` : "";
      selBar = `${caption}<p class="muted small-text" style="margin-top:.4rem">Pick a piece from Your furniture below, then tap a tile in the room to place it. Tap a placed piece to move or put it away. Your pet sits in the room with your furniture.</p>`;
    }

    const roomPanel = `<section class="panel room-panel">
      ${c.titleBar("Your room", c.heroColor(me), "")}
      ${scene}
      <div class="panel-body">
        <div class="form">
          ${colorRow("Wallpaper", WALLPAPERS, room.wallpaper, "room-wall")}
          ${colorRow("Floor", FLOORS, room.floor, "room-floor")}
        </div>
        ${selBar}
      </div>
    </section>`;

    const ownedGrid = owned.length
      ? `<div class="item-grid">${owned.map((o) => furnitureTile(c, o, {
          placed: isPlaced(o),
          selected: o.id === selId,
          actions: isPlaced(o)
            ? `<div class="actions"><span class="pill tag">in room</span><button class="small" data-act="room-pick" data-id="${o.id}">Move</button><button class="small ghost" data-act="room-remove" data-id="${o.id}">Put away</button></div>`
            : `<div class="actions"><span class="pill tag">in storage</span><button class="small primary" data-act="room-pick" data-id="${o.id}">Place</button></div>`,
        })).join("")}</div>`
      : `<p class="empty">No furniture yet. Buy some in the Reward shop or find a piece in loot.</p>`;
    const ownedPanel = c.panel("Your furniture", c.PILLS[4], "", ownedGrid);

    return `<div class="stack">
      ${roomPanel}
      ${ownedPanel}
    </div>`;
  };

  // The furniture shop lives in the Reward shop tab with everything else gold buys.
  HH.renderFurnitureShop = function (c) {
    const st = c.state, me = st.me;
    const furniture = st.payload.furniture || [];
    const owned = (st.payload.player_furniture || []).filter((o) => o.player_id === me.id);
    const ownedIds = new Set(owned.map((o) => o.furniture_id));
    const gold = me.gold || 0;
    const shopGrid = furniture.length
      ? `<div class="item-grid">${furniture.map((f) => {
          const own = ownedIds.has(f.id);
          const actions = own
            ? `<div class="actions"><span class="pill tag">owned</span></div>`
            : `<div class="actions"><button class="small gold" data-act="furniture-buy" data-id="${f.id}" ${gold < f.price ? "disabled" : ""}>${gold < f.price ? `Need ${f.price - gold} more` : `${f.price} gold`}</button></div>`;
          return furnitureTile(c, f, { price: f.price, actions });
        }).join("")}</div>`
      : `<p class="empty">The shop is empty right now.</p>`;
    return c.panel("Furniture shop", c.PILLS[5], "", shopGrid + `<p class="muted small-text" style="margin-top:.6rem">Furniture is just for your room. It never changes XP, gold or stats.</p>`);

  };

  // ---------------------------------------------------------------- placement

  function currentState() {
    const h = HH._roomState ? HH._roomState() : null;
    return h ? h.state : null;
  }

  function selectedContext() {
    const st = currentState();
    if (!st || !st.me || selId == null) return null;
    const owned = (st.payload.player_furniture || []).filter((o) => o.player_id === st.me.id);
    const item = owned.find((o) => o.id === selId);
    return item ? { st, owned, item } : null;
  }

  function artPoint(ev, svg) {
    const r = svg.getBoundingClientRect();
    return {
      x: VIEW_X + ((ev.clientX - r.left) / r.width) * VIEW_W,
      y: VIEW_Y + ((ev.clientY - r.top) / r.height) * VIEW_H,
    };
  }

  function eventToCell(ev, item) {
    const svg = document.querySelector(".room-svg");
    if (!svg) return null;
    const p = artPoint(ev, svg);
    const m = meta(item);
    const wall = isWall(item.slot);
    const ox = 0, oy = wall ? 0 : FLOOR_Y;
    let gx = Math.round((p.x - ox) / TILE - m.fw / 2);
    let gy = Math.round((p.y - oy) / TILE - m.fh / 2);
    gx = Math.max(0, Math.min(COLS - m.fw, gx));
    gy = Math.max(0, Math.min(zoneRows(item.slot) - m.fh, gy));
    return { x: gx, y: gy };
  }

  function drawGhost(ev) {
    const ctx = selectedContext();
    const ghost = document.getElementById("room-ghost");
    if (!ghost) return;
    if (!ctx) { ghost.innerHTML = ""; return; }
    const svg = ghost.ownerSVGElement || document.querySelector(".room-svg");
    if (!svg) return;
    const r = svg.getBoundingClientRect();
    if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) {
      ghost.innerHTML = "";
      return;
    }
    const cell = eventToCell(ev, ctx.item);
    if (!cell) return;
    const ok = validPlace(ctx.owned, ctx.item, cell.x, cell.y);
    const box = candidate(ctx.item, cell.x, cell.y);
    const f = box.foot;
    ghost.innerHTML = `<g opacity=".9">
      <rect x="${f.x}" y="${f.y}" width="${f.w}" height="${f.h}" fill="${ok ? "rgba(118,249,175,.24)" : "rgba(249,118,118,.28)"}" stroke="${ok ? "#76f9af" : "#f97676"}" stroke-width="1.5" stroke-dasharray="3 2"/>
      ${furnSprite(ctx.item, box.x, box.y)}
    </g>`;
  }

  function placeSelected(ev) {
    const ctx = selectedContext();
    if (!ctx) return;
    ev.preventDefault();
    ev.stopPropagation();
    const cell = eventToCell(ev, ctx.item);
    if (!cell) return;
    const target = validPlace(ctx.owned, ctx.item, cell.x, cell.y) ? cell : bestCell(ctx.owned, ctx.item, cell);
    if (!target) { HH.flash("That won't fit there.", true); return; }
    const ownedId = ctx.item.id;
    selId = null;
    HH.act(() => HH.api("POST", "/room/place", { owned_id: ownedId, x: target.x, y: target.y }), "Placed!");
  }

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["room-wall"] = (el) => {
      const st = HH._roomState ? HH._roomState() : null;
      const room = st ? roomFor(st.state, st.state.me.id) : { floor: DEFAULT_FLOOR };
      return HH.act(() => HH.api("POST", "/room/colors", { wallpaper: el.dataset.color, floor: room.floor }), "Wallpaper changed.");
    };
    HH.actions["room-floor"] = (el) => {
      const st = HH._roomState ? HH._roomState() : null;
      const room = st ? roomFor(st.state, st.state.me.id) : { wallpaper: DEFAULT_WALL };
      return HH.act(() => HH.api("POST", "/room/colors", { wallpaper: room.wallpaper, floor: el.dataset.color }), "Floor changed.");
    };
    HH.actions["furniture-buy"] = (el) => {
      const st = HH._roomState ? HH._roomState() : null;
      const item = st ? (st.state.payload.furniture || []).find((f) => f.id === +el.dataset.id) : null;
      if (!item) return null;
      if (!window.confirm(`Buy ${item.name} for ${item.price} gold?`)) return null;
      return HH.act(() => HH.api("POST", "/furniture/buy", { furniture_id: item.id }), "Bought! It's in your furniture list.");
    };
    const afterSelect = () => {
      if (HH.rerender) HH.rerender();
      fitRoomScale();
      const panel = document.querySelector(".room-panel");
      if (panel && panel.scrollIntoView) panel.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    HH.actions["room-pick"] = (el) => {
      selId = +el.dataset.id;
      afterSelect();
    };
    HH.actions["room-cancel"] = () => {
      selId = null;
      if (HH.rerender) HH.rerender();
      fitRoomScale();
    };
    HH.actions["room-remove"] = (el) => {
      const id = +el.dataset.id;
      if (selId === id) selId = null;
      return HH.act(() => HH.api("POST", "/room/remove", { owned_id: id }), "Put away.");
    };
    HH.actions["room-item"] = (el) => {
      selId = +el.dataset.id;
      afterSelect();
    };

    // While a piece is picked up, taps on the room canvas place it (capture so
    // tapping another placed piece while placing doesn't just select that piece).
    document.addEventListener("click", (ev) => {
      if (selId == null) return;
      const t = ev.target;
      if (!t || !t.closest || !t.closest(".room-svg")) return;
      placeSelected(ev);
    }, true);

    document.addEventListener("pointermove", (ev) => {
      if (selId != null) drawGhost(ev);
    });

    // Phones and tablets: while a piece is picked up, the room stops scrolling
    // the page (CSS touch-action on .room-svg.placing), the piece follows the
    // finger, and lifting the finger puts it down there.
    let touchDrag = false;
    let skipClick = false;
    document.addEventListener("pointerdown", (ev) => {
      if (selId == null || ev.pointerType === "mouse") return;
      const t = ev.target;
      if (!t || !t.closest || !t.closest(".room-svg")) return;
      touchDrag = true;
      drawGhost(ev);
    });
    document.addEventListener("pointerup", (ev) => {
      if (!touchDrag) return;
      touchDrag = false;
      if (selId == null) return;
      skipClick = true;
      setTimeout(() => { skipClick = false; }, 400);
      placeSelected(ev);
    });
    document.addEventListener("pointercancel", () => { touchDrag = false; });
    document.addEventListener("click", (ev) => {
      if (!skipClick) return;
      const t = ev.target;
      if (t && t.closest && t.closest(".room-svg")) { ev.preventDefault(); ev.stopPropagation(); }
    }, true);

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && selId != null) {
        ev.preventDefault();
        selId = null;
        if (HH.rerender) HH.rerender();
        fitRoomScale();
      }
    });

    // Keep keyboard activation working on placed pieces.
    document.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      const t = ev.target;
      if (!t || !t.classList || !t.classList.contains("room-item")) return;
      ev.preventDefault();
      selId = +t.dataset.id;
      afterSelect();
    });

    window.addEventListener("resize", fitRoomScale);
  }
  boot();
})();
