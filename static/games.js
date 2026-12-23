// Habit Hero pet mini games: the game picker and Snack trail (first game).
// One canvas for Snack trail, drawn with letter-grid pixel art at 2x: the garden is
// 16x12 cells on computers and tablets and 10x14 portrait cells on phones under
// 600 px wide (hedge ring outside the playable grid). The pet head is the player's
// real 16x18 sprite from HH.creatureSvg; each treat adds a 10x10 heart buddy to the line.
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

  const PORTRAIT_MQ = "(max-width: 599px)";
  const SCALE = 2;             // CSS px per art pixel (2x everywhere, phone included)
  const TILE = 16;             // art px per tile
  const BASE_STEP = 200;       // ms per step at the start of a round
  const MIN_STEP = 100;        // fastest step
  const STEP_GAIN = 15;        // ms shaved off every 5 treats
  const POTS = { landscape: 3, portrait: 2 };
  const DIR_VEC = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] };
  const OPPOSITE = { up: "down", down: "up", left: "right", right: "left" };
  const KEY_DIR = {
    ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
    w: "up", s: "down", a: "left", d: "right", W: "up", S: "down", A: "left", D: "right",
  };

  function isPortrait() { return !!(window.matchMedia && window.matchMedia(PORTRAIT_MQ).matches); }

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

  function paintGarden(ctx, cols, rows, pots, dpr) {
    const cssW = (cols + 2) * TILE * SCALE, cssH = (rows + 2) * TILE * SCALE;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.fillStyle = "#aee59b";
    ctx.fillRect(0, 0, cssW, cssH);
    for (let ty = 0; ty < rows + 2; ty++) for (let tx = 0; tx < cols + 2; tx++) {
      const ox = tx * TILE * SCALE, oy = ty * TILE * SCALE;
      if (tx === 0 || ty === 0 || tx === cols + 1 || ty === rows + 1) drawRuns(ctx, HEDGE_ART, HEDGE_PALETTE, ox, oy, SCALE);
      else drawRuns(ctx, GRASS_ART[(tx + 2 * ty) % 4 < 2 ? 0 : 1], GRASS_PALETTE, ox, oy, SCALE);
    }
    // soft inner shadow along the top and left just inside the hedge
    const cell = TILE * SCALE;
    ctx.fillStyle = "rgba(36, 95, 58, .18)";
    ctx.fillRect(cell, cell, cols * cell, 6);
    ctx.fillRect(cell, cell, 6, rows * cell);
    pots.forEach((p) => {
      const idx = p.kind === "gold" ? 1 : 0;
      drawRuns(ctx, POT_ART[idx], POT_PALETTES[idx], (p.x + 1) * cell, (p.y + 1) * cell, SCALE);
    });
  }

  function loadPetImage(pet) {
    return new Promise((resolve) => {
      const img = new Image();
      img.onload = () => {
        // Bake the pet into a small canvas once: drawing an SVG image every step is slow on iPhones.
        try {
          const dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
          const c = document.createElement("canvas");
          c.width = 16 * SCALE * dpr; c.height = 18 * SCALE * dpr;
          const x = c.getContext("2d");
          x.imageSmoothingEnabled = false;
          x.drawImage(img, 0, 0, c.width, c.height);
          resolve(c);
        } catch (e) { resolve(img); }
      };
      img.onerror = () => resolve(null);
      if (pet.drawing) img.src = pet.drawing;
      else img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(HH.creatureSvg(pet, { mood: "happy" }));
    });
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

  // ---------------------------------------------------------------- game panel

  HH.renderPetGame = function (c, gameId) {
    const st = c.state, payload = st.payload || {}, me = st.me || {};
    const pg = payload.games || {};
    const meta = (pg.list || []).find((g) => g.id === gameId);
    if (!meta || meta.id !== "snack_trail") {
      return c.panel("Pet games", c.PILLS[3], "", `<p class="empty">That game isn't ready yet.</p>`);
    }
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const petName = pet ? pet.name : "your pet";
    const boneIcon = HH.pixels(TREATS.bone.rows, TREATS.bone.palette, "treat");
    const goalText = meta.goal_text || "10 treats";
    const gold = pg.gold_reward || 2;
    const playsLeft = pg.plays_left || 0, perDay = pg.plays_per_day || 0;
    const act = (a, cls, label) => `<button type="button" class="${cls}" data-snack-act="${a}">${label}</button>`;
    return `<section class="panel game-panel" id="snack-trail">
      <div class="panel-title" style="background:#76f9af"><span class="name">Snack trail</span><span class="dots" aria-hidden="true"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span></div>
      <div class="panel-body game-body">
        <div class="game-main">
          <div class="game-phone-top">
            <div class="game-score"><span class="game-score-icon">${boneIcon}</span><span class="n" data-snack-score>0</span><span class="l">treats</span></div>
            <div class="game-phone-meta"><span>Goal ${c.esc(goalText)} · +${gold} gold</span><span>Best <span data-snack-best>${meta.best || 0}</span> · <span data-snack-plays>${playsLeft} of ${perDay}</span> plays left</span></div>
          </div>
          <div class="game-board-frame"><div class="game-board-wrap">
            <canvas id="snack-canvas" aria-label="Snack trail garden"></canvas>
            <div class="snack-overlay" id="snack-overlay" aria-live="polite"></div>
          </div></div>
          <div class="game-phone-controls">
            <div class="dpad" aria-label="Turn">
              <span></span><button type="button" aria-label="Up" data-snack-dir="up">▲</button><span></span>
              <button type="button" aria-label="Left" data-snack-dir="left">◀</button><span class="dpad-mid">swipe<br>or tap</span><button type="button" aria-label="Right" data-snack-dir="right">▶</button>
              <span></span><button type="button" aria-label="Down" data-snack-dir="down">▼</button><span></span>
            </div>
            <div class="actions game-actions-phone">${act("start", "primary", "Start")}${act("pause", "gold", "Pause")}${act("done", "ghost", "Done")}</div>
          </div>
          <div class="game-phone-audio">${audioButtons()}<p class="muted small-text game-credit">${MUSIC_CREDIT}</p></div>
        </div>
        <aside class="game-side">
          <div class="game-score-row"><div class="game-score"><span class="n" data-snack-score>0</span><span class="l">treats</span></div><span class="game-score-icon" title="Treat">${boneIcon}</span></div>
          <div class="game-goal">
            <div class="game-goal-text"><span>Goal: ${c.esc(goalText)}</span><b>+${gold} gold</b></div>
            <div class="bar" role="progressbar" aria-valuenow="0" aria-valuemin="0" aria-valuemax="100" data-snack-bar><div class="fill" style="width:0%;background:#76f9af"></div></div>
          </div>
          <div class="game-stats">
            <div><span>Pet</span><b>${c.esc(petName)}</b></div>
            <div><span>Best</span><b><span data-snack-best>${meta.best || 0}</span> treats</b></div>
            <div><span>Plays left today</span><b><span data-snack-plays>${playsLeft} of ${perDay}</span></b></div>
          </div>
          <div class="actions game-actions desktop-actions">${act("start", "primary", "Start")}${act("pause", "gold", "Pause")}${act("done", "ghost", "Done")}</div>
          <div class="game-desktop-audio">${audioButtons()}</div>
          <p class="muted small-text"><b>Turn:</b> <span class="game-key">←↑↓→</span> or <span class="game-key">W A S D</span>, or swipe the garden.</p>
          <p class="muted small-text game-credit game-desktop-audio">${MUSIC_CREDIT}</p>
          <p class="muted small-text">Eat a treat and a buddy joins your line. Every 5 treats ${c.esc(petName)} trots faster. Bump a hedge, a flowerpot or your own line and it's nap time!</p>
        </aside>
      </div>
    </section>`;
  };

  // ---------------------------------------------------------------- Snack trail engine

  const audio = () => HH.gameAudio || null; // static/audio.js (music + sound effects)
  function audioButtons() {
    const a = audio();
    if (!a) return "";
    const b = (kind, label) => {
      const on = a.isOn(kind);
      return `<button type="button" class="small ${on ? "" : "ghost"}" data-snack-audio="${kind}" aria-pressed="${on}">${label} ${on ? "on" : "off"}</button>`;
    };
    return `<div class="actions game-audio">${b("music", "Music")}${b("sounds", "Sounds")}</div>`;
  }
  const MUSIC_CREDIT = `Music: <a href="https://opengameart.org/content/peaceful-times" target="_blank" rel="noopener">“Peaceful Times”</a> by Marcelo Fernández, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC-BY 4.0</a>`;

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

  function paintBackground(G) {
    const bg = document.createElement("canvas");
    bg.width = Math.round(G.cssW * G.dpr);
    bg.height = Math.round(G.cssH * G.dpr);
    paintGarden(bg.getContext("2d"), G.cols, G.rows, G.pots, G.dpr);
    G.bg = bg;
  }

  function resetRound(G) {
    const start = G.portrait ? { x: 3, y: 8 } : { x: 5, y: 6 };
    G.snake = [start];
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
    const count = G.portrait ? POTS.portrait : POTS.landscape;
    for (let i = 0; i < count; i++) {
      const cell = randCell(G.cols, G.rows, avoid.concat(G.pots));
      if (!cell) break;
      G.pots.push({ x: cell.x, y: cell.y, kind: i % 2 === 0 ? "pink" : "gold" });
    }
    spawnTreat(G);
    paintBackground(G);
  }

  function layoutBoard(G) {
    G.cols = G.portrait ? 10 : 16;
    G.rows = G.portrait ? 14 : 12;
    G.cssW = (G.cols + 2) * TILE * SCALE;
    G.cssH = (G.rows + 2) * TILE * SCALE;
    const c = G.canvas;
    c.style.width = G.cssW + "px";
    c.style.height = G.cssH + "px";
    c.width = Math.round(G.cssW * G.dpr);
    c.height = Math.round(G.cssH * G.dpr);
    G.ctx.setTransform(G.dpr, 0, 0, G.dpr, 0, 0);
    G.ctx.imageSmoothingEnabled = false;
  }

  function draw(G) {
    if (!G || G.removed) return;
    const ctx = G.ctx, cell = TILE * SCALE;
    ctx.setTransform(G.dpr, 0, 0, G.dpr, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.clearRect(0, 0, G.cssW, G.cssH);
    if (G.bg) ctx.drawImage(G.bg, 0, 0, G.cssW, G.cssH);
    if (G.treat) {
      drawRuns(ctx, TREAT_ART[G.treat.kind], TREATS[G.treat.kind].palette,
        (G.treat.x + 1) * cell + 2 * SCALE, (G.treat.y + 1) * cell + 2 * SCALE, SCALE);
    }
    for (let i = G.snake.length - 1; i >= 1; i--) {
      const seg = G.snake[i];
      drawRuns(ctx, HEART_ART, heartPalette(HEART_COLORS[(i - 1) % HEART_COLORS.length]),
        (seg.x + 1) * cell + 3 * SCALE, (seg.y + 1) * cell + 3 * SCALE, SCALE);
    }
    const head = G.snake[0];
    if (!head) return;
    if (G.petImg) ctx.drawImage(G.petImg, (head.x + 1) * cell, (head.y + 1) * cell - 2 * SCALE, 16 * SCALE, 18 * SCALE);
    else drawRuns(ctx, HEART_ART, heartPalette(HEART_COLORS[1]), (head.x + 1) * cell + 3 * SCALE, (head.y + 1) * cell + 3 * SCALE, SCALE);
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
    G.snake.unshift({ x: nx, y: ny });
    if (!eating) {
      G.snake.pop();
    } else {
      G.score += 1;
      if (audio()) audio().play(G.score === G.goal ? "goal" : "eat");
      G.stepMs = Math.max(MIN_STEP, BASE_STEP - STEP_GAIN * Math.floor(G.score / 5));
      spawnTreat(G);
      updateHud(G);
    }
    draw(G);
  }

  function frame(G, ts) {
    if (!G || G.removed) return;
    G.raf = requestAnimationFrame((t) => frame(G, t));
    if (G.state !== "running") { G.lastTs = ts; return; }
    if (!G.lastTs) G.lastTs = ts;
    let dt = ts - G.lastTs;
    G.lastTs = ts;
    if (dt > 250) dt = 250;
    G.acc += dt;
    while (G.acc >= G.stepMs && G.state === "running") {
      G.acc -= G.stepMs;
      step(G);
    }
  }

  function turn(G, dir) {
    if (!G || G.state !== "running" || !DIR_VEC[dir]) return;
    const last = G.queue.length ? G.queue[G.queue.length - 1] : G.dir;
    if (dir === last || dir === OPPOSITE[last]) return;
    if (G.queue.length >= 2) return;
    G.queue.push(dir);
  }

  function updateHud(G) {
    if (!G || G.removed) return;
    const root = G.root;
    root.querySelectorAll("[data-snack-score]").forEach((el) => { el.textContent = String(G.score); });
    root.querySelectorAll("[data-snack-best]").forEach((el) => { el.textContent = String(G.best); });
    root.querySelectorAll("[data-snack-plays]").forEach((el) => { el.textContent = `${G.playsLeft} of ${G.perDay}`; });
    const pct = Math.max(0, Math.min(100, Math.round(G.score / Math.max(1, G.goal) * 100)));
    root.querySelectorAll("[data-snack-bar]").forEach((el) => {
      el.setAttribute("aria-valuenow", String(pct));
      const fill = el.querySelector(".fill");
      if (fill) fill.style.width = pct + "%";
    });
    const running = G.state === "running", paused = G.state === "paused";
    const finished = G.state === "ended";
    root.querySelectorAll('[data-snack-act="start"]').forEach((b) => {
      b.disabled = G.recording || !(G.state === "ready" || finished) || G.playsLeft <= 0;
      b.textContent = finished ? "Play again" : "Start";
    });
    root.querySelectorAll('[data-snack-act="pause"]').forEach((b) => {
      b.disabled = !(running || paused);
      b.textContent = paused ? "Resume" : "Pause";
    });
  }

  function updateOverlay(G) {
    const box = document.getElementById("snack-overlay");
    if (!box) return;
    const esc = HH.esc;
    if (G.state === "running") {
      box.classList.add("hidden");
      box.innerHTML = "";
      return;
    }
    box.classList.remove("hidden");
    if (G.state === "ready") {
      box.innerHTML = G.playsLeft <= 0
        ? `<div class="snack-card nap"><b class="snack-title">Nap time!</b><span class="snack-line tired">Your pet is tired, play again tomorrow.</span></div>`
        : `<div class="snack-card"><b class="snack-title">Ready?</b>` +
          `<span>Press <b>Start</b>. Turn with the arrow keys or W A S D, or swipe / tap the arrows.</span></div>`;
    } else if (G.state === "paused") {
      box.innerHTML = `<div class="snack-card"><b class="snack-title">Paused</b><span>Press <b>Resume</b> to keep going.</span></div>`;
    } else {
      const r = G.recordResult;
      let line;
      if (G.recording) line = "Counting your treats...";
      else if (G.recordError) line = G.recordError;
      else if (r && r.gold > 0) line = `Goal reached! +${r.gold} gold.`;
      else if (r && r.goal_met) line = G.gi.gold_on ? "Goal reached! Today's gold for Snack trail is already in the bag." : "Goal reached!";
      else line = G.score > 0 ? "Every treat counts. Ready for another go?" : "Every trail starts with one step. Ready for another go?";
      const tired = !G.recording && !G.recordError && G.playsLeft <= 0;
      const treats = `${G.score} ${G.score === 1 ? "treat" : "treats"}`;
      box.innerHTML = `<div class="snack-card nap"><b class="snack-title">Nap time!</b>` +
        `<span class="snack-score">${esc(treats)}</span><span class="snack-line">${esc(line)}</span>` +
        (tired ? `<span class="snack-line tired">Your pet is tired, play again tomorrow.</span>` : "") + `</div>`;
    }
  }

  function startRound(G) {
    if (!G || G.removed || G.recording) return;
    if (G.state === "running" || G.state === "paused") return;
    if (G.playsLeft <= 0) { updateOverlay(G); return; }
    resetRound(G);
    if (audio()) { audio().start(); audio().play("start"); }
    G.state = "running";
    updateHud(G);
    updateOverlay(G);
    draw(G);
  }

  function togglePause(G) {
    if (!G || G.removed) return;
    if (G.state === "running") {
      G.state = "paused";
      if (audio()) audio().pause();
      updateHud(G);
      updateOverlay(G);
    } else if (G.state === "paused") {
      if (audio()) audio().resume();
      G.state = "running";
      G.lastTs = 0;
      updateHud(G);
      updateOverlay(G);
    }
  }

  function endRound(G) {
    if (audio()) audio().play("bump");
    G.state = "ended";
    G.queue = [];
    G.recording = true;
    G.recordError = "";
    updateHud(G);
    updateOverlay(G);
    draw(G);
    recordPlay(G);
  }

  async function recordPlay(G) {
    try {
      const res = await HH.api("POST", "/game/play", { game: "snack_trail", score: G.score });
      G.recordResult = res;
      await HH.reloadPayload();
      const st = HH._roomState().state;
      const goldNum = document.querySelector(".game-head .pill.gold .num");
      if (goldNum && st.me) goldNum.textContent = st.me.gold || 0;
      if (G.removed) {
        // Done was pressed while the round was still saving: refresh the page it went back to.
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
        if (G.recordError) G.recordResult = null;
        G.recording = false;
        updateHud(G);
        updateOverlay(G);
        draw(G);
      }
    }
  }

  function exitGame(G) {
    teardown();
    const st = HH._roomState().state;
    st.playGame = null;
    HH.rerender();
  }

  function teardown() {
    const G = game;
    if (!G) return;
    if (audio()) audio().stop();
    G.removed = true;
    if (G.raf) cancelAnimationFrame(G.raf);
    G.listeners.forEach(([t, type, fn, opts]) => { try { t.removeEventListener(type, fn, opts); } catch (e) { /* ignore */ } });
    G.listeners = [];
    if (G.mq && G.mqHandler) { try { G.mq.removeEventListener("change", G.mqHandler); } catch (e) { /* ignore */ } }
    game = null;
  }

  function bindInput(G) {
    const on = (target, type, fn, opts) => { target.addEventListener(type, fn, opts); G.listeners.push([target, type, fn, opts]); };
    on(window, "keydown", (e) => {
      if (G.removed) return;
      const t = e.target;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
      const dir = KEY_DIR[e.key];
      if (dir) {
        if (G.state === "running") { e.preventDefault(); turn(G, dir); }
        else if (e.key.indexOf("Arrow") === 0) e.preventDefault();
        return;
      }
      if (e.key === " " || e.key === "Spacebar" || e.key === "p" || e.key === "P") {
        if (t && t.tagName === "BUTTON") return;
        e.preventDefault();
        if (G.state === "running" || G.state === "paused") togglePause(G);
        else startRound(G);
      }
    });
    // Arrow buttons turn the moment they're pressed (a click only fires after the finger lifts).
    on(G.root, "pointerdown", (e) => {
      const dirBtn = e.target.closest("[data-snack-dir]");
      if (dirBtn && G.root.contains(dirBtn)) { e.preventDefault(); turn(G, dirBtn.dataset.snackDir); }
    });
    on(G.root, "click", (e) => {
      const audioBtn = e.target.closest("[data-snack-audio]");
      if (audioBtn && G.root.contains(audioBtn) && audio()) {
        e.preventDefault();
        const kind = audioBtn.dataset.snackAudio;
        const on = audio().toggle(kind, G.state === "running");
        G.root.querySelectorAll(`[data-snack-audio="${kind}"]`).forEach((b) => {
          b.setAttribute("aria-pressed", String(on));
          b.classList.toggle("ghost", !on);
          b.textContent = `${kind === "music" ? "Music" : "Sounds"} ${on ? "on" : "off"}`;
        });
        return;
      }
      const dirBtn = e.target.closest("[data-snack-dir]");
      if (dirBtn && G.root.contains(dirBtn)) { e.preventDefault(); if (e.detail === 0) turn(G, dirBtn.dataset.snackDir); return; }
      const actBtn = e.target.closest("[data-snack-act]");
      if (!actBtn || !G.root.contains(actBtn) || actBtn.disabled) return;
      e.preventDefault();
      const a = actBtn.dataset.snackAct;
      if (a === "start") startRound(G);
      else if (a === "pause") togglePause(G);
      else if (a === "done") exitGame(G);
    });
    let sx = 0, sy = 0, tracking = false;
    on(G.canvas, "touchstart", (e) => {
      const t = e.changedTouches[0];
      sx = t.clientX; sy = t.clientY; tracking = true;
    }, { passive: true });
    // Turn as soon as the finger has moved far enough (no waiting for it to lift);
    // keep tracking from there so one long swipe can turn again.
    on(G.canvas, "touchmove", (e) => {
      if (!tracking) return;
      e.preventDefault();
      const t = e.changedTouches[0];
      const dx = t.clientX - sx, dy = t.clientY - sy;
      if (Math.max(Math.abs(dx), Math.abs(dy)) < 14) return;
      turn(G, Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "right" : "left") : (dy > 0 ? "down" : "up"));
      sx = t.clientX; sy = t.clientY;
    }, { passive: false });
    on(G.canvas, "touchend", () => { tracking = false; });
    on(G.canvas, "touchcancel", () => { tracking = false; });
    on(document, "visibilitychange", () => {
      if (document.hidden && G.state === "running") {
        G.state = "paused";
        updateHud(G);
        updateOverlay(G);
      }
    });
    if (window.matchMedia) {
      G.mq = window.matchMedia(PORTRAIT_MQ);
      G.mqHandler = () => {
        if (G.removed) return;
        if (isPortrait() !== G.portrait) { teardown(); HH.rerender(); }
      };
      if (G.mq.addEventListener) G.mq.addEventListener("change", G.mqHandler);
    }
  }

  HH.initGame = function (gameId) {
    if (gameId !== "snack_trail") return;
    teardown();
    const root = document.getElementById("snack-trail");
    const canvas = document.getElementById("snack-canvas");
    if (!root || !canvas) return;
    const st = HH._roomState().state;
    const payload = st.payload || {}, me = st.me || {};
    const pg = payload.games || {};
    const meta = (pg.list || []).find((g) => g.id === "snack_trail") || {};
    const pet = (payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const G = {
      root, canvas, ctx: canvas.getContext("2d"),
      dpr: Math.max(1, Math.min(3, window.devicePixelRatio || 1)),
      gi: pg, goal: meta.goal || 10,
      playsLeft: pg.plays_left || 0, perDay: pg.plays_per_day || 0, best: meta.best || 0,
      petImg: null, state: "ready", portrait: isPortrait(),
      cols: 0, rows: 0, cssW: 0, cssH: 0, bg: null,
      snake: [], dir: "right", queue: [], pots: [], treat: null,
      score: 0, stepMs: BASE_STEP, acc: 0, lastTs: 0, raf: 0,
      recording: false, recordError: "", recordResult: null,
      listeners: [], mq: null, mqHandler: null, removed: false,
    };
    game = G;
    layoutBoard(G);
    resetRound(G);
    updateHud(G);
    updateOverlay(G);
    draw(G);
    bindInput(G);
    G.raf = requestAnimationFrame((t) => frame(G, t));
    if (pet) loadPetImage(pet).then((img) => { if (game === G) { G.petImg = img; draw(G); } });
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
