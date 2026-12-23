// Habit Hero pets: creature sprites and the Pet tab.
// Sprites are original pixel art authored as half-width letter strings and
// mirrored. A creature is its line's top rows stacked on a stage body.
// o = ink, b = body, l = light, d = dark, e = eye, p = cheek/inner ear,
// a = line accent, g = leaf, s = stone, w = shine.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});

  const BODIES = {
    baby: [
      "....oooo", "..oolbbb", ".olbbbbb", ".obbbbbb", "obbbeebb", "obbbeebb",
      "obpbbbbb", "obbbbbbb", ".obbbbbb", "..oddddd", "...ooooo",
    ],
    grown: [
      "...ooooo", "..olllbb", ".olbbbbb", "obbbbbbb", "obbbeebb", "obbbeebb",
      "obpbbbbb", "obbbbbbb", "obbbbbbb", ".odddddd", ".obo.obo", ".ooo.ooo",
    ],
    elder: [
      "..oooooo", ".olllbbb", "olbbbbbb", "obbbbbbb", "obbdddbb", "obbbeebb", "obbbeebb",
      "obpbbbbb", "obbbbbbb", "obbbbbbb", ".odddddd", ".obbo.ob", ".oooo.oo",
    ],
  };

  const TOPS = {
    pebblepup: {
      baby: ["......oo", "..oo.oss"],
      grown: ["..oo.ooo", ".odo.oss", ".odoosss"],
      elder: [".g...ooo", "oggooggs", "osssssss"],
    },
    sproutle: {
      baby: [".....ogg", "......og", ".......o"],
      grown: ["...oo.og", "..oggoog", "..ogggog"],
      elder: ["..oggggo", ".ogggggg", "oggdgggg", ".ogo.ogo"],
    },
    dustbunny: {
      baby: ["....o.o.", "...olol."],
      grown: [".oo.....", ".opo....", ".opo....", "..opo..."],
      elder: [".oo.....", ".opo....", ".opo.ooo", "..opoaaa"],
    },
    bookwyrm: {
      baby: ["...ooooo", "..oppppp", "..oddddd"],
      grown: ["oo......", "opo....o", "oppo..ob", ".oppo.ob"],
      elder: ["ooo....o", "oppo..ob", "opppo.ob", ".oppoob."],
    },
    moonmoth: {
      baby: ["...o....", "....o...", ".....o.."],
      grown: ["..o.....", "...o....", "oo..o...", "oaao...."],
      elder: ["..oa....", "...o....", "ooo.o...", "oaaao..."],
    },
    emberkit: {
      baby: ["..o....a", "..oo..aa", "..obo.oo"],
      grown: [".o......", ".oo....a", ".obo..aa", ".obbo.oo"],
      elder: [".o.....a", ".oo...aa", ".obo.oaa", ".obbo.oo"],
    },
    kaiju: {
      baby: [".......o", "......oa"],
      grown: [".......o", "..o...oa", ".oao.oaa"],
      elder: ["..o....o", ".oao..oa", ".oaao.oa", "..oaooaa"],
    },
  };

  const SLIME = [
    "........", "......oo", "....oolb", "...olllb", "..olbbbb", ".obbbbbb", ".obbeebb",
    "obbbeebb", "obbbbbbb", "obpbbbbb", "obbbbbbb", "obdbbbbb", ".ooooooo",
  ];
  const EGG = [
    "......oo", ".....owl", "....olll", "...ollll", "...olbll", "..olllll", "..olllbl",
    "..olllll", "..ollbll", "..olllll", "...olllb", "....oooo",
  ];

  const LINE_COLORS = {
    pebblepup: "#f976e4", sproutle: "#76f9af", dustbunny: "#f9c076", bookwyrm: "#76d4f9",
    moonmoth: "#7692f9", emberkit: "#f99176", slime: "#76f9af", kaiju: "#76e9f9",
  };
  const ACCENTS = {
    pebblepup: "#a7b1bb", sproutle: "#3fae5a", dustbunny: "#fffcf6", bookwyrm: "#fffcf6",
    moonmoth: "#f9f3a0", emberkit: "#ff6b2c", slime: "#ffffff", kaiju: "#f9c076",
  };

  function mirror(rows) {
    return rows.map((r) => r + r.split("").reverse().join(""));
  }

  // Apply the mood to the eyes: sleeping eyes close to a line, awake eyes get a shine.
  function eyes(rows, mood) {
    const grid = rows.map((r) => r.split(""));
    const isE = (x, y) => grid[y] && grid[y][x] === "e";
    const out = grid.map((r) => r.slice());
    grid.forEach((r, y) => r.forEach((c, x) => {
      if (c !== "e") return;
      if (mood === "napping" && isE(x, y + 1)) out[y][x] = "b";
      else if (mood !== "napping" && !isE(x - 1, y) && !isE(x, y - 1)) out[y][x] = "w";
    }));
    return out.map((r) => r.join(""));
  }

  function rowsFor(pet) {
    const line = pet.line;
    if (!line || pet.stage === "egg") return { rows: mirror(EGG), egg: true };
    if (line === "slime") {
      const base = mirror(SLIME);
      if (pet.stage === "elder") return { rows: mirror(["...o.o.o", "...oaoao"]).concat(base) };
      return { rows: base };
    }
    const stage = BODIES[pet.stage] ? pet.stage : "baby";
    const top = (TOPS[line] || TOPS.sproutle)[stage] || [];
    return { rows: mirror(top.concat(BODIES[stage])) };
  }

  function creatureSvg(pet, opts) {
    if (!pet) return "";
    if (pet.drawing) {
      return `<img class="drawing-pet" src="${HH.esc(pet.drawing)}" alt="${HH.esc(pet.name || "drawing")}">`;
    }
    const mood = (opts && opts.mood) || pet.mood || "happy";
    const { rows, egg } = rowsFor(pet);
    const body = pet.color || LINE_COLORS[pet.line] || "#f9c076";
    const mix = HH.mix || ((c) => c);
    const sil = opts && opts.silhouette;
    const palette = sil
      ? { o: "#232136", b: "#4a4766", l: "#5a5778", d: "#3a3754", e: "#4a4766", w: "#4a4766", p: "#4a4766", a: "#4a4766", g: "#4a4766", s: "#4a4766" }
      : egg
      ? { o: "#232136", l: "#fffcf6", b: "#f9c076", w: "#ffffff" }
      : {
          o: "#232136", b: body, l: mix(body, "#ffffff", 0.45), d: mix(body, "#232136", 0.3), e: "#232136",
          w: "#ffffff", p: "#f9769b", a: ACCENTS[pet.line] || "#f9c076", g: "#3fae5a", s: "#a7b1bb",
        };
    // Pad to a common canvas so babies look small next to elders.
    const H = 18, W = 16;
    const drawn = egg || sil ? rows : eyes(rows, mood);
    const padTop = Math.max(0, H - drawn.length);
    const canvas = Array.from({ length: padTop }, () => ".".repeat(W)).concat(drawn);
    return HH.pixels(canvas, palette, pet.name || "pet").replace("<svg ", '<svg class="creature" ');
  }
  HH.creatureSvg = creatureSvg;

  // ---------------------------------------------------------------- party bosses
  // Weekly party bosses are full 32x32 letter grids (not mirrored), drawn with the
  // same auto-shading and ink outline as the heroes: every letter is its own layer,
  // e/w/k/p stay flat, and the top-left pixel of each eye gets a white shine.
  // opts.state: "normal", "hurt" (white flash) or "defeated" (dazed + stars).
  const BOSS_SPRITES = {
    laundry_golem: {
      palette: { b: "#76d4f9", a: "#d9a066", n: "#9a6a3a", p: "#f9769b", g: "#76f9af", w: "#fffcf6", k: "#232136" },
      rows: [
        "................................", "........wwppp......gggww........", "........pppppp.....ggggg........", "...........ppp.....ggg..........",
        "...........ppp.....ggg..........", ".............bbbbbb.............", "..ww..bbbbbbbbbbbbbbbbbbbb......", "..ww..bbbbbbbbbbbbbbbbbbbb......",
        "......bbbbeebbbbbbbbeebbbb......", "......bbbbeebbbbbbbbeebbbb......", "......bbbbeebbbbbbbbeebbbb......", "......bbbbbbbbbbbbbbbbbbbb......",
        "......bbbbbbbkkkkkkbbbbbbb......", "..pppppbbbbkkbbbbbbkkbbbbb......", "..pppppbbbbbbbbbbbbbbbbbbb......", ".ppppppaaaaaaaaaaaaaaaaaaaa.....",
        ".ppppppaaaaaaaaaaaaaaaaaaaa.....", ".ppppppaaaaaaaaaaaaaaaaaaa......", ".ppppppaaaaaaaaaaaaaaaaaaa......", ".ppppppannnaannnaannnannna......",
        ".ggggggaaaaaaaaaaaaaaaaaaa......", ".ggggggaaaaaaaaaaaaaaaaaaa......", "...pppannnannnaannnannnaaappp...", "..pppppaaaaaaaaaaaaaaaaaappppp..",
        ".pppppppaaaaaaaaaaaaaaaappppppp.", ".pppppppnnnaannnaannnannppppppp.", ".pppppppaaaaaaaaaaaaaaaappppppp.", "..pppppaaaaaaaaaaaaaaaaaappppp..",
        "...ppp..bbbbaaaaaaaabbbb..ppp...", ".......bbbbbb......bbbbbb.......", ".......bbbbbb......bbbbbb.......", "................................",
      ],
      defeated: [
        "................................", "........wwppp......gggww........", "........pppppp.....ggggg........", "...........ppp..y..ggg..........",
        "...........ppp.yyy.ggg..........", ".............bbbybb..........y..", "..ww..bbbbbbbbbbbbbbbbbbbb..yyy.", "..ww..bbbbbbbbbbbbbbbbbbbb...y..",
        "......bbbbkkbbbbbbbbkkbbbb......", "..y...bbbbkkbbbbbbbbkkbbbb......", ".yyy..bbbbkkbbbbbbbbkkbbbb......", "..y...bbbbbbbbkkkkbbbbbbbb......",
        "......bbbbbbbbkkkkbbbbbbbb......", "..pppppbbbbbbbkkkkbbbbbbbb......", "..pppppbbbbbbbbbbbbbbbbbbb......", ".ppppppaaaaaaaaaaaaaaaaaaaa.....",
        ".ppppppaaaaaaaaaaaaaaaaaaaa.....", ".ppppppaaaaaaaaaaaaaaaaaaa......", ".ppppppaaaaaaaaaaaaaaaaaaa......", ".ppppppannnaannnaannnannna......",
        ".ggggggaaaaaaaaaaaaaaaaaaa......", ".ggggggaaaaaaaaaaaaaaaaaaa......", "...pppannnannnaannnannnaaappp...", "..pppppaaaaaaaaaaaaaaaaaappppp..",
        ".pppppppaaaaaaaaaaaaaaaappppppp.", ".pppppppnnnaannnaannnannppppppp.", ".pppppppaaaaaaaaaaaaaaaappppppp.", "..pppppaaaaaaaaaaaaaaaaaappppp..",
        "...ppp..bbbbaaaaaaaabbbb..ppp...", ".......bbbbbb......bbbbbb.......", ".......bbbbbb......bbbbbb.......", "................................",
      ],
    },
    dust_bunny_king: {
      palette: { b: "#cfc6dd", q: "#f9a9c0", y: "#e9b82f", r: "#f9769b", a: "#f9c076", n: "#8f5a2f", w: "#fffcf6", k: "#232136" },
      rows: [
        "................................", "...............yy...............", "........bbby...yy...ybbb........", ".......bbqbyy..yy..yybqbb.......",
        ".......bqqqyyyyyyyyyyqqqb.......", ".......bqqqyyyyrryyyyqqqb.aaa...", ".......bqqqb........bqqqbaaaaa..", ".......bqqqb........bqqqbaaaaa..",
        ".......bqqqb...bbb..bqqqb.aaaaa.", ".......bbbbb.bbbbbbbbbbbb.aaaaa.", ".......bbbbbbbbbbbbbbbbbbaaaaaa.", "......bbbbbbbbbbbbbbbbbbbaaaaa..",
        "......bbbbbbbbbbbbbbbbbbbbaa....", "......bbbbbbbbbbbbbbbbbbbbb.....", ".......bbbbbbbbbbbbbbbbbbb......", "......bbbbeebbbbbbbbeebbbbb..nn.",
        "....bbbbbbeebbbbbbbbeebbbbbbbnn.", "...bbbbbbbeebbbbbbbbeebbbbbbnn..", "...bbbbbbbbbbbbbbbbbbbbbbbbbnn..", "...bbbbbbbbbbbbkkbbbbbbbbbbbnn..",
        "...bbbbbqqbbbbkkkkbbbbqqbbbnnb..", "...bbbbbbbbbbbkwwkbbbbbbbbbnnb..", "....bbbbbbbbbbkwwkbbbbbbbbbnn...", "........bbbbbbbbbbbbbbbbb.nn....",
        "........bbbbbbbbbbbbbbbbb.nn....", ".......bbbbbbbbbbbbbbbbbbbnn....", ".......bbbbbbbbbbbbbbbbbbb......", ".......bbbbbbbbbbbbbbbbbbb......",
        ".......bbbbbbb.....bbbbbbb......", "........bbbbb.......bbbbb.......", "................................", "................................",
      ],
      defeated: [
        "................................", "...............yy...........y...", "........bbby...yy...ybbb...yyy..", ".......bbqbyy..yy..yybqbb...y...",
        ".......bqqqyyyyyyyyyyqqqb.......", ".......bqqqyyyyrryyyyqqqb.aaa...", ".......bqqqb........bqqqbaaaaa..", "...y...bqqqb........bqqqbaaaaa..",
        "..yyy..bqqqb...bbb..bqqqb.aaaaa.", "...y...bbbbb.bbbbbbbbbbbb.aaaaa.", ".......bbbbbbbbbbbbbbbbbbaaaaaa.", "......bbbbbbbbbbbbbbbbbbbaaaaa..",
        "......bbbbbbbbbbbbbbbbbbbbaa....", "......bbbbbbbbbbbbbbbbbbbbb.....", ".......bbbbbbbbbbbbbbbbbbb......", "......bbbbkkbbbbbbbbkkbbbbb..nn.",
        "....bbbbbbkkbbbbbbbbkkbbbbbbbnn.", "...bbbbbbbkkbbbbbbbbkkbbbbbbnn..", "...bbbbbbbbbbbbbbbbbbbbbbbbbnn..", "...bbbbbbbbbbbbkkbbbbbbbbbbbnn..",
        "...bbbbbqqbbbbkkkkbbbbqqbbbnnb..", "...bbbbbbbbbbbkrrkbbbbbbbbbnnb..", "....bbbbbbbbbbkrrkbbbbbbbbbnn...", "........bbbbbbbbbbbbbbbbb.nn....",
        "..y.....bbbbbbbbbbbbbbbbb.nn....", ".yyy...bbbbbbbbbbbbbbbbbbbnn....", "..y....bbbbbbbbbbbbbbbbbbb......", ".......bbbbbbbbbbbbbbbbbbb......",
        ".......bbbbbbb.....bbbbbbb......", "........bbbbb.......bbbbb.......", "................................", "................................",
      ],
    },
    sock_hydra: {
      palette: { g: "#76f9af", p: "#f9769b", b: "#76d4f9", u: "#7692f9", a: "#f9c076", w: "#fffcf6", k: "#232136" },
      rows: [
        "................................", "...............gg...............", ".............gggggg.............", "............gggggggg............",
        "............geegggee............", "............geegggee............", ".....ppppp..gggggggg..bbbbb.....", "....ppppppp.ggwkkwgg.bbbbbbb....",
        "...peepppeep.gkkkkg.beebbbeeb...", "...peepppeep..gggg..beebbbeeb...", "...ppppppppp..gggg..bbbbbbbbb...", "...ppwkkwpppp.wwww.bbbwkkwbbb...",
        "....pkkkkpppp.gggg.bbbkkkkbb....", ".....pppppppp.gggg.bbbbbbbb.....", "..........pwwwggggwwwb..........", "...........pppggggbbb...........",
        "..........wpppggggbbbw..........", ".........wwwwwwwwwwwwww.........", ".........wwwwwwwwwwwwww.........", "........uuuwwwwwwwwwwuuu........",
        "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuauaaauuuuuuuu......",
        "......uuuuuuuaaaaauuuuuuuu......", "......uuuuuuuaaauauuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......",
        ".....uuuwwwwuuuuuuuuwwwwuuu.....", ".....uuuuu...uuuuuu...uuuuu.....", ".....uuuuu............uuuuu.....", "................................",
      ],
      defeated: [
        "................................", "...............gg...............", "..y..........gggggg..........y..", ".yyy........gggggggg........yyy.",
        "..y.........gkkgggkk.........y..", "............gkkgggkk............", ".....ppppp..gggggggg..bbbbb.....", "....ppppppp.ggkkkkgg.bbbbbbb....",
        "...pkkpppkkp.gggggg.bkkbbbkkb...", "...pkkpppkkp..gggg..bkkbbbkkb...", "...ppppppppp..gggg..bbbbbbbbb...", "...ppkkkkpppp.wwww.bbbkkkkbbb...",
        "....ppppppppp.gggg.bbbbbbbbb....", ".....pppppppp.gggg.bbbbbbbb.....", "..........pwwwggggwwwb..........", "...........pppggggbbb...........",
        "..y.......wpppggggbbbw..........", ".yyy.....wwwwwwwwwwwwww.........", "..y......wwwwwwwwwwwwww.........", "........uuuwwwwwwwwwwuuu........",
        "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuauaaauuuuuuuu......",
        "......uuuuuuuaaaaauuuuuuuu......", "......uuuuuuuaaauauuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......", "......uuuuuuuuuuuuuuuuuuuu......",
        ".....uuuwwwwuuuuuuuuwwwwuuu.....", ".....uuuuu...uuuuuu...uuuuu.....", ".....uuuuu............uuuuu.....", "................................",
      ],
    },
    couch_dragon: {
      palette: { c: "#76e9f9", h: "#f9c076", t: "#f9c076", y: "#e9b82f", b: "#7692f9", w: "#fffcf6", k: "#232136", r: "#f99176" },
      rows: [
        "................................", "........rr............rr........", "........rrr..........rrr........", "...bb....rrr..hhhh..rrr....bb...",
        "..bbbb....rrhhhhhhhhrr....bbbb..", "..bbbbbbb..hhhhhhhhhh..bbbbbbb..", "..bbbbbbb.heehhhhhheeh.bbbbbbb..", "..bbbbbbb.heehhhhhheeh.bbbbbbb..",
        "..bbbbbb..heehhhhhheeh..bbbbbb..", ".bbbbbbbb.hhhhhhhhhhhh.bbbbbbbb.", ".bbbbbbbb..hhhhhhhhhh..bbbbbbbb.", "..bbbbbb..cchhhhhhhhcc..bbbbbb..",
        "..bbbbbb.ccchkkhhkkhccc.bbbbbb..", "...bbbb.cccchhhhhhhhcccc.bbbb...", "....bb.cccchkkkkkkkkhcccc.rr....", ".......ccccchwhhhhwhcccccrrrr...",
        "...hhhhcccccccchhcccccccrrrrr...", "..hhhhhhcccccccccccccccchhrrhh..", "..hhhhhhcyyccccyyccccyychhtthh..", "..hhhhhhcyyccccyyccccyychhtthh..",
        "..hhhhhhcccccccccccccccchhhtth..", "..hhhhhhcccccccccccccccchhhhtt..", "..hhhhhhhhhhhhhhhhhhhhhhhhhhhtt.", "..hhhhhhhhhhhhhhhhhhhhhhhhhhhtt.",
        "..hhhhhhhhhhhhhhhhhhhhhhhhhhht..", "..hhhhhhhhhhhhhhhhhhhhhhtthttt..", "...hhhhhhhhhhhhhhhhhhhhhhtttt...", "........hhhhh......hhhhh........",
        "........hhhhh......hhhhh........", "........hhhhh......hhhhh........", "................................", "................................",
      ],
      defeated: [
        "................................", "........rr.....y......rr........", "..y.....rrr...yyy....rrr.....y..", ".yyyb....rrr..hyhh..rrr....byyy.",
        "..ybbb....rrhhhhhhhhrr....bbby..", "..bbbbbbb..hhhhhhhhhh..bbbbbbb..", "..bbbbbbb.hkkhhhhhhkkh.bbbbbbb..", "..bbbbbbb.hkkhhhhhhkkh.bbbbbbb..",
        "..bbbbbb..hkkhhhhhhkkh..bbbbbb..", ".bbbbbbbb.hhhhhhhhhhhh.bbbbbbbb.", ".bbbbbbbb..hhhhhhhhhh..bbbbbbbb.", "..bbbbbb..cchhhhhhhhcc..bbbbbb..",
        "..bbbbbb.ccchkkhhkkhccc.bbbbbb..", "...bbbb.cccchhhhhhhhcccc.bbbb...", "....bb.cccchhkkkkkkhhcccc.rr....", ".......ccccchhhhhhhhcccccrrrr...",
        "...hhhhcccccccchhcccccccrrrrr...", "..hhhhhhcccccccccccccccchhrrhh..", "..hhhhhhcyyccccyyccccyychhtthh..", "..hhhhhhcyyccccyyccccyychhtthh..",
        "..hhhhhhcccccccccccccccchhhtth..", "..hhhhhhcccccccccccccccchhhhtt..", "..hhhhhhhhhhhhhhhhhhhhhhhhhhhtt.", "..hhhhhhhhhhhhhhhhhhhhhhhhhhhtt.",
        "..hhhhhhhhhhhhhhhhhhhhhhhhhhht..", "..hhhhhhhhhhhhhhhhhhhhhhtthttt..", "...hhhhhhhhhhhhhhhhhhhhhhtttt...", "........hhhhh......hhhhh........",
        "........hhhhh......hhhhh........", "........hhhhh......hhhhh........", "................................", "................................",
      ],
    },
  };
  const BOSS_FLAT = new Set(["e", "w", "k", "p"]);
  function bossSvg(sprite, opts) {
    const b = BOSS_SPRITES[sprite];
    if (!b) return "";
    const o = opts || {};
    const state = o.state || "normal";
    const rows = state === "defeated" ? b.defeated : b.rows;
    const W = 32, H = 32, INK = "#232136";
    const mix = HH.mix || ((c) => c);
    const pal = {};
    for (const k of Object.keys(b.palette)) {
      pal[k] = state === "hurt" && k !== "k" && k !== "e" ? mix(b.palette[k], "#ffffff", 0.7) : b.palette[k];
    }
    const at = (x, y) => (x >= 0 && x < W && y >= 0 && y < H) ? (rows[y][x] || ".") : ".";
    const isEye = (x, y) => at(x, y) === "e";
    const grid = Array.from({ length: H }, () => Array(W).fill(null));
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const ch = at(x, y);
      if (ch === "." || !pal[ch]) continue;
      let c = pal[ch];
      if (ch === "e" && !isEye(x - 1, y) && !isEye(x, y - 1)) c = "#ffffff";
      else if (state === "hurt" && ch === "e") c = INK;
      else if (!BOSS_FLAT.has(ch)) {
        if (at(x, y - 1) !== ch) c = mix(c, "#ffffff", 0.22);
        else if (at(x, y + 1) !== ch || at(x + 1, y) !== ch) c = mix(c, INK, 0.2);
      }
      grid[y][x] = c;
    }
    const filled = (x, y) => x >= 0 && x < W && y >= 0 && y < H && grid[y][x] !== null;
    const out = grid.map((r) => r.slice());
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      if (out[y][x] === null && (filled(x - 1, y) || filled(x + 1, y) || filled(x, y - 1) || filled(x, y + 1))) out[y][x] = INK;
    }
    let rects = "";
    for (let y = 0; y < H; y++) {
      let x = 0;
      while (x < W) {
        const c = out[y][x];
        let run = 1;
        while (x + run < W && out[y][x + run] === c) run++;
        if (c) rects += `<rect x="${x}" y="${y}" width="${run}" height="1" fill="${c}"/>`;
        x += run;
      }
    }
    return `<svg class="boss-svg" viewBox="0 0 ${W} ${H}" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(o.label || "Party boss")}" xmlns="http://www.w3.org/2000/svg">${rects}</svg>`;
  }
  HH.bossSvg = bossSvg;

  // ------------------------------------------------------------------ Pet tab

  function meter(c, label, value, color) {
    return `<div class="meter-row"><span>${label}</span>${c.bar(value, color, true)}<span class="num">${value}</span></div>`;
  }

  HH.renderPet = function (c) {
    const st = c.state, me = st.me;
    const mine = (st.payload.pets || []).filter((p) => p.player_id === me.id);
    const pet = mine.find((p) => p.active) || mine[0];
    const treats = me.treats || 0;
    const lines = st.payload.pet_lines || {};
    const shimmers = me.shimmers || 0;
    const gamesOn = !!(st.payload.games && st.payload.games.enabled);
    const shimmerBtn = pet && pet.stage !== "egg" && shimmers > 0
      ? `<button class="small" data-act="pet-shimmer" data-id="${pet.id}">Give a Shimmer treat (${shimmers})</button>` : "";
    let main;
    if (!pet) {
      main = c.panel("Pet", c.PILLS[0], "~/pets/stable.txt", `<p class="empty">No pet yet.</p>`);
    } else if (pet.stage === "egg") {
      const have = Math.min(pet.hatch_days || 0, pet.hatch_need || 7), need = pet.hatch_need || 7;
      main = c.panel("A mysterious egg", c.PILLS[3], "~/pets/egg.txt", `
        <div class="pet-stage" style="--pet-bg:${HH.mix("#f9c076", "#fffcf6", 0.5)}">${creatureSvg(pet)}</div>
        <p style="margin-top:.75rem"><strong>${have} of ${need} habit days.</strong> Your egg hatches after a week of habit days, into a pet that matches the habits you did most${mine.some((p) => p.line) ? ", picking a kind you don't have yet" : ""}.</p>
        ${c.bar(Math.round(have / need * 100), c.PILLS[3])}`);
    } else {
      const bubble = pet.mood === "hungry" ? "treat?" : pet.mood === "napping" ? "z Z" : "♥";
      const next = pet.next_stage_at;
      const lineInfo = lines[pet.line] || {};
      main = c.panel(pet.name, pet.color, `~/pets/${c.slug(pet.name)}.pet`, `
        <div class="pet-stage mood-${c.esc(pet.mood)}" style="--pet-bg:${HH.mix(pet.color, "#fffcf6", 0.55)}">
          <span class="bubble">${bubble}</span>${creatureSvg(pet)}<div class="hearts" id="hearts"></div>
        </div>
        <div class="card-head" style="margin-top:.75rem">
          <h3 style="margin:0">${c.esc(pet.name)}</h3>
          <span class="pill tag">${c.esc(pet.stage)} ${c.esc(lineInfo.name || pet.line_name || "")}</span>
        </div>
        <div class="meters" style="margin:.75rem 0">
          ${meter(c, "Full", pet.full, c.PILLS[4])}
          ${meter(c, "Happy", pet.happy, c.PILLS[1])}
          ${meter(c, "Bond", next ? Math.min(100, Math.round(pet.bond / next * 100)) : 100, c.PILLS[7]).replace(/<span class="num">\d+<\/span>/, `<span class="num">${pet.bond}</span>`)}
        </div>
        <div class="actions">
          <button class="primary" data-act="pet-feed" data-id="${pet.id}" ${treats < 1 ? "disabled" : ""}>Give a treat (${treats} left)</button>
          ${gamesOn ? `<button class="gold" data-act="pet-play" data-id="${pet.id}">Play</button>` : ""}
          <button data-act="pet-pat" data-id="${pet.id}" ${pet.played_today ? "disabled" : ""}>${pet.played_today ? "Pat (done today)" : "Pat"}</button>
          ${shimmerBtn}
        </div>
        <p class="muted small-text" style="margin-top:.6rem">${gamesOn ? "Play opens the pet mini games. Pat is the quick one-tap play. " : ""}When meters are low, pets just nap. ${next ? `Bond ${pet.bond} of ${next} to grow.` : "Fully grown into an elder."}</p>
        <details><summary>Rename</summary><form class="actions" data-form="pet-rename" data-id="${pet.id}" style="margin-top:.5rem"><input name="name" maxlength="24" value="${c.esc(pet.name)}" aria-label="Pet name"><button class="small primary" type="submit">Save</button></form></details>`);
    }

    const about = c.panel("About pets", c.PILLS[5], "~/pets/readme.txt", `
      <div class="pet-about">
        <p><strong>Hatching.</strong> Every hero starts with an egg. A week of habit days hatches it into the pet that matches the habits you did most.</p>
        <p><strong>Care.</strong> Treats fill Full, play fills Happy, and care builds Bond, which only goes up. Each habit day earns a treat, and quests earn one (two if hard). Pets never get sick or run away.</p>
        <p><strong>Collecting.</strong> Each time a pet grows up, a new egg appears. It hatches into a kind you don't have yet. Once you have all six, an extra egg cracks into a Shimmer treat that gives a pet a new color. Rare pets come from loot.</p>
      </div>`);

    // Field guide: every kind of pet, with the ones not found yet as silhouettes.
    const owned = new Set(mine.map((p) => p.line).filter(Boolean));
    const guideOrder = ["pebblepup", "sproutle", "dustbunny", "bookwyrm", "moonmoth", "emberkit", "slime", "kaiju"];
    const guide = c.panel("Pet field guide", c.PILLS[7], "~/pets/field-guide.txt", `
      <div class="pet-guide">${guideOrder.map((line) => {
        const info = lines[line] || {};
        const have = owned.has(line);
        const sample = { line, stage: "grown", name: info.name || line, mood: "happy" };
        const pic = have ? creatureSvg(sample) : creatureSvg({ ...sample, color: "#232136" }, { silhouette: true });
        const how = info.stat ? `${info.stat} habits` : "rare loot";
        return `<div class="guide-entry ${have ? "found" : "unfound"}">${pic}<strong>${have ? c.esc(info.name || line) : "???"}</strong><span class="muted">${how}</span></div>`;
      }).join("")}</div>
      <p class="muted small-text" style="margin-top:.6rem">${owned.size} of ${guideOrder.length} found.</p>`);

    // Stable room: the pets that aren't out wander around. Tap one to bring it out.
    const resting = mine.filter((p) => p !== pet);
    const stable = mine.length > 1 ? c.panel("Stable", c.PILLS[5], "~/pets/stable.txt", `
      <div class="pet-room" style="--room-n:${resting.length}">${resting.map((p, i) => {
        const dur = 9 + (i * 3.7) % 7, delay = -((i * 2.3) % dur);
        return `<button class="stable-pet" data-act="pet-active" data-id="${p.id}" title="Bring ${c.esc(p.name)} out"
          style="--x:${Math.round(6 + (i + 0.5) / resting.length * 76)}%;--dur:${dur.toFixed(1)}s;--delay:${delay.toFixed(1)}s;--hop:${(0.7 + (i % 3) * 0.15).toFixed(2)}s">
          <span class="stable-pet-body">${creatureSvg(p, { mood: p.stage === "egg" ? "egg" : "happy" })}</span><span class="stable-pet-name">${p.stage === "egg" ? `Egg ${Math.min(p.hatch_days || 0, p.hatch_need || 7)}/${p.hatch_need || 7}` : c.esc(p.name)}</span></button>`;
      }).join("")}</div>
      <p class="muted small-text" style="margin-top:.6rem">Tap a pet to bring it out. Only the pet that's out gets hungry or sleepy.</p>`) : "";

    const drawingsOn = ["1", "true", "on"].includes(String(c.setting("pet_drawings", "0")));
    const gm = me.is_gm && drawingsOn ? c.panel("Drawing to pet", c.PILLS[2], "~/gm/drawing.txt", `
      <form class="form" data-form="pet-drawing">
        <div class="form-row"><label>For</label><select name="player_id">${c.options((st.payload.players || []).map((p) => [p.id, p.name]))}</select></div>
        <div class="form-row"><label>Line</label><select name="line">${c.options(Object.entries(lines).filter(([, v]) => v.stat).map(([k, v]) => [k, `${v.name} (${v.stat})`]))}</select></div>
        <div class="form-row"><label>Name</label><input name="name" maxlength="24" placeholder="Doodle"></div>
        <div class="form-row"><label>Drawing</label><input type="file" name="image" accept="image/png,image/jpeg,image/webp" required></div>
        <div class="actions"><button class="primary" type="submit">Bring it to life</button></div>
      </form>`) : "";
    return `<div class="stack">${about}
      <div class="grid two"><div class="stack">${main}</div><div class="stack">${guide}</div></div>
      ${stable}${gm}</div>`;
  };

  function hearts() {
    const box = document.getElementById("hearts");
    if (!box) return;
    for (let i = 0; i < 6; i++) {
      const s = document.createElement("span");
      s.textContent = "♥";
      s.style.left = 20 + Math.random() * 60 + "%";
      s.style.animationDelay = i * 120 + "ms";
      box.appendChild(s);
    }
  }

  // Shrink a photo of a drawing so it stores small.
  function readDrawing(file) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      const url = URL.createObjectURL(file);
      img.onload = () => {
        const max = 320, scale = Math.min(1, max / Math.max(img.width, img.height));
        const cv = document.createElement("canvas");
        cv.width = Math.round(img.width * scale);
        cv.height = Math.round(img.height * scale);
        cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
        URL.revokeObjectURL(url);
        resolve(cv.toDataURL("image/webp", 0.85));
      };
      img.onerror = () => reject(new Error("Could not read that picture"));
      img.src = url;
    });
  }

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["pet-feed"] = (el) => HH.act(() => HH.api("POST", "/pet/feed", { pet_id: +el.dataset.id }), "Yum!");
    // One-tap play ("Pat"): the old instant Play. pet-play now opens the game picker (games.js).
    HH.actions["pet-pat"] = async (el) => {
      const res = await HH.act(() => HH.api("POST", "/pet/play", { pet_id: +el.dataset.id }), "So much fun!");
      if (res) hearts();
    };
    HH.actions["pet-shimmer"] = (el) => HH.act(() => HH.api("POST", "/pet/shimmer", { pet_id: +el.dataset.id }), "Sparkle! A brand new color.");
    HH.actions["pet-active"] = (el) => HH.act(() => HH.api("POST", "/pet/active", { pet_id: +el.dataset.id }), "Swapped pets.");
    HH.forms["pet-rename"] = (f, d) => HH.act(() => HH.api("POST", "/pet/rename", { pet_id: +f.dataset.id, name: d.name }), "Renamed.");
    HH.forms["pet-drawing"] = async (f, d) => {
      const file = f.querySelector('input[type="file"]').files[0];
      if (!file) return HH.flash("Pick a picture first.", true);
      try {
        const image = await readDrawing(file);
        return HH.act(() => HH.api("POST", "/pet/drawing", { player_id: +d.player_id, line: d.line, name: d.name || "Doodle", image }), "A drawing came to life!");
      } catch (e) {
        HH.flash(e.message, true);
      }
    };
  }
  boot();
})();
