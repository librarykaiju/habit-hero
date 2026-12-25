// Habit Hero game frame: the full-screen shell every pet mini game plays in.
// It owns the top bar, the free area for the game's canvas, the thumb pad, the
// keys, and the menu before, between and during rounds. Rules, drawing and
// scoring stay in each game (games.js runs the rounds, castle.js and paddle.js are games).
// On touch screens the frame looks like a handheld console: a gray shell, a dark
// screen edge and a cross pad. Every game gets that look from here.
//
//   root.innerHTML = HH.gameFrame.html({ name, icon, pet, how: { touch, keys }, extra, label })
//   const f = HH.gameFrame.mount(root, { onDir, onGo, onPause, onExit, onLayout, isRunning })
//     onDir(dir)    every press, and each time a sliding thumb changes direction.
//                   Repeats are passed on, so a game that wants them ignored does it itself.
//     onGo()        Play, Play again or Keep going (also Space and Enter)
//     onPause()     the pause button, Space, P, Escape, Back, or the app going to the background
//     onExit(back)  Back to pet; back is true for the browser's Back or an edge swipe
//     onLayout()    the free area changed size: read f.size() and redraw
//     isRunning()   true while a round is being played
//   f.held()      the direction held down right now, or null: for games that move while you hold
//   f.canvas  f.stage  f.extra  f.size()  f.hud({ score, pct, goal, best })
//   f.menu({ title, big, text, go, off, wait, exit })   f.play()   f.destroy()
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const KEYS = {
    ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
    w: "up", s: "down", a: "left", d: "right",
  };
  const MUSIC_CREDIT = `Music: <a href="https://opengameart.org/content/peaceful-times" target="_blank" rel="noopener">“Peaceful Times”</a> by Marcelo Fernández, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">CC-BY 4.0</a>`;
  const SHELL = "#cdc8da"; // the console's gray, also in app.css
  const MASH_MS = 500; // thumbs are still busy when a round ends: ignore Play again this long
  const audio = () => HH.gameAudio || null;

  // The cross pad: each arm lights up while it is pressed.
  const PAD = `<svg viewBox="0 0 200 200" aria-hidden="true">
    <path fill="#a49fb8" d="M62 0H138V6H144V56H194V62H200V138H194V144H144V194H138V200H62V194H56V144H6V138H0V62H6V56H56V6H62Z"/>
    <path fill="#232136" d="M66 6H134V10H138V62H190V66H194V134H190V138H138V190H134V194H66V190H62V138H10V134H6V66H10V62H62V10H66Z"/>
    <g data-pad="up"><rect x="68" y="12" width="64" height="56" fill="#3a3650"/><rect class="hi" x="68" y="12" width="64" height="5" fill="#67618a"/><rect class="lit" x="68" y="12" width="64" height="56" fill="#76f9af"/><g fill="#cdc8da"><rect x="94" y="28" width="12" height="6"/><rect x="88" y="34" width="24" height="6"/><rect x="82" y="40" width="36" height="6"/></g></g>
    <g data-pad="down"><rect x="68" y="132" width="64" height="56" fill="#3a3650"/><rect class="lit" x="68" y="132" width="64" height="56" fill="#76f9af"/><g fill="#cdc8da"><rect x="82" y="154" width="36" height="6"/><rect x="88" y="160" width="24" height="6"/><rect x="94" y="166" width="12" height="6"/></g></g>
    <g data-pad="left"><rect x="12" y="68" width="56" height="64" fill="#3a3650"/><rect class="hi" x="12" y="68" width="56" height="5" fill="#67618a"/><rect class="lit" x="12" y="68" width="56" height="64" fill="#76f9af"/><g fill="#cdc8da"><rect x="28" y="94" width="6" height="12"/><rect x="34" y="88" width="6" height="24"/><rect x="40" y="82" width="6" height="36"/></g></g>
    <g data-pad="right"><rect x="132" y="68" width="56" height="64" fill="#3a3650"/><rect class="hi" x="132" y="68" width="56" height="5" fill="#67618a"/><rect class="lit" x="132" y="68" width="56" height="64" fill="#76f9af"/><g fill="#cdc8da"><rect x="154" y="82" width="6" height="36"/><rect x="160" y="88" width="6" height="24"/><rect x="166" y="94" width="6" height="12"/></g></g>
    <rect x="68" y="68" width="64" height="64" fill="#3a3650"/><path fill="#2b2840" d="M88 82H112V88H118V112H112V118H88V112H82V88H88Z"/><rect x="88" y="112" width="24" height="6" fill="#67618a"/></svg>
    <span class="gf-deco gf-name" aria-hidden="true">HABIT HERO<i></i></span><span class="gf-deco gf-led" aria-hidden="true">ON</span><span class="gf-deco gf-grille" aria-hidden="true"></span>`;

  function html(o) {
    const esc = HH.esc;
    const sw = (kind) => `<button type="button" data-gf-audio="${kind}"></button>`;
    return `<section class="game-full" role="application" aria-label="${esc(o.name)}">
      <div class="gf-play">
        <header class="gf-bar">
          <span class="gf-icon">${o.icon || ""}</span><span class="gf-score" data-gf="score">0</span>
          <div class="gf-goal"><span data-gf="goal"></span><div class="gf-meter"><i data-gf="pct"></i></div></div>
          <span class="gf-extra">${o.extra || ""}</span>
          <span class="gf-best">Best <span data-gf="best">0</span></span>
          <button type="button" class="gf-pause" aria-label="Pause"></button>
        </header>
        <div class="gf-stage"><canvas aria-label="${esc(o.label || o.name)}"></canvas></div>
        <div class="gf-pad">${PAD}</div>
      </div>
      <div class="gf-menu" role="dialog" aria-modal="true" aria-labelledby="gf-title">
        <div class="gf-card"><h2 id="gf-title">${esc(o.name)}</h2><div class="gf-body" aria-live="polite">
          <div class="gf-top"><span class="gf-pet">${o.pet || ""}</span><div><p class="gf-big"></p><p class="gf-text"></p></div></div>
          <button type="button" class="gf-go">Play</button>
          <p class="gf-small gf-how-touch">${esc(o.how.touch)}</p><p class="gf-small gf-how-keys">${esc(o.how.keys)}</p>
          ${audio() ? `<div class="gf-row">${sw("music")}${sw("sounds")}</div>` : ""}
          <button type="button" class="gf-exit">Back to pet</button>
          ${audio() ? `<p class="gf-small">${MUSIC_CREDIT}</p>` : ""}
        </div></div>
      </div>
    </section>`;
  }

  function mount(host, on) {
    const root = host.querySelector(".game-full"), $ = (s) => root.querySelector(s);
    const play = $(".gf-play"), stage = $(".gf-stage"), pad = $(".gf-pad"), menuEl = $(".gf-menu"), go = $(".gf-go");
    const off = [];
    let touch = !!(window.matchMedia && matchMedia("(pointer: coarse)").matches);
    let thumb = null, padDir = null, readyAt = 0, dead = false;
    const listen = (t, type, fn, opts) => { t.addEventListener(type, fn, opts); off.push(() => t.removeEventListener(type, fn, opts)); };
    const menuOpen = () => !menuEl.hidden;
    const covered = () => !!document.querySelector(".modal-backdrop"); // a level-up window is on top

    const keysDown = []; // direction keys held, the newest last

    const f = {
      held: () => padDir || keysDown[keysDown.length - 1] || null,
      canvas: $("canvas"), stage, extra: $(".gf-extra"),
      size() { const r = stage.getBoundingClientRect(); return { width: r.width, height: r.height, dpr: Math.max(1, window.devicePixelRatio || 1) }; },
      hud(h) {
        const put = (k, v) => { if (v !== undefined) $(`[data-gf="${k}"]`).textContent = String(v); };
        put("score", h.score); put("goal", h.goal); put("best", h.best);
        if (h.pct !== undefined) $('[data-gf="pct"]').style.width = Math.max(0, Math.min(100, h.pct)) + "%";
      },
      // Show the menu, or change what it says. wait: ignore Play for a moment (a round just ended).
      menu(m) {
        if (m.wait) readyAt = performance.now() + MASH_MS;
        $("#gf-title").textContent = m.title;
        $(".gf-big").textContent = m.big || "";
        $(".gf-text").textContent = m.text || "";
        go.textContent = m.go;
        go.setAttribute("aria-disabled", String(!!m.off)); // keeps the focus, so Space never lands on Back to pet
        $(".gf-exit").textContent = m.exit || "Back to pet";
        const opening = menuEl.hidden;
        menuEl.hidden = false;
        play.inert = true;
        release();
        // Computers can carry on from the keyboard, unless a level-up window is on top.
        if (!covered() && (opening || !root.contains(document.activeElement))) go.focus({ preventScroll: true });
      },
      play() {
        menuEl.hidden = true;
        play.inert = false;
        if (root.contains(document.activeElement)) document.activeElement.blur();
      },
      // again: the same game is about to be mounted anew, so its Back entry stays.
      destroy(again) {
        if (dead) return;
        dead = true;
        off.forEach((fn) => fn());
        if (tint) tint.content = tintWas;
        if (!again && history.state && history.state.game && !root.dataset.back) history.back();
      },
    };

    function setTouch(v) {
      if (touch === v) return;
      touch = v;
      root.classList.toggle("touch", v);
      setTint();
      on.onLayout();
    }
    root.classList.toggle("touch", touch);
    // The phone's own status bar takes the shell's gray too, where the browser allows it.
    const tint = document.querySelector('meta[name="theme-color"]'), tintWas = tint && tint.content;
    const setTint = () => { if (tint) tint.content = touch ? SHELL : tintWas; };
    setTint();
    // The last thing used decides: a finger brings the pad up, a direction key puts it away.
    listen(root, "pointerdown", (e) => { if (e.pointerType === "touch") setTouch(true); }, true);

    // ---- thumb pad: any spot counts, going by where the thumb sits from the middle
    function release() {
      thumb = padDir = null;
      root.querySelectorAll("[data-pad]").forEach((g) => g.classList.remove("on"));
    }
    function press(e) {
      const r = pad.firstElementChild.getBoundingClientRect();
      const x = e.clientX - r.left - r.width / 2, y = e.clientY - r.top - r.height / 2;
      if (Math.hypot(x, y) < 12) return;
      const dir = Math.abs(x / r.width) > Math.abs(y / r.height) ? (x > 0 ? "right" : "left") : (y > 0 ? "down" : "up");
      if (dir === padDir) return;
      padDir = dir;
      root.querySelectorAll("[data-pad]").forEach((g) => g.classList.toggle("on", g.dataset.pad === dir));
      if (on.isRunning()) on.onDir(dir);
    }
    listen(pad, "pointerdown", (e) => {
      e.preventDefault();
      thumb = e.pointerId;
      padDir = null;
      try { pad.setPointerCapture(thumb); } catch (x) { /* already lifted */ }
      press(e);
    });
    listen(pad, "pointermove", (e) => { if (e.pointerId === thumb) press(e); });
    ["pointerup", "pointercancel"].forEach((t) => listen(pad, t, (e) => { if (e.pointerId === thumb) release(); }));

    // ---- keys
    listen(window, "keydown", (e) => {
      if (covered() || e.ctrlKey || e.metaKey || e.altKey) return;
      const k = e.key.length === 1 ? e.key.toLowerCase() : e.key, dir = KEYS[k];
      if (dir) {
        e.preventDefault();
        if (e.repeat) return;
        keysDown.push(dir);
        setTouch(false);
        if (on.isRunning()) on.onDir(dir);
        return;
      }
      if (![" ", "Enter", "p", "Escape"].includes(k)) return;
      const t = e.target;
      if ((k === " " || k === "Enter") && t !== go && t.matches && t.matches("button, a")) return;
      e.preventDefault();
      if (e.repeat) return;
      if (menuOpen()) { if (k !== "Escape") start(); }
      else if (k !== "Enter") on.onPause();
    });

    listen(window, "keyup", (e) => {
      const at = keysDown.lastIndexOf(KEYS[e.key.length === 1 ? e.key.toLowerCase() : e.key]);
      if (at >= 0) keysDown.splice(at, 1);
    });
    listen(window, "blur", () => { keysDown.length = 0; });

    // ---- buttons
    function start() {
      if (go.getAttribute("aria-disabled") === "true" || performance.now() < readyAt) return;
      on.onGo();
    }
    function showAudio() {
      root.querySelectorAll("[data-gf-audio]").forEach((b) => {
        const is = audio().isOn(b.dataset.gfAudio);
        b.textContent = `${b.dataset.gfAudio === "music" ? "Music" : "Sounds"} ${is ? "on" : "off"}`;
        b.setAttribute("aria-pressed", String(is));
      });
    }
    showAudio();
    listen(root, "click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      if (b.dataset.gfAudio) { audio().toggle(b.dataset.gfAudio, on.isRunning()); showAudio(); }
      else if (b === go) start();
      else if (b.classList.contains("gf-pause")) on.onPause();
      else if (b.classList.contains("gf-exit")) on.onExit(false);
    });

    // ---- nothing in here scrolls or zooms the page (the menu may scroll on tiny screens)
    ["touchmove", "gesturestart", "dblclick", "contextmenu"].forEach((t) =>
      listen(root, t, (e) => { if (t !== "touchmove" || !e.target.closest(".gf-menu")) e.preventDefault(); }, { passive: false }));

    // ---- Back (or an edge swipe) pauses a round, and leaves from the menu
    if (!(history.state && history.state.game)) history.pushState({ game: 1 }, "");
    listen(window, "popstate", () => {
      if (history.state && history.state.game) return;
      if (on.isRunning()) { history.pushState({ game: 1 }, ""); on.onPause(); return; }
      root.dataset.back = "1";
      on.onExit(true);
    });
    listen(document, "visibilitychange", () => { if (document.hidden && on.isRunning()) on.onPause(); });
    listen(window, "resize", () => on.onLayout());
    return f;
  }

  HH.gameFrame = { html, mount };
})();
