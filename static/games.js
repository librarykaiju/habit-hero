// Habit Hero pet mini games: the game picker, the rounds every game shares, and Snack trail.
// A game is an entry in HH.petGames, keyed by its id in games.py (castle.js and paddle.js add more):
//   icon()  barIcon()  label  how: { touch, keys }  goalNote  endSound
//   words: { ready, waiting, counting, some, none, rest }
//   title(G)      optional: the menu title when a round is over (G.stopped: the player chose to stop)
//   setup(G)      once, when the game opens
//   reset(G)      start a new round    layout(G)  the screen changed size    draw(G)
//   tick(G, ms)   move the round on    dir(G, d)  a press on the pad or a direction key
//   hud(G)        optional: fill G.frame.extra
// G has frame, score, goal, state and petImgs { happy, napping }; a game calls G.hud() when
// the score changes and G.finish() when the round is over. G.rest() stops at a good moment to
// ask whether to go on; a game with words.rest can be stopped and saved once its goal is reached.
//
// Snack trail plays full screen inside HH.gameFrame (gameframe.js: top bar, thumb pad,
// keys and menu). One canvas, drawn with letter-grid pixel art at a whole number of
// screen pixels: the garden takes the shape of the screen, about 130 cells with one row
// of hedge around them. The pet head is the
// player's real 16x18 sprite from HH.creatureSvg; each treat adds a 10x10 heart buddy.
// Logic runs on a fixed step inside requestAnimationFrame; pause when the tab is hidden.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";

  // ---------------------------------------------------------------- art (16x16 tiles, 12x12 treats, 10x10 hearts)
  const GRASS_PALETTE = { g: "#aee59b", l: "#c6efb4", d: "#8ad383" };
  const GRASS_ROWS = [
[
      "gggggggggggggggg", "gggggggggggdgggg", "gggdggggggdgdggg", "ggdgdggggggggggg",
      "gggggggggggggggg", "ggggllgggggggggg", "gggggggggggggllg", "gggggggdgggggggg",
      "ggggggdgdggggggg", "gggggggggggggggg", "gggggggggggggdgg", "ggggggggggggdgdg",
      "ggggdggggggggggg", "gggdgdgggggggggg", "gggggggggggggggg", "gggggggggggggggg",
    ],
[
      "gggggggggggggggg", "gggggdgggggggggg", "ggggdgdggggggggg", "gggggggggggggdgg",
      "ggggggggllggdgdg", "gggggggggggggggg", "gggggggggggggggg", "gggggggggggggggg",
      "gggdgggggggggggg", "ggdgdggggdgggggg", "ggggggggdgdggggg", "gllggggggggggggg",
      "gggggggggggggggg", "ggggggggdgggggdg", "gggggggdgdgggdgd", "gggggggggggggggg",
    ]
  ];
  const HEDGE_PALETTE = { m: "#3f9a55", g: "#5fbd68", l: "#86d982", n: "#2f7a48", s: "#245f3a" };
  const HEDGE_ROWS = [
    "gglggnnnmmmmmmlg", "gggggggmmmmmmlgg", "gggngggnmmmmmggg", "ggnnggnnmmmmmggg",
    "gnnggnnmmmmlgggg", "nngnnnmmmmlggggn", "nmnnnmmmmlgggggg", "nmmmmmmmmggggggn",
    "mmmmmmmmmgggggnn", "mmmmmmmmlgggnnnm", "mmmmmlglgggggnmm", "mmmmlggggggggnmm",
    "mmmlggggggggnnmm", "mmmggggggggnnmmm", "mmmgggggnnnnmmmm", "mmmmggnnnmmmmmmm",
  ];
  const POT_PALETTES = [{ o: "#232136", p: "#f99176", a: "#fbb7a3", d: "#c75f47", g: "#3fae5a", h: "#76f9af", f: "#f9769b", l: "#fbb3c4", y: "#f9c076" }, { o: "#232136", p: "#f99176", a: "#fbb7a3", d: "#c75f47", g: "#3fae5a", h: "#76f9af", f: "#f9c076", l: "#fde2ae", y: "#f99176" }];
  const POT_ROWS = [
[
      ".....oo..oo.....", "....olfooffo....", "....ollffffo....", "....offyyffooo..",
      "...ooffffffhggo.", "..oghhffffggggo.", "..oggggggooooo..", "...ooooggoooo...",
      "..oappppppppdo..", "..oapddddddpdo..", "...oappppppdo...", "...oappppppdo...",
      "...oappppppdo...", "...oappppppdo...", "....oppppddo....", ".....oooooo.....",
    ],
[
      ".....oo..oo.....", "....olfooffo....", "....ollffffo....", "....offyyffooo..",
      "...ooffffffhggo.", "..oghhffffggggo.", "..oggggggooooo..", "...ooooggoooo...",
      "..oappppppppdo..", "..oapddddddpdo..", "...oappppppdo...", "...oappppppdo...",
      "...oappppppdo...", "...oappppppdo...", "....oppppddo....", ".....oooooo.....",
    ]
  ];
  const TREATS = {
    bone: {
      palette: { o: "#232136", m: "#f9c076", l: "#fde3b0", d: "#c98b45", g: "#3fae5a", h: "#76f9af", w: "#fffcf6" },
      rows: [
        "............", "..oo....oo..", ".ollo..ollo.", "olmmloolmmlo",
        "odmmmllmmmdo", ".ommmmmmmdo.", ".ommmddmmdo.", "olmmdoommmlo",
        "odmmdoodmmdo", ".oddo..oddo.", "..oo....oo..", "............",
      ],
    },
    carrot: {
      palette: { o: "#232136", m: "#f99176", l: "#f9b79e", d: "#c75f47", g: "#3fae5a", h: "#76f9af", w: "#fffcf6" },
      rows: [
        "....oooo....", "...oghhgo...", "..oghhgggo..", "..ollllllo..",
        "..ommmmmdo..", "..odmmmmdo..", "...ommmdo...", "...ommmdo...",
        "...odmmdo...", "....omdo....", "....oddo....", ".....oo.....",
      ],
    },
    berry: {
      palette: { o: "#232136", m: "#f9769b", l: "#fbb3c4", d: "#c24a6c", g: "#3fae5a", h: "#76f9af", w: "#fffcf6" },
      rows: [
        ".....oo.....", "...oohhoo...", "..ogghhggo..", "..ollllllo..",
        ".olmmmmwmlo.", ".ommwmmmmdo.", ".odmmmmmwdo.", "..ommwmmdo..",
        "..odmmmmdo..", "...odmmdo...", "....oddo....", ".....oo.....",
      ],
    },
  };
  const HEART_COLORS = ["#f976e4", "#f9769b", "#f99176", "#f9c076", "#76f9af", "#76d4f9", "#7692f9"];
  const HEART_ROWS = [
    "..oo..oo..", ".olloollo.", "olmwllmmlo", "ommmmmmmdo",
    "odmmmmmmdo", ".ommmmmdo.", ".odmmmmdo.", "..odmmdo..",
    "...oddo...", "....oo....",
  ];

  const TILE = 16;             // art px per tile
  const BASE_STEP = 200;       // ms per step at the start of a round
  const MIN_STEP = 100;        // fastest step
  const STEP_GAIN = 15;        // ms shaved off every 5 treats
  const HURRY = 2.5;           // how much faster a square finishes once a turn is waiting
  const DIR_VEC = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
  const OPPOSITE = { up: "down", down: "up", left: "right", right: "left" };

  // Letter grid -> horizontal colour runs [x, y, width, letter] so drawing is a few fillRects.
  function prep(rows) {
    const out = [];
    rows.forEach((row, y) => {
      let x = 0;
      while (x < row.length) {
        const ch = row[x];
        let run = 1;
        while (x + run < row.length && row[x + run] === ch) run++;
        if (ch !== ".") out.push([x, y, run, ch]);
        x += run;
      }
    });
    return out;
  }
  const GRASS_ART = GRASS_ROWS.map(prep);
  const HEDGE_ART = prep(HEDGE_ROWS);
  const POT_ART = POT_ROWS.map(prep);
  const TREAT_ART = Object.fromEntries(Object.keys(TREATS).map((k) => [k, prep(TREATS[k].rows)]));
  const HEART_ART = prep(HEART_ROWS);

  function heartPalette(color) {
    return { o: INK, m: color, l: HH.mix(color, "#ffffff", 0.5), d: HH.mix(color, INK, 0.32), w: "#ffffff" };
  }

  function drawRuns(ctx, runs, palette, ox, oy, px) {
    let last = null;
    for (const [x, y, w, ch] of runs) {
      const color = palette[ch];
      if (!color) continue;
      if (color !== last) { ctx.fillStyle = color; last = color; }
      ctx.fillRect(ox + x * px, oy + y * px, w * px, px);
    }
  }

  function paintGarden(ctx, cols, rows, pots, dpr, px) {
    const cssW = (cols + 2) * TILE * px, cssH = (rows + 2) * TILE * px;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.fillStyle = "#aee59b";
    ctx.fillRect(0, 0, cssW, cssH);
    for (let ty = 0; ty < rows + 2; ty++) for (let tx = 0; tx < cols + 2; tx++) {
      const ox = tx * TILE * px, oy = ty * TILE * px;
      if (tx === 0 || ty === 0 || tx === cols + 1 || ty === rows + 1) drawRuns(ctx, HEDGE_ART, HEDGE_PALETTE, ox, oy, px);
      else drawRuns(ctx, GRASS_ART[(tx + 2 * ty) % 4 < 2 ? 0 : 1], GRASS_PALETTE, ox, oy, px);
    }
    // soft inner shadow along the top and left just inside the hedge
    const cell = TILE * px;
    ctx.fillStyle = "rgba(36, 95, 58, .18)";
    ctx.fillRect(cell, cell, cols * cell, 3 * px);
    ctx.fillRect(cell, cell, 3 * px, rows * cell);
    pots.forEach((p) => {
      const idx = p.kind === "gold" ? 1 : 0;
      drawRuns(ctx, POT_ART[idx], POT_PALETTES[idx], (p.x + 1) * cell, (p.y + 1) * cell, px);
    });
  }

  function loadPetImage(pet, mood) {
    return new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      if (pet.drawing) img.src = pet.drawing;
      else img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(HH.creatureSvg(pet, { mood }));
    });
  }
  // Bake the pet into a small canvas at its real size: drawing an SVG image every frame is slow on iPhones.
  const bakePet = HH.bakePet = function (img, px, dpr) {
    if (!img) return null;
    try {
      const c = document.createElement("canvas");
      c.width = Math.round(16 * px * dpr); c.height = Math.round(18 * px * dpr);
      const x = c.getContext("2d");
      x.imageSmoothingEnabled = false;
      x.drawImage(img, 0, 0, c.width, c.height);
      return c;
    } catch (e) { return img; }
  };

  function titleBar(name, color) {
    const esc = HH.esc;
    return `<div class="panel-title" style="background:${esc(color)}"><span class="name">${esc(name)}</span>` +
      `<span class="dots" aria-hidden="true"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span></div>`;
  }

  // ---------------------------------------------------------------- shared by every game

  HH.petGames = HH.petGames || {};
  HH.gameHeart = () => HH.pixels(HEART_ROWS, heartPalette(HEART_COLORS[1]), "");
  const TIRED = "Your pet is tired, play again tomorrow.";
  const count = (n, unit) => `${n} ${unit}${n === 1 ? "" : "s"}`;
  const playsLeft = (pg, g) => (g.plays_left === undefined ? pg.plays_left : g.plays_left) || 0;
  const goldLeft = (pg) => pg.gold_on !== false && !pg.gold_today; // one goal a day pays, whichever game it is

  const audio = () => HH.gameAudio || null; // static/audio.js (music + sound effects)
  let game = null;

  // ---------------------------------------------------------------- picker

  function closePicker() {
    const old = document.querySelector(".picker-backdrop");
    if (old) old.remove();
  }

  function openPicker() {
    closePicker();
    const st = HH._roomState().state;
    const payload = st.payload || {};
    const me = st.me || {};
    const pg = payload.games || {};
    if (!pg.enabled) { HH.flash("Pet mini games are turned off in settings.", true); return; }
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    if (!pet) return;
    const reward = goldLeft(pg) ? ` · +${pg.gold_reward || 2} gold` : "";
    const cards = (pg.list || []).map((g) => {
      const kind = g.built && HH.petGames[g.id];
      const left = playsLeft(pg, g);
      const icon = kind ? kind.icon() : `<span class="picker-q">?</span>`;
      const best = g.best ? `Best: ${count(g.best, g.unit)}` : "No plays yet";
      const meta = kind ? `Goal: ${g.goal_text || g.goal}${reward} · ${best}` : "More pet games coming soon";
      const plays = !kind ? "" : left > 0
        ? `<span class="picker-meta">${left} of ${pg.plays_per_day} plays left today</span>`
        : `<span class="picker-tired">${HH.esc(g.tired || TIRED)}</span>`;
      const action = kind
        ? `<button type="button" class="small primary" data-pick-game="${HH.esc(g.id)}"${left > 0 ? "" : " disabled"}>Play</button>`
        : `<span class="pill tag">coming soon</span>`;
      return `<div class="picker-card${kind ? " on" : ""}">
        <div class="picker-icon${kind ? "" : " soon"}">${icon}</div>
        <div class="picker-info"><b>${HH.esc(g.name)}</b><span class="muted small-text">${HH.esc(g.blurb || "")}</span><span class="picker-meta">${HH.esc(meta)}</span>${plays}</div>
        ${action}</div>`;
    }).join("");
    const goldLine = pg.gold_on && pg.gold_today ? "Today's pet game gold is already in the bag. " : "";
    const wrap = document.createElement("div");
    wrap.className = "modal-backdrop picker-backdrop";
    wrap.innerHTML = `<div class="modal panel game-picker-modal" role="dialog" aria-modal="true" aria-labelledby="picker-title">
      ${titleBar(`Play with ${pet.name}`, pet.color || "#76f9af")}
      <div class="panel-body">
        <p class="picker-plays" id="picker-title">${goldLine}${pet.played_today ? "Today's play is done." : "A round also counts as today's play."}</p>
        <div class="picker-list">${cards}</div>
        <div class="actions game-picker-actions"><button type="button" class="ghost small" data-picker-close>Close</button></div>
      </div></div>`;
    const close = () => { document.removeEventListener("keydown", onKey); wrap.remove(); };
    const onKey = (e) => { if (e.key === "Escape") { e.preventDefault(); close(); } };
    wrap.addEventListener("click", (e) => {
      if (e.target === wrap || e.target.closest("[data-picker-close]")) { close(); return; }
      const pick = e.target.closest("[data-pick-game]");
      if (!pick || pick.disabled) return;
      const id = pick.dataset.pickGame;
      close();
      st.playGame = id;
      HH.rerender();
    });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(wrap);
    const focus = wrap.querySelector("[data-pick-game]:not(:disabled)") || wrap.querySelector("[data-picker-close]");
    if (focus) focus.focus();
  }

  // ---------------------------------------------------------------- game screen

  HH.renderPetGame = function (c, gameId) {
    const st = c.state, payload = st.payload || {}, me = st.me || {};
    const pg = payload.games || {};
    const meta = (pg.list || []).find((g) => g.id === gameId);
    const kind = meta && meta.built && HH.petGames[meta.id];
    if (!kind) {
      return c.panel("Pet games", c.PILLS[3], "", `<p class="empty">That game isn't ready yet.</p>`);
    }
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    return HH.gameFrame.html({
      name: meta.name, label: kind.label, how: kind.how,
      icon: kind.barIcon ? kind.barIcon() : kind.icon(),
      pet: pet ? HH.creatureSvg(pet, { mood: "happy" }) : "",
    });
  };

  // ---------------------------------------------------------------- Snack trail engine

  function randCell(cols, rows, avoid) {
    const taken = new Set(avoid.map((c) => `${c.x},${c.y}`));
    const free = [];
    for (let y = 0; y < rows; y++) for (let x = 0; x < cols; x++) if (!taken.has(`${x},${y}`)) free.push({ x, y });
    return free.length ? free[Math.floor(Math.random() * free.length)] : null;
  }

  function spawnTreat(G) {
    const cell = randCell(G.cols, G.rows, G.snake.concat(G.pots));
    if (!cell) { G.treat = null; return; }
    const kinds = Object.keys(TREATS);
    G.treat = { x: cell.x, y: cell.y, kind: kinds[Math.floor(Math.random() * kinds.length)] };
  }

  function resetRound(G) {
    pickGarden(G);
    const start = { x: G.cols < 12 ? 2 : 4, y: Math.floor(G.rows / 2) };
    G.snake = [start];
    G.prev = [start];
    G.eaten = null;
    G.dir = "right";
    G.queue = [];
    G.stepMs = BASE_STEP;
    G.acc = 0;
    const avoid = [start];
    for (let i = 1; i <= 4; i++) avoid.push({ x: start.x + i, y: start.y });
    G.pots = [];
    for (let i = 0; i < (G.cols < 12 ? 2 : 3); i++) {
      const cell = randCell(G.cols, G.rows, avoid.concat(G.pots));
      if (!cell) break;
      G.pots.push({ x: cell.x, y: cell.y, kind: i % 2 === 0 ? "pink" : "gold" });
    }
    spawnTreat(G);
    layout(G);
  }

  // The garden that fills this screen best: near 130 cells, with little left over at the edges.
  function pickGarden(G) {
    const { width, height, dpr } = G.frame.size();
    let least = Infinity;
    G.cols = 9;
    G.rows = 7;
    for (let d = Math.ceil(dpr); d <= 12 * dpr; d++) {
      const cell = TILE * d / dpr, cols = Math.floor(width / cell) - 2, rows = Math.floor(height / cell) - 2;
      if (cols < 9 || rows < 7) break;
      const spare = 1 - (cols + 2) * (rows + 2) * cell * cell / (width * height);
      const cost = Math.abs(Math.log(cols * rows / 130)) + 3 * spare;
      if (cost < least) { least = cost; G.cols = cols; G.rows = rows; }
    }
  }

  // CSS px per art pixel, kept to whole screen pixels so the art stays crisp.
  function scaleFor(G, rows) {
    const { width, height, dpr } = G.frame.size();
    return Math.max(1, Math.floor(Math.min(width / (G.cols + 2), height / (rows + 2)) / TILE * dpr)) / dpr;
  }

  function layout(G) {
    const { dpr } = G.frame.size(), c = G.frame.canvas;
    G.dpr = dpr;
    G.px = scaleFor(G, G.rows);
    const cell = TILE * G.px, w = (G.cols + 2) * cell, h = (G.rows + 2) * cell;
    c.style.width = w + "px";
    c.style.height = h + "px";
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
    G.bg = document.createElement("canvas");
    G.bg.width = c.width;
    G.bg.height = c.height;
    paintGarden(G.bg.getContext("2d"), G.cols, G.rows, G.pots, dpr, G.px);
    G.pet = bakePet(G.petImgs.happy, G.px, dpr);
    draw(G);
  }

  function draw(G) {
    const ctx = G.ctx, px = G.px, cell = TILE * px, dpr = G.dpr;
    const part = G.state === "ended" ? 1 : Math.min(1, G.acc / G.stepMs);
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(G.bg, 0, 0);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const treat = (t) => drawRuns(ctx, TREAT_ART[t.kind], TREATS[t.kind].palette, (t.x + 1) * cell + 2 * px, (t.y + 1) * cell + 2 * px, px);
    if (G.treat) treat(G.treat);
    if (G.eaten && part < 0.6) treat(G.eaten); // still there until the pet reaches it
    // Everyone glides from their last square to this one instead of hopping.
    const snap = (v) => Math.round(v * dpr) / dpr;
    const at = (i) => {
      const b = G.snake[i], a = G.prev[i] || b;
      return [snap((a.x + (b.x - a.x) * part + 1) * cell), snap((a.y + (b.y - a.y) * part + 1) * cell)];
    };
    for (let i = G.snake.length - 1; i >= 1; i--) {
      const [x, y] = at(i);
      drawRuns(ctx, HEART_ART, heartPalette(HEART_COLORS[(i - 1) % HEART_COLORS.length]), x + 3 * px, y + 3 * px, px);
    }
    const [hx, hy] = at(0);
    if (G.pet) ctx.drawImage(G.pet, hx, hy - 2 * px, 16 * px, 18 * px);
    else drawRuns(ctx, HEART_ART, heartPalette(HEART_COLORS[1]), hx + 3 * px, hy + 3 * px, px);
  }

  function step(G) {
    if (G.queue.length) G.dir = G.queue.shift();
    const head = G.snake[0], d = DIR_VEC[G.dir];
    const nx = head.x + d[0], ny = head.y + d[1];
    if (nx < 0 || ny < 0 || nx >= G.cols || ny >= G.rows) return G.finish();
    if (G.pots.some((p) => p.x === nx && p.y === ny)) return G.finish();
    const eating = !!(G.treat && G.treat.x === nx && G.treat.y === ny);
    const limit = eating ? G.snake.length : G.snake.length - 1;
    for (let i = 0; i < limit; i++) if (G.snake[i].x === nx && G.snake[i].y === ny) return G.finish();
    G.prev = G.snake;
    G.snake = [{ x: nx, y: ny }].concat(G.snake);
    G.eaten = null;
    if (!eating) { G.snake.pop(); return; }
    G.eaten = G.treat;
    G.score += 1;
    if (audio()) audio().play(G.score === G.goal ? "goal" : "eat");
    G.stepMs = Math.max(MIN_STEP, BASE_STEP - STEP_GAIN * Math.floor(G.score / 5));
    spawnTreat(G);
    G.hud();
  }

  // A waiting turn makes the pet finish its square sooner, so presses feel instant.
  function tick(G, ms) {
    G.acc += ms * (G.queue.length ? HURRY : 1);
    while (G.acc >= G.stepMs && G.state === "running") {
      G.acc -= G.stepMs;
      step(G);
    }
  }

  function turn(G, dir) {
    if (!DIR_VEC[dir]) return;
    const last = G.queue.length ? G.queue[G.queue.length - 1] : G.dir;
    if (dir === last || dir === OPPOSITE[last]) return;
    if (G.queue.length >= 2) return;
    G.queue.push(dir);
  }

  HH.petGames.snack_trail = {
    icon: () => HH.pixels(TREATS.bone.rows, TREATS.bone.palette, "treats"),
    label: "Snack trail garden",
    how: {
      touch: "Press the pad to turn. Keep your thumb down and slide to turn again. Watch out for the hedge, the flowerpots and your own line!",
      keys: "Turn with W A S D or the arrow keys. Space pauses. Watch out for the hedge, the flowerpots and your own line!",
    },
    words: { counting: "Counting your treats...", some: "Every treat counts.", none: "Every trail starts with one step." },
    goalNote: true, // room in the top bar for the gold next to the goal
    endSound: "bump",
    reset: resetRound, layout, draw, tick, dir: turn,
  };

  // ---------------------------------------------------------------- rounds, the same for every game

  function updateHud(G) {
    const reward = G.kind.goalNote && goldLeft(G.gi) ? ` · +${G.gi.gold_reward || 2} gold` : "";
    G.frame.hud({
      score: G.score, best: G.best, pct: G.score / Math.max(1, G.goal) * 100,
      goal: G.score >= G.goal ? (G.kind.goalNote ? "Goal reached!" : "Goal!") : `Goal ${G.goal}${reward}`,
    });
    if (G.kind.hud) G.kind.hud(G);
  }

  function startRound(G) {
    G.score = 0;
    G.lastTs = 0;
    G.recordError = "";
    G.recordResult = null;
    G.kind.reset(G);
    updateHud(G);
  }

  function frame(G, ts) {
    if (!G || G.removed) return;
    if (!G.frame.canvas.isConnected) { teardown(); return; } // another page was opened over the game
    G.raf = requestAnimationFrame((t) => frame(G, t));
    if (G.state !== "running") { G.lastTs = 0; return; }
    const ms = Math.min(100, G.lastTs ? ts - G.lastTs : 0);
    G.lastTs = ts;
    G.kind.tick(G, ms);
    if (G.state === "running") G.kind.draw(G);
  }

  const playsLine = (G) => (G.playsLeft > 0 ? `${G.playsLeft} of ${G.perDay} plays left today.` : G.tired || TIRED);

  // Paused with the goal reached, in a game that lets the player stop there and keep the score.
  const canStop = (G) => G.state === "paused" && !!G.kind.words.rest && G.score >= G.goal;

  function showMenu(G, wait) {
    const off = G.playsLeft <= 0, big = count(G.score, G.unit), words = G.kind.words;
    // Tired of this game, with rounds left in another one: the way out leads there.
    G.toPicker = off && !G.recording && (G.gi.list || []).some((g) => g.built && g.id !== G.id && playsLeft(G.gi, g) > 0);
    const exit = G.toPicker ? "Pick another game" : "";
    if (canStop(G)) {
      G.frame.menu({ title: G.resting ? "You win!" : "Paused", big, text: words.rest, go: "Keep going", exit: "Stop here", wait });
    } else if (G.state === "paused") {
      G.frame.menu({ title: "Paused", big, text: "Your pet is waiting.", go: "Keep going" });
    } else if (G.state === "ready") {
      const gold = goldLeft(G.gi) ? ` for +${G.gi.gold_reward || 2} gold` : "";
      G.frame.menu({ title: off ? "Nap time!" : G.name, big: off ? "All played out" : "Ready?", text: off ? playsLine(G) : `Goal: ${G.goalText}${gold}. ${playsLine(G)}`, go: "Play", off, exit });
    } else {
      const r = G.recordResult;
      let line;
      if (G.recording) line = words.counting;
      else if (G.recordError) line = G.recordError;
      else {
        if (r && r.gold > 0) line = `Goal reached! +${r.gold} gold.`;
        else if (r && r.goal_met) line = G.gi.gold_on ? "Goal reached! Today's pet game gold is already in the bag." : "Goal reached!";
        else line = G.score > 0 ? words.some : words.none;
        line = `${G.newBest ? "New best! " : ""}${line} ${playsLine(G)}`;
      }
      G.frame.menu({ title: G.kind.title ? G.kind.title(G) : "Nap time!", big, text: line, go: "Play again", off: off || G.recording, wait, exit });
    }
  }

  function go(G) {
    if (G.removed || G.recording || G.state === "running") return;
    if (G.state === "paused") {
      if (audio()) audio().resume();
    } else {
      if (G.playsLeft <= 0) return;
      startRound(G);
      if (audio()) { audio().start(); audio().play("start"); }
    }
    G.state = "running";
    G.resting = false;
    G.lastTs = 0;
    G.frame.play();
  }

  function pause(G) {
    if (G.removed || G.state !== "running") return;
    G.state = "paused";
    if (audio()) audio().pause();
    showMenu(G);
  }

  // A breather the game asked for, such as between matches.
  function rest(G) {
    if (G.removed || G.state !== "running") return;
    G.state = "paused";
    G.resting = true;
    if (audio()) audio().pause();
    showMenu(G, true);
  }

  function endRound(G, stopped) {
    G.stopped = !!stopped;
    if (audio()) { if (G.kind.endSound) audio().play(G.kind.endSound); audio().pause(); }
    G.state = "ended";
    G.recording = true;
    G.recordError = "";
    G.newBest = G.score > G.best;
    G.kind.draw(G);
    showMenu(G, true);
    recordPlay(G);
  }

  // Plays left, today's gold and the other games, from the newest payload.
  function readGames(G) {
    const pg = (HH._roomState().state.payload || {}).games;
    const meta = pg && (pg.list || []).find((g) => g.id === G.id);
    if (!meta) return;
    G.gi = pg;
    G.playsLeft = playsLeft(pg, meta);
    G.tired = meta.tired || "";
  }

  async function recordPlay(G) {
    try {
      const res = await HH.api("POST", "/game/play", { game: G.id, score: G.score });
      G.recordResult = res;
      await HH.reloadPayload();
      if (G.removed) {
        // Back to pet was pressed while the round was still saving: refresh the page it went back to.
        const st = HH._roomState().state;
        if (st.payload && st.tab === "pet" && !st.playGame) HH.rerender();
        return;
      }
      readGames(G);
      G.playsLeft = res.plays_left;
      G.tired = res.tired || "";
      G.best = res.best;
      HH.queueEvents(res);
    } catch (err) {
      G.recordError = (err && err.message) || "Could not save that round.";
      try {
        await HH.reloadPayload();
        readGames(G);
      } catch (e) { /* keep the friendly message */ }
    } finally {
      if (!G.removed) {
        if (G.recordError) { G.recordResult = null; G.newBest = false; }
        G.recording = false;
        updateHud(G);
        showMenu(G);
      }
    }
  }

  function exitGame() {
    teardown();
    HH._roomState().state.playGame = null;
    HH.rerender();
    window.scrollTo(0, 0);
  }

  function teardown(again) {
    const G = game;
    if (!G) return;
    if (audio()) audio().stop();
    G.removed = true;
    if (G.raf) cancelAnimationFrame(G.raf);
    G.frame.destroy(again);
    game = null;
  }

  HH.initGame = function (gameId) {
    const kind = HH.petGames[gameId];
    if (!kind) return;
    // The page can be drawn again while the same game is open; its Back entry stays then.
    teardown(true);
    if (!document.querySelector(".game-full")) return;
    const st = HH._roomState().state;
    const payload = st.payload || {}, me = st.me || {};
    const pg = payload.games || {};
    const meta = (pg.list || []).find((g) => g.id === gameId) || {};
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const G = {
      id: gameId, kind, name: meta.name || "", unit: meta.unit || "point",
      gi: pg, goal: meta.goal || 1, goalText: meta.goal_text || String(meta.goal || 1),
      playsLeft: 0, tired: "", perDay: pg.plays_per_day || 0, best: meta.best || 0,
      state: "ready", petImgs: {}, score: 0, lastTs: 0, raf: 0, toPicker: false,
      recording: false, recordError: "", recordResult: null, newBest: false, removed: false, resting: false, stopped: false,
    };
    G.hud = () => updateHud(G);
    G.finish = () => endRound(G);
    G.rest = () => rest(G);
    readGames(G);
    G.frame = HH.gameFrame.mount(document, {
      onDir: (dir) => kind.dir(G, dir), onGo: () => go(G), onPause: () => pause(G),
      onExit: (back) => {
        // Stop here saves the round; going Back from there saves it too, on the way out.
        if (canStop(G)) { endRound(G, true); if (!back) return; }
        const pick = G.toPicker && !back; exitGame(); if (pick) openPicker();
      },
      // Between rounds the board may change shape with the screen; mid-round it only rescales.
      onLayout: () => { if (G.state === "ready") kind.reset(G); else kind.layout(G); },
      isRunning: () => G.state === "running",
    });
    G.ctx = G.frame.canvas.getContext("2d");
    game = G;
    if (kind.setup) kind.setup(G);
    startRound(G);
    showMenu(G);
    G.raf = requestAnimationFrame((t) => frame(G, t));
    if (pet) ["happy", "napping"].forEach((mood) => loadPetImage(pet, mood).then((img) => {
      if (game === G) { G.petImgs[mood] = img; kind.layout(G); }
    }));
  };

  // The open game's state (handy for tests and debugging).
  HH.petGameState = () => game;

  // ---------------------------------------------------------------- boot

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["pet-play"] = () => openPicker();
  }
  boot();
})();
