// Habit Hero avatars: chibi pixel heroes built from a look and equipped gear.
//
// The avatar is painted on a 34x42 grid in named layers (back, legs, body,
// head, face, hair, gear and so on). After painting, every pixel is shaded:
// lighter when the pixel above belongs to another layer, darker when the
// pixel below or to the right does. Layers in FLAT are left alone. An ink
// outline is then drawn on every empty pixel next to a filled one, and the
// grid is written out as SVG runs.
//
// Everything here is cosmetic. Race, body and outfit never change stats.
(function () {
  const HH = (window.HH = window.HH || {});
  const W = 34, H = 42;
  const INK = "#232136", PAPER = "#fffcf6", SHOE = "#5a3a22", BELT = "#5a3a22";
  const MIRROR = (x) => 33 - x;

  const RACES = {
    human: { label: "Human", skins: ["#f5d0a9", "#e8b48a", "#c68642", "#8d5524", "#5c3a21"] },
    elf: { label: "Elf", skins: ["#f7dcc4", "#ecc8a6", "#d9a77a", "#a77c5a", "#6f4e37"] },
    halfling: { label: "Halfling", skins: ["#f5c9a0", "#e2ad84", "#c68a5c", "#8d5a3a"] },
    catfolk: { label: "Cat-folk", skins: ["#f2a65a", "#efe3cf", "#9e9e9e", "#b5835a", "#3a3638"] },
  };
  const BODIES = { m: "He", f: "She", n: "They" };
  const HAIR_STYLES = { short: "Short", long: "Long", ponytail: "Ponytail", bun: "Bun", curly: "Curly", spiky: "Spiky", mohawk: "Mohawk", bald: "Bald" };
  const BEARDS = { none: "None", short: "Short", full: "Full" };
  const OUTFITS = { tunic: "Tunic", robe: "Robe", plate: "Plate" };
  const DEFAULT_LOOK = {
    race: "human", body: "m", hairStyle: "short", beardStyle: "none", outfit: "tunic",
    hair: "#6b4226", eyes: "#3b82f6", beard: "#6b4226", skin: "#f5d0a9", c1: "", c2: "#5d5878",
  };
  HH.AVATAR = { RACES, BODIES, HAIR_STYLES, BEARDS, OUTFITS, DEFAULT_LOOK };

  // Layers that keep their flat color (face details, muzzle, small trims).
  const FLAT = new Set(["face", "muzzlex", "trimx", "stubblex", "forged", "modeled", "beardmodel", "hairmodel"]);

  // Races, hair styles and beards drawn in the character modeler, keyed "custom:<id>".
  // Each has front and back layers of [x, y, paint] cells drawn on a bald human.
  const CUSTOM = { race: {}, hair: {}, beard: {} };
  HH.setCustomLooks = function (list) {
    CUSTOM.race = {}; CUSTOM.hair = {}; CUSTOM.beard = {};
    (list || []).forEach((c) => { if (CUSTOM[c.kind]) CUSTOM[c.kind][c.key] = { ...c.data, label: c.name }; });
  };
  HH.customLooks = CUSTOM;
  HH.lookPalette = (kind, look, def) => lookPalette(kind, normalizeLook(look), def || {});
  // The accent and its light (b) and dark (e) shades.
  const accents = (a) => ({ a, b: mix(a, "#ffffff", 0.4), e: mix(a, INK, 0.35) });
  function lookPalette(kind, look, def) {
    if (kind === "race") {
      const s = look.skin;
      return { s, l: mix(s, "#ffffff", 0.3), d: mix(s, INK, 0.3), ...accents(def.accent || "#f9a9c0"), k: INK, w: PAPER };
    }
    const h = kind === "beard" ? (look.beard || look.hair) : look.hair;
    return { h, l: mix(h, "#ffffff", 0.3), d: mix(h, INK, 0.3), k: INK, w: PAPER };
  }
  function paintModeled(g, cells, pal, dy, layer) {
    (cells || []).forEach(([x, y, p]) => { if (pal[p]) g.set(x, y + dy, pal[p], layer || "modeled"); });
  }

  // Forged gear: [x, y, paint] cells drawn on a human hero (head top at row 7).
  // Paint letters map to colors; trophies pass their material as the main color.
  function forgePalette(color, accent) {
    const m = color || "#a7b1bb";
    return { m, l: mix(m, "#ffffff", 0.4), d: mix(m, INK, 0.35), ...accents(accent || "#f9c076"), k: INK, w: PAPER };
  }
  HH.forgePalette = forgePalette;
  // Rows to shift a forged item so it sits right on other races (halflings are shorter).
  function forgeShift(slot, t) { return slot === "feet" ? 0 : t - 7; }

  function hex(c) {
    const m = /^#?([0-9a-f]{6})$/i.exec(c || "");
    const n = parseInt(m ? m[1] : "888888", 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function mix(a, b, t) {
    const x = hex(a), y = hex(b);
    return "#" + x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, "0")).join("");
  }

  function Grid() {
    const cells = new Array(W * H).fill(null);
    const g = {
      get: (x, y) => (x < 0 || y < 0 || x >= W || y >= H ? null : cells[y * W + x]),
      set(x, y, c, l) { if (x >= 0 && y >= 0 && x < W && y < H) cells[y * W + x] = { c, l }; },
      clear(x, y) { if (x >= 0 && y >= 0 && x < W && y < H) cells[y * W + x] = null; },
      rect(x0, y0, x1, y1, c, l) { for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) g.set(x, y, c, l); },
      // Same rect on both sides of the center line.
      both(x0, y0, x1, y1, c, l) { g.rect(x0, y0, x1, y1, c, l); g.rect(MIRROR(x1), y0, MIRROR(x0), y1, c, l); },
      dot(x, y, c, l) { g.set(x, y, c, l); },
      dots(list, c, l) { list.forEach(([x, y]) => g.set(x, y, c, l)); },
      cells,
    };
    return g;
  }

  function normalizeLook(look, heroColor) {
    const l = { ...DEFAULT_LOOK, ...(look || {}) };
    if (!RACES[l.race] && !CUSTOM.race[l.race]) l.race = "human";
    if (!BODIES[l.body]) l.body = "m";
    if (!HAIR_STYLES[l.hairStyle] && !CUSTOM.hair[l.hairStyle]) l.hairStyle = "short";
    if (!BEARDS[l.beardStyle] && !CUSTOM.beard[l.beardStyle]) l.beardStyle = "none";
    if (!OUTFITS[l.outfit]) l.outfit = "tunic";
    if (!l.c1) l.c1 = heroColor || "#76f9af";
    return l;
  }
  HH.normalizeLook = normalizeLook;

  // Equipped items keyed by slot, as {shape, color}.
  function gearBySlot(items) {
    const out = {};
    (items || []).forEach((i) => {
      if (!i || !i.slot || i.slot === "pet") return;
      out[i.slot] = i.pixels ? { forged: true, pixels: i.pixels, color: i.color, accent: i.accent } : { shape: i.shape, color: i.color || "#a7b1bb" };
    });
    return out;
  }

  function paintForged(g, slot, item, t) {
    const pal = forgePalette(item.color, item.accent), dy = forgeShift(slot, t);
    (item.pixels || []).forEach(([x, y, p]) => {
      if (!pal[p]) return;
      g.set(x, y + dy, pal[p], "forged");
      const cell = g.get(x, y + dy);
      if (cell) cell.s = slot;  // remembered so poses can put held gear away
    });
  }

  function paint(look, allGear) {
    const g = Grid();
    // Built-in gear is drawn by shape below; forged gear is laid on from its pixels.
    const gear = {}, forged = {};
    Object.entries(allGear || {}).forEach(([slot, it]) => { (it.forged ? forged : gear)[slot] = it; });
    const fem = look.body === "f";
    const slim = fem || look.body === "n"; // They: the slim frame with straight sides and a plain face
    const cRace = CUSTOM.race[look.race], cHair = CUSTOM.hair[look.hairStyle], cBeard = CUSTOM.beard[look.beardStyle];
    const half = look.race === "halfling" || !!(cRace && cRace.short), elf = look.race === "elf", cat = look.race === "catfolk";
    const skin = look.skin, hair = look.hair;
    const t = half ? 10 : 7;              // head top
    const hx0 = elf ? 10 : 9, hx1 = MIRROR(hx0); // head left and right
    const T0 = t + 15;                    // torso top
    const legTop = T0 + 9, feetY = 38;
    const sh0 = slim ? 11 : 10;           // shoulder left edge
    const armX = slim ? 9 : 8;            // left arm column
    const handY = T0 + 7;
    const c1 = gear.body ? gear.body.color : look.c1;
    const t0 = t;
    const c2 = look.c2;

    // ---- back: cape, long hair, ponytail, tail
    if (forged.back) paintForged(g, "back", forged.back, t);
    if (gear.back) {
      for (let y = T0; y <= 37; y++) {
        const k = Math.floor((y - T0) / 3);
        g.rect(9 - k, y, MIRROR(9 - k), y, gear.back.color, "back");
      }
    }
    const dy = t - 7; // modeled looks are drawn with the head top at row 7
    if (cRace) paintModeled(g, cRace.back, lookPalette("race", look, cRace), dy, "tail");
    if (cHair && !(gear.head && gear.head.shape === "helm")) paintModeled(g, cHair.back, lookPalette("hair", look, cHair), dy, "backhair");
    if (look.hairStyle === "long") {
      g.rect(hx0 - 1, t + 1, hx1 + 1, t + 19, hair, "backhair");
    }
    if (look.hairStyle === "ponytail") {
      g.rect(hx1, t + 2, hx1 + 2, t + 4, hair, "backhair");
      g.rect(hx1 + 1, t + 5, hx1 + 3, t + 15, hair, "backhair");
      g.rect(hx1 + 2, t + 16, hx1 + 3, t + 17, hair, "backhair");
    }
    if (cat) {
      const tail = [[23, T0 + 8], [24, T0 + 8], [25, T0 + 7], [26, T0 + 6], [27, T0 + 5], [27, T0 + 4], [28, T0 + 3], [28, T0 + 2], [28, T0 + 1], [27, T0]];
      tail.forEach(([x, y], i) => g.rect(x, y, x + 1, y, i > 7 ? mix(skin, "#ffffff", 0.45) : skin, "tail"));
    }

    // ---- legs and feet
    const pants = look.outfit === "plate" ? "#a7b1bb" : c2;
    if (look.outfit !== "robe") g.both(12, legTop, 15, feetY - 1, pants, "legs");
    else g.both(12, 34, 15, feetY - 1, pants, "legs");
    if (gear.feet) {
      g.both(11, feetY - 3, 15, feetY, gear.feet.color, "feet");
      g.both(11, feetY - 3, 15, feetY - 3, mix(gear.feet.color, "#ffffff", 0.35), "feet");
    } else if (half) {
      g.both(10, feetY - 1, 15, feetY, skin, "feet");
      g.dots([[11, feetY - 2], [13, feetY - 2], [MIRROR(11), feetY - 2], [MIRROR(13), feetY - 2]], hair, "feet");
    } else {
      g.both(11, feetY - 1, 15, feetY, SHOE, "feet");
    }

    // ---- torso and outfit
    const torso = look.outfit === "plate" ? "#a7b1bb" : c1;
    g.rect(sh0, T0, MIRROR(sh0), T0 + 8, torso, "body");
    if (fem) { for (let y = T0 + 4; y <= T0 + 6; y++) { g.clear(11, y); g.clear(MIRROR(11), y); } }
    if (look.outfit === "tunic") {
      g.rect(sh0, T0 + 6, MIRROR(sh0), T0 + 6, BELT, "trimx");
      g.rect(16, T0 + 6, 17, T0 + 6, "#e9b82f", "trimx");
      g.rect(15, T0, 18, T0, mix(torso, INK, 0.25), "trimx");
    } else if (look.outfit === "robe") {
      for (let y = T0 + 7; y <= 37; y++) {
        const k = Math.floor((y - T0 - 7) / 3);
        g.rect(11 - k, y, MIRROR(11 - k), y, c1, "body");
      }
      g.rect(10 - Math.floor((37 - T0 - 7) / 3), 37, MIRROR(10 - Math.floor((37 - T0 - 7) / 3)), 37, c2, "trimx");
      g.rect(sh0, T0 + 5, MIRROR(sh0), T0 + 5, c2, "trimx");
      g.rect(16, T0, 17, T0 + 4, mix(c1, INK, 0.2), "trimx");
    } else {
      g.rect(14, T0 + 1, 19, T0 + 8, c1, "tabard");
      g.both(sh0 - 1, T0, sh0 + 2, T0 + 1, "#c3cbd3", "pauldron");
    }

    // ---- arms and hands
    const sleeve = look.outfit === "plate" ? "#a7b1bb" : c1;
    g.both(armX, T0 + 1, armX + 1, T0 + 6, sleeve, "arms");
    const hand = gear.gloves ? gear.gloves.color : skin;

    // ---- weapon (right of the picture), drawn under the hand so the hand grips it
    const wx = MIRROR(armX) - 1;
    if (gear.weapon) {
      const m = gear.weapon.color, shape = gear.weapon.shape;
      if (shape === "sword") {
        g.rect(wx, handY - 12, wx + 1, handY - 2, m, "weapon");
        g.dot(wx, handY - 13, m, "weapon");
        g.rect(wx - 2, handY - 1, wx + 3, handY - 1, mix(m, INK, 0.35), "guard");
        g.rect(wx, handY, wx + 1, handY + 2, SHOE, "grip");
      } else if (shape === "broom") {
        g.rect(wx + 1, handY - 10, wx + 1, handY + 6, "#a8743e", "weapon");
        g.rect(wx - 1, handY + 7, wx + 3, handY + 10, m, "bristle");
        g.rect(wx - 1, handY + 7, wx + 3, handY + 7, BELT, "trimx");
      } else {
        const shaft = shape === "staff" && (m === "#a8743e" || m === "#e8dcc0") ? m : "#a8743e";
        g.rect(wx + 1, handY - 13, wx + 1, 37, shaft, "weapon");
        g.rect(wx, handY - 16, wx + 2, handY - 14, m, "orb");
        g.dot(wx + 1, handY - 17, m, "orb");
      }
    }

    // ---- off-hand (left of the picture)
    if (gear.offhand) {
      const m = gear.offhand.color;
      if (gear.offhand.shape === "shield") {
        g.rect(3, handY - 5, 9, handY + 1, m, "shield");
        g.rect(4, handY + 2, 8, handY + 2, m, "shield");
        g.rect(5, handY + 3, 7, handY + 3, m, "shield");
        g.rect(6, handY - 3, 6, handY - 1, mix(m, "#ffffff", 0.5), "trimx");
      }
    }
    g.both(armX, handY, armX + 1, handY + 1, hand, "hands");
    if (gear.offhand && gear.offhand.shape !== "shield") {
      const m = gear.offhand.color;
      g.rect(4, handY - 1, 9, handY + 4, m, "tome");
      g.rect(9, handY, 9, handY + 3, PAPER, "trimx");
      g.rect(5, handY + 1, 7, handY + 1, mix(m, "#ffffff", 0.5), "trimx");
    }

    // ---- head
    g.rect(hx0, t, hx1, t + 14, skin, "head");
    [[0, 0], [1, 0], [0, 1], [0, 14], [1, 14], [0, 13]].forEach(([dx, dy]) => { g.clear(hx0 + dx, t + dy); g.clear(hx1 - dx, t + dy); });
    if (elf) { g.clear(hx0 + 2, t + 14); g.clear(hx1 - 2, t + 14); g.clear(hx0 + 1, t + 13); g.clear(hx1 - 1, t + 13); }

    // ---- ears
    if (elf) {
      const ey = t + 8;
      g.both(hx0 - 2, ey, hx0 - 1, ey + 2, skin, "ear");
      g.both(hx0 - 3, ey - 1, hx0 - 2, ey, skin, "ear");
      g.both(hx0 - 4, ey - 2, hx0 - 4, ey - 1, skin, "ear");
    } else if (!cat && !(cRace && cRace.noEars)) {
      g.both(hx0 - 1, t + 8, hx0 - 1, t + 10, skin, "ear");
    }

    // ---- face
    const ey = t + 7;
    g.both(12, ey, 13, ey + 1, look.eyes, "face");
    if (cat) {
      g.both(13, ey, 13, ey + 1, INK, "face");
    } else {
      g.dot(12, ey, "#ffffff", "face"); g.dot(MIRROR(13), ey, "#ffffff", "face");
    }
    if (fem) g.dots([[11, ey - 1], [MIRROR(11), ey - 1], [11, ey], [MIRROR(11), ey]], INK, "face");
    if (fem || half) g.dots([[11, ey + 3], [MIRROR(11), ey + 3]], mix(skin, "#f9769b", 0.55), "face");
    if (cat) {
      g.rect(13, t + 9, 20, t + 12, mix(skin, "#ffffff", 0.5), "muzzlex");
      g.rect(14, t + 13, 19, t + 13, mix(skin, "#ffffff", 0.5), "muzzlex");
      g.rect(16, t + 9, 17, t + 9, "#f9769b", "face");
      g.dots([[15, t + 11], [18, t + 11], [16, t + 10], [17, t + 10]], INK, "face");
      g.dots([[10, t + 10], [11, t + 10], [10, t + 12], [MIRROR(10), t + 10], [MIRROR(11), t + 10], [MIRROR(10), t + 12]], mix(skin, INK, 0.6), "face");
    }

    // ---- beard (before the mouth so the mouth shows through)
    const beard = look.beard || hair;
    if (look.beardStyle === "short") {
      g.both(hx0, t + 8, hx0 + 1, t + 12, beard, "beard");
      g.rect(hx0 + 1, t + 12, hx1 - 1, t + 14, beard, "beard");
      g.rect(hx0 + 3, t + 15, hx1 - 3, t + 15, beard, "beard");
    } else if (look.beardStyle === "full") {
      g.both(hx0, t + 7, hx0 + 2, t + 13, beard, "beard");
      g.rect(hx0, t + 11, hx1, t + 15, beard, "beard");
      g.rect(hx0 + 2, t + 16, hx1 - 2, t + 16, beard, "beard");
      g.rect(hx0 + 5, t + 17, hx1 - 5, t + 17, beard, "beard");
      g.rect(14, t + 10, 19, t + 10, beard, "beard");
    }
    if (cBeard) paintModeled(g, cBeard.front, lookPalette("beard", look, cBeard), dy, "beardmodel");
    if (!cat) g.rect(16, t + 12, 17, t + 12, mix(skin, INK, 0.5), "face");

    // ---- hair
    const style = look.hairStyle;
    const helm = gear.head && gear.head.shape === "helm";
    if (cHair || style === "bald") {
      if (cHair && !helm) paintModeled(g, cHair.front, lookPalette("hair", look, cHair), dy, "hairmodel");
    } else if (!helm && style === "mohawk") {
      // Shaved sides with a hint of stubble, and a tall crest down the middle.
      const stubble = mix(skin, hair, 0.35);
      g.rect(hx0 + 2, t, hx1 - 2, t + 3, stubble, "stubblex");
      g.both(hx0, t + 2, hx0 + 1, t + 6, stubble, "stubblex");
      g.rect(16, t - 6, 17, t - 6, hair, "hair");
      g.rect(15, t - 5, 18, t + 4, hair, "hair");
      g.rect(14, t - 3, 19, t + 1, hair, "hair");
    } else if (!helm) {
      g.rect(hx0 + 3, t - 1, hx1 - 3, t - 1, hair, "hair");
      g.rect(hx0 + 1, t, hx1 - 1, t, hair, "hair");
      g.rect(hx0, t + 1, hx1, t + 4, hair, "hair");
      // fringe
      g.rect(hx0, t + 5, hx0 + 4, t + 5, hair, "hair");
      g.rect(14, t + 5, 19, t + 5, hair, "hair");
      g.rect(hx1 - 4, t + 5, hx1, t + 5, hair, "hair");
      g.rect(hx0 + 1, t + 6, hx0 + 2, t + 6, hair, "hair");
      g.rect(hx1 - 2, t + 6, hx1 - 1, t + 6, hair, "hair");
      // sides
      g.both(hx0, t + 5, hx0, t + 8, hair, "hair");
      if (style === "long" || (fem && style !== "spiky")) g.both(hx0, t + 5, hx0, t + 12, hair, "hair");
      else if (look.body === "n" && style !== "spiky") g.both(hx0, t + 5, hx0, t + 10, hair, "hair");
      if (style === "spiky") {
        [hx0 + 2, 15, hx1 - 3].forEach((x) => { g.rect(x, t - 2, x + 1, t - 2, hair, "hair"); g.dot(x + (x < 16 ? 0 : 1), t - 3, hair, "hair"); });
      } else if (style === "curly") {
        [[hx0 + 2, t - 2], [hx0 + 3, t - 2], [15, t - 2], [16, t - 2], [17, t - 2], [18, t - 2], [hx1 - 3, t - 2], [hx1 - 2, t - 2]].forEach(([x, y]) => g.dot(x, y, hair, "hair"));
        g.both(hx0 - 1, t + 2, hx0 - 1, t + 3, hair, "hair");
        g.both(hx0 - 1, t + 6, hx0 - 1, t + 7, hair, "hair");
      } else if (style === "bun") {
        g.rect(14, t - 4, 19, t - 2, hair, "bun");
        g.rect(15, t - 5, 18, t - 5, hair, "bun");
      }
    }

    // ---- head gear
    if (gear.head) {
      const m = gear.head.color, shape = gear.head.shape;
      if (shape === "helm") {
        g.rect(hx0 + 2, t - 2, hx1 - 2, t - 2, m, "gear");
        g.rect(hx0, t - 1, hx1, t + 9, m, "gear");
        for (let y = t + 5; y <= t + 9; y++) for (let x = hx0 + 2; x <= hx1 - 2; x++) g.set(x, y, skin, "head");
        g.both(12, ey, 13, ey + 1, look.eyes, "face");
        g.dot(12, ey, "#ffffff", "face"); g.dot(MIRROR(13), ey, "#ffffff", "face");
        g.rect(16, t - 4, 17, t - 3, look.c1, "crest");
        g.rect(16, t + 1, 17, t + 4, mix(m, INK, 0.3), "trimx");
      } else if (shape === "circlet") {
        g.rect(hx0, t + 3, hx1, t + 3, m, "gear");
        g.rect(16, t + 2, 17, t + 3, "#f976e4", "trimx");
      } else {
        g.rect(hx0 + 2, t - 3, hx1 - 2, t - 3, m, "gear");
        g.rect(hx0, t - 2, hx1, t + 3, m, "gear");
        g.rect(hx0 - 1, t + 4, hx1 + 1, t + 4, mix(m, INK, 0.25), "brim");
      }
    }
    // Cat ears go on last so they poke through hair, caps and circlets.
    if (cat && !helm) {
      const inner = "#f9a9c0";
      for (let i = 0; i < 4; i++) g.both(10, t - 4 + i, 11 + i, t - 4 + i, skin, "ear");
      g.both(11, t - 2, 11, t - 1, inner, "ear");
      g.both(12, t - 1, 12, t - 1, inner, "ear");
    }
    // Modeled race features (horns, snouts, big ears) sit over hair, under gear.
    if (cRace) paintModeled(g, cRace.front, lookPalette("race", look, cRace), dy);
    // Forged gear goes on top of everything except the back piece. Beards, and hair
    // that hangs below the chin, are then put back over a forged shirt, so shirts
    // can be drawn without thinking about who wears them.
    ["feet", "body", "gloves", "offhand", "weapon", "head"].forEach((slot) => {
      if (!forged[slot]) return;
      const over = slot !== "body" ? [] : g.cells.map((c, i) => [c, i]).filter(([c, i]) => c
        && (c.l === "beard" || c.l === "beardmodel" || (c.l === "hairmodel" && i >= T0 * W)));
      paintForged(g, slot, forged[slot], t0);
      over.forEach(([c, i]) => { g.cells[i] = c; });
    });
    g.meta = { t, T0, handY, armX, legTop, feetY };
    return g;
  }

  // ------------------------------------------------------------------ poses
  // Poses move the arm, hand and leg pixels of a painted hero, so they work for
  // every race, outfit and Workshop design without new art. The hero still faces
  // front. Each pose returns frames; each frame also says where the hands are so
  // a held prop (book, dumbbell, apple) can be drawn in them.
  const HELD = new Set(["weapon", "guard", "grip", "bristle", "orb", "shield", "tome"]);
  const isHeld = (c) => HELD.has(c.l) || (c.l === "forged" && ["weapon", "offhand", "gloves"].includes(c.s));
  const LEFT = (x) => x < 17;

  function cloneGrid(g) {
    const n = Grid();
    g.cells.forEach((c, i) => { n.cells[i] = c ? { ...c } : null; });
    n.meta = g.meta;
    return n;
  }
  // Move the cells matching pred by (dx, dy). Moved cells never cover others.
  function shift(g, pred, dx, dy) {
    const moved = [];
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const c = g.get(x, y);
      if (c && pred(c, x, y)) { moved.push([x + dx, y + dy, c]); g.clear(x, y); }
    }
    moved.forEach(([x, y, c]) => { if (!g.get(x, y)) g.set(x, y, c.c, c.l); });
  }
  function clearWhere(g, pred) {
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const c = g.get(x, y); if (c && pred(c, x, y)) g.clear(x, y); }
  }
  function colorAt(g, x, y, fallback) { const c = g.get(x, y); return c ? c.c : fallback; }

  // Lift one foot (frame 1 left, frame 3 right) and swing the opposite arm.
  function walkLegs(g, f) {
    if (f !== 1 && f !== 3) return;
    const lift = f === 1 ? LEFT : (x) => !LEFT(x);
    shift(g, (c, x) => (c.l === "legs" || c.l === "feet") && lift(x), 0, -1);
  }
  function swingArms(g, f) {
    if (f !== 1 && f !== 3) return;
    const armSide = (c) => c.l === "arms" || c.l === "hands" || isHeld(c);
    const fwd = f === 1 ? (x) => !LEFT(x) : LEFT;
    shift(g, (c, x) => armSide(c) && fwd(x), 0, -1);
    shift(g, (c, x) => armSide(c) && !fwd(x), 0, 1);
  }
  function handsAt(g) {
    const m = g.meta, out = { l: [m.armX + 1, m.handY + 1], r: [33 - m.armX, m.handY + 1] };
    return out;
  }
  // Bend one or both arms: clear the forearm and hand below `fromY`, then draw a
  // forearm from the elbow to the hand at (hx, hy) and the hand there.
  function bendArm(g, side, hx, hy) {
    const m = g.meta, x0 = side === "l" ? m.armX : 32 - m.armX;
    const sleeve = colorAt(g, x0, m.T0 + 1, "#76f9af"), skin = colorAt(g, x0, m.handY, "#f5d0a9");
    const elbowY = m.T0 + 3;
    clearWhere(g, (c, x, y) => (c.l === "arms" || c.l === "hands") && (side === "l" ? LEFT(x) : !LEFT(x)) && (y > elbowY || c.l === "hands"));
    const ax = Math.min(x0, hx), bx = Math.max(x0 + 1, hx + 1);
    if (hy >= elbowY) g.rect(ax, Math.min(hy, elbowY + 1), bx, Math.min(hy, elbowY + 1) + 1, sleeve, "forearm");
    else {
      g.rect(x0, hy + 2, x0 + 1, elbowY, sleeve, "forearm");
      // reaching across (to the mouth): join the hand to the raised forearm
      if (Math.abs(hx - x0) > 1) g.rect(Math.min(hx + 2, x0), hy + 1, Math.max(hx - 1, x0 + 1), hy + 2, sleeve, "forearm");
    }
    g.rect(hx, hy, hx + 1, hy + 1, skin, "hands");
    return [hx + 1, hy + 1];
  }

  // arms: free | swing | hold | curl | bite | wave | broom; legs: stand | walk
  const POSES = {
    idle: { legs: "stand", arms: "free", frames: 1 },
    walk: { legs: "walk", arms: "swing", frames: 4 },
    read: { legs: "walk", arms: "hold", frames: 4 },
    sweep: { legs: "walk", arms: "broom", frames: 4 },
    curl: { legs: "stand", arms: "curl", frames: 2 },
    bite: { legs: "stand", arms: "bite", frames: 2 },
    wave: { legs: "stand", arms: "wave", frames: 2 },
    meditate: { legs: "stand", arms: "hold", frames: 1 },
  };
  HH.AVATAR.POSES = POSES;

  function posedFrame(base, poseName, f) {
    const P = POSES[poseName] || POSES.idle;
    const g = cloneGrid(base), m = g.meta;
    let hands = handsAt(g);
    if (P.arms !== "free" && P.arms !== "swing") clearWhere(g, isHeld);
    if (P.legs === "walk") walkLegs(g, f);
    if (P.arms === "swing" || P.arms === "broom") {
      swingArms(g, f);
      const d = f === 1 ? [-1, 1] : f === 3 ? [1, -1] : [0, 0];  // [right dy, left dy]
      hands = { l: [hands.l[0], hands.l[1] + d[1]], r: [hands.r[0], hands.r[1] + d[0]] };
    } else if (P.arms === "hold") {
      const y = m.T0 + 4;
      hands = { l: bendArm(g, "l", 12, y), r: bendArm(g, "r", 20, y) };
    } else if (P.arms === "curl" && f === 1) {
      hands.r = bendArm(g, "r", 32 - m.armX - 1, m.T0 + 1);
    } else if (P.arms === "bite" && f === 1) {
      hands.r = bendArm(g, "r", 19, m.T0 - 1);
    } else if (P.arms === "wave") {
      const x0 = 32 - m.armX, sleeve = colorAt(g, x0, m.T0 + 1, "#76f9af"), skin = colorAt(g, x0, m.handY, "#f5d0a9");
      clearWhere(g, (c, x) => (c.l === "arms" || c.l === "hands") && !LEFT(x));
      const hx = x0 + 1 + f;  // hand tips out and back
      g.rect(x0 + 1, m.T0 - 4, x0 + 2, m.T0 + 1, sleeve, "forearm");
      g.rect(hx, m.T0 - 6, hx + 1, m.T0 - 5, skin, "hands");
      hands.r = [hx + 1, m.T0 - 5];
    }
    return { colors: shade(g), hands };
  }

  // Frames of a posed hero: [{ svg, hands: { l: [x, y], r: [x, y] } }].
  HH.avatarFrames = function (look, opts) {
    const o = opts || {};
    const l = normalizeLook(look, o.color);
    const base = paint(l, gearBySlot(o.gear));
    const P = POSES[o.pose] || POSES.idle;
    const out = [];
    for (let f = 0; f < P.frames; f++) {
      const fr = posedFrame(base, o.pose, f);
      out.push({ svg: toSvg(fr.colors, o.label), hands: fr.hands });
    }
    return out;
  };

  // A forged item on its own, cropped, for bag tiles and slots.
  HH.forgedIconSvg = function (item, label) {
    const pal = forgePalette(item.color, item.accent);
    const px = item.pixels || [];
    if (!px.length) return "";
    const xs = px.map((p) => p[0]), ys = px.map((p) => p[1]);
    const x0 = Math.min(...xs) - 1, y0 = Math.min(...ys) - 1;
    const w = Math.max(...xs) - x0 + 2, h = Math.max(...ys) - y0 + 2, size = Math.max(w, h);
    const ox = x0 - Math.floor((size - w) / 2), oy = y0 - Math.floor((size - h) / 2);
    const has = new Set(px.map(([x, y]) => `${x},${y}`));
    let rects = "";
    px.forEach(([x, y, p]) => { if (pal[p]) rects += `<rect x="${x - ox}" y="${y - oy}" width="1" height="1" fill="${pal[p]}"/>`; });
    // ink outline around the drawing
    px.forEach(([x, y]) => [[1, 0], [-1, 0], [0, 1], [0, -1]].forEach(([dx, dy]) => {
      const k = `${x + dx},${y + dy}`;
      if (!has.has(k)) { has.add(k); rects += `<rect x="${x + dx - ox}" y="${y + dy - oy}" width="1" height="1" fill="${INK}"/>`; }
    }));
    const esc = HH.esc || ((s) => String(s));
    return `<svg viewBox="0 0 ${size} ${size}" shape-rendering="crispEdges" role="img" aria-label="${esc(label || "")}" xmlns="http://www.w3.org/2000/svg">${rects}</svg>`;
  };

  function shade(g) {
    const out = [];
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const cell = g.get(x, y);
        if (!cell || !cell.c) { out.push(null); continue; }
        let c = cell.c;
        if (!FLAT.has(cell.l)) {
          const up = g.get(x, y - 1), dn = g.get(x, y + 1), rt = g.get(x + 1, y);
          if (!up || up.l !== cell.l) c = mix(c, "#ffffff", 0.22);
          else if (!dn || dn.l !== cell.l || !rt || rt.l !== cell.l) c = mix(c, INK, 0.2);
        }
        out.push(c);
      }
    }
    // Ink outline on empty pixels touching a filled one.
    const filled = (x, y) => x >= 0 && y >= 0 && x < W && y < H && out[y * W + x] && out[y * W + x] !== "outline";
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        if (out[y * W + x]) continue;
        if (filled(x - 1, y) || filled(x + 1, y) || filled(x, y - 1) || filled(x, y + 1)) out[y * W + x] = "outline";
      }
    }
    return out.map((c) => (c === "outline" ? INK : c));
  }

  function toSvg(colors, label) {
    let rects = "";
    for (let y = 0; y < H; y++) {
      let x = 0;
      while (x < W) {
        const c = colors[y * W + x];
        let run = 1;
        while (x + run < W && colors[y * W + x + run] === c) run++;
        if (c) rects += `<rect x="${x}" y="${y}" width="${run}" height="1" fill="${c}"/>`;
        x += run;
      }
    }
    const esc = HH.esc || ((s) => String(s));
    return `<svg class="avatar-svg" viewBox="0 0 ${W} ${H}" shape-rendering="crispEdges" role="img" aria-label="${esc(label || "Hero")}" xmlns="http://www.w3.org/2000/svg">${rects}</svg>`;
  }

  // look: a player's saved look; items: their equipped inventory rows.
  HH.avatarSvg = function (look, opts) {
    const o = opts || {};
    const l = normalizeLook(look, o.color);
    return toSvg(shade(paint(l, gearBySlot(o.gear))), o.label);
  };

  // A plain wooden doll the size of a human hero, for drawing gear on. It has no
  // hair, clothes or face, only faint eye marks to help place masks and hats.
  HH.mannequinSvg = function (label) {
    const g = paint(normalizeLook({ hairStyle: "bald" }), {}), wood = "#d2a679", eyes = mix(wood, INK, 0.35);
    g.cells.forEach((c, i) => {
      if (!c) return;
      const y = Math.floor(i / W), eye = c.l === "face" && y < g.meta.t + 10;
      if (eye) { c.c = eyes; return; }
      c.c = wood;
      if (c.l === "face") c.l = "head";
      else if (c.l === "trimx") c.l = "body";
    });
    return toSvg(shade(g), label || "Mannequin");
  };

  // Convenience for a player row plus the payload's inventory.
  HH.playerAvatar = function (player, payload, color) {
    const gear = ((payload && payload.inventory) || []).filter((i) => i.player_id === player.id && i.equipped);
    return HH.avatarSvg(player.look, { gear, color, label: player.name });
  };
})();
