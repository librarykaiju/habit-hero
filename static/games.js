// Habit Hero pet mini games: the game picker and Snack trail (first game).
// Snack trail plays full screen inside HH.gameFrame (gameframe.js: top bar, thumb pad,
// keys and menu). One canvas, drawn with letter-grid pixel art at a whole number of
// screen pixels: the garden is 16x12 cells on wide screens and 10 wide by 9 to 14 tall
// on upright or squarish ones (hedge ring outside the playable grid). The pet head is the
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

  function loadPetImage(pet) {
    return new Promise((resolve) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => resolve(null);
      if (pet.drawing) img.src = pet.drawing;
      else img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(HH.creatureSvg(pet, { mood: "happy" }));
    });
  }
  // Bake the pet into a small canvas at its real size: drawing an SVG image every frame is slow on iPhones.
  function bakePet(img, px, dpr) {
    if (!img) return null;
    try {
      const c = document.createElement("canvas");
      c.width = Math.round(16 * px * dpr); c.height = Math.round(18 * px * dpr);
      const x = c.getContext("2d");
      x.imageSmoothingEnabled = false;
      x.drawImage(img, 0, 0, c.width, c.height);
      return c;
    } catch (e) { return img; }
  }

  function titleBar(name, color) {
    const esc = HH.esc;
    return `<div class="panel-title" style="background:${esc(color)}"><span class="name">${esc(name)}</span>` +
      `<span class="dots" aria-hidden="true"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span></div>`;
  }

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
    const tired = (pg.plays_left || 0) <= 0;
    const boneIcon = HH.pixels(TREATS.bone.rows, TREATS.bone.palette, "treat");
    const cards = (pg.list || []).map((g) => {
      const built = !!g.built;
      const icon = g.id === "snack_trail" ? boneIcon : `<span class="picker-q">?</span>`;
      const best = g.best ? `Best: ${g.best} ${g.best === 1 ? g.unit : g.unit + "s"}` : "No plays yet";
      const meta = built ? `Goal: ${g.goal_text || g.goal} · +${pg.gold_reward || 2} gold · ${best}` : "More pet games coming soon";
      const action = built
        ? `<button type="button" class="small primary" data-pick-game="${HH.esc(g.id)}"${tired ? " disabled" : ""}>Play</button>`
        : `<span class="pill tag">coming soon</span>`;
      return `<div class="picker-card${built ? " on" : ""}">
        <div class="picker-icon${built ? "" : " soon"}">${icon}</div>
        <div class="picker-info"><b>${HH.esc(g.name)}</b><span class="muted small-text">${HH.esc(g.blurb || "")}</span><span class="picker-meta">${HH.esc(meta)}</span></div>
        ${action}</div>`;
    }).join("");
    const plays = `${pg.plays_left} of ${pg.plays_per_day}`;
    const wrap = document.createElement("div");
    wrap.className = "modal-backdrop picker-backdrop";
    wrap.innerHTML = `<div class="modal panel game-picker-modal" role="dialog" aria-modal="true" aria-labelledby="picker-title">
      ${titleBar(`Play with ${pet.name}`, pet.color || "#76f9af")}
      <div class="panel-body">
        <p class="picker-plays" id="picker-title"><b>${HH.esc(plays)}</b> plays left today. ${pet.played_today ? "Today's play is done." : "A round also counts as today's play."}</p>
        ${tired ? `<p class="picker-tired">Your pet is tired, play again tomorrow.</p>` : ""}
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
    if (!meta || meta.id !== "snack_trail") {
      return c.panel("Pet games", c.PILLS[3], "", `<p class="empty">That game isn't ready yet.</p>`);
    }
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    return HH.gameFrame.html({
      name: "Snack trail", label: "Snack trail garden",
      icon: HH.pixels(TREATS.bone.rows, TREATS.bone.palette, "treats"),
      pet: pet ? HH.creatureSvg(pet, { mood: "happy" }) : "",
      how: {
        touch: "Press the pad to turn. Keep your thumb down and slide to turn again. Watch out for the hedge, the flowerpots and your own line!",
        keys: "Turn with W A S D or the arrow keys. Space pauses. Watch out for the hedge, the flowerpots and your own line!",
      },
    });
  };

  // ---------------------------------------------------------------- Snack trail engine

  const audio = () => HH.gameAudio || null; // static/audio.js (music + sound effects)
  let game = null;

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
    const { width, height } = G.frame.size();
    // Pick the garden for this screen: as wide as fits, then as many rows as fit.
    G.cols = width < height * 1.15 ? 10 : 16;
    G.rows = 12;
    if (G.cols === 10) {
      const px = scaleFor(G, 1);
      G.rows = Math.max(9, Math.min(14, Math.floor(height / (px * TILE)) - 2));
    }
    const start = { x: G.cols === 10 ? 2 : 5, y: Math.floor(G.rows / 2) };
    G.snake = [start];
    G.prev = [start];
    G.eaten = null;
    G.dir = "right";
    G.queue = [];
    G.score = 0;
    G.stepMs = BASE_STEP;
    G.acc = 0;
    G.lastTs = 0;
    G.recordError = "";
    G.recordResult = null;
    const avoid = [start];
    for (let i = 1; i <= 4; i++) avoid.push({ x: start.x + i, y: start.y });
    G.pots = [];
    for (let i = 0; i < (G.cols === 10 ? 2 : 3); i++) {
      const cell = randCell(G.cols, G.rows, avoid.concat(G.pots));
      if (!cell) break;
      G.pots.push({ x: cell.x, y: cell.y, kind: i % 2 === 0 ? "pink" : "gold" });
    }
    spawnTreat(G);
    layout(G);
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
    G.pet = bakePet(G.petImg, G.px, dpr);
    // The hedge carries on, in shade, to the edges of the screen.
    const t = document.createElement("canvas");
    t.width = t.height = Math.round(cell * dpr);
    const x = t.getContext("2d");
    x.scale(dpr, dpr);
    drawRuns(x, HEDGE_ART, HEDGE_PALETTE, 0, 0, G.px);
    x.fillStyle = "rgba(35, 33, 54, .28)";
    x.fillRect(0, 0, cell, cell);
    G.frame.stage.style.background = `url(${t.toDataURL()}) center / ${cell}px`;
    draw(G);
  }

  function draw(G) {
    if (!G || G.removed) return;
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
    if (nx < 0 || ny < 0 || nx >= G.cols || ny >= G.rows) return endRound(G);
    if (G.pots.some((p) => p.x === nx && p.y === ny)) return endRound(G);
    const eating = !!(G.treat && G.treat.x === nx && G.treat.y === ny);
    const limit = eating ? G.snake.length : G.snake.length - 1;
    for (let i = 0; i < limit; i++) if (G.snake[i].x === nx && G.snake[i].y === ny) return endRound(G);
    G.prev = G.snake;
    G.snake = [{ x: nx, y: ny }].concat(G.snake);
    G.eaten = null;
    if (!eating) { G.snake.pop(); return; }
    G.eaten = G.treat;
    G.score += 1;
    if (audio()) audio().play(G.score === G.goal ? "goal" : "eat");
    G.stepMs = Math.max(MIN_STEP, BASE_STEP - STEP_GAIN * Math.floor(G.score / 5));
    spawnTreat(G);
    updateHud(G);
  }

  function frame(G, ts) {
    if (!G || G.removed) return;
    if (!G.frame.canvas.isConnected) { teardown(); return; } // another page was opened over the game
    G.raf = requestAnimationFrame((t) => frame(G, t));
    if (G.state !== "running") { G.lastTs = 0; return; }
    const dt = Math.min(100, G.lastTs ? ts - G.lastTs : 0);
    G.lastTs = ts;
    // A waiting turn makes the pet finish its square sooner, so presses feel instant.
    G.acc += dt * (G.queue.length ? HURRY : 1);
    while (G.acc >= G.stepMs && G.state === "running") {
      G.acc -= G.stepMs;
      step(G);
    }
    if (G.state === "running") draw(G);
  }

  function turn(G, dir) {
    if (!G || G.state !== "running" || !DIR_VEC[dir]) return;
    const last = G.queue.length ? G.queue[G.queue.length - 1] : G.dir;
    if (dir === last || dir === OPPOSITE[last]) return;
    if (G.queue.length >= 2) return;
    G.queue.push(dir);
  }

  function updateHud(G) {
    const reward = G.gi.gold_on === false ? "" : ` · +${G.gi.gold_reward || 2} gold`;
    G.frame.hud({
      score: G.score, best: G.best, pct: G.score / Math.max(1, G.goal) * 100,
      goal: G.score >= G.goal ? "Goal reached!" : `Goal ${G.goal}${reward}`,
    });
  }

  const treats = (n) => `${n} ${n === 1 ? "treat" : "treats"}`;
  const playsLine = (G) => (G.playsLeft > 0 ? `${G.playsLeft} of ${G.perDay} plays left today.` : "Your pet is tired, play again tomorrow.");

  function showMenu(G, wait) {
    const off = G.playsLeft <= 0;
    if (G.state === "paused") {
      G.frame.menu({ title: "Paused", big: treats(G.score), text: "Your pet is waiting.", go: "Keep going" });
    } else if (G.state === "ready") {
      G.frame.menu({ title: off ? "Nap time!" : "Snack trail", big: off ? "All played out" : "Ready?", text: off ? playsLine(G) : `Goal: ${G.goalText}. ${playsLine(G)}`, go: "Play", off });
    } else {
      const r = G.recordResult;
      let line;
      if (G.recording) line = "Counting your treats...";
      else if (G.recordError) line = G.recordError;
      else {
        if (r && r.gold > 0) line = `Goal reached! +${r.gold} gold.`;
        else if (r && r.goal_met) line = G.gi.gold_on ? "Goal reached! Today's gold for Snack trail is already in the bag." : "Goal reached!";
        else line = G.score > 0 ? "Every treat counts." : "Every trail starts with one step.";
        line = `${G.newBest ? "New best! " : ""}${line} ${playsLine(G)}`;
      }
      G.frame.menu({ title: "Nap time!", big: treats(G.score), text: line, go: "Play again", off: off || G.recording, wait });
    }
  }

  function go(G) {
    if (G.removed || G.recording || G.state === "running") return;
    if (G.state === "paused") {
      if (audio()) audio().resume();
    } else {
      if (G.playsLeft <= 0) return;
      resetRound(G);
      if (audio()) { audio().start(); audio().play("start"); }
      updateHud(G);
    }
    G.state = "running";
    G.lastTs = 0;
    G.frame.play();
  }

  function pause(G) {
    if (G.removed || G.state !== "running") return;
    G.state = "paused";
    if (audio()) audio().pause();
    showMenu(G);
  }

  function endRound(G) {
    if (audio()) { audio().play("bump"); audio().pause(); }
    G.state = "ended";
    G.queue = [];
    G.recording = true;
    G.recordError = "";
    G.newBest = G.score > G.best;
    draw(G);
    showMenu(G, true);
    recordPlay(G);
  }

  async function recordPlay(G) {
    try {
      const res = await HH.api("POST", "/game/play", { game: "snack_trail", score: G.score });
      G.recordResult = res;
      await HH.reloadPayload();
      if (G.removed) {
        // Back to pet was pressed while the round was still saving: refresh the page it went back to.
        const st = HH._roomState().state;
        if (st.payload && st.tab === "pet" && !st.playGame) HH.rerender();
        return;
      }
      G.playsLeft = res.plays_left;
      G.best = res.best;
      HH.queueEvents(res);
    } catch (err) {
      G.recordError = (err && err.message) || "Could not save that round.";
      try {
        await HH.reloadPayload();
        const gm = HH._roomState().state.payload && HH._roomState().state.payload.games;
        if (gm) G.playsLeft = gm.plays_left;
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
    if (gameId !== "snack_trail") return;
    teardown(true);
    if (!document.querySelector(".game-full")) return;
    const st = HH._roomState().state;
    const payload = st.payload || {}, me = st.me || {};
    const pg = payload.games || {};
    const meta = (pg.list || []).find((g) => g.id === "snack_trail") || {};
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const G = {
      gi: pg, goal: meta.goal || 10, goalText: meta.goal_text || "10 treats",
      playsLeft: pg.plays_left || 0, perDay: pg.plays_per_day || 0, best: meta.best || 0,
      state: "ready", petImg: null, pet: null, bg: null, dpr: 1, px: 2, cols: 0, rows: 0,
      snake: [], prev: [], dir: "right", queue: [], pots: [], treat: null, eaten: null,
      score: 0, stepMs: BASE_STEP, acc: 0, lastTs: 0, raf: 0,
      recording: false, recordError: "", recordResult: null, newBest: false, removed: false,
    };
    G.frame = HH.gameFrame.mount(document, {
      onDir: (dir) => turn(G, dir), onGo: () => go(G), onPause: () => pause(G), onExit: exitGame,
      // Between rounds the garden may change shape with the screen; mid-round it only rescales.
      onLayout: () => { if (G.state === "ready") resetRound(G); else layout(G); },
      isRunning: () => G.state === "running",
    });
    G.ctx = G.frame.canvas.getContext("2d");
    game = G;
    resetRound(G);
    updateHud(G);
    showMenu(G);
    G.raf = requestAnimationFrame((t) => frame(G, t));
    if (pet) loadPetImage(pet).then((img) => { if (game === G) { G.petImg = img; layout(G); } });
  };

  // Read-only view of the mounted Snack trail state (handy for tests and debugging).
  HH.snackState = () => game;

  // ---------------------------------------------------------------- boot

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["pet-play"] = () => openPicker();
  }
  boot();
})();
