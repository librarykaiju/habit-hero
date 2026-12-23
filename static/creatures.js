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

  // ------------------------------------------------------------------ Pet care: Brush + Tricks
  // Brush: mud splats on the active, hatched pet, rubbed off for +2 Bond once
  // a day. Tricks: copy a 3-move pattern to earn 1 of 3 stars; 3 stars learns
  // the trick, in order (High-five, Spin, Bow). One practice a day per pet
  // spends 1 treat, only when the third move finishes. Tricks are cosmetic.
  const CARE_ART = {
    mud: {
      w: 11, h: 8,
      palette: { o: "#232136", l: "#a8743e", m: "#6b4226", d: "#5a3a22" },
      rows: [
        "....oo.oo..",
        "...ommommo.",
        "..ommmmmmmo",
        ".ommlllmmmo",
        "ommmmmmdddo",
        ".oooddodoo.",
        "...oddoo...",
        "....oo.....",
      ],
    },
    bubble: {
      w: 7, h: 7,
      palette: { o: "#232136", w: "#ffffff", l: "#d7eefc", b: "#76d4f9" },
      rows: [
        "..ooo..",
        ".owwlo.",
        "owwwllo",
        "owwwllo",
        "olllbbo",
        ".olbbo.",
        "..ooo..",
      ],
    },
    sparkle: {
      w: 5, h: 5,
      palette: { o: "#232136", y: "#f9c076", w: "#fffcf6" },
      rows: [
        "..o..",
        ".oyo.",
        "oywyo",
        ".oyo.",
        "..o..",
      ],
    },
    brush: {
      w: 12, h: 12,
      palette: { o: "#232136", l: "#d9b98c", m: "#a8743e", g: "#e9b82f", p: "#f9769b", w: "#fbb3c4", d: "#d9507a" },
      rows: [
        ".........oo.",
        "........olmo",
        ".......olmo.",
        "......olmo..",
        ".....olmo...",
        "....ogggo...",
        "...oppppo...",
        "..oppppppo..",
        "..owppddpo..",
        "..opppdddo..",
        "...opdddo...",
        "....oooo....",
      ],
    },
  };

  // A decorative letter-grid sprite (the surrounding button/label carries the text).
  function careSprite(name) {
    const a = CARE_ART[name];
    if (!a) return "";
    let rects = "";
    a.rows.forEach((row, y) => {
      let x = 0;
      while (x < a.w) {
        const ch = row[x];
        let run = 1;
        while (x + run < a.w && row[x + run] === ch) run++;
        if (a.palette[ch]) rects += `<rect x="${x}" y="${y}" width="${run}" height="1" fill="${a.palette[ch]}"/>`;
        x += run;
      }
    });
    return `<svg viewBox="0 0 ${a.w} ${a.h}" shape-rendering="crispEdges" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">${rects}</svg>`;
  }
  HH.careSprite = careSprite;

  const CARE_DIRS = ["left", "up", "down", "right"];
  const CARE_GLYPH = { left: "\u2190", up: "\u2191", down: "\u2193", right: "\u2192" };
  const CARE_DIR_LABEL = { left: "Step left", up: "Hop up", down: "Dip down", right: "Step right" };
  const CARE_KEY_DIR = { ArrowLeft: "left", ArrowUp: "up", ArrowDown: "down", ArrowRight: "right" };
  // Mud splat centers inside the 176 px pet wrap, kept off the eyes and cheeks.
  const CARE_SPOTS = [{ x: 26, y: 18 }, { x: 82, y: 55 }, { x: 31, y: 82 }, { x: 68, y: 87 }];
  const CARE_BRUSH_TAP = 0.36;
  const CARE_BRUSH_RATE = 1.15;
  const CARE_BRUSH_HIT = 27;
  const CARE_BOND_FALLBACK = 2;
  const CARE_STARS_FALLBACK = 3;

  let care = null;          // active brush or practice session for the active pet
  let keepCare = false;     // true only while this module re-renders for its own mode
  let partialBrush = null;  // { petId, spots } kept after "Stop for now"
  let brushDown = false, brushPointerId = null, brushX = 0, brushY = 0, brushLast = 0, brushRaf = null;
  let brushFinishTimer = null, practiceTimer = null, showTimer = null;

  function careStateNow() { return HH._roomState().state; }
  function carePetById(id) {
    const payload = careStateNow().payload || {};
    return (payload.pets || []).find((p) => p.id === id) || null;
  }
  function careTrickById(pet, trickId) {
    return ((pet && pet.tricks) || []).find((t) => t.id === trickId) || null;
  }
  function careBubbleFor(pet) {
    return pet.mood === "hungry" ? "treat?" : pet.mood === "napping" ? "z Z" : "♥";
  }
  function rerenderCare() {
    keepCare = true;
    try { HH.rerender(); } finally { keepCare = false; }
  }
  function stopBrushLoop() {
    brushDown = false;
    if (brushRaf) cancelAnimationFrame(brushRaf);
    brushRaf = null;
    const stage = document.getElementById("pet-stage");
    if (brushPointerId != null && stage) {
      try { stage.releasePointerCapture(brushPointerId); } catch (e) { /* ignore */ }
    }
    brushPointerId = null;
  }
  function resetCare() {
    stopBrushLoop();
    clearTimeout(brushFinishTimer);
    clearTimeout(practiceTimer);
    clearTimeout(showTimer);
    brushFinishTimer = null;
    practiceTimer = null;
    showTimer = null;
    care = null;
    partialBrush = null;
    keepCare = false;
  }
  HH.petCareLeave = resetCare;

  function mudSpotsHtml(spots, live) {
    return CARE_SPOTS.map((pos, i) => {
      const p = spots ? spots[i] || 0 : 0;
      if (p >= 1) return "";
      return `<button type="button" class="mud-spot ${live ? "live" : "idle"}" data-spot="${i}" tabindex="${live ? 0 : -1}" ` +
        `aria-label="Muddy splat ${i + 1} of ${CARE_SPOTS.length}.${live ? " Rub it or press Enter to clean." : ""}" ` +
        `style="left:${pos.x}%;top:${pos.y}%;--p:${p.toFixed(2)}"><span class="mud-art">${careSprite("mud")}</span></button>`;
    }).join("");
  }

  function brushHudHtml() {
    const done = care && care.brushCleaned >= CARE_SPOTS.length;
    const n = care ? care.brushCleaned : 0;
    return `<div class="brush-hud" id="brush-hud"><span id="brush-label">${done ? "Fresh and fluffy!" : "Rub the mud splats!"}</span>` +
      `<span class="brush-pips" id="brush-pips" aria-label="${n} of ${CARE_SPOTS.length} splats cleaned">` +
      CARE_SPOTS.map((_, i) => `<i class="${i < n ? "on" : ""}"></i>`).join("") + `</span></div>`;
  }

  function patternHtml(c, pattern) {
    const labels = pattern.map((d) => CARE_DIR_LABEL[d] || d).join(", ");
    return `<div class="trick-pattern" aria-label="Moves: ${c.esc(labels)}">` +
      pattern.map((d) => `<span class="pat-chip" aria-hidden="true">${CARE_GLYPH[d] || ""}</span>`).join("") +
      `<span class="pat-note">${pattern.length} moves</span></div>`;
  }

  function pipsHtml(n, stars) {
    return `<span class="practice-pips" aria-label="${n} of ${stars} practice stars">` +
      Array.from({ length: stars }, (_, i) => `<i class="pip ${i < n ? "on" : ""}">${i < n ? careSprite("sparkle") : ""}</i>`).join("") +
      `</span>`;
  }

  function tricksPanelHtml(c, pet, tricks, stars, inMode) {
    const practicedToday = !!pet.practiced_today;
    const treats = c.state.me.treats || 0;
    const current = tricks.find((t) => !t.learned) || null;
    const learnedCount = tricks.filter((t) => t.learned).length;
    const cards = tricks.map((t) => {
      const pattern = t.pattern || [];
      if (t.learned) {
        return `<div class="trick-card learned">
          <div class="trick-head"><b>${c.esc(t.name)}</b><span class="pill tag">Learned</span></div>
          ${patternHtml(c, pattern)}
          <div class="trick-foot"><span class="muted small-text">Tap Show to watch ${c.esc(pet.name)} do it.</span>
            <button type="button" class="small" data-act="pet-show-trick" data-id="${pet.id}" data-trick="${c.esc(t.id)}" ${inMode ? "disabled" : ""}>Show</button></div>
        </div>`;
      }
      if (current && t.id === current.id) {
        const can = !practicedToday && treats > 0 && !inMode;
        let hint = `Uses 1 treat when you finish all ${pattern.length} moves.`;
        let label = "Practice (1 treat)";
        if (practicedToday) { hint = "Practiced today. Come back tomorrow for the next one."; label = "Practiced today"; }
        else if (treats < 1) { hint = "Needs 1 treat. Each habit day earns one, and quests earn one or two."; }
        return `<div class="trick-card current">
          <div class="trick-head"><b>${c.esc(t.name)}</b>${pipsHtml(t.practices, stars)}</div>
          ${patternHtml(c, pattern)}
          <div class="trick-foot"><span class="muted small-text">${c.esc(hint)}</span>
            <button type="button" class="small primary" data-act="pet-practice" data-id="${pet.id}" data-trick="${c.esc(t.id)}" ${can ? "" : "disabled"}>${c.esc(label)}</button></div>
        </div>`;
      }
      return `<div class="trick-card locked">
        <div class="trick-head"><b>${c.esc(t.name)}</b><span class="pill tag">Up next</span></div>
        ${patternHtml(c, pattern)}
        <p class="muted small-text">Learn ${c.esc(current ? current.name : "the trick before")} first.</p>
      </div>`;
    }).join("");
    const allDone = learnedCount === tricks.length;
    return c.panel("Tricks", c.PILLS[3], "~/pets/tricks.txt", `
      <div class="tricks-top"><p>${allDone ? `All three tricks learned! Tap Show whenever you want to watch ${c.esc(pet.name)} do one.` : "Practice one trick a day: copy its 3 moves to earn a practice star. Three stars learns the trick."}</p>` +
      `<span class="pill tag">${learnedCount} of ${tricks.length} learned</span></div>
      <div class="trick-list">${cards}</div>
      <p class="muted small-text" style="margin-top:.6rem">Tricks are just for fun: no XP, gold or stats. Practice is per pet, so switching pets keeps each one's stars with that pet.</p>`, "tricks-panel");
  }

  function trainDockHtml(c, trick, practice, stars) {
    const pattern = trick.pattern || [];
    const expected = pattern[practice.step];
    const labels = pattern.map((d) => CARE_DIR_LABEL[d] || d).join(", ");
    return `<div class="train-dock" id="train-dock">
      <div class="train-head">
        <div><span class="train-title">Copy the ${pattern.length} moves in order</span><span class="train-sub" id="train-sub">${c.esc(trick.name)} · move ${Math.min(practice.step + 1, pattern.length)} of ${pattern.length} · ${trick.practices + 1} of ${stars} stars</span></div>
        <div class="train-slots" id="train-slots" aria-label="Move pattern: ${c.esc(labels)}">${pattern.map((d, i) => `<span class="train-slot ${i < practice.step ? "done" : i === practice.step ? "now" : ""}" data-slot="${i}" aria-hidden="true">${CARE_GLYPH[d] || ""}</span>`).join("")}</div>
      </div>
      <div class="train-pad" role="group" aria-label="Trick moves">
        ${CARE_DIRS.map((d) => `<button type="button" class="pad-btn ${d === expected ? "next" : ""}" data-act="pet-move" data-dir="${d}" aria-label="${CARE_DIR_LABEL[d] || d}">${CARE_GLYPH[d]}</button>`).join("")}
        <button type="button" class="small ghost train-stop" data-act="pet-stop-practice" ${practice.step >= pattern.length ? "disabled" : ""}>Stop</button>
      </div>
      <p class="muted small-text train-foot">Tap the arrows or use the arrow keys. 1 treat is spent when you finish; Stop costs nothing.</p>
    </div>`;
  }

  function hearts() {
    const box = document.getElementById("hearts");
    if (!box) return;
    for (let i = 0; i < 6; i++) {
      const s = document.createElement("span");
      s.textContent = "♥";
      s.style.left = 20 + Math.random() * 60 + "%";
      s.style.animationDelay = i * 110 + "ms";
      box.appendChild(s);
      setTimeout(() => s.remove(), 1600 + i * 110);
    }
  }

  function spawnSparkles(count) {
    const wrap = document.getElementById("pet-wrap");
    if (!wrap) return;
    const n = count || 6;
    for (let i = 0; i < n; i++) {
      const s = document.createElement("span");
      s.className = "pc-sparkle";
      s.innerHTML = careSprite("sparkle");
      s.style.left = 18 + Math.random() * 62 + "%";
      s.style.top = 18 + Math.random() * 54 + "%";
      s.style.setProperty("--dx", Math.round(Math.random() * 36 - 18) + "px");
      s.style.setProperty("--dy", -Math.round(22 + Math.random() * 26) + "px");
      s.style.animationDelay = i * 70 + "ms";
      wrap.appendChild(s);
      setTimeout(() => s.remove(), 1150 + i * 70);
    }
  }

  function spawnBubbles(clientX, clientY, n) {
    const stage = document.getElementById("pet-stage");
    if (!stage) return;
    const r = stage.getBoundingClientRect();
    for (let i = 0; i < n; i++) {
      const b = document.createElement("span");
      b.className = "pc-bubble-fx";
      b.innerHTML = careSprite("bubble");
      const size = i % 2 ? 21 : 28;
      b.style.width = b.style.height = size + "px";
      b.style.left = clientX - r.left - size / 2 + (Math.random() * 26 - 13) + "px";
      b.style.top = clientY - r.top - size / 2 + (Math.random() * 16 - 8) + "px";
      b.style.setProperty("--dx", Math.round(Math.random() * 30 - 15) + "px");
      b.style.animationDelay = i * 55 + "ms";
      stage.appendChild(b);
      setTimeout(() => b.remove(), 1000 + i * 55);
    }
  }

  function animatePet(cls, ms) {
    const wrap = document.getElementById("pet-wrap");
    if (!wrap) return;
    wrap.classList.remove("mv-up", "mv-down", "mv-left", "mv-right");
    void wrap.offsetWidth;
    wrap.classList.add(cls);
    setTimeout(() => wrap.classList.remove(cls), ms || 400);
  }

  function playTrickEffect(trickId, bubbleOverride) {
    const wrap = document.getElementById("pet-wrap");
    if (!wrap) return;
    const pet = carePetById(care ? care.petId : null) || (() => {
      const st = careStateNow(), payload = st.payload || {};
      const mine = (payload.pets || []).filter((p) => p.player_id === st.me.id);
      return mine.find((p) => p.active) || mine[0] || null;
    })();
    const trick = careTrickById(pet, trickId);
    const bubble = document.getElementById("pet-bubble");
    ["highfive", "spin", "bow"].forEach((k) => wrap.classList.remove("do-" + k));
    void wrap.offsetWidth;
    wrap.classList.add("do-" + trickId);
    if (bubble) { bubble.hidden = false; bubble.textContent = trick ? trick.bubble : (bubbleOverride || ""); }
    hearts();
    spawnSparkles(5);
    clearTimeout(showTimer);
    showTimer = setTimeout(() => {
      const w = document.getElementById("pet-wrap");
      if (w && w.isConnected) ["highfive", "spin", "bow"].forEach((k) => w.classList.remove("do-" + k));
      const b = document.getElementById("pet-bubble");
      if (b && b.isConnected && !care) b.textContent = b.dataset.moodBubble || "♥";
    }, 1900);
  }

  // ------------------------------------------------------------------ Brush interaction

  function startBrush(el) {
    if (care) return;
    const pet = carePetById(+el.dataset.id);
    if (!pet || pet.stage === "egg" || !pet.active || pet.brushed_today) return;
    const spots = partialBrush && partialBrush.petId === pet.id ? partialBrush.spots.slice() : CARE_SPOTS.map(() => 0);
    care = {
      petId: pet.id, mode: "brush", brushSpots: spots,
      brushCleaned: spots.filter((p) => p >= 1).length, brushLocked: false, practice: null,
    };
    rerenderCare();
  }

  function stopBrush() {
    if (!care || care.mode !== "brush" || care.brushLocked) return;
    partialBrush = { petId: care.petId, spots: care.brushSpots.slice() };
    stopBrushLoop();
    clearTimeout(brushFinishTimer);
    brushFinishTimer = null;
    care = null;
    HH.rerender();
  }

  function scrubAt(clientX, clientY, amount) {
    if (!care || care.mode !== "brush") return;
    const wrap = document.getElementById("pet-wrap");
    if (!wrap) return;
    const r = wrap.getBoundingClientRect();
    let hit = -1, best = Infinity;
    CARE_SPOTS.forEach((s, i) => {
      if (care.brushSpots[i] >= 1) return;
      const cx = r.left + r.width * s.x / 100, cy = r.top + r.height * s.y / 100;
      const d = Math.hypot(clientX - cx, clientY - cy);
      if (d <= CARE_BRUSH_HIT && d < best) { best = d; hit = i; }
    });
    if (hit >= 0) spotProgress(hit, amount);
  }

  function spotProgress(i, amount) {
    if (!care || care.mode !== "brush" || care.brushLocked) return;
    if (care.brushSpots[i] >= 1) return;
    care.brushSpots[i] = Math.min(1, care.brushSpots[i] + amount);
    const el = document.querySelector('.mud-spot[data-spot="' + i + '"]');
    if (el) el.style.setProperty("--p", care.brushSpots[i].toFixed(2));
    if (care.brushSpots[i] >= 1) cleanSpot(i);
  }

  function cleanSpot(i) {
    if (!care) return;
    care.brushSpots[i] = 1;
    care.brushCleaned = CARE_SPOTS.filter((_, k) => care.brushSpots[k] >= 1).length;
    const el = document.querySelector('.mud-spot[data-spot="' + i + '"]');
    if (el) {
      const r = el.getBoundingClientRect();
      spawnBubbles(r.left + r.width / 2, r.top + r.height / 2, 4);
      el.classList.add("cleaned");
    }
    updateBrushHud();
    if (care.brushCleaned >= CARE_SPOTS.length && !care.brushLocked) {
      care.brushLocked = true;
      const stopBtn = document.querySelector('[data-act="pet-stop-brush"]');
      if (stopBtn) stopBtn.disabled = true;
      stopBrushLoop();
      clearTimeout(brushFinishTimer);
      brushFinishTimer = setTimeout(finishBrush, 420);
    }
  }

  function updateBrushHud() {
    if (!care) return;
    const n = CARE_SPOTS.filter((_, k) => care.brushSpots[k] >= 1).length;
    care.brushCleaned = n;
    const pips = document.getElementById("brush-pips");
    if (pips) {
      pips.setAttribute("aria-label", n + " of " + CARE_SPOTS.length + " splats cleaned");
      Array.from(pips.children).forEach((el, i) => el.classList.toggle("on", i < n));
    }
    const label = document.getElementById("brush-label");
    if (label) label.textContent = n >= CARE_SPOTS.length ? "Fresh and fluffy!" : "Rub the mud splats!";
  }

  function moveBrushCursor(clientX, clientY) {
    const stage = document.getElementById("pet-stage");
    const cur = document.getElementById("brush-cursor");
    if (!stage || !cur) return;
    const r = stage.getBoundingClientRect();
    cur.classList.add("on");
    cur.style.transform = `translate(${Math.round(clientX - r.left - 5)}px, ${Math.round(clientY - r.top - 28)}px)`;
  }

  function brushFrame(now) {
    if (!brushDown || !care || care.mode !== "brush") { brushRaf = null; return; }
    const dt = Math.min(0.05, Math.max(0, (now - brushLast) / 1000));
    brushLast = now;
    if (dt > 0) scrubAt(brushX, brushY, dt * CARE_BRUSH_RATE);
    if (care && care.mode === "brush" && brushDown && !care.brushLocked) brushRaf = requestAnimationFrame(brushFrame);
    else brushRaf = null;
  }

  async function finishBrush() {
    if (!care || care.mode !== "brush") return;
    const petId = care.petId;
    const rules = (careStateNow().payload || {}).pet_rules || {};
    const bondReward = typeof rules.brush_bond === "number" ? rules.brush_bond : CARE_BOND_FALLBACK;
    stopBrushLoop();
    clearTimeout(brushFinishTimer);
    brushFinishTimer = null;
    care = null;
    partialBrush = null;
    const res = await HH.act(
      () => HH.api("POST", "/pet/brush", { pet_id: petId }),
      `Fresh and fluffy! +${bondReward} Bond`
    );
    if (!res) { HH.rerender(); return; }
    hearts();
    spawnSparkles(7);
  }

  // ------------------------------------------------------------------ Trick practice interaction

  function startPractice(el) {
    if (care) return;
    const st = careStateNow(), pet = carePetById(+el.dataset.id);
    if (!pet || pet.stage === "egg" || !pet.active || pet.practiced_today) return;
    const current = (pet.tricks || []).find((t) => !t.learned);
    if (!current || current.id !== el.dataset.trick || (st.me.treats || 0) < 1) return;
    care = {
      petId: pet.id, mode: "practice", brushSpots: [], brushCleaned: 0, brushLocked: false,
      practice: { trickId: current.id, step: 0, busy: false },
    };
    rerenderCare();
  }

  function stopPractice() {
    if (!care || care.mode !== "practice" || (care.practice && care.practice.busy)) return;
    clearTimeout(practiceTimer);
    practiceTimer = null;
    care = null;
    HH.rerender();
  }

  function updateTrainUi() {
    if (!care || care.mode !== "practice" || !care.practice) return;
    const p = care.practice;
    const pet = carePetById(care.petId);
    const trick = careTrickById(pet, p.trickId);
    if (!trick) return;
    const pattern = trick.pattern || [];
    const stars = (() => {
      const rules = (careStateNow().payload || {}).pet_rules || {};
      return typeof rules.trick_stars === "number" ? rules.trick_stars : CARE_STARS_FALLBACK;
    })();
    const expected = p.step < pattern.length ? pattern[p.step] : null;
    document.querySelectorAll("#train-slots .train-slot").forEach((el, i) => {
      el.classList.toggle("done", i < p.step);
      el.classList.toggle("now", i === p.step);
    });
    document.querySelectorAll(".train-pad .pad-btn").forEach((btn) => {
      btn.classList.toggle("next", btn.dataset.dir === expected);
    });
    const sub = document.getElementById("train-sub");
    if (sub) sub.textContent = `${trick.name} · move ${Math.min(p.step + 1, pattern.length)} of ${pattern.length} · ${trick.practices + 1} of ${stars} stars`;
    const stopBtn = document.querySelector(".train-stop");
    if (stopBtn) stopBtn.disabled = p.step >= pattern.length;
  }

  function pressMove(dir) {
    if (!care || care.mode !== "practice" || !care.practice || care.practice.busy) return;
    const p = care.practice;
    const pet = carePetById(care.petId);
    const trick = careTrickById(pet, p.trickId);
    if (!trick) return;
    const pattern = trick.pattern || [];
    const expected = pattern[p.step];
    if (dir !== expected) {
      const btn = document.querySelector('.train-pad .pad-btn[data-dir="' + dir + '"]');
      if (btn) { btn.classList.remove("wrong"); void btn.offsetWidth; btn.classList.add("wrong"); setTimeout(() => btn.classList.remove("wrong"), 280); }
      const nextBtn = document.querySelector(".train-pad .pad-btn.next");
      if (nextBtn) { nextBtn.classList.remove("next"); void nextBtn.offsetWidth; nextBtn.classList.add("next"); }
      return;
    }
    animatePet("mv-" + dir, 380);
    p.step += 1;
    updateTrainUi();
    if (p.step >= pattern.length) {
      p.busy = true;
      const stopBtn = document.querySelector(".train-stop");
      if (stopBtn) stopBtn.disabled = true;
      clearTimeout(practiceTimer);
      practiceTimer = setTimeout(finishPractice, 380);
    }
  }

  async function finishPractice() {
    if (!care || care.mode !== "practice" || !care.practice || !care.practice.busy) return;
    const p = care.practice;
    const petId = care.petId, trickId = p.trickId;
    clearTimeout(practiceTimer);
    practiceTimer = null;
    const pet = carePetById(petId), trick = careTrickById(pet, trickId);
    const trickName = trick ? trick.name : "";
    const rules = (careStateNow().payload || {}).pet_rules || {};
    const stars = typeof rules.trick_stars === "number" ? rules.trick_stars : CARE_STARS_FALLBACK;
    care = null;
    const res = await HH.act(
      () => HH.api("POST", "/pet/practice", { pet_id: petId, trick: trickId }),
      (r) => {
        const after = ((r && r.tricks) || []).find((t) => t.id === trickId);
        if (after && after.learned) return `New trick learned: ${after.name || trickName}!`;
        return after ? `Practice star ${after.practices} of ${stars} earned!` : "Practice done!";
      }
    );
    if (!res) { HH.rerender(); return; }
    const after = (res.tricks || []).find((t) => t.id === trickId);
    if (after && after.learned) playTrickEffect(trickId);
    else { hearts(); spawnSparkles(3); }
  }

  // ------------------------------------------------------------------ Pet tab render

  function meter(c, label, value, color) {
    return `<div class="meter-row"><span>${label}</span>${c.bar(value, color, true)}<span class="num">${value}</span></div>`;
  }

  HH.renderPet = function (c) {
    const st = c.state, me = st.me;
    if (care && !keepCare) resetCare();
    const mine = (st.payload.pets || []).filter((p) => p.player_id === me.id);
    const pet = mine.find((p) => p.active) || mine[0];
    if (care && (!pet || !pet.active || pet.stage === "egg" || pet.id !== care.petId ||
        (care.mode === "brush" && pet.brushed_today) ||
        (care.mode === "practice" && (!care.practice || !careTrickById(pet, care.practice.trickId))))) resetCare();
    const mode = care ? care.mode : null;
    const rules = st.payload.pet_rules || {};
    const bondReward = typeof rules.brush_bond === "number" ? rules.brush_bond : CARE_BOND_FALLBACK;
    const trickStars = typeof rules.trick_stars === "number" ? rules.trick_stars : CARE_STARS_FALLBACK;
    const treats = me.treats || 0;
    const lines = st.payload.pet_lines || {};
    const shimmers = me.shimmers || 0;
    const gamesOn = !!(st.payload.games && st.payload.games.enabled);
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
      const petMode = mode;
      const inMode = !!petMode;
      const bubble = careBubbleFor(pet);
      const next = pet.next_stage_at;
      const lineInfo = lines[pet.line] || {};
      const spotProgress = petMode === "brush" && care
        ? care.brushSpots
        : (partialBrush && partialBrush.petId === pet.id ? partialBrush.spots : null);
      const spots = pet.brushed_today ? "" : mudSpotsHtml(spotProgress, petMode === "brush");
      const stageCls = ["pet-stage", "mood-" + pet.mood, petMode === "brush" ? "brushing" : "", petMode === "practice" ? "practicing" : ""].filter(Boolean).join(" ");
      let below;
      if (petMode === "brush") {
        below = `<div class="mode-actions"><button type="button" class="small ghost" data-act="pet-stop-brush">Stop for now</button>` +
          `<span class="muted small-text">Nothing is lost: the mud stays until you finish.</span></div>`;
      } else if (petMode === "practice" && care) {
        below = trainDockHtml(c, careTrickById(pet, care.practice.trickId), care.practice, trickStars);
      } else {
        const shimmerBtn = shimmers > 0
          ? `<button class="small" data-act="pet-shimmer" data-id="${pet.id}">Give a Shimmer treat (${shimmers})</button>` : "";
        const hint = `${gamesOn ? "Play opens the pet mini games. Pat is the quick one-tap play. " : ""}` +
          `${pet.brushed_today ? "Brushed today — fluffy! " : `Brush off the ${CARE_SPOTS.length} mud splats for +${bondReward} Bond today. `}` +
          `When meters are low, pets just nap. ${next ? `Bond ${pet.bond} of ${next} to grow.` : "Fully grown into an elder."}`;
        below = `<div class="card-head" style="margin-top:.75rem">
            <h3 style="margin:0">${c.esc(pet.name)}</h3>
            <span class="pill tag">${c.esc(pet.stage)} ${c.esc(lineInfo.name || pet.line_name || "")}</span>
          </div>
          <div class="meters" style="margin:.75rem 0">
            ${meter(c, "Full", pet.full, c.PILLS[4])}
            ${meter(c, "Happy", pet.happy, c.PILLS[1])}
            ${meter(c, "Bond", next ? Math.min(100, Math.round(pet.bond / next * 100)) : 100, c.PILLS[7]).replace(/<span class="num">\d+<\/span>/, `<span class="num">${pet.bond}</span>`)}
          </div>
          <div class="actions pet-actions">
            <button class="primary" data-act="pet-feed" data-id="${pet.id}" ${treats < 1 ? "disabled" : ""}>Give a treat (${treats} left)</button>
            ${gamesOn ? `<button class="gold" data-act="pet-play" data-id="${pet.id}">Play</button>` : ""}
            <button type="button" class="brush-btn" data-act="pet-brush" data-id="${pet.id}" ${pet.brushed_today ? 'disabled aria-label="Brushed today"' : ""}>${pet.brushed_today ? "Brushed" : "Brush"}</button>
            <button data-act="pet-pat" data-id="${pet.id}" ${pet.played_today ? "disabled" : ""}>${pet.played_today ? "Pat (done today)" : "Pat"}</button>
            ${shimmerBtn}
          </div>
          <p class="muted small-text pet-hint">${c.esc(hint)}</p>
          <details style="margin-top:.45rem"><summary>Rename</summary><form class="actions" data-form="pet-rename" data-id="${pet.id}" style="margin-top:.5rem"><input name="name" maxlength="24" value="${c.esc(pet.name)}" aria-label="Pet name"><button class="small primary" type="submit">Save</button></form></details>`;
      }
      const body = `
        <div class="${stageCls}" id="pet-stage" style="--pet-bg:${HH.mix(pet.color, "#fffcf6", 0.55)}">
          ${petMode === "brush" ? brushHudHtml() : ""}
          <span class="bubble" id="pet-bubble" data-mood-bubble="${c.esc(bubble)}" ${inMode ? "hidden" : ""}>${c.esc(bubble)}</span>
          <div class="pet-wrap ${inMode ? "still" : ""}" id="pet-wrap">
            ${creatureSvg(pet, { mood: pet.mood })}
            <div class="hearts" id="hearts"></div>
            ${spots}
          </div>
          ${petMode === "brush" ? `<div class="brush-cursor" id="brush-cursor" aria-hidden="true">${careSprite("brush")}</div>` : ""}
        </div>
        ${below}`;
      main = c.panel(pet.name, pet.color, `~/pets/${c.slug(pet.name)}.pet`, body);
    }

    const about = c.panel("About pets", c.PILLS[5], "~/pets/readme.txt", `
      <div class="pet-about">
        <p><strong>Hatching.</strong> Every hero starts with an egg. A week of habit days hatches it into the pet that matches the habits you did most. Each time a pet grows up, a new egg arrives for a kind you don't have yet; once you have all six, it becomes a Shimmer treat. Rare pets come from loot.</p>
        <p><strong>Care.</strong> Treats fill Full, play fills Happy, and care builds Bond, which only goes up. Each habit day earns a treat, and quests earn one (two if hard). Rub off the mud splats each day to brush your pet (+${bondReward} Bond). Pets never get sick or run away.</p>
        <p><strong>Tricks.</strong> Spend a treat to practice a trick once a day: copy the 3 moves to earn a practice star, and 3 stars learns the trick. Tap Show to watch a learned trick anytime. Tricks are just for fun.</p>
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

    // Tricks: only for the active, hatched pet. Desktop shows it under the field
    // guide in the right column; phones show it under the pet.
    const tricks = pet && pet.stage !== "egg" && (pet.tricks || []).length
      ? tricksPanelHtml(c, pet, pet.tricks || [], trickStars, !!mode) : "";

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
      <div class="pet-layout">
        <div class="pet-main">${main}</div>
        <div class="pet-side"><div class="pet-guide-wrap">${guide}</div>${tricks ? `<div class="pet-tricks-wrap">${tricks}</div>` : ""}</div>
      </div>
      ${stable}${gm}</div>`;
  };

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

  // ------------------------------------------------------------------ Pet care events

  function bindCareEvents() {
    document.addEventListener("click", (e) => {
      const spot = e.target.closest && e.target.closest(".mud-spot.live");
      if (!spot || !care || care.mode !== "brush") return;
      if (e.detail === 0) spotProgress(+spot.dataset.spot, CARE_BRUSH_TAP);
    });
    document.addEventListener("pointerdown", (e) => {
      if (!care || care.mode !== "brush" || care.brushLocked) return;
      const stage = e.target.closest && e.target.closest("#pet-stage");
      if (!stage) return;
      e.preventDefault();
      brushDown = true;
      brushPointerId = e.pointerId;
      brushX = e.clientX; brushY = e.clientY; brushLast = performance.now();
      try { stage.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      moveBrushCursor(brushX, brushY);
      scrubAt(brushX, brushY, CARE_BRUSH_TAP);
      if (care && care.mode === "brush" && brushDown && !brushRaf) brushRaf = requestAnimationFrame(brushFrame);
    });
    document.addEventListener("pointermove", (e) => {
      if (!care || care.mode !== "brush") return;
      const stage = document.getElementById("pet-stage");
      const inside = stage && stage.contains(e.target);
      if (inside || (brushDown && e.pointerId === brushPointerId)) {
        if (inside) moveBrushCursor(e.clientX, e.clientY);
        if (brushDown && e.pointerId === brushPointerId) { brushX = e.clientX; brushY = e.clientY; }
      }
    });
    const endBrushPointer = (e) => {
      if (!brushDown) return;
      if (e && e.pointerId != null && brushPointerId != null && e.pointerId !== brushPointerId) return;
      stopBrushLoop();
    };
    document.addEventListener("pointerup", endBrushPointer);
    document.addEventListener("pointercancel", endBrushPointer);
    document.addEventListener("pointerleave", (e) => {
      if (e.target && e.target.id === "pet-stage" && !brushDown) {
        const cur = document.getElementById("brush-cursor");
        if (cur) cur.classList.remove("on");
      }
    }, true);
    document.addEventListener("keydown", (e) => {
      const t = e.target;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
      if (e.key === "Escape") {
        if (care && care.mode === "practice") { e.preventDefault(); stopPractice(); }
        else if (care && care.mode === "brush") { e.preventDefault(); stopBrush(); }
        return;
      }
      if (!care || care.mode !== "practice" || !care.practice) return;
      const dir = CARE_KEY_DIR[e.key];
      if (dir) { e.preventDefault(); pressMove(dir); }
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
    HH.actions["pet-brush"] = (el) => startBrush(el);
    HH.actions["pet-stop-brush"] = () => stopBrush();
    HH.actions["pet-practice"] = (el) => startPractice(el);
    HH.actions["pet-move"] = (el) => pressMove(el.dataset.dir);
    HH.actions["pet-stop-practice"] = () => stopPractice();
    HH.actions["pet-show-trick"] = (el) => { if (!care) playTrickEffect(el.dataset.trick); };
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
    bindCareEvents();
  }
  boot();
})();
