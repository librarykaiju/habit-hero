// Paddle play, a pong-style pet game (id paddle_play in games.py). The pet and a sleepy
// wizard cat bat a ball of magic yarn across the throne room. First to 3 points wins the
// match; every win wakes the cat up more, and a lost match ends the round. From the goal on,
// the player may also stop after a match. Score = the win streak, which starts over every round. games.js runs the rounds, gameframe.js the screen, and castle.js
// lends the castle art.
//
// Positions and speeds are in squares: the court is 9 to 13 squares wide and
// 12 tall, or up to 14 on tall screens.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  const { spr, img, flag, royal, wall, banner, torch, star } = HH.gameArt;
  const T = 16, MIN_ROWS = 12, MAX_ROWS = 14, POINTS = 3;
  const CAT_Y = 1.7;                    // the face of the cat's cushion, where yarn bounces
  const petY = (G) => G.rows - 1.5;     // and of the pet's
  const HALF = 1.12, R = 0.36;          // half a cushion, and the yarn
  const PET_SPEED = 7.5;
  const NUDGE = 0.07;                   // the least a quick tap moves the pet, in seconds
  const yarnSpeed = (G) => Math.min(10, 4.8 + 0.45 * G.score);
  const catSpeed = (G) => Math.min(8, 2.5 + 0.65 * G.score);
  const catWait = (G) => Math.max(0.06, 0.33 - 0.04 * G.score); // how long it takes to notice a hit
  const catSlip = (G) => Math.max(0.5, 1.45 - 0.08 * G.score);   // how far off its guess can be

  // ---------------------------------------------------------------- art

  const cushion = (c) => spr(36, 8, (P) => {
    P(2, 1, 32, 6, c); P(1, 2, 34, 4, c); P(3, 1, 30, 1, HH.mix(c, "#ffffff", 0.45)); P(2, 6, 32, 1, HH.mix(c, INK, 0.3));
    P(1, 2, 2, 4, "#f9c076"); P(33, 2, 2, 4, "#f9c076"); P(16, 3, 4, 2, "#fff3a8");
  });
  const PET_CUSHION = cushion("#8a63d2"), CAT_CUSHION = cushion("#e0506f");
  const yarn = spr(14, 14, (P, E) => {
    E(7, 7, 6, 6, "#f976c4"); E(5.6, 5, 3, 2.4, "#fbb3df");
    P(3, 7, 7, 1, "#c94a96"); P(4, 9, 7, 1, "#c94a96"); P(8, 3, 1, 4, "#c94a96"); P(10, 4, 1, 5, "#c94a96"); P(5, 4, 2, 1, "#fff");
  });
  // The cat, loafing behind its cushion: eyes shut, or open while the yarn comes its way.
  const cat = (awake) => spr(36, 24, (P, E) => {
    const fur = "#8d86a8", light = "#b6b0cc", dark = "#6a6485";
    E(22, 18, 12, 6, fur); E(22, 15, 8, 2, light);
    for (const x of [21, 25, 29]) P(x, 13, 2, 4, dark);
    P(31, 12, 3, 8, fur); P(30, 10, 3, 3, fur); P(30, 10, 3, 1, "#fff");
    P(5, 9, 3, 4, fur); P(16, 9, 3, 4, fur); P(6, 10, 1, 2, "#f9b3dc"); P(17, 10, 1, 2, "#f9b3dc");
    E(12, 16, 8, 6, fur); E(12, 19, 4, 2.6, "#fffcf6");
    if (awake) { for (const x of [7, 14]) { P(x, 14, 3, 3, "#fff3a8"); P(x + 1, 14, 1, 3, INK); } }
    else { for (const x of [7, 14]) { P(x, 16, 3, 1, INK); P(x - 1, 15, 1, 1, INK); P(x + 3, 15, 1, 1, INK); } }
    P(11, 17, 2, 1, "#f9769b"); P(11, 19, 2, 1, dark);
    P(6, 10, 12, 1, "#4a3a8c"); P(7, 8, 10, 2, "#f9c076"); P(8, 5, 8, 3, "#5a48a8"); P(9, 3, 6, 2, "#5a48a8"); P(11, 1, 4, 2, "#5a48a8"); P(11, 5, 2, 2, "#fff3a8");
  });
  const CAT_ASLEEP = cat(false), CAT_AWAKE = cat(true);
  const socket = spr(10, 10, (P, E) => E(5, 5, 3.6, 3.6, "#8f88ad"));
  const pip = spr(10, 10, (P, E) => { E(5, 5, 3.6, 3.6, "#f976c4"); P(3, 5, 4, 1, "#c94a96"); P(3, 3, 2, 1, "#fff"); });
  const STONES = [flag(0), flag(1)], CARPET = royal(0);
  const icon = spr(16, 16, (P, E) => {
    E(8, 6.5, 5, 5, "#f976c4"); E(6.8, 5, 2.4, 1.8, "#fbb3df"); P(4, 7, 6, 1, "#c94a96"); P(6, 9, 5, 1, "#c94a96"); P(9, 3, 1, 4, "#c94a96");
    P(2, 13, 12, 2, "#8a63d2"); P(2, 13, 12, 1, "#b494ee");
  });

  // ---------------------------------------------------------------- the court

  const X = (G, x) => G.ox + x * G.cell;
  const Y = (G, y) => G.oy + y * G.cell;

  function reset(G) {
    G.cols = 0;
    layout(G);
    newMatch(G);
    draw(G);
  }

  function newMatch(G) {
    G.points = { pet: 0, cat: 0 };
    G.pet = G.cat = G.cols / 2;
    G.nudge = null;
    serve(G);
    G.hold.match = true;
    G.hold.len = 1.3;
  }

  // The yarn waits in the middle for a moment, then rolls gently toward the pet.
  function serve(G) {
    const lean = (Math.random() < 0.5 ? -1 : 1) * (0.15 + Math.random() * 0.25);
    G.ball = { x: G.cols / 2, y: G.rows / 2, dx: Math.sin(lean), dy: Math.cos(lean), hits: 0 };
    G.trail = [];
    G.notice = 0;
    G.aim = 0;
    G.hold = { kind: "serve", t: 0, len: 0.9 };
  }

  function layout(G) {
    const { width, height, dpr } = G.frame.size(), c = G.frame.canvas, was = G.cols, wasRows = G.rows;
    G.dpr = dpr;
    G.px = Math.max(1, Math.floor(Math.min(width / 9, height / MIN_ROWS) / T * dpr)) / dpr;
    G.cell = G.px * T;
    const cols = Math.min(13, Math.floor(width / G.cell + 0.01));
    G.cols = Math.max(9, cols - (1 - cols % 2));
    G.rows = Math.max(MIN_ROWS, Math.min(MAX_ROWS, Math.floor(height / G.cell + 0.01)));
    c.width = Math.round(width * dpr);
    c.height = Math.round(height * dpr);
    c.style.width = width + "px";
    c.style.height = height + "px";
    G.ox = Math.round((width - G.cols * G.cell) / 2 * dpr) / dpr;
    G.oy = Math.round((height - G.rows * G.cell) * dpr) / dpr;
    // A turned screen changes the court's shape: keep everyone at the same part of it.
    if (was && (was !== G.cols || wasRows !== G.rows)) {
      const k = G.cols / was;
      G.pet *= k; G.cat *= k; G.ball.x *= k; G.ball.y *= G.rows / wasRows;
      G.trail = [];
      clampAll(G);
    }
    paintCourt(G, width, height);
    G.pets = {};
    for (const mood of ["happy", "napping"]) G.pets[mood] = HH.bakePet(G.petImgs[mood] || G.petImgs.happy, G.px, dpr);
    draw(G);
  }

  function paintCourt(G, W, H) {
    const { cell, px, ox, oy, cols } = G, right = X(G, cols);
    G.bg = document.createElement("canvas");
    G.bg.width = G.frame.canvas.width;
    G.bg.height = G.frame.canvas.height;
    const c = G.bg.getContext("2d");
    c.setTransform(G.dpr, 0, 0, G.dpr, 0, 0);
    c.imageSmoothingEnabled = false;
    for (let y = oy - Math.ceil(oy / cell) * cell; y < H; y += cell) for (let x = ox - Math.ceil(ox / cell) * cell; x < W; x += cell) img(G, c, wall, x, y);
    for (let r = 0; r < G.rows; r++) for (let x = 0; x < cols; x++) img(G, c, STONES[(x + r) % 2], X(G, x), Y(G, r));
    for (let x = 0; x < cols; x++) img(G, c, CARPET, X(G, x), Y(G, G.rows / 2 - 0.5));
    c.fillStyle = "rgb(35 33 54 / .16)";
    c.fillRect(ox, oy, cols * cell, 2 * px);
    c.fillRect(ox, Y(G, G.rows / 2 + 0.5), cols * cell, 2 * px);
    c.fillStyle = "#55507a";
    if (ox >= px) { c.fillRect(ox - 2 * px, oy, 2 * px, H); c.fillRect(right, oy, 2 * px, H); }
    // torches and banners on the side walls, where there is room
    if (ox >= 2 * cell) for (const r of [1.5, 5.3, 9.1]) for (const at of [ox - 1.3 * cell, right + 1.3 * cell]) {
      const art = r === 5.3 ? torch : banner;
      img(G, c, art, at - art.width / 2 * px, Y(G, r));
    }
  }

  // ---------------------------------------------------------------- drawing

  function draw(G) {
    if (!G.bg || !G.ball) return;
    const { ctx, px, cell, dpr, hold, ball } = G;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(G.bg, 0, 0);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.save();
    ctx.beginPath();
    ctx.rect(G.ox, 0, G.cols * cell, G.frame.canvas.height);
    ctx.clip();
    // points: three spots on each side of the carpet
    for (let i = 0; i < POINTS; i++) {
      img(G, ctx, i < G.points.cat ? pip : socket, X(G, 0.2 + i * 0.7), Y(G, G.rows / 2 - 1.25));
      img(G, ctx, i < G.points.pet ? pip : socket, X(G, 0.2 + i * 0.7), Y(G, G.rows / 2 + 0.65));
    }
    // the cat
    const kind = hold && hold.kind, awake = kind !== "win" && ball.dy < 0 && G.notice <= 0;
    img(G, ctx, awake ? CAT_AWAKE : CAT_ASLEEP, X(G, G.cat) - 18 * px, Y(G, CAT_Y) - 28 * px);
    img(G, ctx, CAT_CUSHION, X(G, G.cat) - 18 * px, Y(G, CAT_Y) - 8 * px);
    // the pet
    const sad = kind === "lose" || kind === "miss";
    const petArt = G.pets[sad ? "napping" : "happy"];
    const bob = kind === "win" ? Math.abs(Math.sin(hold.t * 9)) * 3 * px : 0;
    img(G, ctx, PET_CUSHION, X(G, G.pet) - 18 * px, Y(G, petY(G)));
    if (petArt) ctx.drawImage(petArt, X(G, G.pet) - 8 * px, Y(G, petY(G)) + 6 * px - bob, 16 * px, 18 * px);
    // the yarn and its loose end
    if (kind !== "win" && kind !== "lose") {
      ctx.fillStyle = "#c94a96";
      for (const [x, y] of G.trail) ctx.fillRect(Math.round(X(G, x) / px) * px, Math.round(Y(G, y) / px) * px, px, 2 * px);
      img(G, ctx, yarn, X(G, ball.x) - 7 * px, Y(G, ball.y) - 7 * px);
    }
    if (kind === "win") {
      for (let i = 0; i < 5; i++) {
        const a = hold.t * 3 + i * 1.257;
        img(G, ctx, star, X(G, G.pet + Math.cos(a) * 1.5) - 3.5 * px, Y(G, petY(G) + 0.6 + Math.sin(a) * 0.9) - 3.5 * px);
      }
      say(G, "You win!");
    } else if (kind === "lose") say(G, "Cat wins!");
    else if (kind === "serve" && hold.match) say(G, `Match ${G.score + 1}`);
    ctx.restore();
  }

  function say(G, words) {
    const { ctx, px, cell } = G, w = 6 * cell, h = 1.3 * cell, x = X(G, G.cols / 2) - w / 2, y = Y(G, G.rows / 2) - h / 2;
    ctx.fillStyle = INK; ctx.fillRect(x - 2 * px, y - 2 * px, w + 4 * px, h + 4 * px);
    ctx.fillStyle = "#fffcf6"; ctx.fillRect(x, y, w, h);
    ctx.fillStyle = INK;
    ctx.font = `700 ${14 * px}px "Space Mono", monospace`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(words, x + w / 2, y + h / 2 + px);
  }

  // ---------------------------------------------------------------- rules

  const sound = (name) => { if (HH.gameAudio) HH.gameAudio.play(name); };
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  function clampAll(G) {
    G.pet = clamp(G.pet, HALF, G.cols - HALF);
    G.cat = clamp(G.cat, HALF, G.cols - HALF);
    G.ball.x = clamp(G.ball.x, R, G.cols - R);
  }

  function dir(G, d) {
    if (d === "left" || d === "right") G.nudge = { d, t: NUDGE };
  }

  function tick(G, ms) {
    for (let left = ms / 1000; left > 0 && G.state === "running"; left -= 1 / 120) step(G, Math.min(left, 1 / 120));
  }

  function step(G, dt) {
    let d = G.frame.held();
    if (G.nudge) {
      if (d !== "left" && d !== "right") d = G.nudge.d;
      G.nudge.t -= dt;
      if (G.nudge.t <= 0) G.nudge = null;
    }
    if (!G.hold || G.hold.kind === "serve") {
      if (d === "left") G.pet -= PET_SPEED * dt;
      if (d === "right") G.pet += PET_SPEED * dt;
    }
    moveCat(G, dt);
    clampAll(G);
    if (G.hold) {
      G.hold.t += dt;
      if (G.hold.t < G.hold.len) return;
      const { kind } = G.hold;
      G.hold = null;
      if (kind === "lose") G.finish();
      else if (kind === "win") { newMatch(G); if (G.score >= G.goal) G.rest(); }
      else if (kind !== "serve") serve(G);
      return;
    }
    const b = G.ball, y = b.y, v = yarnSpeed(G) * Math.min(1.5, 1 + 0.04 * b.hits) * dt;
    b.x += b.dx * v;
    b.y += b.dy * v;
    if ((b.x < R && b.dx < 0) || (b.x > G.cols - R && b.dx > 0)) { b.dx = -b.dx; sound("wallTap"); }
    if (b.dy > 0 && y + R <= petY(G) && b.y + R > petY(G)) bat(G, G.pet, -1);
    else if (b.dy < 0 && y - R >= CAT_Y && b.y - R < CAT_Y) bat(G, G.cat, 1);
    G.trailT = (G.trailT || 0) + dt;
    if (G.trailT > 0.012) {
      G.trailT = 0;
      G.trail.push([b.x + Math.sin(b.y * 5) * 0.12, b.y]);
      if (G.trail.length > 34) G.trail.shift();
    }
    if (b.y > G.rows + 0.4) point(G, "cat");
    else if (b.y < -0.4) point(G, "pet");
  }

  // Where the yarn lands on the cushion decides how steeply it leaves.
  function bat(G, who, dy) {
    const off = (G.ball.x - who) / HALF;
    if (Math.abs(off) > 1 + R / HALF * 0.7) return;
    const lean = clamp(off, -1, 1) * 0.9 + (Math.random() - 0.5) * 0.12;
    Object.assign(G.ball, { dx: Math.sin(lean), dy: Math.cos(lean) * dy, y: dy < 0 ? petY(G) - R : CAT_Y + R });
    G.ball.hits += 1;
    if (dy < 0) { G.notice = catWait(G); G.aim = (Math.random() - 0.5) * catSlip(G); }
    sound(dy < 0 ? "bat" : "catBat");
  }

  // The cat follows the yarn once it notices, and drifts back to the middle after.
  function moveCat(G, dt) {
    if (G.hold && G.hold.kind !== "serve") return;
    if (G.notice > 0) { G.notice -= dt; return; }
    const coming = !G.hold && G.ball.dy < 0;
    const to = (coming ? G.ball.x + G.aim : G.cols / 2) - G.cat, most = catSpeed(G) * (coming ? 1 : 0.5) * dt;
    G.cat += clamp(to, -most, most);
  }

  function point(G, who) {
    G.points[who] += 1;
    const over = G.points[who] >= POINTS;
    G.trail = [];
    if (who === "pet" && over) {
      G.score += 1;
      G.hold = { kind: "win", t: 0, len: 1.7 };
      sound("goal");
    } else {
      G.hold = who === "pet" ? { kind: "point", t: 0, len: 0.6 } : { kind: over ? "lose" : "miss", t: 0, len: over ? 1.4 : 0.7 };
      sound(who === "pet" ? "eat" : "bump");
    }
    G.hud();
  }

  function hud(G) {
    if (!G.points) return;
    G.frame.extra.setAttribute("role", "img");
    G.frame.extra.setAttribute("aria-label", `Match points: you ${G.points.pet}, cat ${G.points.cat}`);
  }

  if (HH.gameAudio) HH.gameAudio.addSounds((tone) => ({
    bat: (t) => tone(520, t, 0.06, "square", 0.14),
    catBat: (t) => tone(390, t, 0.06, "square", 0.14),
    wallTap: (t) => tone(260, t, 0.04, "triangle", 0.2),
  }));

  const HOW = "First to 3 points wins a match. Win matches in a row to build a streak. Each win wakes the cat up more, and one loss ends the streak.";
  HH.petGames.paddle_play = {
    icon: () => `<img src="${icon.toDataURL()}" alt="">`,
    label: "Paddle play court",
    how: { touch: `Hold left or right on the pad to slide your cushion. ${HOW}`, keys: `Hold A and D or the left and right arrow keys to slide your cushion. Space pauses. ${HOW}` },
    words: { counting: "Counting your wins...", some: "The cat ended your streak.", rest: "Ready for a wider awake cat, or stop here? Your streak counts either way.", none: "The cat purrs. Good match!" },
    title: (G) => (G.stopped ? "Well played!" : "Cat wins!"),
    goalNote: true,
    reset, layout, draw, tick, dir, hud,
  };
})();
