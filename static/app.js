// Habit Hero front end. Plain JS, no build step.
// One render function per tab; clicks and form submits are handled by
// delegation through data-act / data-form attributes.
(function () {
  "use strict";

  const TOKEN_KEY = "habit_hero_token";
  const TAB_KEY = "habit_hero_tab";
  const SEEN_LEVEL_KEY = "habit_hero_seen_level_";
  const STATS = ["STR", "CON", "DEX", "INT", "WIS", "CHA"];
  // Units an amount habit can be measured in (1 XP per 3 of them, up to 60 XP a day).
  const HABIT_UNITS = ["minutes", "pages", "chapters", "reps", "laps", "glasses of water"];
  const STAT_NAMES = {
    STR: "Fitness",
    CON: "Healthy habits",
    DEX: "Chores",
    INT: "Reading and learning",
    WIS: "Self-care",
    CHA: "Kindness and helping",
  };
  const DIFFS = { easy: [10, 2], medium: [25, 5], hard: [50, 10], epic: [100, 20] };
  const GOAL_SIZES = { small: [50, 10], big: [150, 30], huge: [300, 60], legendary: [600, 120] };
  const CLASSES = ["Adventurer", "Ranger", "Bard", "Paladin", "Wizard", "Rogue", "Cleric", "Druid", "Monk", "Barbarian", "Artificer"];
  const PILLS = ["#f976e4", "#f9769b", "#f99176", "#f9c076", "#76f9af", "#76e9f9", "#76d4f9", "#7692f9"];
  const LOOK_DEFAULTS = { hair: "#6b4226", eyes: "#3b82f6", beard: "#6b4226", skin: "#f5d0a9" };
  const TABS = [
    { id: "character", label: "Character sheet", color: PILLS[4] },
    { id: "bounty", label: "Bounty board", color: PILLS[3] },
    { id: "story", label: "Story", color: PILLS[7], when: () => !!state.payload.campaign },
    { id: "shop", label: "Reward shop", color: PILLS[5] },
    { id: "inventory", label: "Inventory", color: PILLS[6] },
    { id: "pet", label: "Pet", color: PILLS[0] },
    { id: "room", label: "Room", color: PILLS[1] },
    { id: "messages", label: "Messages", color: PILLS[6] },
    { id: "gm", label: "Game master", color: PILLS[2], gm: true },
    { id: "workshop", label: "Workshop", color: PILLS[7] },
  ];

  const state = {
    token: localStorage.getItem(TOKEN_KEY),
    tab: localStorage.getItem(TAB_KEY) || "character",
    forgeModel: localStorage.getItem("habit_hero_forge_model") || "mannequin",
    gmSection: localStorage.getItem("habit_hero_gm_section") || "today",
    logAll: false,
    sheetTab: localStorage.getItem("habit_hero_sheet_tab") || "habits",
    shopSection: localStorage.getItem("habit_hero_shop_section") || "rewards",
    view: document.body.dataset.view || "app",
    payload: null,
    me: null,
    edit: {}, // which GM row is being edited, by kind
    menuOpen: false, // the folded menu on phones
    playGame: null, // open pet mini game (full screen, from the Pet tab)
  };
  const root = document.getElementById("app") || document.getElementById("party");
  const HH = (window.HH = window.HH || {});

  // ------------------------------------------------------------------ utils

  function esc(s) {
    if (s == null) return "";
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function isoDate(d) {
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }
  function today() { return isoDate(new Date()); }
  function addDays(iso, n) {
    const d = new Date(iso + "T12:00:00");
    d.setDate(d.getDate() + n);
    return isoDate(d);
  }
  function fmtDay(iso) {
    return new Date(iso + "T12:00:00").toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  }
  // Server timestamps are UTC without a zone suffix (e.g. "2026-12-23T06:05:45.123456"); treat as UTC.
  function parseServerTime(iso) {
    if (!iso) return null;
    let s = String(iso);
    if (!/([zZ]|[+-]\d\d:?\d\d)$/.test(s)) s += "Z";
    const d = new Date(s);
    return isNaN(d.getTime()) ? null : d;
  }
  function messageTime(iso) {
    const d = parseServerTime(iso);
    if (!d) return "";
    const diff = Math.max(0, Date.now() - d.getTime());
    if (diff < 60000) return "just now";
    if (diff < 3600000) return `${Math.floor(diff / 60000)} min ago`;
    return d.toLocaleDateString(undefined, { weekday: "short" }) + " " + d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }
  function levelFloor(l) { return 50 * l * (l - 1); }
  function levelOf(xp) {
    let l = 1;
    while (levelFloor(l + 1) <= (xp || 0)) l++;
    return l;
  }
  function levelProgress(xp) {
    const l = levelOf(xp);
    const lo = levelFloor(l), hi = levelFloor(l + 1);
    return { level: l, next: hi, pct: Math.max(0, Math.min(100, Math.round(((xp || 0) - lo) / (hi - lo) * 100))) };
  }
  // Points are whole stat points a game master gave with a bonus.
  function statScore(xp, points) { return Math.min(30, 10 + Math.floor(Math.sqrt(Math.floor((xp || 0) / 25))) + (points || 0)); }
  function statMod(score) { return Math.floor((score - 10) / 2); }
  function heroColor(p) { return (p && p.color) || PILLS[4]; }
  function jsonList(v) {
    if (Array.isArray(v)) return v;
    try { const x = JSON.parse(v || "[]"); return Array.isArray(x) ? x : []; } catch (e) { return []; }
  }
  function playerById(id) { return (state.payload.players || []).find((p) => p.id === id); }
  function nameOf(id) { const p = playerById(id); return p ? p.name : "?"; }
  function setting(key, dflt) {
    const s = (state.payload && state.payload.settings) || {};
    return s[key] == null ? dflt : s[key];
  }
  function backlogDays() { return Math.max(0, parseInt(setting("backlog_days", "14"), 10) || 0); }
  function backlogDates() {
    const out = [];
    for (let i = 0; i <= backlogDays(); i++) out.push(addDays(today(), -i));
    return out;
  }
  function multiParty() { return (state.payload.parties || []).length > 1; }
  function plural(n, word, many) { return `${n} ${n === 1 ? word : many || word + "s"}`; }
  HH.esc = esc;

  // Brand mark: the grid lives in static/logo.js (the one source for the
  // header logo, favicon.svg and apple-touch-icon.png; see tools/build_logo.py).
  function logoSvg() { return HH.pixels(HH.LOGO.rows, HH.LOGO.palette, "Habit Hero"); }
  HH.logoSvg = logoSvg;

  // ------------------------------------------------------------------ api

  // A wall screen (the kitchen TV) opens party.html?kiosk&screen=<key> and needs no login.
  const SCREEN_KEY = new URLSearchParams(location.search).get("screen") || "";

  async function api(method, path, body) {
    const opts = { method, headers: { "Content-Type": "application/json" }, cache: "no-store" };
    if (state.token) opts.headers.Authorization = "Bearer " + state.token;
    if (SCREEN_KEY) opts.headers["X-Screen-Key"] = SCREEN_KEY; // a login still comes first
    if (body !== undefined) opts.body = JSON.stringify(body);
    let res;
    try {
      res = await fetch("/api" + path, opts);
    } catch (e) {
      throw new Error("Couldn't reach Habit Hero. Check your connection and try again.");
    }
    const text = await res.text();
    let data = null;
    if (text) {
      // A proxy or Cloudflare error page is HTML, not our JSON: show a short message instead.
      try { data = JSON.parse(text); } catch (e) { data = { error: `Couldn't reach Habit Hero (error ${res.status}). Nothing was saved. Try again in a moment.` }; }
    }
    // On Cloudflare a device gives the family passcode once, before anything else. The wall
    // screen asks for its page with its own key, so only a wrong key brings the passcode up.
    if (res.status === 401 && data && data.passcode && !(SCREEN_KEY && path === "/setup")) {
      showPasscode();
      return new Promise(() => {}); // the page starts over once the passcode is right
    }
    if (!res.ok) {
      const err = new Error((data && data.error) || "HTTP " + res.status);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  // "+5 XP, +1 gold" (or just "+5 XP") for a tick or quest result.
  function earned(r) {
    const parts = [];
    if (r && r.xp) parts.push(`+${r.xp} XP`);
    if (r && r.gold) parts.push(`+${r.gold} gold`);
    return parts.length ? parts.join(", ") : "";
  }

  let flashTimer = null;
  function flash(msg, bad) {
    let el = document.getElementById("flash");
    if (!el) {
      el = document.createElement("div");
      el.id = "flash";
      el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.className = bad ? "bad" : "ok";
    clearTimeout(flashTimer);
    flashTimer = setTimeout(() => el.classList.add("hidden"), bad ? 6000 : 3000);
  }

  async function loadPayload() {
    state.payload = await api("GET", "/payload");
    state.me = state.payload.me;
    lastFresh = Date.now();
    if (HH.setCustomLooks) HH.setCustomLooks(state.payload.custom_looks);
    document.documentElement.style.setProperty("--hero", heroColor(state.me));
  }

  // Run an action, refresh, then show any level-up / loot moments.
  async function act(fn, okMsg) {
    try {
      const prevBoss = state.payload && state.payload.boss ? { ...state.payload.boss } : null;
      const res = await fn();
      await loadPayload();
      render();
      if (okMsg) flash(typeof okMsg === "function" ? okMsg(res) : okMsg);
      showBossResult(prevBoss);
      queueEvents(res);
      checkLevelUp();
      return res;
    } catch (err) {
      if (err.status === 401) return logout(true);
      flash(err.message, true);
      return null;
    }
  }

  // ------------------------------------------------------------------ new_item.txt moments

  const moments = [];
  let momentOpen = false;

  function queueEvents(res) {
    const events = [];
    const walk = (r) => {
      if (!r) return;
      if (Array.isArray(r)) return r.forEach(walk);
      if (Array.isArray(r.events)) events.push(...r.events);
    };
    walk(res);
    // Only celebrate things that happened to the hero on this screen.
    events.filter((ev) => !ev.player_id || !state.me || ev.player_id === state.me.id || state.me.is_gm)
      .forEach((ev) => showMoment(momentFor(ev)));
  }

  function momentFor(ev) {
    const item = ev.item;
    const art = item && HH.itemSvg ? (item.trophy ? HH.trophySvg(item) : HH.itemSvg(item)) : "";
    const who = ev.player_id && state.me && ev.player_id !== state.me.id ? `${nameOf(ev.player_id)}: ` : "";
    if (ev.type === "loot") {
      return { title: "Loot!", color: rarityColor(item.rarity), art, headline: who + item.name, sub: `${item.rarity} ${item.slot} from ${ev.from || "a lucky drop"}`, path: "~/loot/new_item.txt" };
    }
    if (ev.type === "chest") {
      return { title: "Level-up chest", color: rarityColor(item.rarity), art, headline: who + item.name, sub: `Chest for reaching level ${ev.level}`, path: "~/loot/chest.txt" };
    }
    if (ev.type === "trophy") {
      return {
        title: "Trophy", color: rarityColor(item.rarity), art, headline: who + item.name,
        sub: ev.upgraded ? `Upgraded to ${item.material} after ${plural(ev.weeks, "week")} of "${ev.habit}". +25 XP, +5 gold.` : `Weekly aim reached for "${ev.habit}". +25 XP, +5 gold.`,
        path: "~/trophies/new_item.txt",
      };
    }
    if (ev.type === "pet") {
      const svg = HH.creatureSvg ? HH.creatureSvg(ev.pet, { mood: "happy" }) : "";
      return { title: ev.hatched ? "It hatched!" : "New pet", color: ev.pet.color || PILLS[0], art: svg, headline: who + ev.pet.name, sub: ev.message || "", path: "~/pets/new_pet.txt" };
    }
    if (ev.type === "stage") {
      const svg = HH.creatureSvg ? HH.creatureSvg(ev.pet, { mood: "happy" }) : "";
      return { title: "Your pet grew", color: ev.pet.color || PILLS[0], art: svg, headline: `${who}${ev.pet.name} is ${ev.pet.stage} now`, sub: "Bond keeps rising with care.", path: "~/pets/new_item.txt" };
    }
    return { title: "New!", color: PILLS[3], art: "", headline: ev.message || "Something new", sub: "", path: "~/new_item.txt" };
  }

  function rarityColor(r) {
    return { common: "#e9e3d6", uncommon: PILLS[4], rare: PILLS[6], epic: PILLS[0], legendary: PILLS[3] }[r] || PILLS[3];
  }
  HH.rarityColor = rarityColor;

  function checkLevelUp() {
    const me = state.me;
    if (!me) return;
    const key = SEEN_LEVEL_KEY + me.id;
    const seen = parseInt(localStorage.getItem(key) || "0", 10);
    const level = levelOf(me.xp);
    if (seen && level > seen) {
      showMoment({
        title: "Level up", color: heroColor(me), art: HH.avatarSvg ? heroAvatar(me) : `<span>${level}</span>`,
        headline: `${me.name} reached level ${level}!`, sub: "Keep going, hero.", path: "~/heroes/new_item.txt",
      });
    }
    localStorage.setItem(key, String(level));
  }

  function showMoment(m) {
    moments.push(m);
    if (!momentOpen) nextMoment();
  }

  function nextMoment() {
    const m = moments.shift();
    if (!m) { momentOpen = false; return; }
    momentOpen = true;
    const wrap = document.createElement("div");
    wrap.className = "modal-backdrop";
    wrap.innerHTML = `
      <div class="modal panel" role="dialog" aria-modal="true" aria-labelledby="moment-head">
        ${titleBar(m.title, m.color, m.path)}
        <div class="panel-body" style="position:relative;">
          <span class="sparkle" style="left:1rem;top:1rem;" aria-hidden="true">*</span>
          <span class="sparkle" style="right:1.2rem;top:2.5rem;" aria-hidden="true">+</span>
          <div class="reveal" style="--reveal-bg:${esc(m.color)}">${m.art || "!"}</div>
          <div class="headline" id="moment-head">${esc(m.headline)}</div>
          <div class="sub">${esc(m.sub)}</div>
          <div class="actions"><button class="primary" data-close>Nice!</button></div>
        </div>
      </div>`;
    const close = () => { wrap.remove(); document.removeEventListener("keydown", onKey); nextMoment(); };
    const onKey = (e) => { if (e.key === "Escape" || e.key === "Enter") { e.preventDefault(); close(); } };
    wrap.addEventListener("click", (e) => { if (e.target === wrap || e.target.hasAttribute("data-close")) close(); });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(wrap);
    wrap.querySelector("[data-close]").focus();
  }
  HH.showMoment = showMoment;
  HH.queueEvents = queueEvents;
  HH.reloadPayload = loadPayload;

  // ------------------------------------------------------------------ building blocks

  function titleBar(name, color, path) {
    return `<div class="panel-title" style="background:${esc(color)}">
      <span class="name">${esc(name)}</span>
      <span class="dots" aria-hidden="true"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span>
    </div>`;
  }
  function panel(name, color, path, body, extraClass) {
    return `<section class="panel ${extraClass || ""}">${titleBar(name, color, path)}<div class="panel-body">${body}</div></section>`;
  }
  function slug(name) { return String(name || "hero").toLowerCase().replace(/[^a-z0-9]+/g, "-"); }
  function bar(pct, color, thin) {
    return `<div class="bar${thin ? " thin" : ""}" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><div class="fill" style="width:${pct}%;background:${esc(color)}"></div></div>`;
  }
  function options(list, current) {
    return list.map((o) => {
      const [v, label] = Array.isArray(o) ? o : [o, o];
      return `<option value="${esc(v)}" ${String(v) === String(current) ? "selected" : ""}>${esc(label)}</option>`;
    }).join("");
  }
  function dateSelect(name, extraLabel) {
    if (backlogDays() === 0) return `<input type="hidden" name="${name}" value="${today()}">`;
    return `<select name="${name}" aria-label="${esc(extraLabel || "Day")}">${backlogDates().map((d, i) => `<option value="${d}">${i === 0 ? "Today" : i === 1 ? "Yesterday" : fmtDay(d)}</option>`).join("")}</select>`;
  }
  function partySelect(name, current, allowShared) {
    const parties = state.payload.parties || [];
    if (!multiParty()) return `<input type="hidden" name="${name}" value="${allowShared ? "" : (parties[0] ? parties[0].id : "")}">`;
    const opts = (allowShared ? [["", "Shared by all parties"]] : []).concat(parties.map((p) => [p.id, p.name]));
    return `<div class="form-row"><label>Party</label><select name="${name}">${options(opts, current == null ? "" : current)}</select></div>`;
  }
  function playerChecks(name, selected) {
    const sel = new Set((selected || []).map(Number));
    return `<div class="checks">${(state.payload.players || []).map((p) =>
      `<label><input type="checkbox" name="${name}" value="${p.id}" ${sel.has(p.id) ? "checked" : ""}> ${esc(p.name)}</label>`).join("")}</div>`;
  }
  function formData(form) {
    const fd = new FormData(form);
    const out = {};
    for (const [k, v] of fd.entries()) {
      if (k in out) out[k] = [].concat(out[k], v);
      else out[k] = v;
    }
    return out;
  }
  function intOrNull(v) { return v === "" || v == null ? null : parseInt(v, 10); }
  function ids(v) { return [].concat(v || []).map((x) => parseInt(x, 10)); }

  // ------------------------------------------------------------------ login / first run

  function showLogin(firstRun, error) {
    document.documentElement.style.setProperty("--hero", PILLS[4]);
    root.innerHTML = `
      <div class="login-wrap">
        <div class="brand" style="justify-content:center;margin-bottom:1.5rem;"><span class="logo">${logoSvg()}</span> Habit Hero</div>
        ${panel(firstRun ? "Set up your game" : "Log in", firstRun ? PILLS[3] : PILLS[4], firstRun ? "~/setup/first_run.txt" : "~/heroes/login.txt", `
          ${firstRun ? `<p>Make the first game master account. You can add the rest of the family after this.</p>` : ""}
          <form class="form" data-form="${firstRun ? "setup" : "login"}">
            <div class="form-row"><label for="f-name">Name</label><input id="f-name" name="name" autocomplete="username" required autofocus></div>
            <div class="form-row"><label for="f-secret">${firstRun ? "Password" : "PIN or password"}</label><input id="f-secret" name="secret" type="password" autocomplete="${firstRun ? "new-password" : "current-password"}" required></div>
            ${firstRun ? `<div class="form-row"><label for="f-party">Party name</label><input id="f-party" name="party_name" placeholder="The Smith family" required></div>` : ""}
            ${firstRun ? `<div class="form-row"><label>Starter pack</label><label><input type="checkbox" name="starter_pack" checked> Start with the starter pack</label></div>
            <p class="muted small-text" style="margin:-.25rem 0 .5rem">10 habits, 9 weekly quests, 12 bounties, 12 rewards, armory gear and Workshop designs. You can edit or delete any of it later.</p>` : ""}
            <div class="actions"><button class="primary" type="submit">${firstRun ? "Start the game" : "Log in"}</button></div>
            ${error ? `<p class="error">${esc(error)}</p>` : ""}
          </form>`)}
      </div>`;
  }

  function showPasscode(error) {
    if (!error && document.querySelector('[data-form="passcode"]')) return; // keep what is being typed
    document.documentElement.style.setProperty("--hero", PILLS[4]);
    root.innerHTML = `
      <div class="login-wrap">
        <div class="brand" style="justify-content:center;margin-bottom:1.5rem;"><span class="logo">${logoSvg()}</span> Habit Hero</div>
        ${panel("Family passcode", PILLS[3], "~/castle/gate.txt", `
          <p>Enter your family's passcode. This device will remember it.</p>
          <form class="form" data-form="passcode">
            <div class="form-row"><label for="f-passcode">Passcode</label><input id="f-passcode" name="passcode" type="password" autocomplete="off" autocapitalize="none" required autofocus></div>
            <div class="actions"><button class="primary" type="submit">Open the gate</button></div>
            ${error ? `<p class="error" role="alert">${esc(error)}</p>` : ""}
          </form>`)}
      </div>`;
  }

  async function onPasscode(form) {
    try {
      await api("POST", "/gate", { passcode: formData(form).passcode });
      location.reload();
    } catch (err) {
      showPasscode(err.message);
    }
  }

  async function onLogin(form, firstRun) {
    const d = formData(form);
    try {
      const res = firstRun
        ? await api("POST", "/players", { name: d.name.trim(), pin: d.secret, party_name: d.party_name, is_kid: false, color: PILLS[4], device: navigator.userAgent.slice(0, 60), starter_pack: !!d.starter_pack })
        : await api("POST", "/login", { name: d.name.trim(), pin: d.secret, device: navigator.userAgent.slice(0, 60) });
      state.token = res.token;
      localStorage.setItem(TOKEN_KEY, res.token);
      if (state.view === "party") return startParty();
      await loadPayload();
      if (HH.pushSync) HH.pushSync();
      if (firstRun) { state.tab = "gm"; state.gmSection = "heroes"; }
      render();
      if (res.starter_pack) flash(`Starter pack added: ${plural(res.starter_pack.added_total, "item")}. Edit or delete any of it in Game master.`);
      checkLevelUp();
    } catch (err) {
      showLogin(firstRun, err.message);
    }
  }

  async function logout(expired) {
    if (!expired) { try { await api("POST", "/logout", {}); } catch (e) { /* ignore */ } }
    if (HH.petCareLeave) HH.petCareLeave();
    // This device stops getting the old player's alerts.
    if (HH.pushLeave) HH.pushLeave(false);
    flushDrafts();
    if (state.studioOpen) leaveStudio();
    Object.keys(EDITORS).forEach((ed) => { state[ed] = null; });
    state.token = null;
    state.payload = null;
    state.me = null;
    localStorage.removeItem(TOKEN_KEY);
    showLogin(false, expired ? "Your session ended. Log in again." : "");
  }

  // ------------------------------------------------------------------ shell

  function render() {
    if (!state.payload) return;
    const me = state.me;
    if (needsCreator(me)) { root.innerHTML = renderCreator(); return; }
    // The drawing studio takes the whole screen.
    if (inStudio()) { root.innerHTML = renderTab("workshop"); bindForge(); return; }
    // A pet mini game takes the whole screen too (gameframe.js and games.js).
    if (state.tab === "pet" && state.playGame && HH.renderPetGame) {
      root.innerHTML = HH.renderPetGame(ctx(), state.playGame);
      if (HH.initGame) HH.initGame(state.playGame);
      return;
    }
    const tabs = TABS.filter((t) => (!t.gm || me.is_gm) && (!t.when || t.when()));
    const storyWaiting = !!HH.storyWaiting && HH.storyWaiting(state);
    if (state.tab !== "settings" && !tabs.find((t) => t.id === state.tab)) state.tab = "character";
    const lp = levelProgress(me.xp);
    const pendingCount = waitingCount();
    const unreadCount = state.payload.messages_unread || 0;
    const tab = tabs.find((t) => t.id === state.tab);
    root.innerHTML = `
      <header class="app-header">
        <div class="brand"><span class="logo">${logoSvg()}</span> Habit Hero</div>
        <div class="hero-chip">
          <span class="pill hero">${esc(me.name)} · Lv <span class="num">${lp.level}</span></span>
          <div class="xp-chip"><div style="width:10rem">${bar(lp.pct, heroColor(me))}</div><div class="bar-label">${me.xp || 0} / ${lp.next} XP</div></div>
          <span class="pill gold"><span class="num">${me.gold || 0}</span> gold</span>
          <div class="header-links">
            <a class="pill" href="party.html">Party view</a>
            <button class="small" data-act="refresh" title="Get the latest from the server">Refresh</button>
            <button class="small ${state.tab === "settings" ? "primary" : ""}" data-act="tab" data-tab="settings" aria-pressed="${state.tab === "settings"}">Settings</button>
            <button class="small ghost" data-act="logout">Log out</button>
          </div>
        </div>
      </header>
      <button class="menu-toggle" data-act="menu" aria-expanded="${state.menuOpen}" aria-controls="main-menu">
        <span class="burger" aria-hidden="true"><i></i><i></i><i></i></span>
        <span>${esc(state.tab === "settings" ? "Settings" : (tab ? tab.label : "Menu"))}</span>${pendingCount && me.is_gm ? `<span class="badge">${pendingCount}</span>` : ""}${unreadCount ? `<span class="badge msg-badge" title="Unread messages">${unreadCount}</span>` : ""}
      </button>
      <div id="main-menu" class="menu ${state.menuOpen ? "open" : ""}">
        <nav class="tab-bar" role="tablist">
          ${tabs.map((t) => `<button role="tab" aria-selected="${t.id === state.tab}" style="--tab-color:${t.color}" data-act="tab" data-tab="${t.id}">${esc(t.label)}${t.id === "gm" && pendingCount ? `<span class="badge">${pendingCount}</span>` : ""}${t.id === "messages" && unreadCount ? `<span class="badge msg-badge" title="Unread messages">${unreadCount}</span>` : ""}${t.id === "story" && storyWaiting ? `<span class="badge story-badge" title="Your hero hasn't acted yet">!</span>` : ""}</button>`).join("")}
        </nav>
        <div class="menu-links">
          <a class="pill" href="party.html">Party view</a>
          <button class="small" data-act="refresh">Refresh</button>
          <button class="small ${state.tab === "settings" ? "primary" : ""}" data-act="tab" data-tab="settings">Settings</button>
          <button class="small ghost" data-act="logout">Log out</button>
        </div>
      </div>
      <div id="tab-content" role="tabpanel">${renderTab(state.tab)}</div>`;
    bindForge();
    if (HH.fitRoomScale) HH.fitRoomScale();
    if (state.tab === "messages" && unreadCount > 0) markMessagesRead();
  }

  function renderTab(id) {
    if (id === "bounty") return renderBounty();
    if (id === "story") return HH.renderStory(ctx());
    if (id === "shop") return renderGoldShop();
    if (id === "inventory") return HH.renderInventory ? HH.renderInventory(ctx()) : panel("Inventory", PILLS[6], "~/loot/inventory.txt", `<p class="empty">Loot and gear will show up here.</p>`);
    if (id === "pet") return HH.renderPet ? HH.renderPet(ctx()) : panel("Pet", PILLS[0], "~/pets/stable.txt", `<p class="empty">Your pet will show up here.</p>`);
    if (id === "room") return HH.renderRoom ? HH.renderRoom(ctx()) : panel("Room", PILLS[1], "", `<p class="empty">Your room is getting ready.</p>`);
    if (id === "messages") return renderMessages();
    if (id === "gm") return renderGM();
    if (id === "workshop") return `<div class="workshop">${state.workshop === "look" ? gmModeler() : state.workshop === "furniture" ? gmFurniture() : gmItems()}</div>`;
    if (id === "settings") return renderSettings();
    return renderCharacter();
  }

  // ------------------------------------------------------------------ party messages tab

  let markingMessagesRead = false;
  async function markMessagesRead() {
    if (markingMessagesRead || !state.payload || !state.me || !(state.payload.messages_unread > 0)) return;
    markingMessagesRead = true;
    try {
      await api("POST", "/messages/read", {});
      if (state.payload) state.payload.messages_unread = 0;
      document.querySelectorAll(".msg-badge").forEach((el) => el.remove());
    } catch (err) {
      if (err.status === 401) return logout(true);
    } finally {
      markingMessagesRead = false;
    }
  }

  function renderMessages() {
    const me = state.me;
    const payload = state.payload || {};
    const players = payload.players || [];
    const mates = players.filter((p) => p.id !== me.id && me.party_id != null && p.party_id === me.party_id)
      .sort((a, b) => String(a.name).localeCompare(String(b.name)));
    const options = `<option value="party">Whole party</option>` +
      mates.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    const compose = panel("New message", PILLS[6], "~/messages/new.txt", `
      <form class="form msg-form" data-form="message">
        <div class="form-row"><label for="msg-to">To</label><select id="msg-to" name="to_player">${options}</select></div>
        <label class="field-label" for="msg-body">Message</label>
        <textarea id="msg-body" name="body" class="msg-input" maxlength="200" rows="3" placeholder="Write a message..." required></textarea>
        <div class="msg-form-foot"><span class="muted small-text msg-count" aria-live="polite">0 / 200</span><button class="primary" type="submit">Send</button></div>
        <p class="muted small-text msg-note">Messages to the whole party show on the kitchen screen. Messages to one person are only visible to the two of you — not even a game master can read them.</p>
      </form>`);
    const msgs = payload.messages || [];
    const byId = Object.fromEntries(players.map((p) => [p.id, p]));
    const cards = msgs.map((m) => {
      const sender = byId[m.from_player];
      const color = sender ? heroColor(sender) : PILLS[4];
      const fromName = m.from_name || (sender && sender.name) || "Someone";
      const isPrivate = m.to_player != null;
      const scope = !isPrivate ? "to everyone" : (m.mine ? `to ${m.to_name || "someone"}` : `from ${fromName}, just you`);
      const scopeCls = !isPrivate ? "party" : (m.mine ? "sent" : "received");
      const d = parseServerTime(m.created);
      return `<article class="msg ${isPrivate ? "private" : "party"}">
        <div class="msg-head">
          <span class="msg-from" style="background:${esc(color)}">${esc(fromName)}</span>
          <span class="msg-scope ${scopeCls}">${esc(scope)}</span>
          <time class="msg-time" datetime="${esc(m.created || "")}"${d ? ` title="${esc(d.toLocaleString())}"` : ""}>${esc(messageTime(m.created))}</time>
        </div>
        <div class="msg-body">${esc(m.body)}</div>
        ${m.can_delete ? `<div class="msg-actions"><button type="button" class="small ghost" data-act="message-delete" data-id="${m.id}">Delete</button></div>` : ""}
      </article>`;
    }).join("");
    const list = panel("Messages", PILLS[5], "~/messages/list.txt", cards
      ? `<div class="msg-list">${cards}</div>`
      : `<p class="empty">No messages yet. Say hello!</p>`);
    return `<div class="stack msg-page">${compose}${list}</div>`;
  }

  // Shared helpers handed to the inventory / pet / room renderers.
  function ctx() {
    return { state, esc, panel, titleBar, bar, options, PILLS, STATS, STAT_NAMES, fmtDay, today, plural, nameOf, setting, slug, heroColor, messageTime };
  }

  // ------------------------------------------------------------------ character sheet

  function heroAvatar(p, lookOverride) {
    if (!HH.avatarSvg) return `<span class="initial">${esc((p.name || "?").slice(0, 1).toUpperCase())}</span>`;
    const gear = ((state.payload && state.payload.inventory) || []).filter((i) => i.player_id === p.id && i.equipped);
    return HH.avatarSvg(lookOverride || p.look, { gear, color: heroColor(p), label: p.name });
  }
  HH.heroAvatar = heroAvatar;
  // Posed animation frames of a hero with their equipped gear (used by the room).
  HH.heroFrames = function (p, pose) {
    if (!HH.avatarFrames) return [];
    const gear = ((state.payload && state.payload.inventory) || []).filter((i) => i.player_id === p.id && i.equipped);
    return HH.avatarFrames(p.look, { gear, color: heroColor(p), label: p.name, pose });
  };

  // Built-in looks plus the ones drawn in the character modeler.
  function allRaces() { return { ...HH.AVATAR.RACES, ...((HH.customLooks && HH.customLooks.race) || {}) }; }
  function allLooks(kind) {
    const A = HH.AVATAR, extra = (HH.customLooks && HH.customLooks[kind]) || {};
    const base = kind === "hair" ? A.HAIR_STYLES : A.BEARDS;
    return { ...base, ...Object.fromEntries(Object.entries(extra).map(([k, v]) => [k, v.label])) };
  }

  function lookFields(look, heroCol) {
    const A = HH.AVATAR;
    if (!A) return "";
    const opts = (map, cur) => Object.entries(map).map(([k, v]) => `<option value="${k}" ${k === cur ? "selected" : ""}>${esc(typeof v === "string" ? v : v.label)}</option>`).join("");
    const races = allRaces();
    const skins = (races[look.race] || A.RACES.human).skins;
    return `
      <div class="form-row"><label for="lk-race">Race</label><select id="lk-race" name="race">${opts(races, look.race)}</select></div>
      <div class="form-row"><label for="lk-body">Body</label><select id="lk-body" name="body">${opts(A.BODIES, look.body)}</select></div>
      <div class="form-row"><label for="lk-hair">Hair style</label><select id="lk-hair" name="hairStyle">${opts(allLooks("hair"), look.hairStyle)}</select></div>
      <div class="form-row"><label for="lk-beard">Beard</label><select id="lk-beard" name="beardStyle">${opts(allLooks("beard"), look.beardStyle)}</select></div>
      <div class="form-row"><label for="lk-outfit">Outfit</label><select id="lk-outfit" name="outfit">${opts(A.OUTFITS, look.outfit)}</select></div>
      <div class="form-row"><span class="field-label">${look.race === "catfolk" ? "Fur" : "Skin"}</span><div class="swatches skin-swatches">${skins.map((c) => `<button type="button" class="swatch-btn" data-act="pick-skin" data-color="${c}" title="${c}" style="background:${c}"></button>`).join("")}<input type="color" name="skin" value="${esc(look.skin)}" aria-label="Skin color"></div></div>
      <div class="form-row"><label>Hair</label><input type="color" name="hair" value="${esc(look.hair)}"><label style="min-width:auto">Eyes</label><input type="color" name="eyes" value="${esc(look.eyes)}"><label style="min-width:auto">Beard</label><input type="color" name="beard" value="${esc(look.beard)}"></div>
      <div class="form-row"><label>Clothes</label><input type="color" name="c1" value="${esc(look.c1 || heroCol)}" aria-label="Outfit color"><label style="min-width:auto">Trim</label><input type="color" name="c2" value="${esc(look.c2)}" aria-label="Trim color"></div>
      <p class="muted small-text">Looks are just for fun. They never change stats.</p>`;
  }

  function lookFromForm(f) {
    const d = formData(f);
    // Clothes that match the hero color follow it when the hero color changes.
    if (d.c1 && d.color && d.c1.toLowerCase() === d.color.toLowerCase()) d.c1 = "";
    return { race: d.race, body: d.body, hairStyle: d.hairStyle, beardStyle: d.beardStyle, outfit: d.outfit, hair: d.hair, eyes: d.eyes, beard: d.beard, skin: d.skin, c1: d.c1, c2: d.c2 };
  }

  function renderCharacter() {
    const me = state.me;
    const color = heroColor(me);
    const lp = levelProgress(me.xp);
    const cls = me.cls || "Adventurer";
    const stats = STATS.map((s) => {
      const score = statScore((me.stats || {})[s], (me.stat_points || {})[s]);
      const mod = statMod(score);
      return `<div class="stat-box"><div class="abbr">${s}</div><div class="what">${esc(STAT_NAMES[s])}</div><div class="score">${score}</div><span class="mod">${mod >= 0 ? "+" : ""}${mod}</span></div>`;
    }).join("");
    const activePet = (state.payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const petArt = activePet && HH.creatureSvg ? `<div class="pet-corner">${HH.creatureSvg(activePet, { mood: activePet.mood })}</div>` : "";
    const equipped = (state.payload.inventory || []).filter((i) => i.player_id === me.id && i.equipped);
    const week = me.week || {};
    const habitDays = Object.values(week.habits || {}).reduce((n, d) => n + d.length, 0);
    const questsDone = Object.values(week.quests || {}).reduce((n, c) => n + c, 0);

    return `
      <div class="grid two">
        ${panel(me.name, color, `~/heroes/${slug(me.name)}.sheet`, `
          <div class="portrait"><div class="avatar" id="sheet-avatar">${heroAvatar(me)}</div>${petArt}</div>
          <div class="sheet-name"><h2 style="margin:0;color:var(--ink)">${esc(me.name)}</h2><div class="cls">${esc(cls)} · level ${lp.level}</div></div>
          <div style="margin-top:.75rem">${bar(lp.pct, color)}<div class="bar-label">${me.xp || 0} XP · ${lp.next - (me.xp || 0)} to level ${lp.level + 1}</div></div>
          ${equipped.length ? `<div class="section-head" style="margin-top:1rem"><h4>Wearing</h4></div><div class="meta">${equipped.map((i) => `<span class="pill tag" style="background:${rarityColor(i.rarity)}">${esc(i.name)}</span>`).join("")}</div>` : ""}
        `)}
        <div class="stack">
          ${panel("Stats", color, "~/heroes/stats.txt", `<div class="stat-grid">${stats}</div>`)}
          ${panel("This week", PILLS[6], "~/heroes/week.txt", `
            <div class="big-numbers">
              <div><div class="n">${questsDone}</div><div class="l">quests done</div></div>
              <div><div class="n">${habitDays}</div><div class="l">habit days</div></div>
              <div><div class="n">${week.fit_minutes || 0}</div><div class="l">active minutes</div></div>
              <div><div class="n">${me.gold || 0}</div><div class="l">gold</div></div>
            </div>
            ${bossSheetBar()}`)}
        </div>
      </div>
      ${renderSheetTabs()}
      <div style="margin-top:1.5rem">
        ${panel("Recent activity", PILLS[1], "~/heroes/log.txt", renderMyLog())}
      </div>`;
  }

  // The hero editor: used once as the character creator, then from Settings.
  function heroEditor(me, creator) {
    const color = heroColor(me);
    const look = HH.normalizeLook ? HH.normalizeLook(me.look, color) : { ...LOOK_DEFAULTS, ...(me.look || {}) };
    const cls = me.cls || "Adventurer";
    return `
      <div class="editor">
        <div class="editor-preview">
          <div class="portrait"><div class="avatar" id="look-preview">${heroAvatar(me, look)}</div></div>
          <button type="button" class="small" data-act="random-look">Surprise me</button>
        </div>
        <form class="form" data-form="character" ${creator ? 'data-creator="1"' : ""}>
          <div class="form-row"><label>Class</label><select name="cls">${options(CLASSES.includes(cls) ? CLASSES : [cls].concat(CLASSES), cls)}</select></div>
          <div class="form-row"><span class="field-label">Hero color</span><div class="swatches">${PILLS.map((c) => `<label class="swatch" title="${c}"><input type="radio" name="color" value="${c}" ${c === color ? "checked" : ""}><span style="background:${c}"></span></label>`).join("")}</div></div>
          ${lookFields(look, color)}
          <div class="actions"><button type="submit" class="primary">${creator ? "Start the adventure" : "Save hero"}</button></div>
        </form>
      </div>`;
  }

  function needsCreator(me) {
    return !!(me && HH.avatarSvg && !(me.look && me.look.race));
  }

  function renderCreator() {
    const me = state.me;
    return `
      <header class="app-header">
        <div class="brand"><span class="logo">${logoSvg()}</span> Habit Hero</div>
        <div class="hero-chip"><button class="small ghost" data-act="logout">Log out</button></div>
      </header>
      ${panel(`Create your hero, ${me.name}`, heroColor(me), `~/heroes/${slug(me.name)}.new`, `
        <p class="lead">Pick how your hero looks. It is just for fun and never changes your stats. You can change it later in Settings.</p>
        ${heroEditor(me, true)}`)}`;
  }

  function renderSettings() {
    const me = state.me;
    return `
      ${panel("Edit hero", PILLS[7], `~/settings/${slug(me.name)}.cfg`, heroEditor(me, false))}
      ${HH.renderPushPanel ? `<div style="margin-top:1rem">${HH.renderPushPanel(ctx())}</div>` : ""}
      ${me.is_gm ? `<p class="muted small-text" style="margin-top:1rem">Game rules (backlog days, kid approval, quiet hours, pet drawings, party boss) are under Game master, then Settings.</p>` : ""}`;
  }

  function renderMyLog() {
    const all = (state.payload.ledger || []).filter((l) => l.player_id === state.me.id).slice(0, 12);
    const mine = state.logAll ? all : all.slice(0, 5);
    if (!mine.length) return `<p class="empty">Nothing logged yet. Tick a habit or finish a quest above.</p>`;
    return `<div class="table-wrap"><table><thead><tr><th>Day</th><th>What</th><th>XP</th><th>Gold</th><th></th></tr></thead><tbody>
      ${mine.map((l) => `<tr class="${l.undone ? "undone" : ""}">
        <td>${esc(fmtDay(l.log_date))}</td><td>${esc(l.note || l.kind)}${l.stat_point ? ` <span class="pill tag">+1 ${esc(l.stat_point)}</span>` : ""}${l.pending ? ` <span class="pill tag">waiting</span>` : ""}</td>
        <td class="num">${l.xp}</td><td class="num">${l.gold}</td>
        <td>${!l.undone && !l.pending && l.log_date === today() && ["quest", "habit", "fit"].includes(l.kind) ? `<button class="small ghost" data-act="undo" data-id="${l.id}">Undo</button>` : ""}</td>
      </tr>`).join("")}</tbody></table></div>
      ${all.length > 5 ? `<div class="actions" style="margin-top:.5rem"><button class="small ghost" data-act="log-more">${state.logAll ? "Show less" : `Show more (${all.length - 5})`}</button></div>` : ""}`;
  }

  // ------------------------------------------------------------------ bounty board

  function assignedToMe(item) {
    const list = jsonList(item.assigned_to);
    return !list.length || list.includes(state.me.id);
  }

  function renderBounty() {
    const all = (state.payload.quests || []).filter((q) => q.bounty && !q.hidden);
    const open = all.filter((q) => !q.claimed_by);
    // Claimed bounties stay on the board, shaded, for a week after the claim.
    const cutoff = addDays(today(), -7);
    const claimed = all.filter((q) => q.claimed_by && String(q.claimed_on) > cutoff)
      .sort((a, b) => String(b.claimed_on).localeCompare(String(a.claimed_on)));
    const reopensOn = (q) => (q.reopen_days ? addDays(q.claimed_on, q.reopen_days) : null);
    const card = (q) => {
      const stat = q.stat || jsonList(q.stats)[0] || "DEX";
      const mine = q.claimed_by_id === state.me.id;
      return `<div class="card ${q.claimed_by ? "done" : ""}">
        <div class="card-head"><h5>${esc(q.title)}</h5><span class="pill tag diff-${esc(q.diff)}">${esc(q.diff)}</span></div>${HH.storyLine(state.payload, "quest", q.id)}
        <div class="meta"><span class="num">+${q.xp} XP</span>·<span class="num">+${q.gold} gold</span>·<span>${esc(stat)}</span></div>
        ${q.claimed_by
          ? `<div class="meta"><strong>${mine ? "You claimed it" : `Claimed by ${esc(q.claimed_by)}`}</strong>·<span>${esc(fmtDay(q.claimed_on))}</span>${q.claim_pending ? `·<span class="pill tag">waiting</span>` : ""}</div>
            ${reopensOn(q) ? `<div class="meta"><span>Back on the board ${esc(fmtDay(reopensOn(q)))}</span></div>` : ""}
            ${state.me.is_gm ? `<div class="actions"><button class="small" data-act="bounty-reopen" data-id="${q.id}">Reopen now</button></div>` : ""}`
          : `<form class="actions" data-form="quest-done" data-id="${q.id}">${dateSelect("date")}<button class="small primary" type="submit">I did it!</button></form>`}
      </div>`;
    };
    const cards = open.concat(claimed);
    const body = cards.length ? `<div class="bounty-grid">${cards.map(card).join("")}</div>`
      : `<p class="empty">No bounties right now. ${state.me.is_gm ? "Post one from Game master > Quests." : "Your game master can post some."}</p>`;
    return panel("Bounty board", PILLS[3], "~/bounty/board.txt",
      `<p class="muted small-text" style="margin:0 0 .75rem">One-off jobs anyone can do. The first to finish one claims it. Claimed bounties stay up for a week, then come down${state.me.is_gm ? "; reopen them from here or from Game master, Quests" : ""}.</p>` + body);
  }

  function renderQuests() {
    const week = state.me.week || {};
    const quests = (state.payload.quests || []).filter((q) => !q.hidden && !q.bounty && jsonList(q.assigned_to).includes(state.me.id));
    const body = quests.length ? `<div class="list">${quests.map((q) => {
      const done = (week.quests || {})[q.id] || 0;
      const full = done >= q.repeats;
      const stat = q.stat || jsonList(q.stats)[0] || "DEX";
      return `<div class="card ${full ? "done" : ""}">
        <div class="card-head"><h5>${esc(q.title)}</h5><span class="pill tag diff-${esc(q.diff)}">${esc(q.diff)}</span></div>${HH.storyLine(state.payload, "quest", q.id)}
        <div class="meta"><span class="num">+${q.xp} XP</span>·<span class="num">+${q.gold} gold</span>·<span>${esc(stat)}</span>·<span>${done}/${q.repeats} this week</span></div>
        ${full ? `<div class="meta"><strong>Done for this week.</strong></div>` : `<form class="actions" data-form="quest-done" data-id="${q.id}">${dateSelect("date")}<button class="small primary" type="submit">Done!</button></form>`}
      </div>`;
    }).join("")}</div>` : `<p class="empty">No quests for you right now. Check the bounty board.</p>`;
    return panel("Your quests", PILLS[3], `~/heroes/${slug(state.me.name)}.quests`, body);
  }

  function weekDays() {
    const start = (state.me.week && state.me.week.start) || today();
    return Array.from({ length: 7 }, (_, i) => addDays(start, i));
  }

  // Habits are compact rows; ones that met their weekly aim tuck into a "done" fold.
  function habitTickButton(h, d, done, wait, t, earliest) {
    const cls = [done.has(d) ? "on" : "", wait.has(d) ? "wait" : "", d === t ? "today" : "", d > t ? "future" : ""].join(" ");
    const can = d <= t && d >= earliest && !done.has(d) && !wait.has(d);
    const day = new Date(d + "T12:00:00").toLocaleDateString(undefined, { weekday: "narrow" });
    return `<button class="${cls}" ${can ? `data-act="tick" data-id="${h.id}" data-date="${d}"` : "disabled"} title="${esc(fmtDay(d))}${done.has(d) ? " (done)" : wait.has(d) ? " (waiting for approval)" : ""}">
      <span>${day}</span><span class="d">${done.has(d) ? "✓" : wait.has(d) ? "…" : "·"}</span></button>`;
  }

  const FIT_KINDS = ["Walk", "Run", "Bike", "Elliptical", "Weights", "Sport", "Play", "Other"];

  function habitAmountForm(h, unit) {
    return `<form class="actions habit-log" data-form="habit-amount" data-id="${h.id}">
      <input type="number" name="amount" min="1" max="600" value="${unit === "minutes" ? 30 : 10}" aria-label="Amount in ${esc(unit)}">
      <span class="muted small-text">${esc(unit)}</span>${unit === "minutes" ? `<select name="what" aria-label="What did you do? (optional)"><option value="">Activity…</option>${FIT_KINDS.map((k) => `<option>${k}</option>`).join("")}</select>` : ""}${dateSelect("date")}<button class="small primary" type="submit">Log</button></form>`;
  }

  // Quests, habits and goals share one full-width spot under the hero, in tabs.
  function renderSheetTabs() {
    const week = state.me.week || {};
    const t = today();
    const quests = (state.payload.quests || []).filter((q) => !q.hidden && !q.bounty && jsonList(q.assigned_to).includes(state.me.id));
    const questsLeft = quests.filter((q) => ((week.quests || {})[q.id] || 0) < q.repeats).length;
    const habitsLeft = (state.payload.habits || []).filter((h) => assignedToMe(h) && !h.template && (h.count_mode || "tick") === "tick"
      && !((week.habits || {})[h.id] || []).includes(t) && !((week.pending_habits || {})[h.id] || []).includes(t)).length;
    const goalsOpen = (state.payload.goals || []).filter((g) => g.player_id === state.me.id && !["declined", "completed"].includes(g.status)).length;
    const tabs = [["habits", "Habits", habitsLeft], ["quests", "Quests", questsLeft], ["goals", "Goals", goalsOpen]];
    const cur = tabs.some(([k]) => k === state.sheetTab) ? state.sheetTab : "habits";
    const body = cur === "quests" ? renderQuests() : cur === "goals" ? renderGoals() : renderHabits();
    return `<div class="workshop-tabs gm-tabs sheet-tabs" role="tablist" style="margin-top:1.5rem">${tabs.map(([k, l, n]) =>
      `<button type="button" role="tab" aria-selected="${k === cur}" class="${k === cur ? "primary" : ""}" data-act="sheet-tab" data-tab="${k}">${l}${n ? `<span class="badge">${n}</span>` : ""}</button>`).join("")}</div>
      <div class="sheet-wide">${body}</div>`;
  }

  function renderHabits() {
    const week = state.me.week || {};
    const habits = (state.payload.habits || []).filter((h) => assignedToMe(h) && !h.template);
    const days = weekDays();
    const t = today();
    const earliest = addDays(t, -backlogDays());
    const info = habits.map((h) => {
      const done = new Set((week.habits || {})[h.id] || []);
      const wait = new Set((week.pending_habits || {})[h.id] || []);
      const trophy = (state.payload.trophies || []).find((x) => x.habit_id === h.id && x.player_id === state.me.id);
      const amount = (h.count_mode || "tick") === "amount";
      const total = (week.habit_amounts || {})[String(h.id)] || 0;
      const target = h.target || 0;
      const met = amount ? !!target && total >= target : done.size >= h.week_aim;
      return { h, done, wait, trophy, amount, total, target, met, unit: h.unit || "units",
        waiting: (week.pending_habit_amounts || {})[String(h.id)] || 0 };
    });
    const progress = (x) => (x.amount ? `${x.total}/${x.target} ${esc(x.unit)}${x.waiting ? `, ${x.waiting} waiting` : ""}` : `${x.done.size}/${x.h.week_aim} days`)
      + (x.trophy ? ` · trophy: ${esc(x.trophy.material)}, ${plural(x.trophy.weeks, "week")}` : "");
    const pct = (x) => (x.target ? Math.min(100, Math.round(x.total / x.target * 100)) : 0);
    let body;
    if (!habits.length) body = `<p class="empty">No habits yet.</p>`;
    else {
      const row = (x) => `<div class="habit-row ${x.met ? "met" : ""} ${x.amount ? "amount" : ""}">
        <div class="habit-info"><div class="habit-name">${esc(x.h.title)}</div>${HH.storyLine(state.payload, "habit", x.h.id)}<div class="habit-sub"><span class="pill tag">${esc(x.h.stat)}</span> ${progress(x)}${x.met ? ", aim met" : ""}</div></div>
        ${x.amount ? `<div class="habit-amount">${bar(pct(x), PILLS[4], true)}${habitAmountForm(x.h, x.unit)}</div>`
          : `<div class="week">${days.map((d) => habitTickButton(x.h, d, x.done, x.wait, t, earliest)).join("")}</div>`}
      </div>`;
      const todo = info.filter((x) => !x.met), met = info.filter((x) => x.met);
      body = (todo.length ? `<div class="habit-rows">${todo.map(row).join("")}</div>` : `<p class="empty">Every habit met its aim this week. Nice!</p>`)
        + (met.length ? `<details class="habit-done"><summary>Done for this week (${met.length})</summary><div class="habit-rows">${met.map(row).join("")}</div></details>` : "");
    }
    return panel("Your habits", PILLS[4], `~/heroes/${slug(state.me.name)}.habits`, body + `<p class="muted small-text" style="margin-top:.6rem">Tap a day to tick it. Missed days never cost anything.</p>`) + renderHabitPicker();
  }

  // Ready-made habits a hero can add. Harder ones mean a longer wait before the next pick.
  function renderHabitPicker() {
    const ideas = state.payload.habit_ideas || [];
    const pick = state.payload.habit_pick || {};
    const waits = pick.waits || {};
    if (!ideas.length && !pick.waiting) return "";
    const blocked = !!pick.waiting || !!pick.next_on;
    const status = pick.waiting
      ? `<div class="actions"><span>Waiting for your game master: <strong>${esc(pick.waiting.title)}</strong></span><button class="small" data-act="habit-pick-cancel">Never mind</button></div>`
      : pick.next_on ? `<p>You can add another habit on <strong>${esc(fmtDay(pick.next_on))}</strong>. Until then, enjoy the ones you have.</p>`
      : `<p>Add one new habit at a time, so each one has time to stick.</p>`;
    const card = (h) => `<div class="card"><div class="card-head"><h5>${esc(h.title)}</h5><span class="pill tag">${esc(h.diff)}</span></div>
      <div class="meta"><span>${h.count_mode === "amount" ? `${h.target} ${esc(h.unit || "")} a week` : h.week_aim >= 7 ? "every day" : `${plural(h.week_aim, "day")} a week`}</span></div>
      ${blocked ? "" : `<div class="actions"><button class="small primary" data-act="habit-pick" data-id="${h.id}">${state.me.is_kid ? "Ask to add" : "Add"}</button></div>`}</div>`;
    const groups = STATS.map((s) => [s, ideas.filter((h) => h.stat === s)]).filter(([, list]) => list.length);
    return panel("Pick a new habit", PILLS[2], `~/heroes/${slug(state.me.name)}.ideas`, `${status}
      <p class="muted small-text">After an easy habit you wait ${plural(waits.easy, "day")} to add another, after a medium one ${plural(waits.medium, "day")}, and after a hard one ${plural(waits.hard, "day")}. They all pay the same XP.</p>
      ${ideas.length ? `<details class="habit-ideas"><summary>See the ideas (${ideas.length})</summary>${groups.map(([s, list]) => `<h4>${esc(STAT_NAMES[s])}</h4><div class="list">${list.map(card).join("")}</div>`).join("")}</details>` : ""}`);
  }

  function renderGoals() {
    const goals = (state.payload.goals || []).filter((g) => g.player_id === state.me.id && g.status !== "declined");
    const list = goals.length ? `<div class="list">${goals.map((g) => {
      const [xp, gold] = GOAL_SIZES[g.size] || [0, 0];
      let action = "";
      if (g.status === "completed") action = `<strong>Completed!</strong>`;
      else if (g.proposed) action = `<span class="muted">Waiting for your game master to say yes.</span>`;
      else action = `<button class="small primary" data-act="goal-done" data-id="${g.id}">I did it!</button>`;
      return `<div class="card ${g.status === "completed" ? "done" : ""}">
        <div class="card-head"><h5>${esc(g.title)}</h5><span class="pill tag">${esc(g.size)}</span></div>
        <div class="meta"><span class="num">+${xp} XP, +${gold} gold</span>·<span>${esc(g.stat)}</span></div>
        <div class="actions">${action}</div></div>`;
    }).join("")}</div>` : `<p class="empty">No goals yet. Dream one up below.</p>`;
    const have = new Set(goals.map((g) => g.title.toLowerCase()));
    const ideas = (state.payload.goal_ideas || []).filter((g) => !have.has(g.title.toLowerCase()));
    const ideaList = ideas.length ? `<details style="margin-top:.75rem"><summary>Goal ideas (${ideas.length})</summary><div class="list">${ideas.map((g) => `
      <div class="card"><div class="card-head"><h5>${esc(g.title)}</h5><span class="pill tag">${esc(g.size)}</span></div>
        <div class="meta"><span class="num">+${GOAL_SIZES[g.size][0]} XP, +${GOAL_SIZES[g.size][1]} gold</span>·<span>${esc(g.stat)}</span></div>
        <div class="actions"><button class="small primary" data-act="goal-idea" data-title="${esc(g.title)}">${state.me.is_kid ? "Propose" : "Add"}</button></div></div>`).join("")}</div></details>` : "";
    return panel("Your goals", PILLS[7], `~/heroes/${slug(state.me.name)}.goals`, `${list}${ideaList}
      <details style="margin-top:.75rem"><summary>${state.me.is_gm ? "Add a goal" : "Propose a goal"}</summary>
        <form class="form" data-form="goal-new" style="margin-top:.5rem">
          <div class="form-row"><label>Goal</label><input name="title" required placeholder="Read a whole chapter book"></div>
          <div class="form-row"><label>Size</label><select name="size">${options(Object.keys(GOAL_SIZES).map((k) => [k, `${k} (+${GOAL_SIZES[k][0]} XP)`]))}</select></div>
          <div class="form-row"><label>Stat</label><select name="stat">${options(STATS.map((s) => [s, `${s}: ${STAT_NAMES[s]}`]), "INT")}</select></div>
          <div class="actions"><button class="primary" type="submit">${state.me.is_gm ? "Add goal" : "Send to game master"}</button></div>
        </form></details>`);
  }

  // Everything gold buys in one place: rewards, armory gear and furniture.
  function renderGoldShop() {
    const c = ctx();
    const rewards = renderShop();
    const armory = HH.renderArmory ? HH.renderArmory(c) : "";
    const furniture = HH.renderFurnitureShop ? HH.renderFurnitureShop(c) : "";
    const sec = state.shopSection || "rewards";
    const tabs = [["rewards", "Rewards"], ["armory", "Armory"], ["furniture", "Furniture"]];
    return `<div class="workshop-tabs gm-tabs shop-tabs" role="tablist">${tabs.map(([k, l]) => `<button type="button" role="tab" aria-selected="${k === sec}" class="${k === sec ? "primary" : ""}" data-act="shop-section" data-tab="${k}">${l}</button>`).join("")}<span class="pill gold tag shop-purse"><span class="num">${state.me.gold || 0}</span> gold</span></div>
      <div class="shop-wide">${sec === "armory" ? armory : sec === "furniture" ? furniture : rewards}</div>`;
  }

  function renderShop() {
    const rewards = state.payload.rewards || [];
    const gold = state.me.gold || 0;
    const waiting = (state.payload.ledger || []).filter((l) => l.kind === "reward" && l.pending && l.player_id === state.me.id);
    const body = rewards.length ? `<div class="list">${rewards.map((r) => `
      <div class="card"><div class="card-head"><h5>${esc(r.title)}</h5><span class="pill gold tag"><span class="num">${r.price}</span> gold</span></div>
        <div class="actions"><button class="small gold" data-act="redeem" data-id="${r.id}" ${gold < r.price ? "disabled" : ""}>${gold < r.price ? `Need ${r.price - gold} more` : "Redeem"}</button></div></div>`).join("")}</div>`
      : `<p class="empty">The reward shop is empty for now.</p>`;
    return panel("Reward shop", PILLS[3], "~/shop/rewards.txt", body + (waiting.length ? `<p class="muted small-text" style="margin-top:.6rem">Waiting for a yes: ${waiting.map((w) => esc(w.note)).join(", ")}</p>` : ""));
  }

  // ------------------------------------------------------------------ game master

  // The game master page is split into sections, so each one fits on a screen
  // instead of one long two-column page.
  const GM_SECTIONS = [["today", "Today"], ["quests", "Quests"], ["habits", "Habits"], ["story", "Story"], ["rewards", "Rewards"],
    ["heroes", "Heroes"], ["settings", "Settings"], ["history", "History"]];
  const gmSections = () => GM_SECTIONS.filter(([k]) => k !== "story" || state.payload.campaign);
  const waitingCount = () => (state.payload.pending || []).length + (state.payload.habit_requests || []).length;
  function renderGM() {
    if (!state.me.is_gm) return "";
    const cur = gmSections().some(([k]) => k === state.gmSection) ? state.gmSection : "today";
    const pending = waitingCount();
    const tabs = `<div class="workshop-tabs gm-tabs" role="tablist">${gmSections().map(([k, label]) =>
      `<button type="button" role="tab" aria-selected="${k === cur}" class="${k === cur ? "primary" : ""}" data-act="gm-section" data-tab="${k}">${label}${k === "today" && pending ? `<span class="badge">${pending}</span>` : ""}</button>`).join("")}</div>`;
    const body = {
      today: () => `<div class="grid two"><div class="stack">${gmHabitRequests()}${gmApprovals()}${gmGoals()}</div><div class="stack">${gmLogForParty()}${gmBonus()}</div></div>`,
      quests: gmQuests,
      habits: gmHabits,
      story: () => HH.gmStory(ctx()),
      rewards: gmRewards,
      heroes: () => `<div class="grid two"><div class="stack">${gmPlayers()}</div><div class="stack">${gmParties()}</div></div>`,
      settings: gmSettings,
      history: gmLog,
    }[cur]();
    return `${tabs}${body}`;
  }

  function gmApprovals() {
    const pending = state.payload.pending || [];
    const body = pending.length ? `<div class="list">${pending.map((a) => `
      <div class="card"><div class="card-head"><h5>${esc(a.note || a.kind)}</h5><span class="pill tag">${esc(a.kind)}</span></div>
        <div class="meta"><strong>${esc(nameOf(a.player_id))}</strong>·<span>${esc(fmtDay(a.log_date))}</span></div>
        <div class="actions"><button class="small primary" data-act="approve" data-id="${a.ledger_id}">Approve</button><button class="small danger" data-act="reject" data-id="${a.ledger_id}">Not this time</button></div></div>`).join("")}
      ${pending.length > 1 ? `<div class="actions"><button class="small primary" data-act="approve-all">Approve all ${pending.length}</button></div>` : ""}</div>`
      : `<p class="empty">Nothing waiting. Nice.</p>`;
    return panel("Approval queue", PILLS[0], "~/gm/pending.txt", body);
  }

  function gmHabitRequests() {
    const asks = state.payload.habit_requests || [];
    if (!asks.length) return "";
    const waits = (state.payload.habit_pick || {}).waits || {};
    return panel("New habit requests", PILLS[4], "~/gm/habit-requests.txt", `<div class="list">${asks.map((k) => `
      <div class="card"><div class="card-head"><h5>${esc(k.title)}</h5><span class="pill tag">${esc(k.diff)}</span></div>
        <div class="meta"><strong>${esc(nameOf(k.player_id))}</strong>·<span>${plural(waits[k.diff], "day")} until the next pick</span></div>
        <div class="actions"><button class="small primary" data-act="habit-pick-ok" data-id="${k.id}">Yes</button><button class="small" data-act="habit-pick-no" data-id="${k.id}">Not yet</button></div></div>`).join("")}</div>`);
  }

  function gmLogForParty() {
    const quests = (state.payload.quests || []).filter((q) => !q.hidden && !q.template).map((q) => [`quest:${q.id}`, `${q.title} (quest)`]);
    const habits = (state.payload.habits || []).filter((h) => !h.template && (h.count_mode || "tick") !== "amount").map((h) => [`habit:${h.id}`, `${h.title} (habit)`]);
    const amounts = (state.payload.habits || []).filter((h) => !h.template && (h.count_mode || "tick") === "amount").map((h) => [`amount:${h.id}`, `${h.title} (amount in ${h.unit || "units"})`]);
    const dates = backlogDates();
    return panel("Log for the party", PILLS[2], "~/gm/batch.txt", `
      <form class="form" data-form="batch">
        <div class="form-row"><label>What</label><select name="what">${options(habits.concat(quests).concat(amounts))}</select></div>
        <div class="form-row"><label>Amount</label><input type="number" name="amount" value="30" min="1"><span class="muted small-text">for amount habits</span></div>
        <fieldset><legend>Who</legend>${playerChecks("players")}</fieldset>
        <fieldset><legend>Which days</legend><div class="checks">${dates.map((d, i) => `<label><input type="checkbox" name="dates" value="${d}" ${i === 0 ? "checked" : ""}> ${i === 0 ? "Today" : esc(fmtDay(d))}</label>`).join("")}</div></fieldset>
        <div class="actions"><button class="primary" type="submit">Log it</button></div>
      </form>`);
  }

  function gmBonus() {
    return panel("Bonus", PILLS[3], "~/gm/bonus.txt", `
      <form class="form" data-form="bonus">
        <div class="form-row"><label>Hero</label><select name="player_id">${options((state.payload.players || []).map((p) => [p.id, p.name]))}</select></div>
        <div class="form-row"><label>XP</label><input type="number" name="xp" value="10" min="0"></div>
        <div class="form-row"><label>Gold</label><input type="number" name="gold" value="0" min="0"></div>
        <div class="form-row"><label>Stat point</label><select name="stat_point">${options([["", "None"]].concat(STATS.map((s) => [s, `+1 ${s}: ${STAT_NAMES[s]}`])))}</select></div>
        <div class="form-row"><label>Why</label><input name="reason" placeholder="Helped a neighbor" required></div>
        <div class="actions"><button class="gold" type="submit">Give bonus</button></div>
      </form>`);
  }

  function gmGoals() {
    const goals = (state.payload.goals || []).filter((g) => g.status !== "declined");
    const body = goals.length ? `<div class="table-wrap"><table><thead><tr><th>Hero</th><th>Goal</th><th>Size</th><th></th></tr></thead><tbody>
      ${goals.map((g) => `<tr><td>${esc(nameOf(g.player_id))}</td><td>${esc(g.title)}</td><td>${esc(g.size)}</td><td><div class="actions">
        ${g.proposed ? `<button class="small primary" data-act="goal-ok" data-id="${g.id}">Yes</button><button class="small" data-act="goal-no" data-id="${g.id}">Not yet</button>` : g.status === "completed" ? `<span class="muted">done</span>` : ""}
        <button class="small danger" data-act="goal-delete" data-id="${g.id}">Delete</button></div></td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No goals yet.</p>`;
    const ideas = state.payload.goal_ideas || [];
    return panel("Goals", PILLS[7], "~/gm/goals.txt", `${body}
      <details style="margin-top:.75rem"><summary>Give a goal</summary>
        <form class="form" data-form="goal-give" style="margin-top:.5rem">
          <div class="form-row"><label>Goal</label><select name="title">${options(ideas.map((g) => [g.title, `${g.title} (${g.size})`]))}</select></div>
          <fieldset><legend>For</legend>${playerChecks("players")}</fieldset>
          <div class="actions"><button class="primary" type="submit">Give goal</button></div>
        </form></details>`);
  }

  function assignedNames(item) {
    const list = jsonList(item.assigned_to);
    return list.length ? list.map(nameOf).join(", ") : "everyone";
  }

  function gmQuests() {
    const quests = state.payload.quests || [];
    const editing = quests.find((q) => q.id === state.edit.quest) || {};
    const sorted = quests.filter((q) => !q.hidden).concat(quests.filter((q) => q.hidden));
    const rows = sorted.map((q) => `<tr class="${q.hidden ? "put-away" : ""}"><td>${esc(q.title)}${q.hidden ? ` <span class="pill tag">put away</span>` : ""}${q.template ? ` <span class="pill tag">template</span>` : ""}</td><td>${esc(q.diff)}</td><td>${q.bounty ? (q.claimed_by ? `bounty, claimed by ${esc(q.claimed_by)}${q.reopen_days ? `, reopens every ${q.reopen_days} days` : ""}` : `bounty, open${q.reopen_days ? `, reopens ${q.reopen_days} days after a claim` : ""}`) : q.template ? `template, ${q.repeats}/wk` : `${q.repeats}/wk`}</td><td>${q.bounty ? "anyone" : q.template && !jsonList(q.assigned_to).length ? "nobody yet" : esc(assignedNames(q))}</td>
      <td><div class="actions"><button class="small" data-act="edit" data-kind="quest" data-id="${q.id}">Edit</button>${q.bounty && q.claimed_by ? `<button class="small" data-act="bounty-reopen" data-id="${q.id}">Reopen</button>` : ""}${q.template ? `<button class="small" data-act="quest-bounty" data-id="${q.id}">Make bounty</button>` : ""}<button class="small" data-act="quest-hide" data-id="${q.id}" data-hidden="${q.hidden ? 0 : 1}">${q.hidden ? "Bring back" : "Put away"}</button><button class="small danger" data-act="quest-delete" data-id="${q.id}">Delete</button></div></td></tr>`).join("");
    return panel("Quests", PILLS[3], "~/gm/quests.txt", `
      <form class="form" data-form="quest">
        <h4>${editing.id ? "Edit quest" : "Post a quest"}</h4>
        <input type="hidden" name="id" value="${editing.id || ""}">
        <div class="form-row"><label>Title</label><input name="title" required value="${esc(editing.title || "")}" placeholder="Empty the dishwasher"></div>
        <div class="form-row"><label>Difficulty</label><select name="diff">${options(Object.keys(DIFFS).map((k) => [k, `${k} (+${DIFFS[k][0]} XP, +${DIFFS[k][1]} gold)`]), editing.diff || "easy")}</select></div>
        <div class="form-row"><label>Stat</label><select name="stat">${options(STATS.map((s) => [s, `${s}: ${STAT_NAMES[s]}`]), editing.stat || jsonList(editing.stats)[0] || "DEX")}</select></div>
        <div class="form-row"><label>Times a week</label><input type="number" name="repeats" min="1" max="21" value="${editing.repeats || 1}"><span class="muted small-text">assigned quests only</span></div>
        <div class="form-row"><label>Reopen after</label><input type="number" name="reopen_days" min="1" max="365" value="${editing.reopen_days || ""}" placeholder="never"><span class="muted small-text">days after it's claimed (bounties only)</span></div>
        ${partySelect("party_id", editing.party_id, true)}
        <div class="form-row"><label>Template</label><label><input type="checkbox" name="template" ${editing.template ? "checked" : ""}> keep unassigned and off the bounty board until I assign it or press Make bounty</label></div>
        <fieldset><legend>For (tick no one to post it on the bounty board: one-off, first to finish claims it, unless it's a template)</legend>${playerChecks("assigned_to", jsonList(editing.assigned_to))}</fieldset>
        <div class="actions"><button class="primary" type="submit">Save quest</button>${editing.id ? `<button type="button" class="small ghost" data-act="edit" data-kind="quest" data-id="">Cancel</button>` : ""}</div>
      </form>
      ${quests.length ? `<div class="table-wrap" style="margin-top:1rem"><table><thead><tr><th>Quest</th><th>Diff</th><th>Repeats</th><th>For</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}`);
  }

  function gmHabits() {
    const habits = state.payload.habits || [];
    const editing = habits.find((h) => h.id === state.edit.habit) || {};
    const rows = habits.map((h) => `<tr><td>${esc(h.title)}${h.template ? ` <span class="pill tag">template</span>` : ""}${(h.count_mode || "tick") === "amount" ? ` <span class="pill tag">amount</span>` : ""}</td><td>${esc(h.stat)}</td><td>${(h.count_mode || "tick") === "amount" ? `${h.target || 0} ${esc(h.unit || "")}/wk` : `${h.week_aim}/wk`}</td><td>${h.template && !jsonList(h.assigned_to).length ? "nobody yet" : esc(assignedNames(h))}</td>
      <td><div class="actions"><button class="small" data-act="edit" data-kind="habit" data-id="${h.id}">Edit</button><button class="small danger" data-act="habit-delete" data-id="${h.id}">Delete</button></div></td></tr>`).join("");
    const trophyOn = editing.id ? !!editing.trophy_enabled : true;
    const countMode = editing.count_mode || "tick";
    const unit = editing.unit || "minutes";
    const unitChoices = HABIT_UNITS.includes(unit) ? HABIT_UNITS : [unit, ...HABIT_UNITS];
    return panel("Habits", PILLS[4], "~/gm/habits.txt", `
      <form class="form" data-form="habit" data-count="${countMode}">
        <h4>${editing.id ? "Edit habit" : "Add a habit"}</h4>
        <input type="hidden" name="id" value="${editing.id || ""}">
        <div class="form-row"><label>Title</label><input name="title" required value="${esc(editing.title || "")}" placeholder="Brush teeth"></div>
        <div class="form-row"><label>Stat</label><select name="stat">${options(STATS.map((s) => [s, `${s}: ${STAT_NAMES[s]}`]), editing.stat || "CON")}</select></div>
        <div class="form-row"><label>Counts</label><select name="count_mode">${options([["tick", "Days done (tick once a day)"], ["amount", "An amount (minutes, pages...)"]], countMode)}</select></div>
        <div class="form-row only-tick"><label>Weekly goal</label><input type="number" name="week_aim" min="1" max="7" value="${editing.week_aim || 5}"><span>days a week</span></div>
        <div class="form-row"><label>Difficulty</label><select name="diff">${options(["easy", "medium", "hard"].map((k) => [k, k]), editing.diff || "easy")}</select><span class="muted small-text">sets the wait before a player's next pick, not the XP</span></div>
        <div class="form-row only-amount"><label>Measured in</label><select name="unit">${options(unitChoices.map((u) => [u, u]), unit)}</select></div>
        <div class="form-row only-amount"><label>Weekly goal</label><input type="number" name="target" min="1" value="${editing.target || 150}"><span class="habit-unit-label">${esc(unit)} a week</span></div>
        <div class="form-row"><label>Trophy</label><label><input type="checkbox" name="trophy_enabled" ${trophyOn ? "checked" : ""}> award a trophy item</label></div>
        <div class="form-row"><label>Trophy item</label><select name="trophy_item">${trophyOptions(editing.trophy_item || "")}</select></div>
        <p class="muted small-text" style="margin:-.25rem 0 .5rem">It starts as leather and upgrades to iron, golden, crystal and flame as the weeks add up. Upload your own in the Item library.</p>
        ${partySelect("party_id", editing.party_id, true)}
        <div class="form-row"><label>Template</label><label><input type="checkbox" name="template" ${editing.template ? "checked" : ""}> keep unassigned, on the "Pick a new habit" list</label></div>
        <fieldset><legend>For (none ticked = everyone, unless it's a template)</legend>${playerChecks("assigned_to", jsonList(editing.assigned_to))}</fieldset>
        <div class="actions"><button class="primary" type="submit">Save habit</button>${editing.id ? `<button type="button" class="small ghost" data-act="edit" data-kind="habit" data-id="">Cancel</button>` : ""}</div>
      </form>
      ${habits.length ? `<div class="table-wrap" style="margin-top:1rem"><table><thead><tr><th>Habit</th><th>Stat</th><th>Aim</th><th>For</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>` : ""}`);
  }

  // Trophy menu: the stat's default, the built-in pictures, then official and private designs.
  function trophyOptions(current) {
    const built = (state.payload.trophy_choices || []).map((t) => `<option value="${esc(t.key)}" ${t.key === current ? "selected" : ""}>${esc(t.name)}</option>`).join("");
    const all = state.payload.custom_items || [];
    const opt = (c) => `<option value="${esc(c.key)}" ${c.key === current ? "selected" : ""}>${esc(c.name)}</option>`;
    const official = all.filter((c) => c.official).map(opt).join("");
    const mine = all.filter((c) => !c.official).map(opt).join("");
    return `<option value="" ${!current ? "selected" : ""}>Default for the habit's stat</option>
      <optgroup label="Built-in">${built}</optgroup>${official ? `<optgroup label="Official designs">${official}</optgroup>` : ""}${mine ? `<optgroup label="Your designs">${mine}</optgroup>` : ""}`;
  }

  // Wearable gear: official and private designs first, then the built-in catalog.
  function gearOptions(current) {
    const all = state.payload.custom_items || [];
    const catalog = (state.payload.catalog || []).filter((c) => c.slot !== "pet" && !c.trophy);
    const opt = (c) => `<option value="${esc(c.key)}" ${c.key === current ? "selected" : ""}>${esc(c.name)} (${esc(c.rarity)})</option>`;
    const official = all.filter((c) => c.official).map(opt).join("");
    const mine = all.filter((c) => !c.official).map(opt).join("");
    return (official ? `<optgroup label="Official designs">${official}</optgroup>` : "")
      + (mine ? `<optgroup label="Your designs">${mine}</optgroup>` : "")
      + `<optgroup label="Built-in">${catalog.map(opt).join("")}</optgroup>`;
  }

  const ITEM_SLOTS = [["head", "Head"], ["body", "Body"], ["weapon", "Weapon (right hand)"], ["offhand", "Off-hand (left hand)"], ["back", "Back"], ["feet", "Feet"], ["gloves", "Gloves"]];
  const RARITIES = ["common", "uncommon", "rare", "epic", "legendary"];

  // ------------------------------------------------------------------ gear forge

  const FORGE_PAINTS = [["m", "Main"], ["l", "Light"], ["d", "Dark"], ["a", "Accent"], ["b", "Light accent"], ["e", "Dark accent"], ["k", "Ink"], ["w", "White"]];

  function forgeState() {
    const items = state.payload.custom_items || [];
    const editing = items.find((i) => i.id === state.edit.item);
    const f = state.forge;
    if (!f || (editing && f.id !== editing.id) || (!editing && f.id)) {
      flushDrafts();
      state.forge = withDraft("forge", newForge(editing));
    }
    return state.forge;
  }
  function newForge(editing) {
    return {
      id: editing ? editing.id : null,
      name: editing ? editing.name : "", slot: editing ? editing.slot : "head", rarity: editing ? editing.rarity : "common",
      color: editing ? editing.color : "#a7b1bb", accent: editing ? editing.accent : "#f9c076",
      px: new Map(((editing && editing.pixels) || []).map(([x, y, p]) => [`${x},${y}`, p])),
      paint: "m", mirror: true,
    };
  }
  function forgePixels(f) { return [...f.px].map(([k, p]) => { const [x, y] = k.split(",").map(Number); return [x, y, p]; }); }
  function forgeItem(f) { return { slot: f.slot, pixels: forgePixels(f), color: f.color, accent: f.accent, shape: "custom", equipped: 1 }; }

  // What gear is drawn on: a plain mannequin, or the player's own hero. Short races
  // show as a human, because forged gear is drawn at human height.
  function forgeGhost() {
    if (!HH.avatarSvg) return "";
    if (state.forgeModel !== "hero") return HH.mannequinSvg();
    const look = { ...(state.me.look || {}) }, custom = HH.customLooks && HH.customLooks.race[look.race];
    if (look.race === "halfling" || (custom && custom.short)) look.race = "human";
    return HH.avatarSvg(look, { color: heroColor(state.me) });
  }
  function forgeModelSwitch() {
    const cur = state.forgeModel === "hero" ? "hero" : "mannequin";
    return `<div class="model-switch" role="group" aria-label="Draw on"><span>Draw on</span>${[["mannequin", "Mannequin"], ["hero", "My hero"]].map(([k, label]) =>
      `<button type="button" class="small ${k === cur ? "primary" : ""}" data-act="forge-model" data-model="${k}" aria-pressed="${k === cur}">${label}</button>`).join("")}</div>`;
  }
  function forgeLayer(f) {
    const pal = HH.forgePalette ? HH.forgePalette(f.color, f.accent) : {};
    return pixelPaths(f.px, pal);
  }
  function forgePreviews(f) {
    if (!HH.avatarSvg) return "";
    const item = forgeItem(f);
    const looks = [
      [state.me.look, "Your hero"],
      [{ ...(state.me.look || {}), race: "halfling" }, "Halfling"],
      [{ ...(state.me.look || {}), race: "catfolk", body: state.me.look && state.me.look.body === "f" ? "m" : "f" }, "Cat-folk"],
    ];
    return looks.map(([look, label]) => `<figure>${HH.avatarSvg(look, { gear: [item], color: heroColor(state.me), label })}<figcaption>${esc(label)}</figcaption></figure>`).join("");
  }
  const forgeMini = (f) => HH.avatarSvg(state.me.look, { gear: [forgeItem(f)], color: heroColor(state.me), label: "Preview" });
  function refreshForge() {
    const layer = document.getElementById("forge-px");
    if (layer) layer.innerHTML = forgeLayer(state.forge);
    previewSoon("forge");
    markDraft("forge");
  }

  // Ready-made weapon shapes to start a drawing from (templates.js).
  function templatePicker(f) {
    const list = HH.WEAPON_TEMPLATES || [];
    if (!list.length || !HH.itemSvg) return "";
    return `<details class="template-picker" ${f.slot === "weapon" || !f.px.size ? "open" : ""}><summary>Start from a weapon template</summary>
      <div class="template-grid">${list.map((t) => `<button type="button" class="template-btn" data-act="forge-template" data-key="${esc(t.key)}"><span class="icon">${HH.itemSvg({ slot: t.slot, pixels: t.pixels, color: f.color, accent: f.accent })}</span><span>${esc(t.name)}</span></button>`).join("")}</div>
      <p class="muted small-text">Pick a shape, then redraw it any way you like. It replaces the drawing you have open, and Undo brings the old one back.</p>
    </details>`;
  }
  function applyTemplate(key) {
    const t = (HH.WEAPON_TEMPLATES || []).find((x) => x.key === key), f = state.forge;
    if (!t || !f) return;
    remember("forge");
    f.px = new Map(t.pixels.map(([x, y, p]) => [`${x},${y}`, p]));
    f.slot = t.slot;
    f.remix = null;
    f.mirror = false; // weapons sit in one hand, so mirroring would draw a second one
    markDraft("forge");
    openStudio();
  }

  // ------------------------------------------------------------------ furniture forge (canvases sized per slot)
  // Canvas sizes follow docs/ROOM-ART-RULES.md: 1 tile = 16 px, canvas = footprint + overhang.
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
  const FURN_SLOTS = Object.keys(FURN_TYPES).map((k) => [k, FURN_TYPES[k].label]);
  const FURN_PRICES = { common: 20, uncommon: 40, rare: 80, epic: 150, legendary: 300 };

  function furnDims(f) {
    const t = FURN_TYPES[f && f.slot] || { fw: 1, fh: 1, overhang: 0 };
    return { fw: t.fw, fh: t.fh, overhang: t.overhang, cw: t.fw * 16, ch: t.fh * 16 + t.overhang };
  }

  const furnLabel = (f) => (FURN_TYPES[f.slot] || { label: "Furniture" }).label;

  function furnState() {
    const items = state.payload.furniture || [];
    const editing = items.find((i) => i.id === state.edit.furniture);
    const f = state.furn;
    if (!f || (editing && f.id !== editing.id) || (!editing && f.id)) {
      flushDrafts();
      state.furn = withDraft("furn", newFurn(editing));
    }
    return state.furn;
  }
  function newFurn(editing) {
    const slot = editing && FURN_TYPES[editing.slot] ? editing.slot : "bed";
    return {
      id: editing ? editing.id : null,
      name: editing ? editing.name : "", slot,
      rarity: editing ? editing.rarity : "common", price: editing ? String(editing.price) : "",
      color: editing ? editing.color : "#8f5a2f", accent: editing ? editing.accent : "#f9c076",
      px: new Map(((editing && editing.pixels) || []).map(([x, y, p]) => [`${x},${y}`, p])),
      paint: "m", mirror: true,
    };
  }
  function furnLayer(f) {
    const pal = HH.forgePalette ? HH.forgePalette(f.color, f.accent) : {};
    return pixelPaths(f.px, pal);
  }
  function furnPreview(f) { return { name: f.name || "Furniture", pixels: forgePixels(f), color: f.color, accent: f.accent, slot: f.slot }; }
  function furnBackdrop(f) {
    const m = furnDims(f), cw = m.cw, ch = m.ch, top = m.overhang;
    let out = `<defs>
      <pattern id="furn-overhatch" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <rect width="4" height="4" fill="rgba(249,192,118,.30)"/>
        <rect width="2" height="4" fill="rgba(249,145,118,.35)"/>
      </pattern>
    </defs>`;
    out += `<rect x="0" y="${top}" width="${cw}" height="${ch - top}" fill="rgba(118,233,249,.10)" stroke="#3b9fb5" stroke-width="0.4" stroke-dasharray="1.5 1"/>`;
    if (top > 0) {
      out += `<rect x="0" y="0" width="${cw}" height="${top}" fill="url(#furn-overhatch)" stroke="#f99176" stroke-width="0.4" stroke-dasharray="1.5 1"/>`;
    }
    return out;
  }
  const furnMini = (f) => (HH.furnIcon ? HH.furnIcon(furnPreview(f)) : "");
  function refreshFurn() {
    const layer = document.getElementById("furn-px");
    if (layer) layer.innerHTML = furnLayer(state.furn);
    previewSoon("furn");
    markDraft("furn");
  }

  function gmFurniture() {
    const items = state.payload.furniture || [];
    const f = furnState();
    const m = furnDims(f);
    const pal = HH.forgePalette ? HH.forgePalette(f.color, f.accent) : {};
    const tile = (i, isOfficial) => `
      <div class="item-tile rarity-${esc(i.rarity)}">
        <div class="icon">${HH.furnIcon ? HH.furnIcon(i) : ""}</div>
        <div class="nm">${esc(i.name)}</div>
        <div class="rar">${esc((FURN_SLOTS.find((s) => s[0] === i.slot) || [0, i.slot])[1])} · ${esc(i.rarity)} · ${i.price} g${isOfficial ? ` · by ${esc(i.artist || "Unknown artist")}` : ""}</div>
        ${isOfficial
          ? `${remixCredit(i)}<div class="actions">${remixButton(i, "furniture")}</div>`
          : remixCredit(i) + designActions(i, "furniture")}
      </div>`;
    const official = items.filter((i) => i.official);
    const mine = items.filter((i) => !i.official);
    const list = mine.length ? `<div class="item-grid">${mine.map((i) => tile(i, false)).join("")}</div>` : `<p class="empty">Nothing forged yet.</p>`;
    const officialList = official.length ? `<div class="item-grid">${official.map((i) => tile(i, true)).join("")}</div>` : `<p class="empty">No official furniture yet.</p>`;
    if (inStudio()) {
      return studio("furn", "furniture", {
        w: m.cw, h: m.ch, mini: furnMini(f),
        more: `<p class="small-text">${`Canvas ${m.cw} x ${m.ch} px (${m.fw} x ${m.fh} tile footprint${m.overhang ? ` + ${m.overhang} px overhang` : ", no overhang"}). Cyan outline marks the footprint area${m.overhang ? "; the orange hatched band is the overhang above it" : ""}.`}</p>`,
        paints: FORGE_PAINTS.map(([p, label]) => [p, label, pal[p]]),
        canvas: `${furnBackdrop(f)}<g id="furn-px">${furnLayer(f)}</g>`,
        colorFields: `<div class="studio-colors"><label>Main <input type="color" name="color" value="${esc(f.color)}"></label><label>Accent <input type="color" name="accent" value="${esc(f.accent)}"></label></div>`,
        settings: `
          <div class="form-row"><label>Name</label><input name="name" required maxlength="40" value="${esc(f.name)}" placeholder="Bookshelf"></div>
          <div class="form-row"><label>Rarity</label><select name="rarity">${options(RARITIES, f.rarity)}</select></div>
          ${state.me.is_gm ? `<div class="form-row"><label>Price</label><input type="number" name="price" min="0" value="${esc(f.price)}" placeholder="${FURN_PRICES[f.rarity] || 20}"> <span>gold</span></div>` : ""}`,
        title: "New furniture", finishTitle: `Finish your ${furnLabel(f).toLowerCase()}`,
        previews: `<div class="furn-preview">${furnMini(f)}</div>`,
        note: "It goes to the Furniture shop, ready for any room.",
        save: f.id ? "Save furniture" : "Add furniture",
      });
    }
    return panel("Workshop", PILLS[7], "", `${workshopTabs()}
      ${launcher("furn", "furniture", {
        title: "New furniture", hint: "Pick what you're making, then draw it.",
        pic: f.px.size ? furnMini(f) : icon("pen"),
        fields: `<div class="form-row"><label>Goes in</label><select name="slot">${options(FURN_SLOTS, f.slot)}</select></div>`,
      })}
      <h4 style="margin-top:1.5rem">${state.me.is_gm ? "Your furniture" : "Party furniture"}</h4>
      ${list}
      <h4 style="margin-top:1.5rem">Official designs</h4>
      ${officialList}`);
  }

  function gmItems() {
    const items = state.payload.custom_items || [];
    const f = forgeState();
    const pal = HH.forgePalette ? HH.forgePalette(f.color, f.accent) : {};
    const everyItem = items.map((c) => [c.key, `${c.name} (${c.official ? "official" : "forged"})`])
      .concat((state.payload.catalog || []).filter((c) => c.slot !== "pet").map((c) => [c.key, c.name]));
    const official = items.filter((i) => i.official);
    const mine = items.filter((i) => !i.official);
    const tile = (i, isOfficial) => `
      <div class="item-tile rarity-${esc(i.rarity)}">
        <div class="icon">${HH.itemSvg ? HH.itemSvg(i) : ""}</div>
        <div class="nm">${esc(i.name)}</div>
        <div class="rar">${esc(i.rarity)} · ${esc((ITEM_SLOTS.find((s) => s[0] === i.slot) || [0, i.slot])[1].split(" (")[0])}${isOfficial ? ` · by ${esc(i.artist || "Unknown artist")}` : ""}</div>
        ${isOfficial
          ? `${remixCredit(i)}<div class="actions">${remixButton(i, "item")}</div>`
          : remixCredit(i) + addButton(i) + designActions(i, "item")}
      </div>`;
    const list = mine.length ? `<div class="item-grid">${mine.map((i) => tile(i, false)).join("")}</div>` : `<p class="empty">Nothing forged yet.</p>`;
    const officialList = official.length ? `<div class="item-grid">${official.map((i) => tile(i, true)).join("")}</div>` : `<p class="empty">No official designs loaded yet.</p>`;
    if (inStudio()) {
      return studio("forge", "item", {
        paints: FORGE_PAINTS.map(([p, label]) => [p, label, pal[p]]),
        more: forgeModelSwitch(), mini: forgeMini(f),
        canvas: `<g opacity=".35">${placed(forgeGhost())}</g><g id="forge-px">${forgeLayer(f)}</g>`,
        colorFields: `<div class="studio-colors"><label>Main <input type="color" name="color" value="${esc(f.color)}"></label><label>Accent <input type="color" name="accent" value="${esc(f.accent)}"></label></div>`,
        settings: `
          <div class="form-row"><label>Name</label><input name="name" required maxlength="40" value="${esc(f.name)}" placeholder="Dumbbell"></div>
          <div class="form-row"><label>Worn on</label><select name="slot">${options(ITEM_SLOTS, f.slot)}</select></div>
          <div class="form-row"><label>Rarity</label><select name="rarity">${options(RARITIES, f.rarity)}</select></div>`,
        title: "New gear", finishTitle: "Finish your gear",
        previews: `<div class="forge-previews">${forgePreviews(f)}</div>`,
        note: "Worn gear gets an ink outline and fits every race. As a trophy, Main turns into leather, iron, gold, crystal or flame as the weeks add up.",
        save: f.id ? "Save gear" : "Forge it",
      });
    }
    return panel("Workshop", PILLS[7], "~/gm/workshop.txt", `${workshopTabs()}
      ${launcher("forge", "item", {
        title: "New gear", hint: "Draw hats, armor, weapons and more for any hero to wear.",
        pic: f.px.size ? HH.itemSvg(forgeItem(f)) : icon("pen"),
      })}
      ${templatePicker(f)}
      <h4 style="margin-top:1.5rem">${state.me.is_gm ? "Your gear" : "Party gear"}</h4>
      ${list}
      <h4 style="margin-top:1.5rem">Official designs</h4>
      ${officialList}
      ${state.me.is_gm ? `<h4 style="margin-top:1.25rem">Give an item</h4>
      <form class="form" data-form="give">
        <div class="form-row"><label>Item</label><select name="item_key">${options(everyItem)}</select></div>
        <div class="form-row"><label>To</label><select name="player_id">${options((state.payload.players || []).map((p) => [p.id, p.name]))}</select></div>
        <div class="actions"><button class="primary" type="submit">Give it</button></div>
      </form>` : ""}`);
  }

  // The drawing studio fills the screen: tools and colors sit under the thumb on
  // phones and down the sides on tablets and computers. Name and save come after Done.
  const ICONS = {
    undo: `<path d="M9 14 4 9l5-5"/><path d="M4 9h14v11"/>`,
    redo: `<path d="m15 14 5-5-5-5"/><path d="M20 9H6v11"/>`,
    pen: `<path d="M16.5 3.5l4 4L8 20H4v-4z"/><path d="M14 6l4 4"/>`,
    erase: `<path d="M7.5 20l-4-4a1.5 1.5 0 0 1 0-2.1L13.4 4a1.5 1.5 0 0 1 2.1 0l4.6 4.6a1.5 1.5 0 0 1 0 2.1L11 20z"/><path d="M8.5 9.5l6 6"/><path d="M11 20h9"/>`,
    fill: `<path d="M10 3l8.5 8.5-6.5 6.5a2 2 0 0 1-2.8 0L3.5 12.3a2 2 0 0 1 0-2.8z"/><path d="M3.8 11h13.7"/><path d="M20.5 15.5s-1.8 2.2-1.8 3.4a1.8 1.8 0 0 0 3.6 0c0-1.2-1.8-3.4-1.8-3.4z"/>`,
    line: `<path d="M5 19L19 5"/><circle cx="5" cy="19" r="1.4" fill="currentColor"/><circle cx="19" cy="5" r="1.4" fill="currentColor"/>`,
    box: `<rect x="4" y="5" width="16" height="14" rx="1"/>`,
    oval: `<ellipse cx="12" cy="12" rx="8.5" ry="7"/>`,
    pick: `<path d="M11 8l5 5"/><path d="M13.8 7.2l2.7-2.7a2.1 2.1 0 0 1 3 3l-2.7 2.7"/><path d="M12.5 9.5L6 16l-1 3 3-1 6.5-6.5"/>`,
    shapes: `<path d="M4 14L14 4"/><rect x="10" y="11" width="10" height="9"/>`,
    move: `<path d="M12 3v18M3 12h18M9 6l3-3 3 3M9 18l3 3 3-3M6 9l-3 3 3 3M18 9l3 3-3 3"/>`,
    shade: `<circle cx="12" cy="12" r="8.5"/><path d="M12 3.5a8.5 8.5 0 0 1 0 17z" fill="currentColor"/>`,
    more: `<circle cx="5" cy="12" r="1.5"/><circle cx="12" cy="12" r="1.5"/><circle cx="19" cy="12" r="1.5"/>`,
    mirror: `<path d="M12 3v18" stroke-dasharray="2 2.5"/><path d="M9.5 6 3.5 18h6z"/><path d="M14.5 6l6 12h-6z"/>`,
    filled: `<rect x="4" y="5" width="16" height="14" rx="1" fill="currentColor" fill-opacity=".45"/>`,
    grid: `<rect x="4" y="4" width="16" height="16" rx="1"/><path d="M9.3 4v16M14.7 4v16M4 9.3h16M4 14.7h16"/>`,
    clear: `<path d="M4 7h16"/><path d="M9 7V4.5h6V7"/><path d="M6 7l1 13h10l1-13"/>`,
  };
  const icon = (n) => `<svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[n] || ""}</svg>`;

  function studio(ed, form, o) {
    const st = EDITORS[ed].st(), tool = st.tool || "pen";
    const shape = SHAPE_TOOLS.includes(tool);
    const tbtn = (act, name, label, title, on, extra) => `<button type="button" class="tool-btn ${on ? "on" : ""}" data-act="${act}" data-ed="${ed}" ${extra || ""} title="${esc(title)}" aria-label="${esc(title)}"${on == null ? "" : ` aria-pressed="${!!on}"`}>${icon(name)}<span>${esc(label)}</span></button>`;
    const tool1 = (t, label, title) => tbtn("draw-tool", t, label, title, t === tool, `data-tool="${t}"`);
    const toggle = (opt, label, title, on) => tbtn("draw-toggle", opt, label, title, on, `data-opt="${opt}"`);
    const pref = (key, label, on, cls) => `<button type="button" class="small pref ${cls || ""} ${on ? "primary" : ""}" data-act="studio-pref" data-pref="${key}" aria-pressed="${on}">${label}</button>`;
    const mirror = () => toggle("mirror", "Mirror", "Mirror left and right (M)", !!st.mirror);
    const grid = () => toggle("grid", "Grid", "Grid (G)", st.grid !== false);
    return `<form class="form studio ${localStorage.getItem(LEFTY_KEY) ? "lefty" : ""} ${finePoint() ? "fine" : ""}" data-using="${tool}" data-form="${form}" data-ed="${ed}" role="dialog" aria-modal="true" aria-label="Drawing studio">
      <header class="studio-head">
        <button type="button" class="studio-x" data-act="studio-close" title="Close. Your drawing is kept." aria-label="Close the studio">✕</button>
        <b class="studio-name">${esc(st.name || o.title)}</b>
        <span class="studio-draft" id="studio-draft" role="status">${st.draft ? "Draft saved" : ""}</span>
        <button type="button" class="primary" data-act="studio-done">Done</button>
      </header>
      <aside class="studio-tools" aria-label="Tools">
        <div class="tools-undo">${tbtn("draw-undo", "undo", "Undo", "Undo (Ctrl+Z)")}${tbtn("draw-redo", "redo", "Redo", "Redo (Ctrl+Y)")}</div>
        <div class="tools-main">
          ${tool1("pen", "Pencil", "Pencil (B)")}${tool1("erase", "Eraser", "Eraser (E)")}${tool1("fill", "Fill", "Fill (F)")}
          ${tbtn("studio-pop", shape ? tool : "shapes", "Shapes", "Lines, boxes and ovals", shape, 'data-pop="shapes"')}
          ${tool1("move", "Move", "Move part of the drawing (V)")}
          <div class="wide-only">${tool1("shade", "Shade", "Shade: darker or lighter (S)")}${tool1("pick", "Dropper", "Dropper (I)")}${mirror()}${grid()}</div>
          ${tbtn("studio-pop", "more", "More", "More tools and settings", null, 'data-pop="more"')}
        </div>
      </aside>
      <div class="studio-stage">
        <svg id="${ed}-canvas" class="pixel-canvas ${st.grid === false ? "no-grid" : ""} ${st.mirror ? "" : "no-mirror"}" preserveAspectRatio="none" shape-rendering="crispEdges" xmlns="http://www.w3.org/2000/svg" aria-label="Drawing canvas">
          <rect class="canvas-paper" x="0" y="0" width="${o.w || 34}" height="${o.h || 42}"/>
          ${o.canvas}
          <path class="forge-grid" d="${gridPath(o.w || 34, o.h || 42)}"/>
          <path class="mirror-line" d="M${(o.w || 34) / 2} 0V${o.h || 42}"/>
          <rect class="canvas-edge" x="0" y="0" width="${o.w || 34}" height="${o.h || 42}"/>
          <rect class="canvas-hover" id="studio-hover" width="1" height="1" visibility="hidden"/>
          <rect class="canvas-sel" id="studio-sel" visibility="hidden"/>
          <g class="canvas-cross" id="studio-cross"><path class="halo" d="M0 0h1v1h-1zM.5 -2.5V-.5M.5 1.5V3.5M-2.5 .5H-.5M1.5 .5H3.5"/><path d="M0 0h1v1h-1zM.5 -2.5V-.5M.5 1.5V3.5M-2.5 .5H-.5M1.5 .5H3.5"/></g>
        </svg>
        <button type="button" class="studio-mini" data-act="studio-mini" title="Shrink or grow the preview" aria-label="Preview. Tap to shrink or grow.">${o.mini}</button>
        <div class="studio-zoom" role="group" aria-label="Zoom">
          <button type="button" data-act="studio-zoom" data-dir="out" aria-label="Zoom out">−</button><button type="button" data-act="studio-zoom" data-dir="fit" id="studio-zoom-label" title="Fit the whole drawing">Fit</button><button type="button" data-act="studio-zoom" data-dir="in" aria-label="Zoom in">+</button>
        </div>
        <div class="sel-bar move-bar" role="group" aria-label="Move a piece">
          <span class="sel-hint">Drag a box around a part, or tap it.</span><button type="button" class="sel-hint" data-act="sel-all">Select all</button>
          <button type="button" class="sel-act" data-act="sel-flip">Flip</button><button type="button" class="sel-act" data-act="sel-copy">Copy</button><button type="button" class="sel-act" data-act="sel-delete">Delete</button><button type="button" class="sel-act primary" data-act="sel-place">Place</button>
        </div>
        <div class="sel-bar shade-bar" role="group" aria-label="Shade">${[["dark", "Darker"], ["light", "Lighter"]].map(([w, l]) => `<button type="button" class="${(st.shadeWay || "dark") === w ? "primary" : ""}" data-act="shade-way" data-way="${w}" aria-pressed="${(st.shadeWay || "dark") === w}">${l}</button>`).join("")}</div>
        <button type="button" class="fine-draw ${o.corner ? "raised" : ""}" id="fine-draw">${fineLabel(tool)}</button>
        ${o.corner ? `<div class="studio-corner">${o.corner}</div>` : ""}
        <div class="studio-popup" data-popup="shapes" hidden>
          <div class="pop-tools">${tool1("line", "Line", "Line (L)")}${tool1("box", "Box", "Box (R)")}${tool1("oval", "Oval", "Oval (O)")}${toggle("filled", "Filled", "Filled boxes and ovals", !!st.filled)}</div>
          <p class="small-text keys-only">Hold Shift for straight lines and even shapes.</p>
        </div>
        <div class="studio-popup" data-popup="more" hidden>
          <div class="pop-tools">${tool1("pick", "Dropper", "Dropper (I)")}${mirror()}${grid()}${tbtn(`${ed}-clear`, "clear", "Clear", "Clear the drawing")}</div>
          ${o.more || ""}
          <div class="pop-prefs">${pref("fine", "Fine point", finePoint())}${pref("finger", "Draw with finger", fingerDraws())}${pref("lefty", "Tools on the right", !!localStorage.getItem(LEFTY_KEY), "wide-only")}</div>
          <p class="small-text fine-help">Fine point: slide a finger anywhere to steer the crosshair, then tap or hold the round button.</p>
          <p class="small-text">Pause at the end of a line to straighten it. Two fingers zoom and slide. Tap with two fingers to undo, three to redo.</p>
        </div>
        ${o.colorFields ? `<div class="studio-popup right" data-popup="colors" hidden>${o.colorFields}</div>` : ""}
      </div>
      <aside class="studio-side" aria-label="Colors">
        <div class="palette ${o.paints.length > 6 ? "many" : ""}">${o.paints.map(([p, label, color]) => `<button type="button" class="pal ${st.paint === p && !["erase", "shade"].includes(tool) ? "on" : ""}" data-act="${ed}-paint" data-paint="${p}" title="${esc(label)}"><span class="chip" style="background:${color}"></span><span>${esc(label)}</span></button>`).join("")}
          ${o.colorFields ? `<button type="button" class="pal pal-edit" data-act="studio-pop" data-pop="colors" title="Change the colors"><span class="chip"></span><span>Change</span></button>` : ""}
          <button type="button" class="pal pal-shade ${tool === "shade" ? "on" : ""}" data-act="draw-tool" data-ed="${ed}" data-tool="shade" aria-pressed="${tool === "shade"}" title="Shade: darker or lighter">${icon("shade")}<span>Shade</span></button></div>
        <div class="studio-looks">${o.previews}</div>
      </aside>
      <section class="studio-finish" aria-label="Finish">
        <div class="finish-card">
          <h4>${esc(o.finishTitle)}</h4>
          ${o.previews}
          ${o.settings}
          <p class="muted small-text">${esc(o.note)}</p>
          <div class="actions"><button class="primary" type="submit">${esc(o.save)}</button><button type="button" class="ghost" data-act="studio-back">Back to drawing</button></div>
        </div>
      </section>
    </form>`;
  }

  // What the Workshop page shows for the drawing on the table: a picture and a way in.
  function launcher(ed, form, o) {
    const s = EDITORS[ed].st(), drawn = EDITORS[ed].layers.some((k) => s[k].size);
    const label = drawn ? (s.id && !s.draft ? "Open in the studio" : "Keep drawing") : "Start drawing";
    return `<div class="studio-launch" data-form="${form}">
      <button type="button" class="launch-pic" data-act="studio-open" aria-label="${label}">${o.pic}</button>
      <div class="launch-text">
        <h4>${esc(s.id ? `Editing ${s.name}` : s.name || o.title)}</h4>
        <p class="muted small-text">${s.draft ? "Not finished yet. Your drawing is kept on this device until you save it." : esc(o.hint)}</p>
        ${o.fields || ""}
        <div class="actions"><button type="button" class="primary" data-act="studio-open">${label}</button>${s.draft || s.id ? `<button type="button" class="small ghost" data-act="studio-discard" data-ed="${ed}">${s.draft ? (s.id ? "Undo my changes" : "Throw away") : "Cancel"}</button>` : ""}</div>
      </div>
    </div>`;
  }

  // ---- opening and closing. The studio is a history entry, so a phone's Back
  // button or edge swipe closes it instead of leaving the app.
  const STUDIO_KEY = "habit_hero_studio", FINGER_KEY = "habit_hero_finger_draw", LEFTY_KEY = "habit_hero_lefty", PEN_KEY = "habit_hero_pen_seen", FINE_KEY = "habit_hero_fine_point";
  // The round button does whatever the current tool does, so it says so.
  const fineLabel = (tool) => { const l = { erase: "Erase", fill: "Fill", pick: "Pick", move: "Grab", shade: "Shade" }[tool]; return `${icon(l ? tool : "pen")}<span>${l || "Draw"}</span>`; };
  const finePoint = () => !!localStorage.getItem(FINE_KEY);
  const SHAPE_TOOLS = ["line", "box", "oval"];
  const edNow = () => (state.workshop === "look" ? "model" : state.workshop === "furniture" ? "furn" : "forge");
  const inStudio = () => state.tab === "workshop" && !!state.studioOpen;
  let pageScroll = 0;
  function openStudio() {
    if (!inStudio()) pageScroll = window.scrollY;
    state.studioOpen = true;
    const ed = edNow();
    try { sessionStorage.setItem(STUDIO_KEY, JSON.stringify({ workshop: state.workshop || "gear", id: EDITORS[ed].st() ? EDITORS[ed].st().id : null })); } catch (e) { /* private mode */ }
    if (!(history.state && history.state.studio)) history.pushState({ studio: 1 }, "");
    render();
  }
  function leaveStudio() {
    state.studioOpen = false;
    try { sessionStorage.removeItem(STUDIO_KEY); } catch (e) { /* private mode */ }
    if (history.state && history.state.studio) history.back();
  }
  function closeStudio() {
    flushDrafts();
    leaveStudio();
    render();
    window.scrollTo(0, pageScroll);
  }
  window.addEventListener("popstate", () => { if (inStudio() && !(history.state && history.state.studio)) closeStudio(); });
  // Tablets drop pages they need the memory for: come back to the same drawing.
  function restoreStudio() {
    let was = null;
    try { was = JSON.parse(sessionStorage.getItem(STUDIO_KEY) || "null"); } catch (e) { /* ignore */ }
    if (!was || state.tab !== "workshop") return;
    state.workshop = was.workshop;
    const E = EDITORS[edNow()];
    if (was.id && !E.items().some((i) => i.id === was.id)) return;
    state.edit[E.form] = was.id || null;
    state.studioOpen = true;
    if (!(history.state && history.state.studio)) history.pushState({ studio: 1 }, "");
  }

  // ---- drafts: every change is kept on this device until the design is saved.
  let draftTimer = null, draftEd = null;
  const draftKey = (ed, id) => `habit_hero_draft_${state.me.id}_${ed}_${id || "new"}`;
  function withDraft(ed, s) {
    try {
      const d = JSON.parse(localStorage.getItem(draftKey(ed, s.id)) || "null");
      if (!d) return s;
      const E = EDITORS[ed];
      E.keep.forEach((k) => { if (d[k] !== undefined) s[k] = d[k]; });
      E.layers.forEach((k) => { if (Array.isArray(d[k])) s[k] = new Map(d[k]); });
      s.draft = true;
    } catch (e) { /* unreadable draft: start from the saved design */ }
    return s;
  }
  function markDraft(ed) {
    draftEd = ed;
    clearTimeout(draftTimer);
    draftTimer = setTimeout(flushDrafts, 400);
  }
  function flushDrafts() {
    clearTimeout(draftTimer);
    const ed = draftEd, s = ed && state[ed];
    draftEd = null;
    if (!s || !state.me) return;
    const E = EDITORS[ed], label = document.getElementById("studio-draft");
    if (!s.id && !s.name && !E.layers.some((k) => s[k].size)) { dropDraft(ed, null); s.draft = false; if (label) label.textContent = ""; return; }
    s.draft = true;
    const d = {};
    E.keep.forEach((k) => { d[k] = s[k]; });
    E.layers.forEach((k) => { d[k] = [...s[k]]; });
    let ok = true;
    try { localStorage.setItem(draftKey(ed, s.id), JSON.stringify(d)); } catch (e) { ok = false; }
    if (label) label.textContent = ok ? "Draft saved" : "Draft not saved";
  }
  function dropDraft(ed, id) {
    if (draftEd === ed) { clearTimeout(draftTimer); draftEd = null; }
    try { localStorage.removeItem(draftKey(ed, id)); } catch (e) { /* ignore */ }
  }
  function hasDraft(ed, id) { try { return !!localStorage.getItem(draftKey(ed, id)); } catch (e) { return false; } }
  // After a save: the draft has done its job.
  function finishDesign(ed, r) {
    dropDraft(ed, state[ed].id);
    state[ed] = null;
    state.edit[EDITORS[ed].form] = null;
    leaveStudio();
    return r;
  }
  window.addEventListener("pagehide", () => flushDrafts());
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flushDrafts(); });

  // ---- previews are slower to draw than the canvas, so they follow a moment later.
  let previewTimer = null;
  function previewSoon(ed) {
    if (previewTimer) return;
    previewTimer = setTimeout(() => { previewTimer = null; if (state[ed]) EDITORS[ed].preview(state[ed]); }, 120);
  }
  function fillPreviews(html) {
    document.querySelectorAll(".studio .forge-previews, .studio .furn-preview").forEach((el) => { if (el.offsetParent) el.innerHTML = html; });
  }
  function studioName(name) { const el = document.querySelector(".studio-name"); if (el && name) el.textContent = name; }
  function fillMini(html) { const el = document.querySelector(".studio-mini"); if (el) el.innerHTML = html; }

  // Same-colored squares are joined into one path per paint, which keeps big rugs quick.
  function pixelPaths(map, pal) {
    const d = {};
    map.forEach((p, k) => { const i = k.indexOf(","); d[p] = (d[p] || "") + `M${k.slice(0, i)} ${k.slice(i + 1)}h1v1h-1z`; });
    return Object.keys(d).map((p) => (pal[p] ? `<path d="${d[p]}" fill="${pal[p]}"/>` : "")).join("");
  }
  // The figure under the drawing needs its own size now that the canvas can zoom.
  function placed(svg) { return svg.replace("<svg", '<svg x="0" y="0" width="34" height="42"'); }

  // Everyone can draw in the Workshop. Game masters manage every design;
  // other players edit and delete only their own.
  function designActions(i, kind) {
    const me = state.me;
    if (!me.is_gm && i.created_by !== me.id) {
      const by = (state.payload.players || []).find((p) => p.id === i.created_by);
      return `<div class="actions">${by ? `<span class="pill tag">by ${esc(by.name)}</span>` : ""}${remixButton(i, kind)}</div>`;
    }
    return `<div class="actions"><button class="small" data-act="edit" data-kind="${kind}" data-id="${i.id}">${hasDraft(edOf(kind), i.id) ? "Keep drawing" : "Edit"}</button>${remixButton(i, kind)}${me.is_gm ? `<button class="small" data-act="submit-${kind}" data-id="${i.id}">Submit as official</button>` : ""}<button class="small danger" data-act="${kind}-delete" data-id="${i.id}">Delete</button></div>`;
  }

  // One free copy of your own gear, to wear. Breaking and swapping it is in the Inventory.
  function addButton(i) {
    const me = state.me;
    if (i.official || (!me.is_gm && i.created_by !== me.id)) return "";
    const owned = (state.payload.inventory || []).some((x) => x.player_id === me.id && x.item_key === i.key);
    return `<div class="actions"><button class="small ${owned ? "ghost" : "primary"}" data-act="item-add" data-key="${esc(i.key)}" ${owned ? "disabled" : ""}>${owned ? "In your inventory" : "Add to my inventory"}</button></div>`;
  }

  const remixButton = (i, kind) => `<button class="small" data-act="remix" data-kind="${kind}" data-id="${i.id}" title="Open a copy to change. The original stays as it is.">Remix</button>`;
  const remixCredit = (i) => (i.remix_of ? `<div class="rar">Remix of ${esc(i.remix_of)}</div>` : "");
  // Remix: a copy of any design opens in the studio as a new drawing.
  function remixDesign(kind, id) {
    const ed = edOf(kind), E = EDITORS[ed], src = E.items().find((i) => i.id === id), cur = state[ed];
    if (!src) return;
    flushDrafts();
    const busy = hasDraft(ed, null) || (cur && !cur.id && E.layers.some((k) => cur[k].size));
    if (busy && !confirm(`You have an unfinished new drawing here. Replace it with a remix of ${src.name}?`)) return;
    // "Cape" becomes "Cape remix", then "Cape remix 2".
    const [, base, again, n] = /^(.*?)( remix(?: (\d+))?)?$/.exec(src.name), end = again ? ` remix ${(+n || 1) + 1}` : " remix";
    const s = Object.assign(E.make(src), { id: null, remix: src.id, name: base.slice(0, (kind === "look" ? 30 : 40) - end.length).trim() + end });
    state.edit[E.form] = null;
    state[ed] = s;
    // Mirror starts on only if the design is the same on both sides.
    const [w] = edSize(ed);
    s.mirror = E.layers.every((k) => [...s[k]].every(([c, p]) => { const [x, y] = c.split(",").map(Number); return s[k].get(`${w - 1 - x},${y}`) === p; }));
    markDraft(ed);
    flushDrafts();
    openStudio();
  }

  function workshopTabs() {
    const cur = state.workshop === "look" ? "look" : state.workshop === "furniture" ? "furniture" : "gear";
    return `<div class="workshop-tabs" role="tablist">${[["gear", "Gear design"], ["look", "Character design"], ["furniture", "Furniture"]].map(([k, label]) =>
      `<button type="button" role="tab" aria-selected="${k === cur}" class="${k === cur ? "primary" : ""}" data-act="workshop" data-tab="${k}">${label}</button>`).join("")}</div>`;
  }
  // Drawing tools, undo and redo for either editor ("forge" or "model").
  function setTool(ed, tool) {
    const s = EDITORS[ed].st();
    if (tool === "pick" && s.tool !== "pick") s.lastTool = s.tool || "pen";
    s.tool = tool;
    if (tool !== "move") dropSel(ed);
    const form = document.querySelector(".studio");
    if (form) { form.dataset.using = tool; document.getElementById("fine-draw").innerHTML = fineLabel(tool); }
    document.querySelectorAll(`[data-act=draw-tool][data-ed=${ed}]`).forEach((b) => { b.classList.toggle("on", b.dataset.tool === tool); b.setAttribute("aria-pressed", b.dataset.tool === tool); });
    document.querySelectorAll(`[data-act=${ed}-paint]`).forEach((b) => b.classList.toggle("on", !["erase", "shade"].includes(tool) && b.dataset.paint === s.paint));
    const sb = document.querySelector('[data-act=studio-pop][data-pop=shapes]'), shape = SHAPE_TOOLS.includes(tool);
    if (sb) { sb.classList.toggle("on", shape); sb.setAttribute("aria-pressed", shape); sb.querySelector("svg").outerHTML = icon(shape ? tool : "shapes"); }
  }
  // The shading brush steps a square along its own color: dark, plain, light.
  // Ink and white have no shades, so they stay as they are.
  function shaded(p, way, mid) {
    const run = [`d${mid}l`, "eab"].find((r) => r.includes(p));
    return run ? run[Math.max(0, Math.min(2, run.indexOf(p) + (way === "light" ? 1 : -1)))] : p;
  }
  function setShade(ed, way) {
    EDITORS[ed].st().shadeWay = way;
    document.querySelectorAll("[data-act=shade-way]").forEach((b) => { b.classList.toggle("primary", b.dataset.way === way); b.setAttribute("aria-pressed", b.dataset.way === way); });
  }
  function toggleOpt(ed, opt) {
    const s = EDITORS[ed].st();
    s[opt] = opt === "grid" ? s.grid === false : !s[opt];
    const on = opt === "grid" ? s.grid !== false : s[opt];
    document.querySelectorAll(`[data-act=draw-toggle][data-ed=${ed}][data-opt=${opt}]`).forEach((b) => { b.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
    const c = document.getElementById(`${ed}-canvas`);
    if (c && opt !== "filled") c.classList.toggle(`no-${opt}`, !on);
  }

  // Shapes on the 34x42 grid (the same maths as the Pixels editor).
  function linePts(x0, y0, x1, y1) {
    const pts = [], dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
    let err = dx + dy;
    for (;;) {
      pts.push([x0, y0]);
      if (x0 === x1 && y0 === y1) break;
      const e2 = 2 * err;
      if (e2 >= dy) { err += dy; x0 += sx; }
      if (e2 <= dx) { err += dx; y0 += sy; }
    }
    return pts;
  }
  function boxPts(x0, y0, x1, y1, filled) {
    const pts = [], [ax, bx] = [Math.min(x0, x1), Math.max(x0, x1)], [ay, by] = [Math.min(y0, y1), Math.max(y0, y1)];
    for (let y = ay; y <= by; y++) for (let x = ax; x <= bx; x++) if (filled || x === ax || x === bx || y === ay || y === by) pts.push([x, y]);
    return pts;
  }
  function ovalPts(x0, y0, x1, y1, filled) {
    const [ax, bx] = [Math.min(x0, x1), Math.max(x0, x1)], [ay, by] = [Math.min(y0, y1), Math.max(y0, y1)];
    const cx = (ax + bx + 1) / 2, cy = (ay + by + 1) / 2, rx = (bx - ax + 1) / 2, ry = (by - ay + 1) / 2;
    const inside = (x, y) => ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1;
    const pts = [];
    for (let y = ay; y <= by; y++) for (let x = ax; x <= bx; x++) {
      if (!inside(x, y)) continue;
      if (filled || !inside(x - 1, y) || !inside(x + 1, y) || !inside(x, y - 1) || !inside(x, y + 1)) pts.push([x, y]);
    }
    return pts;
  }
  // Snap the end point: lines to 45 degrees, boxes and ovals to squares.
  function constrain(tool, [x0, y0], [x1, y1]) {
    const dx = x1 - x0, dy = y1 - y0;
    if (tool === "line") {
      const ax = Math.abs(dx), ay = Math.abs(dy);
      if (ax > 2 * ay) return [x1, y0];
      if (ay > 2 * ax) return [x0, y1];
      const d = Math.max(ax, ay);
      return [x0 + Math.sign(dx) * d, y0 + Math.sign(dy) * d];
    }
    const d = Math.max(Math.abs(dx), Math.abs(dy));
    return [x0 + (Math.sign(dx) || 1) * d, y0 + (Math.sign(dy) || 1) * d];
  }
  function floodPts(cells, x, y, w, h) {
    const gx = w || 34, gy = h || 42;
    const want = cells.get(`${x},${y}`), seen = new Set(), out = [], todo = [[x, y]];
    while (todo.length) {
      const [cx, cy] = todo.pop(), k = `${cx},${cy}`;
      if (cx < 0 || cy < 0 || cx >= gx || cy >= gy || seen.has(k) || cells.get(k) !== want) continue;
      seen.add(k); out.push([cx, cy]);
      todo.push([cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]);
    }
    return out;
  }

  const EDITORS = {
    forge: {
      form: "item", items: () => state.payload.custom_items || [], keep: ["name", "slot", "rarity", "color", "accent", "remix"], make: (d) => newForge(d),
      st: () => state.forge, layers: ["px"], cells: (f) => f.px, mid: () => "m", refresh: () => refreshForge(), w: 34, h: 42,
      preview: (f) => { fillMini(forgeMini(f)); fillPreviews(forgePreviews(f)); },
    },
    model: {
      form: "look", items: () => state.payload.custom_looks || [], keep: ["kind", "name", "skins", "accent", "short", "noEars", "remix"], make: (d) => newModel(d),
      st: () => state.model, layers: ["front", "back"], cells: (m) => m[m.layer], mid: (m) => (m.kind === "race" ? "s" : "h"), refresh: () => refreshModel(), w: 34, h: 42,
      preview: (m) => { fillMini(modelMini(m)); fillPreviews(modelPreviews(m)); },
    },
    furn: {
      form: "furniture", items: () => state.payload.furniture || [], keep: ["name", "slot", "rarity", "price", "color", "accent", "remix"], make: (d) => newFurn(d),
      st: () => state.furn, layers: ["px"], cells: (f) => f.px, mid: () => "m", refresh: () => refreshFurn(), w: () => furnDims(state.furn).cw, h: () => furnDims(state.furn).ch,
      preview: (f) => { fillMini(furnMini(f)); fillPreviews(furnMini(f)); },
    },
  };
  const edOf = (form) => Object.keys(EDITORS).find((k) => EDITORS[k].form === form);
  function snapshot(ed) { const E = EDITORS[ed], s = E.st(); return Object.fromEntries(E.layers.map((k) => [k, new Map(s[k])])); }
  function remember(ed) {
    const s = EDITORS[ed].st();
    s.undo = (s.undo || []).concat([snapshot(ed)]).slice(-100);
    s.redo = [];
  }
  function stepHistory(ed, back) {
    const E = EDITORS[ed], s = E.st();
    if (!s) return;
    const from = back ? (s.undo || []) : (s.redo || []), to = back ? "redo" : "undo";
    if (!from.length) return;
    s[to] = (s[to] || []).concat([snapshot(ed)]);
    const snap = from.pop();
    E.layers.forEach((k) => { s[k] = snap[k]; });
    dropSel(ed);
    E.refresh();
  }
  function setPaint(ed, paint) {
    const s = EDITORS[ed].st();
    s.paint = paint;
    if (!s.tool || ["erase", "pick", "move", "shade"].includes(s.tool)) s.tool = s.tool === "pick" ? s.lastTool || "pen" : "pen";
    setTool(ed, s.tool);
  }

  // ---- moving a piece. The layer is always "everything else" plus the piece at its
  // new spot, so drafts and previews stay right and nothing under it is lost until
  // the piece is put down. sel = { cells: [[x, y, paint]], base, dx, dy }.
  const edLayer = (ed) => { const E = EDITORS[ed]; return E.layers.length > 1 ? E.st().layer : E.layers[0]; };
  const edSize = (ed) => { const E = EDITORS[ed]; return [typeof E.w === "function" ? E.w() : E.w, typeof E.h === "function" ? E.h() : E.h]; };
  function selBox(sel) {
    const xs = sel.cells.map((c) => c[0] + sel.dx), ys = sel.cells.map((c) => c[1] + sel.dy);
    const x = Math.min(...xs), y = Math.min(...ys);
    return { x, y, w: Math.max(...xs) - x + 1, h: Math.max(...ys) - y + 1 };
  }
  function showSel(ed, band) {
    const sel = state[ed] && state[ed].sel, el = document.getElementById("studio-sel"), form = document.querySelector(".studio");
    if (!el) return;
    const b = band || (sel && selBox(sel));
    el.setAttribute("visibility", b ? "visible" : "hidden");
    if (b) Object.entries({ x: b.x, y: b.y, width: b.w, height: b.h }).forEach(([k, v]) => el.setAttribute(k, v));
    form.classList.toggle("has-sel", !!sel);
  }
  function dropSel(ed) { if (state[ed]) { state[ed].sel = null; showSel(ed); } }
  function pickUp(ed, cells) {
    const s = state[ed];
    if (!cells.length) { dropSel(ed); return; }
    const base = new Map(s[edLayer(ed)]);
    cells.forEach(([x, y]) => base.delete(`${x},${y}`));
    s.sel = { cells, base, dx: 0, dy: 0 };
    showSel(ed);
  }
  function placeSel(ed) {
    const s = state[ed], [w, h] = edSize(ed), map = new Map(s.sel.base);
    s.sel.cells.forEach(([cx, cy, p]) => {
      const x = cx + s.sel.dx, y = cy + s.sel.dy;
      if (x >= 0 && y >= 0 && x < w && y < h) map.set(`${x},${y}`, p);
    });
    s[edLayer(ed)] = map;
    showSel(ed);
  }
  function changeSel(ed, what, dx, dy) {
    const s = state[ed], sel = s && s.sel;
    if (!sel) return;
    // Holding an arrow key is one undo step, not one for every square.
    if (what !== "nudge" || !sel.nudged) remember(ed);
    sel.nudged = what === "nudge";
    if (what === "nudge") { sel.dx += dx; sel.dy += dy; }
    if (what === "flip") {
      const xs = sel.cells.map((c) => c[0]), ends = Math.min(...xs) + Math.max(...xs);
      sel.cells = sel.cells.map(([x, y, p]) => [ends - x, y, p]);
    }
    if (what === "copy") {
      const [w, h] = edSize(ed), b = selBox(sel);
      sel.base = new Map(s[edLayer(ed)]);
      sel.dx += b.x + b.w + 2 <= w ? 2 : -2;
      sel.dy += b.y + b.h + 2 <= h ? 2 : -2;
    }
    if (what === "delete") { s[edLayer(ed)] = sel.base; dropSel(ed); } else placeSel(ed);
    EDITORS[ed].refresh();
  }

  // ---- who may draw. Once this device has seen a pen, fingers only move the
  // drawing, so a resting palm leaves no marks. "Draw with finger" overrides that.
  function fingerDraws() {
    const pref = localStorage.getItem(FINGER_KEY);
    return pref ? pref === "yes" : !localStorage.getItem(PEN_KEY);
  }
  function closePopups() { document.querySelectorAll(".studio-popup").forEach((p) => { p.hidden = true; }); }

  let studioView = null; // { zoom(factor), fit() } for the open canvas
  // Draw on a pixel canvas with a mouse, pen or finger.
  function bindPixelCanvas(id, ed) {
    const svg = document.getElementById(id);
    if (!svg || svg.dataset.bound) return;
    svg.dataset.bound = "1";
    const E = EDITORS[ed];
    const dims = () => [
      typeof E.w === "function" ? E.w() : (E.w || 34),
      typeof E.h === "function" ? E.h() : (E.h || 42),
    ];
    const layerKey = (s) => (E.layers.length > 1 ? s.layer : E.layers[0]);
    const hover = document.getElementById("studio-hover"), zoomLabel = document.getElementById("studio-zoom-label");

    // The view: k screen pixels per square, with square (x, y) at the canvas's top left.
    const fitScale = () => { const [w, h] = dims(), r = svg.getBoundingClientRect(); return Math.max(1, Math.min(r.width / (w + 1), r.height / (h + 1))); };
    const maxScale = () => Math.max(56, fitScale() * 2);
    function setView(v) {
      const s = E.st(), [w, h] = dims(), r = svg.getBoundingClientRect(), fit = fitScale();
      if (!r.width || !r.height) return;
      const k = Math.max(fit, Math.min(maxScale(), v.k)), vw = r.width / k, vh = r.height / k;
      const atFit = k <= fit * 1.01;
      // Fitted drawings stay centered; zoomed ones can slide until an edge reaches the middle.
      const x = atFit ? (w - vw) / 2 : Math.max(-vw / 2, Math.min(w - vw / 2, v.x));
      const y = atFit ? (h - vh) / 2 : Math.max(-vh / 2, Math.min(h - vh / 2, v.y));
      s.view = { k, x, y, fit: atFit };
      svg.setAttribute("viewBox", `${x} ${y} ${vw} ${vh}`);
      if (zoomLabel) zoomLabel.textContent = atFit ? "Fit" : `${Math.round(k / fit * 10) / 10}x`;
    }
    const zoomAt = (factor, px, py) => {
      const v = E.st().view, k = Math.max(fitScale(), Math.min(maxScale(), v.k * factor));
      setView({ k, x: v.x + px / v.k - px / k, y: v.y + py / v.k - py / k });
    };
    const local = (e) => { const r = svg.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    const fit = () => setView({ k: 0, x: 0, y: 0 });
    const old = E.st().view;
    if (old && !old.fit) setView(old); else fit();
    studioView = { fit, zoom: (f) => { const r = svg.getBoundingClientRect(); zoomAt(f, r.width / 2, r.height / 2); } };
    if (window.ResizeObserver) {
      let last = svg.getBoundingClientRect();
      const ro = new ResizeObserver(() => {
        if (!svg.isConnected || !E.st()) { ro.disconnect(); return; }
        resized();
      });
      const resized = studioView.resized = () => {
        const v = E.st().view, r = svg.getBoundingClientRect();
        // Keep the middle of the picture in the middle when the screen turns.
        if (!v || v.fit) fit(); else setView({ k: v.k, x: v.x + (last.width - r.width) / 2 / v.k, y: v.y + (last.height - r.height) / 2 / v.k });
        last = r;
      };
      ro.observe(svg);
    }

    const cellAt = (e) => { if (e.cell) return e.cell; const p = local(e), v = E.st().view; return [Math.floor(v.x + p.x / v.k), Math.floor(v.y + p.y / v.k)]; };
    const onCanvas = ([x, y]) => { const [w, h] = dims(); return x >= 0 && y >= 0 && x < w && y < h; };
    const plot = (cells, pts, s, tool, mirror) => {
      const [EW, EH] = dims();
      const all = mirror ? pts.concat(pts.map(([x, y]) => [EW - 1 - x, y])) : pts;
      all.forEach(([x, y]) => {
        if (x < 0 || y < 0 || x >= EW || y >= EH) return;
        if (tool === "shade") {
          // Worked out from the picture before the stroke, so going back over a square doesn't shade it twice.
          const was = stroke.base.get(`${x},${y}`);
          if (was) cells.set(`${x},${y}`, shaded(was, s.shadeWay, E.mid(s)));
          return;
        }
        if (s.paint && tool !== "erase") cells.set(`${x},${y}`, s.paint); else cells.delete(`${x},${y}`);
      });
    };
    const shapePts = (tool, a, b, filled) =>
      tool === "line" ? linePts(a[0], a[1], b[0], b[1]) : tool === "box" ? boxPts(a[0], a[1], b[0], b[1], filled) : ovalPts(a[0], a[1], b[0], b[1], filled);

    let paintAsked = false;
    const paintSoon = () => {
      if (paintAsked) return;
      paintAsked = true;
      requestAnimationFrame(() => { paintAsked = false; if (E.st()) E.refresh(); });
    };

    // ---- strokes
    let stroke = null; // { id, touch, tool, start, last, base, redo, t }
    const same = (a, b) => a.size === b.size && [...a].every(([k, p]) => b.get(k) === p);
    function tapTool(tool, c) {
      const s = E.st();
      if (!onCanvas(c)) return;
      if (tool === "pick") {
        const key = `${c[0]},${c[1]}`;
        const found = E.cells(s).get(key) || E.layers.map((k) => s[k].get(key)).find(Boolean);
        if (found) setPaint(ed, found); else setTool(ed, "erase");
        return;
      }
      const [EW, EH] = dims(), cells = E.cells(s), mx = EW - 1 - c[0];
      if (cells.get(`${c[0]},${c[1]}`) === s.paint && (!s.mirror || cells.get(`${mx},${c[1]}`) === s.paint)) return;
      remember(ed);
      const pts = floodPts(cells, c[0], c[1], EW, EH);
      plot(cells, pts, s, tool, false);
      if (s.mirror && !pts.some(([x, y]) => x === mx && y === c[1])) plot(cells, floodPts(cells, mx, c[1], EW, EH), s, tool, false);
      E.refresh();
    }
    function startStroke(e, erase) {
      const s = E.st(), tool = erase ? "erase" : s.tool || "pen", c = cellAt(e), touch = e.pointerType === "touch";
      if (tool === "move") { startMove(e, c, touch); return; }
      dropSel(ed);
      if (tool === "fill" || tool === "pick") {
        // A finger may be the first half of a pinch, so it fills when it lifts.
        if (touch) stroke = { id: e.pointerId, touch, tool, start: c, last: c, tap: true, t: Date.now() };
        else tapTool(tool, c);
        return;
      }
      const redo = s.redo;
      remember(ed);
      stroke = { id: e.pointerId, touch, tool, start: c, last: c, base: new Map(E.cells(s)), redo, t: Date.now(), path: [c], mouse: e.pointerType === "mouse" };
      moveStroke(e);
    }
    // Move: a drag on the piece slides it, a drag anywhere else boxes a new one, and
    // a tap picks up everything joined to that square.
    function startMove(e, c, touch) {
      const s = E.st(), b = s.sel && selBox(s.sel);
      const on = b && c[0] >= b.x && c[1] >= b.y && c[0] < b.x + b.w && c[1] < b.y + b.h;
      if (!on) dropSel(ed);
      stroke = { id: e.pointerId, touch, tool: "move", start: c, last: c, t: Date.now(), slide: on ? { dx: s.sel.dx, dy: s.sel.dy, saved: false } : null };
    }
    const bandBox = (a, b) => ({ x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]), w: Math.abs(a[0] - b[0]) + 1, h: Math.abs(a[1] - b[1]) + 1 });
    function movePiece(c) {
      const s = E.st(), sl = stroke.slide;
      stroke.last = c;
      if (!sl) { showSel(ed, bandBox(stroke.start, c)); return; }
      const dx = sl.dx + c[0] - stroke.start[0], dy = sl.dy + c[1] - stroke.start[1];
      if (dx === s.sel.dx && dy === s.sel.dy) return;
      if (!sl.saved) { sl.saved = true; sl.redo = s.redo; remember(ed); }
      s.sel.nudged = false;
      s.sel.dx = dx; s.sel.dy = dy;
      placeSel(ed);
      paintSoon();
    }
    function endPiece(k, undoIt) {
      const s = E.st();
      if (k.slide) {
        if (undoIt) { s.sel.dx = k.slide.dx; s.sel.dy = k.slide.dy; placeSel(ed); }
        if (k.slide.saved && s.sel.dx === k.slide.dx && s.sel.dy === k.slide.dy) { s.undo.pop(); s.redo = k.slide.redo; }
        E.refresh();
        return;
      }
      if (undoIt) { showSel(ed); return; }
      const all = cellsOf(E.cells(s)), b = bandBox(k.start, k.last);
      pickUp(ed, b.w * b.h === 1 ? joined(E.cells(s), k.start) : all.filter(([x, y]) => x >= b.x && y >= b.y && x < b.x + b.w && y < b.y + b.h));
    }
    function joined(cells, c) {
      const seen = new Set(), out = [], todo = [c];
      while (todo.length) {
        const [x, y] = todo.pop(), k = `${x},${y}`;
        if (seen.has(k) || !cells.has(k)) continue;
        seen.add(k); out.push([x, y, cells.get(k)]);
        for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) todo.push([x + i, y + j]);
      }
      return out;
    }

    // Hold to straighten: pausing at the end of a nearly straight pen or finger line
    // snaps it. Curves and scribbles are left alone. (With a mouse, use Shift.)
    let holdTimer = null, holdAt = null;
    function watchHold(e) {
      if (!stroke || stroke.mouse || !["pen", "erase", "shade"].includes(stroke.tool)) return;
      const p = e.cell ? { x: e.cell[0] * 9, y: e.cell[1] * 9 } : local(e);
      if (holdAt && Math.hypot(p.x - holdAt.x, p.y - holdAt.y) < 5) return;
      holdAt = p;
      clearTimeout(holdTimer);
      const k = stroke;
      holdTimer = setTimeout(() => { if (stroke === k && !k.straight && nearlyStraight(k)) { k.straight = true; straighten(); } }, 550);
    }
    function stopHold() { clearTimeout(holdTimer); holdAt = null; }
    function nearlyStraight(k) {
      const [ax, ay] = k.start, dx = k.last[0] - ax, dy = k.last[1] - ay, len = Math.hypot(dx, dy);
      if (len < 4) return false;
      let far = 0, walked = 0;
      k.path.forEach(([x, y], i) => {
        far = Math.max(far, Math.abs((x - ax) * dy - (y - ay) * dx) / len);
        if (i) walked += Math.hypot(x - k.path[i - 1][0], y - k.path[i - 1][1]);
      });
      return far <= Math.max(1.6, len * 0.12) && walked <= len * 1.5;
    }
    function straighten() {
      const s = E.st(), [ax, ay] = stroke.start;
      let [x, y] = stroke.last;
      const dx = x - ax, dy = y - ay, w = Math.abs(dx), h = Math.abs(dy);
      // Close to level, upright or diagonal counts as exactly that.
      if (h <= Math.max(1, w * 0.12)) y = ay;
      else if (w <= Math.max(1, h * 0.12)) x = ax;
      else if (Math.abs(w - h) <= Math.max(1, Math.max(w, h) * 0.12)) { const d = Math.max(w, h); x = ax + Math.sign(dx) * d; y = ay + Math.sign(dy) * d; }
      s[layerKey(s)] = new Map(stroke.base);
      plot(E.cells(s), linePts(ax, ay, x, y), s, stroke.tool, s.mirror);
      paintSoon();
    }

    function moveStroke(e) {
      const s = E.st(), tool = stroke.tool;
      if (tool === "move") { movePiece(cellAt(e)); return; }
      watchHold(e);
      if (stroke.straight) { stroke.last = cellAt(e); straighten(); return; }
      if (stroke.tap) { stroke.last = cellAt(e); return; }
      if (tool === "pen" || tool === "erase" || tool === "shade") {
        const steps = e.getCoalescedEvents ? e.getCoalescedEvents() : [];
        (steps.length ? steps : [e]).forEach((step) => {
          const c = cellAt(step);
          plot(E.cells(s), linePts(stroke.last[0], stroke.last[1], c[0], c[1]), s, tool, s.mirror);
          if (c[0] !== stroke.last[0] || c[1] !== stroke.last[1]) stroke.path.push(c);
          stroke.last = c;
        });
      } else {
        // Shapes redraw from the stroke's starting picture each move.
        const c = cellAt(e);
        s[layerKey(s)] = new Map(stroke.base);
        plot(E.cells(s), shapePts(tool, stroke.start, e.shiftKey ? constrain(tool, stroke.start, c) : c, !!s.filled), s, tool, s.mirror);
        stroke.last = c;
      }
      paintSoon();
    }
    function endStroke() {
      const s = E.st(), k = stroke;
      stroke = null;
      stopHold();
      if (k.tool === "move") { endPiece(k); return; }
      if (k.tap) { tapTool(k.tool, k.last); return; }
      if (k.tool === "shade" && !k.path.some((c) => k.base.has(c.join()))) flash("Shade works on squares you've already painted.");
      if (same(k.base, E.cells(s))) { s.undo.pop(); s.redo = k.redo; } // nothing changed: no empty undo step
      E.refresh();
    }
    function dropStroke() {
      const s = E.st(), k = stroke;
      stroke = null;
      stopHold();
      if (k.tool === "move") { endPiece(k, true); return; }
      if (k.tap) return;
      s[layerKey(s)] = k.base;
      s.undo.pop();
      s.redo = k.redo;
      E.refresh();
    }

    // ---- fine point: a finger anywhere steers a crosshair, like a trackpad, and the
    // Draw button works the current tool there. The finger never covers the square.
    const cross = document.getElementById("studio-cross"), drawBtn = document.getElementById("fine-draw");
    let aim = null, steer = null; // aim: exact crosshair spot in squares
    const aimCell = () => [Math.floor(aim.x), Math.floor(aim.y)];
    const fineEvent = () => ({ cell: aimCell(), pointerId: "fine", pointerType: "fine", shiftKey: false });
    const viewSize = () => { const r = svg.getBoundingClientRect(), v = E.st().view; return [r.width / v.k, r.height / v.k]; };
    function showCross() {
      const [w, h] = dims(), v = E.st().view, [vw, vh] = viewSize();
      if (!aim || aim.x < v.x || aim.y < v.y || aim.x >= v.x + vw || aim.y >= v.y + vh) aim = { x: v.x + vw / 2, y: v.y + vh / 2 };
      aim.x = Math.max(0, Math.min(w - 0.01, aim.x)); aim.y = Math.max(0, Math.min(h - 0.01, aim.y));
      const [x, y] = aimCell();
      cross.setAttribute("transform", `translate(${x} ${y})`);
    }
    function steerTo(p) {
      const v = E.st().view, now = performance.now(), dx = p.x - steer.x, dy = p.y - steer.y;
      // Slow slides are finer than the finger, quick ones cover more ground.
      const speed = Math.hypot(dx, dy) / Math.max(1, now - steer.t), gain = Math.max(0.5, Math.min(1.4, 0.5 + speed * 0.7));
      steer.far += Math.hypot(dx, dy);
      steer.x = p.x; steer.y = p.y; steer.t = now;
      if (steer.far < 6) return; // still a tap
      const [w, h] = dims(), [vw, vh] = viewSize(), edge = Math.min(2, vw / 4);
      aim.x = Math.max(0, Math.min(w - 0.01, aim.x + dx * gain / v.k)); aim.y = Math.max(0, Math.min(h - 0.01, aim.y + dy * gain / v.k));
      // Zoomed in, the picture follows the crosshair past the edge of the screen.
      const nx = Math.min(Math.max(v.x, aim.x + edge - vw), aim.x - edge), ny = Math.min(Math.max(v.y, aim.y + edge - vh), aim.y - edge);
      if (!v.fit && (nx !== v.x || ny !== v.y)) setView({ k: v.k, x: nx, y: ny });
      showCross();
      if (stroke && stroke.id === "fine") moveStroke(fineEvent());
    }
    studioView.cross = showCross;
    showCross();
    drawBtn.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      closePopups();
      if (stroke) return;
      try { drawBtn.setPointerCapture(e.pointerId); } catch (err) { /* already lifted */ }
      drawBtn.classList.add("down");
      showCross();
      startStroke(fineEvent(), false);
    });
    ["pointerup", "pointercancel"].forEach((n) => drawBtn.addEventListener(n, () => {
      drawBtn.classList.remove("down");
      if (stroke && stroke.id === "fine") endStroke();
    }));
    drawBtn.addEventListener("contextmenu", (e) => e.preventDefault());

    // ---- fingers: two zoom and slide, a quick two-finger tap undoes, three redoes
    const touches = new Map(); // id -> { x, y, off } (off: resting while the pen is in use)
    let gesture = null, slide = null, lastPen = 0;
    const live = () => [...touches.values()].filter((t) => !t.off);
    const middle = (pts) => ({ x: pts.reduce((n, p) => n + p.x, 0) / pts.length, y: pts.reduce((n, p) => n + p.y, 0) / pts.length });
    const spread = (pts) => (pts.length < 2 ? 0 : Math.hypot(pts[0].x - pts[1].x, pts[0].y - pts[1].y));
    function rebase() {
      const pts = live();
      gesture.from = middle(pts); gesture.gap = spread(pts); gesture.v = { ...E.st().view }; gesture.max = Math.max(gesture.max, pts.length);
    }
    function moveGesture() {
      const pts = live(), c = middle(pts), gap = spread(pts), v = gesture.v;
      if (!gesture.moved && Math.hypot(c.x - gesture.from.x, c.y - gesture.from.y) < 10 && Math.abs(gap - gesture.gap) < 14) return;
      gesture.moved = true;
      const k = Math.max(fitScale(), Math.min(maxScale(), gesture.gap && gap ? v.k * gap / gesture.gap : v.k));
      setView({ k, x: v.x + gesture.from.x / v.k - c.x / k, y: v.y + gesture.from.y / v.k - c.y / k });
    }

    svg.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
      closePopups();
      hover.setAttribute("visibility", "hidden");
      try { svg.setPointerCapture(e.pointerId); } catch (err) { /* already lifted */ }
      if (e.pointerType === "touch") {
        const penBusy = (stroke && !stroke.touch && stroke.id !== "fine") || Date.now() - lastPen < 500;
        touches.set(e.pointerId, { ...local(e), off: penBusy });
        if (penBusy) return;
        const n = live().length;
        if (n === 1 && finePoint()) { steer = { id: e.pointerId, ...local(e), t: performance.now(), t0: Date.now(), far: 0 }; return; }
        if (n === 1 && fingerDraws()) { startStroke(e, false); return; }
        let t0 = steer ? steer.t0 : Date.now();
        steer = null;
        if (stroke && stroke.id === "fine") endStroke();
        else if (stroke) {
          t0 = stroke.t;
          // A second finger right after the first was a pinch all along: take the mark back.
          if (Date.now() - stroke.t < 300) dropStroke(); else endStroke();
        }
        if (!gesture) gesture = { start: { ...E.st().view }, t: t0, max: 0, moved: false };
        rebase();
        return;
      }
      if (e.pointerType === "pen") {
        lastPen = Date.now();
        if (!localStorage.getItem(PEN_KEY)) {
          localStorage.setItem(PEN_KEY, "1");
          const b = document.querySelector('[data-pref="finger"]');
          if (b) { b.classList.toggle("primary", fingerDraws()); b.setAttribute("aria-pressed", fingerDraws()); }
          if (!fingerDraws()) flash("Pen found. Fingers now move the drawing. You can change that under More.");
        }
        // The hand landed before the pen: undo whatever it did.
        if (stroke && stroke.touch) dropStroke();
        steer = null;
        if (gesture) { setView(gesture.start); gesture = null; }
        touches.forEach((t) => { t.off = true; });
      }
      if (stroke) return;
      if (e.button === 1 || svg.dataset.space) { slide = { id: e.pointerId, from: local(e), v: { ...E.st().view } }; svg.classList.add("sliding"); return; }
      // Right button, a pen's side button, or the eraser end of the pen.
      startStroke(e, e.button === 2 || e.button === 5 || !!(e.buttons & 32));
    });
    svg.addEventListener("pointermove", (e) => {
      if (e.pointerType === "pen") lastPen = Date.now();
      if (touches.has(e.pointerId)) {
        const t = touches.get(e.pointerId);
        Object.assign(t, local(e));
        if (gesture && !t.off) { moveGesture(); return; }
        if (steer && steer.id === e.pointerId) { steerTo(t); return; }
      }
      if (slide && slide.id === e.pointerId) {
        const p = local(e), v = slide.v;
        setView({ k: v.k, x: v.x + (slide.from.x - p.x) / v.k, y: v.y + (slide.from.y - p.y) / v.k });
        return;
      }
      if (stroke && stroke.id === e.pointerId) { moveStroke(e); return; }
      if (e.pointerType !== "touch" && !stroke) {
        const c = cellAt(e);
        hover.setAttribute("visibility", onCanvas(c) ? "visible" : "hidden");
        hover.setAttribute("x", c[0]); hover.setAttribute("y", c[1]);
      }
    });
    const lift = (e) => {
      if (e.pointerType === "pen") lastPen = Date.now();
      const t = touches.get(e.pointerId);
      touches.delete(e.pointerId);
      if (slide && slide.id === e.pointerId) { slide = null; svg.classList.remove("sliding"); }
      if (stroke && stroke.id === e.pointerId) { if (e.type === "pointercancel" && stroke.tap) stroke = null; else endStroke(); }
      if (steer && steer.id === e.pointerId) {
        // A tap sends the crosshair there.
        if (steer.far < 6 && e.type === "pointerup" && !stroke) { const p = local(e), v = E.st().view; aim = { x: v.x + p.x / v.k, y: v.y + p.y / v.k }; showCross(); }
        steer = null;
        return;
      }
      if (!gesture || !t || t.off) return;
      if (live().length) { rebase(); return; }
      const g = gesture;
      gesture = null;
      if (finePoint()) showCross();
      if (e.type === "pointerup" && !g.moved && Date.now() - g.t < 400 && (g.max === 2 || g.max === 3)) stepHistory(ed, g.max === 2);
    };
    svg.addEventListener("pointerup", lift);
    svg.addEventListener("pointercancel", lift);
    svg.addEventListener("pointerleave", () => hover.setAttribute("visibility", "hidden"));
    svg.addEventListener("contextmenu", (e) => e.preventDefault());
    svg.addEventListener("wheel", (e) => {
      e.preventDefault();
      const p = local(e), lines = e.deltaMode === 1 ? 30 : 1;
      zoomAt(Math.exp(-e.deltaY * lines * (e.ctrlKey ? 0.01 : 0.002)), p.x, p.y);
    }, { passive: false });
    // Keeps iPad Scribble and Safari's own page zoom from taking over the pen and pinches.
    dropSel(ed); // a redrawn studio starts with nothing picked up
    ["touchstart", "touchmove", "gesturestart"].forEach((n) => svg.addEventListener(n, (e) => e.preventDefault(), { passive: false }));
  }
  // The studio zooms its own canvas, so the page around it must never zoom: a pinch
  // on the toolbar would push the tools off the screen. If the page was already
  // zoomed in when the studio opened, the studio is shrunk to match what is visible.
  function fitStudio() {
    const el = document.querySelector(".studio"), vv = window.visualViewport;
    if (!el || !vv) return;
    const zoomed = vv.scale > 1.01;
    el.style.transformOrigin = zoomed ? "0 0" : "";
    el.style.transform = zoomed ? `translate(${vv.offsetLeft}px, ${vv.offsetTop}px) scale(${1 / vv.scale})` : "";
    if (studioView && studioView.resized) studioView.resized();
  }
  if (window.visualViewport) ["resize", "scroll"].forEach((n) => window.visualViewport.addEventListener(n, fitStudio));
  document.addEventListener("wheel", (e) => { if (e.ctrlKey && openCanvas()) e.preventDefault(); }, { passive: false });
  document.addEventListener("gesturestart", (e) => { if (openCanvas()) e.preventDefault(); }, { passive: false });
  function bindForge() {
    document.documentElement.classList.toggle("studio-on", !!document.querySelector(".studio"));
    bindPixelCanvas("forge-canvas", "forge");
    bindPixelCanvas("model-canvas", "model");
    bindPixelCanvas("furn-canvas", "furn");
    fitStudio();
  }
  const openCanvas = () => document.querySelector(".studio .pixel-canvas");
  // Shortcuts in the studio, unless typing in a field.
  document.addEventListener("keydown", (e) => {
    const svg = openCanvas();
    if (!svg) return;
    const form = svg.closest(".studio"), ed = form.dataset.ed, k = e.key.toLowerCase();
    if (k === "escape") {
      if (document.querySelector(".modal-backdrop")) return;
      if (document.querySelector(".studio-popup:not([hidden])")) closePopups();
      else if (form.classList.contains("finishing")) form.classList.remove("finishing");
      else if (state[ed].sel) dropSel(ed);
      else closeStudio();
      return;
    }
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || form.classList.contains("finishing")) return;
    if (!e.ctrlKey && !e.metaKey && !e.altKey) {
      if (k === "s" && state[ed].tool === "shade") { setShade(ed, state[ed].shadeWay === "light" ? "dark" : "light"); return; }
      const keyTool = { b: "pen", e: "erase", l: "line", r: "box", o: "oval", f: "fill", i: "pick", v: "move", s: "shade" }[k];
      if (keyTool) { setTool(ed, keyTool); return; }
      if (k === "m" || k === "g") { toggleOpt(ed, k === "m" ? "mirror" : "grid"); return; }
      const step = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] }[k];
      if (state[ed].sel && step) { e.preventDefault(); changeSel(ed, "nudge", step[0], step[1]); return; }
      if (state[ed].sel && (k === "delete" || k === "backspace")) { e.preventDefault(); changeSel(ed, "delete"); return; }
      if (k === "+" || k === "=") { studioView.zoom(1.5); return; }
      if (k === "-") { studioView.zoom(1 / 1.5); return; }
      if (k === "0") { studioView.fit(); return; }
      // Space slides the drawing, but still presses a button reached with Tab.
      if (k === " " && !(e.target.matches("button") && e.target.matches(":focus-visible"))) { e.preventDefault(); svg.dataset.space = "1"; return; }
    }
    if (!(e.ctrlKey || e.metaKey) || (k !== "z" && k !== "y")) return;
    e.preventDefault();
    stepHistory(ed, k === "z" && !e.shiftKey);
  });
  document.addEventListener("keyup", (e) => {
    const svg = openCanvas();
    if (e.key !== " " || !svg || !svg.dataset.space) return;
    e.preventDefault();
    delete svg.dataset.space;
  });
  window.addEventListener("blur", () => { const svg = openCanvas(); if (svg) delete svg.dataset.space; });
  function gridPath(w, h) {
    let d = "";
    for (let x = 1; x < w; x++) d += `M${x} 0V${h}`;
    for (let y = 1; y < h; y++) d += `M0 ${y}H${w}`;
    return d;
  }
  const cellsOf = (map) => [...map].map(([k, p]) => { const [x, y] = k.split(",").map(Number); return [x, y, p]; });

  // ------------------------------------------------------------------ character modeler

  const MODEL_KINDS = [["hair", "Hair style"], ["beard", "Beard"], ["race", "Race"]];
  const MODEL_PAINTS = {
    hair: [["h", "Hair"], ["l", "Light"], ["d", "Dark"], ["k", "Ink"], ["w", "White"]],
    beard: [["h", "Beard"], ["l", "Light"], ["d", "Dark"], ["k", "Ink"], ["w", "White"]],
    race: [["s", "Skin"], ["l", "Light"], ["d", "Dark"], ["a", "Accent"], ["b", "Light accent"], ["e", "Dark accent"], ["k", "Ink"], ["w", "White"]],
  };

  function modelState() {
    const list = state.payload.custom_looks || [];
    const editing = list.find((c) => c.id === state.edit.look);
    const m = state.model;
    if (!m || (editing && m.id !== editing.id) || (!editing && m.id)) {
      flushDrafts();
      state.model = withDraft("model", newModel(editing, m && !m.id ? m.kind : "hair"));
      state.model.paint = state.model.kind === "race" ? "s" : "h";
    }
    return state.model;
  }
  function newModel(editing, newKind) {
    const d = (editing && editing.data) || {}, kind = editing ? editing.kind : newKind;
    return {
      id: editing ? editing.id : null, kind, name: editing ? editing.name : "",
      front: new Map((d.front || []).map(([x, y, p]) => [`${x},${y}`, p])),
      back: new Map((d.back || []).map(([x, y, p]) => [`${x},${y}`, p])),
      skins: d.skins ? [...d.skins] : ["#b8e0c8", "#8fc9a4", "#6aa882", "#4f8a66", "#356b4c"], accent: d.accent || "#f9a9c0",
      short: !!d.short, noEars: !!d.noEars, layer: "front", paint: kind === "race" ? "s" : "h", mirror: true,
    };
  }
  function modelDef(m) {
    const d = { front: cellsOf(m.front), back: m.kind === "beard" ? [] : cellsOf(m.back), label: m.name || "Preview" };
    if (m.kind === "race") Object.assign(d, { skins: m.skins, accent: m.accent, short: m.short, noEars: m.noEars });
    return d;
  }
  // The bald, beardless hero the drawing goes on, in your hero's colors.
  function modelBaseLook(m, extra) {
    const mine = HH.normalizeLook(state.me.look, heroColor(state.me));
    const look = { ...mine, race: "human", hairStyle: "bald", beardStyle: "none", ...(extra || {}) };
    if (m.kind === "race") look.skin = m.skins[0];
    return look;
  }
  function withPreview(m, fn) {
    const bag = HH.customLooks[m.kind], had = bag["custom:preview"];
    bag["custom:preview"] = modelDef(m);
    try { return fn(); } finally { if (had) bag["custom:preview"] = had; else delete bag["custom:preview"]; }
  }
  function modelGhost(m) {
    // Race previews include the race's height and ears but not its drawing.
    if (m.kind !== "race") return HH.avatarSvg(modelBaseLook(m), { color: heroColor(state.me) });
    const blank = { ...m, front: new Map(), back: new Map() };
    return withPreview(blank, () => HH.avatarSvg(modelBaseLook(m, { race: "custom:preview" }), { color: heroColor(state.me) }));
  }
  function modelLayer(m, which) {
    const pal = HH.lookPalette(m.kind, modelBaseLook(m), { accent: m.accent });
    return pixelPaths(m[which], pal);
  }
  function modelPreviews(m) {
    const key = { hair: "hairStyle", beard: "beardStyle", race: "race" }[m.kind];
    const mine = HH.normalizeLook(state.me.look, heroColor(state.me));
    const looks = m.kind === "race"
      ? [[{ body: "m", skin: m.skins[0] }, "He"], [{ body: "f", skin: m.skins[Math.min(2, m.skins.length - 1)] }, "She"], [{ body: "n", skin: m.skins[m.skins.length - 1], hairStyle: "long" }, "They, long hair"]]
      : [[{ body: "m", race: "human" }, "Human"], [{ body: "f", race: "halfling", hair: "#e9b82f", beard: "#e9b82f" }, "Halfling"], [{ body: "m", race: "elf", hair: "#3a3638", beard: "#3a3638" }, "Elf"]];
    return withPreview(m, () => looks.map(([extra, label]) => {
      const look = { ...mine, hairStyle: m.kind === "hair" ? "custom:preview" : mine.hairStyle, beardStyle: "none", ...extra, [key]: "custom:preview" };
      if (m.kind === "beard") look.hairStyle = "short";
      return `<figure>${HH.avatarSvg(look, { color: heroColor(state.me), label })}<figcaption>${esc(label)}</figcaption></figure>`;
    }).join(""));
  }
  const modelMini = (m) => (modelPreviews(m).match(/<svg[\s\S]*?<\/svg>/) || [""])[0];
  function refreshModel(full) {
    const m = state.model;
    if (full) { const g = document.getElementById("model-ghost"); if (g) g.innerHTML = placed(modelGhost(m)); }
    const fr = document.getElementById("model-front"), bk = document.getElementById("model-back");
    if (fr) { fr.innerHTML = modelLayer(m, "front"); fr.setAttribute("opacity", m.layer === "front" ? "1" : ".45"); }
    if (bk) { bk.innerHTML = modelLayer(m, "back"); bk.setAttribute("opacity", m.layer === "back" ? "1" : ".45"); }
    previewSoon("model");
    markDraft("model");
  }

  function gmModeler() {
    if (!HH.avatarSvg) return "";
    const list = state.payload.custom_looks || [];
    const m = modelState();
    const pal = HH.lookPalette(m.kind, modelBaseLook(m), { accent: m.accent });
    const kindName = (k) => (MODEL_KINDS.find((x) => x[0] === k) || [0, k])[1];
    const lookTile = (c, isOfficial) => {
      const key = { hair: "hairStyle", beard: "beardStyle", race: "race" }[c.kind];
      const look = { ...HH.normalizeLook(state.me.look, heroColor(state.me)), [key]: c.key };
      if (c.kind === "race") look.skin = c.data.skins[0];
      return `<div class="item-tile"><div class="icon">${HH.avatarSvg(look, { color: heroColor(state.me), label: c.name })}</div>
        <div class="nm">${esc(c.name)}</div><div class="rar">${esc(kindName(c.kind))}${isOfficial ? ` · by ${esc(c.artist || "Unknown artist")}` : ""}</div>
        ${isOfficial
          ? `${remixCredit(c)}<div class="actions">${remixButton(c, "look")}</div>`
          : remixCredit(c) + designActions(c, "look")}</div>`;
    };
    const officialLooks = list.filter((c) => c.official);
    const myLooks = list.filter((c) => !c.official);
    const rows = myLooks.length ? `<div class="item-grid">${myLooks.map((c) => lookTile(c, false)).join("")}</div>` : `<p class="empty">Nothing modeled yet.</p>`;
    const officialRows = officialLooks.length ? `<div class="item-grid">${officialLooks.map((c) => lookTile(c, true)).join("")}</div>` : `<p class="empty">No official designs loaded yet.</p>`;
    const hint = m.kind === "race" ? "Skin paint follows whichever skin a hero picks, so draw horns, snouts or big ears in Skin, Light and Dark."
      : `${m.kind === "beard" ? "Beard" : "Hair"} paint follows each hero's chosen ${m.kind === "beard" ? "beard" : "hair"} color.`;
    if (inStudio()) {
      return studio("model", "look", {
        mini: modelMini(m),
        paints: MODEL_PAINTS[m.kind].map(([p, label]) => [p, label, pal[p]]),
        canvas: `<g id="model-back" opacity="${m.layer === "back" ? 1 : 0.45}">${modelLayer(m, "back")}</g>
          <g id="model-ghost" opacity=".35">${placed(modelGhost(m))}</g>
          <g id="model-front" opacity="${m.layer === "front" ? 1 : 0.45}">${modelLayer(m, "front")}</g>`,
        colorFields: m.kind === "race" ? `<div class="studio-colors"><span class="small-text">Skins</span>${m.skins.map((c, i) => `<input type="color" data-model-skin="${i}" value="${esc(c)}" aria-label="Skin ${i + 1}">`).join("")}</div>
          <div class="studio-colors"><label>Accent <input type="color" name="accent" value="${esc(m.accent)}"></label></div>` : "",
        corner: m.kind !== "beard" ? `<div class="layer-switch" role="group" aria-label="Draw">
            <label><input type="radio" name="layer" value="front" ${m.layer === "front" ? "checked" : ""}><span>In front</span></label><label><input type="radio" name="layer" value="back" ${m.layer === "back" ? "checked" : ""}><span>Behind</span></label></div>` : "",
        more: m.kind === "race" ? `<div class="checks"><label><input type="checkbox" name="short" ${m.short ? "checked" : ""}> Short, like halflings</label><label><input type="checkbox" name="noEars" ${m.noEars ? "checked" : ""}> Hide human ears</label></div>` : "",
        settings: `
          <div class="form-row"><label>Name</label><input name="name" required maxlength="30" value="${esc(m.name)}" placeholder="${m.kind === "race" ? "Lizardfolk" : m.kind === "beard" ? "Braided" : "Pigtails"}"></div>`,
        title: `New ${kindName(m.kind).toLowerCase()}`, finishTitle: `Finish your ${kindName(m.kind).toLowerCase()}`,
        previews: `<div class="forge-previews">${modelPreviews(m)}</div>`,
        note: `${hint} Drawings fit halflings, and helmets hide modeled hair.`,
        save: m.id ? "Save" : "Add it",
      });
    }
    return panel("Workshop", PILLS[7], "~/gm/workshop.txt", `${workshopTabs()}
      ${launcher("model", "look", {
        title: `New ${kindName(m.kind).toLowerCase()}`, hint: "Pick what you're making, then draw it on a hero.",
        pic: m.front.size || m.back.size ? modelMini(m) : icon("pen"),
        fields: `<div class="form-row"><label>Make a</label><select name="kind" ${m.id ? "disabled" : ""}>${options(MODEL_KINDS, m.kind)}</select></div>`,
      })}
      <h4 style="margin-top:1.5rem">${state.me.is_gm ? "Your looks" : "Party looks"}</h4>
      ${rows}
      <h4 style="margin-top:1.5rem">Official designs</h4>
      ${officialRows}`);
  }

  function gmRewards() {
    const rewards = state.payload.rewards || [];
    const armory = state.payload.armory || [];
    const catalog = state.payload.catalog || [];
    const itemName = (key) => (catalog.concat(state.payload.custom_items || []).find((c) => c.key === key) || {}).name || key;
    return panel("Rewards and armory", PILLS[6], "~/gm/shop.txt", `
      <h4>Reward shop (real-life treats)</h4>
      <form class="form" data-form="reward">
        <div class="form-row"><label>Reward</label><input name="title" required placeholder="Pick the movie"></div>
        <div class="form-row"><label>Price</label><input type="number" name="price" value="25" min="0"> <span>gold</span></div>
        ${partySelect("party_id", null, true)}
        <div class="actions"><button class="primary" type="submit">Add reward</button></div>
      </form>
      ${rewards.length ? `<div class="table-wrap"><table><tbody>${rewards.map((r) => `<tr><td>${esc(r.title)}</td><td class="num">${r.price} g</td><td><button class="small danger" data-act="reward-delete" data-id="${r.id}">Delete</button></td></tr>`).join("")}</tbody></table></div>` : ""}
      <h4 style="margin-top:1.25rem">Armory (cosmetic gear for gold)</h4>
      ${catalog.length ? `<form class="form" data-form="armory">
        <div class="form-row"><label>Item</label><select name="item_key">${gearOptions()}</select></div>
        <div class="form-row"><label>Price</label><input type="number" name="price" placeholder="leave blank for the suggested price" min="0"> <span>gold</span></div>
        ${partySelect("party_id", null, true)}
        <div class="actions"><button class="primary" type="submit">Stock it</button></div>
      </form>` : `<p class="empty">Armory items arrive with loot and gear.</p>`}
      ${armory.length ? `<div class="table-wrap"><table><tbody>${armory.map((a) => `<tr><td>${esc(a.title || itemName(a.item_key))}</td><td class="num">${a.price} g</td><td><button class="small danger" data-act="armory-delete" data-id="${a.id}">Delete</button></td></tr>`).join("")}</tbody></table></div>` : ""}`);
  }

  function gmPlayers() {
    const players = state.payload.players || [];
    const parties = state.payload.parties || [];
    const editing = players.find((p) => p.id === state.edit.player) || {};
    const partyName = (id) => (parties.find((p) => p.id === id) || {}).name || "none";
    return panel("Players", PILLS[5], "~/gm/players.txt", `
      <form class="form" data-form="player">
        <h4>${editing.id ? `Edit ${esc(editing.name)}` : "Add a player"}</h4>
        <input type="hidden" name="id" value="${editing.id || ""}">
        <div class="form-row"><label>Name</label><input name="name" required value="${esc(editing.name || "")}"></div>
        <div class="form-row"><label>Kind</label><label><input type="checkbox" name="is_kid" ${editing.id ? (editing.is_kid ? "checked" : "") : "checked"}> kid</label><label><input type="checkbox" name="is_gm" ${editing.is_gm ? "checked" : ""}> game master</label></div>
        <div class="form-row"><label>PIN or password</label><input name="pin" type="password" autocomplete="new-password" ${editing.id ? 'placeholder="leave blank to keep"' : 'required placeholder="kids: 4 digits"'}></div>
        ${multiParty() ? `<div class="form-row"><label>Party</label><select name="party_id">${options(parties.map((p) => [p.id, p.name]), editing.party_id || (parties[0] || {}).id)}</select></div>` : `<input type="hidden" name="party_id" value="${editing.party_id || (parties[0] || {}).id || ""}">`}
        <div class="form-row"><span class="field-label">Color</span><div class="swatches">${PILLS.map((c) => `<label class="swatch"><input type="radio" name="color" value="${c}" ${(editing.color || PILLS[(players.length + 1) % 8]) === c ? "checked" : ""}><span style="background:${c}"></span></label>`).join("")}</div></div>
        <div class="actions"><button class="primary" type="submit">Save player</button>${editing.id ? `<button type="button" class="small ghost" data-act="edit" data-kind="player" data-id="">Cancel</button>` : ""}</div>
      </form>
      <div class="table-wrap" style="margin-top:1rem"><table><thead><tr><th>Hero</th><th>Kind</th>${multiParty() ? "<th>Party</th>" : ""}<th>Lv</th><th></th></tr></thead><tbody>
        ${players.map((p) => `<tr><td><span class="pill tag" style="background:${esc(heroColor(p))}">${esc(p.name)}</span></td><td>${p.is_kid ? "kid" : "adult"}${p.is_gm ? " · GM" : ""}</td>${multiParty() ? `<td>${esc(partyName(p.party_id))}</td>` : ""}<td class="num">${levelOf(p.xp)}</td>
          <td><div class="actions"><button class="small" data-act="edit" data-kind="player" data-id="${p.id}">Edit</button>${p.id !== state.me.id ? `<button class="small danger" data-act="player-delete" data-id="${p.id}">Remove</button>` : ""}</div></td></tr>`).join("")}
      </tbody></table></div>`);
  }

  function gmSettings() {
    const kidApproval = !["0", "false", "off", ""].includes(String(setting("kid_approval", "1")));
    const drawings = ["1", "true", "on"].includes(String(setting("pet_drawings", "0")));
    const hasDrawings = "pet_drawings" in ((state.payload && state.payload.settings) || {});
    const bossOn = !["0", "false", "off", ""].includes(String(setting("boss_on", "1")));
    const bossHp = parseInt(setting("boss_hp_per_hero", "40"), 10) || 40;
    const boss = state.payload.boss;
    const campaignOn = !["0", "false", "off", ""].includes(String(setting("campaign_on", "0")));
    const gameGold = !["0", "false", "off", ""].includes(String(setting("game_gold", "1")));
    const gamePlays = setting("game_plays_per_day", "5");
    const bossStatus = !bossOn ? ""
      : boss ? (boss.defeated_on
        ? `<p class="muted small-text" style="margin-top:.5rem">This week's boss (${esc(boss.name)}) was defeated. A new boss arrives Monday.</p>`
        : `<div class="actions" style="margin-top:.5rem"><button class="small" data-act="boss-skip">Skip this week's boss</button><span class="muted small-text">This week: ${esc(boss.name)} — ${boss.left} / ${boss.hp} HP left</span></div>`)
      : `<p class="muted small-text" style="margin-top:.5rem">This week's boss is skipped. A new boss arrives Monday.</p>`;
    return panel("Settings", PILLS[7], "~/gm/settings.cfg", `
      <form class="form" data-form="settings">
        <div class="form-row"><label>Backlog</label><input type="number" name="backlog_days" min="0" max="60" value="${backlogDays()}"><span class="muted small-text">days back a hero can log</span></div>
        <div class="form-row"><label>Approvals</label><label><input type="checkbox" name="kid_approval" ${kidApproval ? "checked" : ""}> kids' entries wait for a game master</label></div>
        <div class="section-head" style="margin-top:.4rem"><h4>Picking new habits</h4></div>
        ${["easy", "medium", "hard"].map((k) => `<div class="form-row"><label for="wait-${k}">After ${k === "easy" ? "an" : "a"} ${k} one</label><input id="wait-${k}" type="number" name="habit_wait_${k}" min="0" max="90" required value="${esc(setting(`habit_wait_${k}`, { easy: "4", medium: "7", hard: "14" }[k]))}"><span class="muted small-text">days until the next pick</span></div>`).join("")}
        <p class="muted small-text">Players can have as many habits as they like, but add them slowly. Habits you assign yourself don't count. Set 0 for no wait.</p>
        ${hasDrawings ? `<div class="form-row"><label>Pets</label><label><input type="checkbox" name="pet_drawings" ${drawings ? "checked" : ""}> let kids' drawings become pets</label></div>` : ""}
        <div class="section-head" style="margin-top:.4rem"><h4>Phone alerts</h4></div>
        <div class="form-row"><label for="quiet-start">Quiet from</label><input id="quiet-start" type="time" name="quiet_start" required value="${esc(setting("quiet_start", "21:00"))}"></div>
        <div class="form-row"><label for="quiet-end">Until</label><input id="quiet-end" type="time" name="quiet_end" required value="${esc(setting("quiet_end", "07:00"))}"></div>
        <p class="muted small-text">No one's phone gets an alert during quiet hours; it waits until they end. Set both to the same time for no quiet hours. Each player turns alerts on under Settings.</p>
        <div class="section-head" style="margin-top:.4rem"><h4>Party boss</h4></div>
        <div class="form-row"><label>Boss</label><label><input type="checkbox" name="boss_on" ${bossOn ? "checked" : ""}> a weekly boss for the whole party to fight together</label></div>
        <div class="form-row"><label>HP per hero</label><input type="number" name="boss_hp_per_hero" min="1" max="999" value="${bossHp}"><span class="muted small-text">boss HP = this × heroes in the party</span></div>
        <p class="muted small-text">Every action that earns XP deals damage (XP ÷ 5). Beating the boss pays every helper +10 gold and a treat. If it is still standing on Sunday it slips away and nothing is lost.</p>
        <div class="section-head" style="margin-top:.4rem"><h4>Campaign</h4></div>
        <div class="form-row"><label>Story</label><label><input type="checkbox" name="campaign_on" ${campaignOn ? "checked" : ""}> chapters you write and the party answers together</label></div>
        <p class="muted small-text">On adds a Story tab for everyone and a Story section here, where you write. Off hides it all and keeps everything you wrote.</p>
        <div class="section-head" style="margin-top:.4rem"><h4>Pet mini games</h4></div>
        <div class="form-row"><label>Rounds a day</label><input type="number" name="game_plays_per_day" min="0" max="50" value="${esc(gamePlays)}"><span class="muted small-text">per hero, for each game; 0 turns mini games off</span></div>
        <div class="form-row"><label>Gold</label><label><input type="checkbox" name="game_gold" ${gameGold ? "checked" : ""}> +2 gold for reaching a game's goal (once a day, across all the games)</label></div>
        <p class="muted small-text">A round counts as the pet's daily play once. Snack trail's goal is 10 treats, Castle crossing's is 3 beds, and Paddle play's is 3 wins in a row. Rounds show in the history as “game” and can be undone there.</p>
        <div class="actions"><button class="primary" type="submit">Save settings</button></div>
      </form>
      ${bossStatus}
      <div class="section-head" style="margin-top:1rem"><h4>Wall screen</h4></div>
      <p class="muted small-text">A TV or tablet can show the Party page without anyone logging in, using this link. It can only look, not change anything. Keep it inside the family.</p>
      ${state.payload.screen_key ? `<input readonly onclick="this.select()" style="width:100%" value="${esc(location.origin + "/party.html?kiosk&screen=" + state.payload.screen_key)}">` : ""}
      <div class="section-head" style="margin-top:1rem"><h4>Bookshelf</h4></div>
      <p class="muted small-text">The Party page shows a quote or short passage from a fantasy book. Add your family's favorites here; they mix in with the built-in classics.</p>
      ${(state.payload.quotes || []).length ? `<div class="list" style="margin-bottom:.6rem">${state.payload.quotes.map((q) => `<div class="card"><div class="quote-text">${esc(q.text)}</div>
        <div class="meta"><span>${esc([q.source, q.author].filter(Boolean).join(", ") || "Unknown book")}</span></div>
        <div class="actions"><button class="small danger" data-act="quote-delete" data-id="${q.id}">Remove</button></div></div>`).join("")}</div>` : ""}
      <form class="form" data-form="quote">
        <div class="form-row"><label>Quote</label><textarea name="text" rows="3" maxlength="600" required placeholder="A line or short passage"></textarea></div>
        <div class="form-row"><label>Book</label><input name="source" maxlength="120" placeholder="The book's title"></div>
        <div class="form-row"><label>Author</label><input name="author" maxlength="80"></div>
        <div class="actions"><button class="small primary" type="submit">Add to the bookshelf</button></div>
      </form>
      <div class="section-head" style="margin-top:1rem"><h4>Starter pack</h4></div>
      <p class="muted small-text">Add the ready-made habits, weekly quests, bounties, rewards, armory gear and Workshop designs, plus any new official designs. Anything with the same name as something you already have is skipped.</p>
      <div class="actions"><button class="small" data-act="starter-pack">Add starter pack</button></div>`);
  }

  function gmParties() {
    const parties = state.payload.parties || [];
    return panel("Parties", PILLS[2], "~/gm/parties.txt", `
      <p class="muted small-text">Most families need one party. Add more for a shared household; each game master sees only their own parties.</p>
      ${parties.length ? `<div class="meta" style="margin-bottom:.75rem">${parties.map((p) => `<span class="pill tag">${esc(p.name)}</span>`).join("")}</div>` : ""}
      <form class="actions" data-form="party"><input name="name" required placeholder="New party name" aria-label="Party name"><button class="small primary" type="submit">Add party</button></form>`);
  }

  function gmLog() {
    const rows = (state.payload.ledger || []).slice(0, 40);
    return panel("Activity log", PILLS[1], "~/gm/ledger.txt", rows.length ? `<div class="table-wrap"><table>
      <thead><tr><th>Day</th><th>Hero</th><th>What</th><th>XP</th><th>Gold</th><th>By</th><th></th></tr></thead><tbody>
      ${rows.map((l) => `<tr class="${l.undone ? "undone" : ""}"><td>${esc(fmtDay(l.log_date))}</td><td>${esc(nameOf(l.player_id))}</td><td>${esc(l.note || l.kind)}${l.stat_point ? ` <span class="pill tag">+1 ${esc(l.stat_point)}</span>` : ""}${l.pending ? ` <span class="pill tag">waiting</span>` : ""}</td>
        <td class="num">${l.xp}</td><td class="num">${l.gold}</td><td>${esc(l.by || "")}</td>
        <td>${!l.undone && !l.pending && l.kind !== "trophy" && !(l.kind === "bonus" && l.ref_id) ? `<button class="small ghost" data-act="undo" data-id="${l.id}">Undo</button>` : ""}</td></tr>`).join("")}
      </tbody></table></div>` : `<p class="empty">Nothing logged yet.</p>`);
  }

  // ------------------------------------------------------------------ click and form handlers

  // Send a private design to GitHub as an official submission (docs/SUBMISSIONS.md).
  function exportDesign(kind, design) {
    // Remember the last credit used on this device, so a regular artist types it once.
    const saved = JSON.parse(localStorage.getItem("habit_hero_credit") || "{}");
    const artist = (window.prompt("Credit name for the official submission:", saved.artist || state.me.name) || "").trim();
    if (!artist) return flash("Add a credit name to submit a design.", true);
    const creditUrl = (window.prompt("Artist link (optional):", saved.url || "") || "").trim();
    localStorage.setItem("habit_hero_credit", JSON.stringify({ artist, url: creditUrl }));
    if (!window.confirm(`License this design under CC-BY 4.0 and confirm it is your own work or that you have permission to share it?${design.remix_of ? ` It will be credited as a remix of ${design.remix_of}.` : ""}`)) return;
    const payload = {
      type: "habit-hero-design",
      version: 1,
      submitted_at: new Date().toISOString(),
      artist,
      credit_url: creditUrl || null,
      license: "CC-BY-4.0",
      design: kind === "gear"
        ? {
            kind: "gear", name: design.name, artist, credit_url: creditUrl || null, license: "CC-BY-4.0",
            slot: design.slot, rarity: design.rarity, color: design.color, accent: design.accent, pixels: design.pixels,
          }
        : kind === "furniture"
          ? {
              kind: "furniture", name: design.name, artist, credit_url: creditUrl || null, license: "CC-BY-4.0",
              slot: design.slot, rarity: design.rarity, price: design.price, color: design.color, accent: design.accent,
              pixels: design.pixels,
            }
          : {
              kind: "look", look_kind: design.kind, name: design.name, artist, credit_url: creditUrl || null,
              license: "CC-BY-4.0", data: design.data,
            },
    };
    if (design.remix_of) payload.design.remix_of = design.remix_of;
    // Open the GitHub submission form with everything filled in (GitHub issue
    // forms read field values from the URL), so nothing is downloaded. Very
    // big designs don't fit in a URL: then copy the design and say to paste it.
    const json = JSON.stringify(payload);
    const form = new URL("https://github.com/librarykaiju/habit-hero/issues/new");
    form.searchParams.set("template", "design-submission.yml");
    form.searchParams.set("title", `[Design] ${design.name}`);
    form.searchParams.set("artist", artist);
    if (creditUrl) form.searchParams.set("credit_url", creditUrl);
    const withDesign = new URL(form);
    withDesign.searchParams.set("design_json", json);
    if (withDesign.href.length <= SUBMIT_URL_MAX) {
      window.open(withDesign.href, "_blank", "noopener");
      flash("Opened the submission form on GitHub with your design filled in. Press Create there to send it.");
      return;
    }
    // Start the copy before opening the tab: iOS only allows it during the tap.
    const copied = copyText(JSON.stringify(payload, null, 2));
    window.open(form.href, "_blank", "noopener");
    copied.then(
      () => flash("Design copied. Paste it into the Design JSON box on the GitHub form, then press Create."),
      () => downloadJson(payload, `habit-hero-design-${slug(design.name)}.json`),
    );
  }
  const SUBMIT_URL_MAX = 8000;

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise((resolve, reject) => {
      const t = document.createElement("textarea");
      t.value = text;
      t.setAttribute("readonly", "");
      t.style.position = "fixed";
      t.style.opacity = "0";
      document.body.appendChild(t);
      t.select();
      const ok = document.execCommand && document.execCommand("copy");
      t.remove();
      ok ? resolve() : reject(new Error("copy failed"));
    });
  }

  // Last resort when copying isn't allowed: save the design as a file.
  function downloadJson(payload, filename) {
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1500);
    flash("Design saved as a file. Attach it to the GitHub submission form.");
  }

  const actions = {
    logout: () => logout(false),
    menu: () => { state.menuOpen = !state.menuOpen; render(); },
    tab: (el) => {
      if (HH.petCareLeave) HH.petCareLeave();
      state.tab = el.dataset.tab;
      state.menuOpen = false;
      state.playGame = null;
      localStorage.setItem(TAB_KEY, state.tab);
      render();
      window.scrollTo({ top: 0 });
    },
    "studio-open": () => openStudio(),
    "studio-close": () => closeStudio(),
    "studio-done": (el) => {
      closePopups();
      el.closest(".studio").classList.add("finishing");
      EDITORS[edNow()].preview(state[edNow()]);
    },
    "studio-back": (el) => el.closest(".studio").classList.remove("finishing"),
    "studio-pop": (el) => {
      const p = document.querySelector(`.studio-popup[data-popup="${el.dataset.pop}"]`), show = p && p.hidden;
      closePopups();
      if (show) p.hidden = false;
    },
    "shade-way": (el) => setShade(edNow(), el.dataset.way),
    "sel-all": () => { const ed = edNow(); pickUp(ed, cellsOf(state[ed][edLayer(ed)])); },
    "sel-flip": () => changeSel(edNow(), "flip"),
    "sel-copy": () => changeSel(edNow(), "copy"),
    "sel-delete": () => changeSel(edNow(), "delete"),
    "sel-place": () => dropSel(edNow()),
    "studio-mini": (el) => el.classList.toggle("tiny"),
    "studio-zoom": (el) => { if (el.dataset.dir === "fit") studioView.fit(); else studioView.zoom(el.dataset.dir === "in" ? 1.5 : 1 / 1.5); },
    "studio-pref": (el) => {
      if (el.dataset.pref === "fine") {
        if (finePoint()) localStorage.removeItem(FINE_KEY); else localStorage.setItem(FINE_KEY, "1");
        el.classList.toggle("primary", finePoint());
        el.setAttribute("aria-pressed", finePoint());
        el.closest(".studio").classList.toggle("fine", finePoint());
        if (finePoint()) { closePopups(); studioView.cross(); }
        return;
      }
      if (el.dataset.pref === "finger") localStorage.setItem(FINGER_KEY, fingerDraws() ? "no" : "yes");
      else if (localStorage.getItem(LEFTY_KEY)) localStorage.removeItem(LEFTY_KEY); else localStorage.setItem(LEFTY_KEY, "1");
      const on = el.dataset.pref === "finger" ? fingerDraws() : !!localStorage.getItem(LEFTY_KEY);
      el.classList.toggle("primary", on);
      el.setAttribute("aria-pressed", on);
      if (el.dataset.pref === "lefty") el.closest(".studio").classList.toggle("lefty", on);
    },
    "studio-discard": (el) => {
      const ed = el.dataset.ed, s = state[ed];
      if (s.draft && !confirm(s.id ? "Undo your unsaved changes to this design?" : "Throw away this drawing?")) return;
      dropDraft(ed, s.id);
      state[ed] = null;
      state.edit[EDITORS[ed].form] = null;
      render();
    },
    remix: (el) => remixDesign(el.dataset.kind, +el.dataset.id),
    edit: (el) => {
      state.edit[el.dataset.kind] = el.dataset.id ? parseInt(el.dataset.id, 10) : null;
      render();
      if (edOf(el.dataset.kind) && el.dataset.id) { openStudio(); return; }
      const form = root.querySelector(`[data-form="${el.dataset.kind}"]`);
      if (form && el.dataset.id) form.scrollIntoView({ behavior: "smooth", block: "center" });
    },
    tick: (el) => act(() => api("POST", "/habit/tick", { habit_id: +el.dataset.id, player_id: state.me.id, date: el.dataset.date }),
      (r) => (r && r.pending ? `Ticked. ${earned(r)} once a game master approves.` : `Ticked! ${earned(r)}`)),
    undo: (el) => act(() => api("POST", "/undo", { ledger_id: +el.dataset.id }), "Undone."),
    "goal-done": (el) => act(() => api("POST", "/goal/progress", { goal_id: +el.dataset.id, amount: 1 }), (r) => (r && r.pending ? "Sent for approval." : "Goal complete!")),
    redeem: (el) => {
      const r = (state.payload.rewards || []).find((x) => x.id === +el.dataset.id);
      if (!r || !confirm(`Spend ${r.price} gold on "${r.title}"?`)) return null;
      return act(() => api("POST", "/reward/redeem", { reward_id: r.id, player_id: state.me.id }), (res) => (res && res.pending ? "Asked your game master." : "Redeemed!"));
    },
    approve: (el) => act(() => api("POST", "/approve", { ledger_id: +el.dataset.id }), "Approved."),
    "approve-all": () => act(async () => {
      const out = [];
      for (const a of state.payload.pending || []) out.push(await api("POST", "/approve", { ledger_id: a.ledger_id }));
      return out;
    }, "All approved."),
    reject: (el) => act(() => api("POST", "/reject", { ledger_id: +el.dataset.id }), "Turned down."),
    "habit-pick": (el) => act(() => api("POST", "/habit/pick", { habit_id: +el.dataset.id }), (r) => (r && r.pending ? "Asked your game master." : "Habit added.")),
    "habit-pick-cancel": () => act(() => api("POST", "/habit/pick/cancel", {}), "Request taken back."),
    "habit-pick-ok": (el) => act(() => api("POST", "/habit/pick/ok", { pick_id: +el.dataset.id }), "Habit added to their sheet."),
    "habit-pick-no": (el) => act(() => api("POST", "/habit/pick/notyet", { pick_id: +el.dataset.id }), "Told them not yet."),
    "goal-idea": (el) => {
      const g = (state.payload.goal_ideas || []).find((x) => x.title === el.dataset.title);
      return g && act(() => api("POST", "/goal", { ...g, player_id: state.me.id }), state.me.is_kid ? "Sent to your game master." : "Goal added.");
    },
    "goal-ok": (el) => act(() => api("POST", "/goal/ok", { goal_id: +el.dataset.id }), "Goal approved."),
    "goal-no": (el) => act(() => api("POST", "/goal/notyet", { goal_id: +el.dataset.id }), "Goal set aside."),
    "goal-delete": (el) => confirm("Delete this goal?") && act(() => api("POST", "/goal/delete", { goal_id: +el.dataset.id }), "Goal deleted."),
    "bounty-reopen": (el) => act(() => api("POST", "/quest/reopen", { quest_id: +el.dataset.id }), "Back on the bounty board."),
    "quest-bounty": (el) => act(() => api("POST", "/quest/bounty", { quest_id: +el.dataset.id }), "Posted on the bounty board."),
    "quest-hide": (el) => act(() => api("POST", "/quest/hide", { quest_id: +el.dataset.id, hidden: el.dataset.hidden === "1" }), el.dataset.hidden === "1" ? "Quest put away. Bring it back any time." : "Quest is back on the board."),
    "forge-paint": (el) => setPaint("forge", el.dataset.paint),
    "furn-paint": (el) => setPaint("furn", el.dataset.paint),
    "furn-clear": () => { dropSel("furn"); remember("furn"); state.furn.px = new Map(); refreshFurn(); },
    "furniture-delete": (el) => confirm("Delete this furniture from the library?") && act(() => api("POST", "/furniture/delete", { id: +el.dataset.id }), "Furniture deleted."),
    "submit-furniture": (el) => {
      const item = (state.payload.furniture || []).find((i) => i.id === +el.dataset.id);
      if (item) exportDesign("furniture", item);
    },
    "draw-tool": (el) => setTool(el.dataset.ed, el.dataset.tool),
    "draw-toggle": (el) => toggleOpt(el.dataset.ed, el.dataset.opt),
    "draw-undo": (el) => stepHistory(el.dataset.ed, true),
    "draw-redo": (el) => stepHistory(el.dataset.ed, false),
    workshop: (el) => { state.workshop = el.dataset.tab; render(); },
    refresh: () => freshen(true),
    "message-delete": (el) => confirm("Delete this message? It will disappear for everyone.") &&
      act(() => api("POST", "/message/delete", { id: +el.dataset.id }), "Message deleted."),
    "quote-delete": (el) => act(() => api("POST", "/quote/delete", { id: +el.dataset.id }), "Taken off the bookshelf."),
    "sheet-tab": (el) => { state.sheetTab = el.dataset.tab; localStorage.setItem("habit_hero_sheet_tab", el.dataset.tab); render(); },
    "log-more": () => { state.logAll = !state.logAll; render(); },
    "shop-section": (el) => { state.shopSection = el.dataset.tab; localStorage.setItem("habit_hero_shop_section", el.dataset.tab); render(); },
    "gm-section": (el) => { state.gmSection = el.dataset.tab; localStorage.setItem("habit_hero_gm_section", el.dataset.tab); render(); window.scrollTo({ top: 0 }); },
    "model-paint": (el) => setPaint("model", el.dataset.paint),
    "model-clear": () => { dropSel("model"); remember("model"); state.model[state.model.layer] = new Map(); refreshModel(); },
    "look-delete": (el) => confirm("Delete this look?") && act(() => api("POST", "/looks/delete", { id: +el.dataset.id }), "Deleted."),
    "submit-look": (el) => {
      const look = (state.payload.custom_looks || []).find((c) => c.id === +el.dataset.id);
      if (look) exportDesign("look", look);
    },
    "forge-model": (el) => { state.forgeModel = el.dataset.model; localStorage.setItem("habit_hero_forge_model", el.dataset.model); render(); },
    "forge-template": (el) => applyTemplate(el.dataset.key),
    "forge-clear": () => { dropSel("forge"); remember("forge"); state.forge.px = new Map(); refreshForge(); },
    "item-delete": (el) => confirm("Delete this item from the library?") && act(() => api("POST", "/items/delete", { id: +el.dataset.id }), "Item deleted."),
    "item-add": (el) => act(() => api("POST", "/items/add", { item_key: el.dataset.key }), (r) => `${r ? r.name : "Gear"} is in your inventory.`),
    "submit-item": (el) => {
      const item = (state.payload.custom_items || []).find((i) => i.id === +el.dataset.id);
      if (item) exportDesign("gear", item);
    },
    "quest-delete": (el) => confirm("Delete this quest?") && act(() => api("POST", "/quest/delete", { quest_id: +el.dataset.id }), "Quest deleted."),
    "habit-delete": (el) => confirm("Delete this habit?") && act(() => api("POST", "/habit/delete", { habit_id: +el.dataset.id }), "Habit deleted."),
    "reward-delete": (el) => confirm("Delete this reward?") && act(() => api("POST", "/reward/delete", { id: +el.dataset.id }), "Reward deleted."),
    "armory-delete": (el) => confirm("Remove this from the armory?") && act(() => api("POST", "/armory/delete", { id: +el.dataset.id }), "Removed."),
    "player-delete": (el) => confirm(`Remove ${nameOf(+el.dataset.id)} and all their history? This cannot be undone.`) && act(() => api("POST", "/player/delete", { id: +el.dataset.id }), "Player removed."),
    "starter-pack": () => confirm("Add the starter pack? Anything with the same name as something you already have is skipped.") &&
      act(() => api("POST", "/starter-pack", {}), (r) => `Starter pack: ${plural((r && r.added_total) || 0, "item")} added${r && r.skipped_total ? `, ${r.skipped_total} already there` : ""}.`),
    "boss-skip": () => confirm("Skip this week's boss? A new boss arrives Monday. Nobody loses anything.") &&
      act(() => api("POST", "/boss/skip", {}), "This week's boss skipped."),
  };

  const forms = {
    passcode: (f) => onPasscode(f),
    login: (f) => onLogin(f, false),
    setup: (f) => onLogin(f, true),
    character: (f, d) => {
      const creator = !!f.dataset.creator;
      if (creator) { state.tab = "character"; localStorage.setItem(TAB_KEY, "character"); }
      return act(() => api("POST", "/character", { cls: d.cls, color: d.color, look: { ...lookFromForm(f), race: d.race || "human" } }),
        creator ? `Welcome, ${state.me.name}! Your adventure starts now.` : "Hero saved.");
    },
    "quest-done": (f, d) => act(() => api("POST", "/quest/done", { quest_id: +f.dataset.id, player_id: state.me.id, date: d.date || today() }),
      (r) => (r && r.pending ? `Logged. ${earned(r)} once a game master approves.` : `Quest done! ${earned(r)}`)),
    "goal-new": (f, d) => act(() => api("POST", "/goal", { title: d.title, size: d.size, stat: d.stat, player_id: state.me.id }), state.me.is_gm ? "Goal added." : "Sent to your game master."),
    "goal-give": (f, d) => {
      const g = (state.payload.goal_ideas || []).find((x) => x.title === d.title);
      const players = ids(d.players);
      if (!g || !players.length) return flash("Pick at least one hero.", true);
      return act(async () => { for (const id of players) await api("POST", "/goal", { ...g, player_id: id }); return {}; }, "Goal given.");
    },
    "habit-amount": (f, d) => act(() => api("POST", "/habit/log", {
      habit_id: +f.dataset.id, player_id: state.me.id, amount: parseInt(d.amount, 10) || 0, date: d.date || today(), what: d.what || "",
    }), (r) => (r && r.pending ? "Logged. Waiting for a game master." : `Logged! ${earned(r)}${r && r.bonus ? " Weekly target bonus!" : ""}`)),
    batch: async (f, d) => {
      const players = ids(d.players), dates = [].concat(d.dates || []);
      if (!players.length || !dates.length) return flash("Pick at least one hero and one day.", true);
      let ok = 0, skipped = 0;
      const results = [];
      for (const pid of players) {
        for (const day of dates) {
          try {
            const [kind, id] = d.what.split(":");
            if (kind === "amount") results.push(await api("POST", "/habit/log", { habit_id: +id, player_id: pid, amount: parseInt(d.amount, 10) || 0, date: day }));
            else results.push(kind === "quest"
              ? await api("POST", "/quest/done", { quest_id: +id, player_id: pid, date: day })
              : await api("POST", "/habit/tick", { habit_id: +id, player_id: pid, date: day }));
            ok++;
          } catch (e) { skipped++; }
        }
      }
      return act(async () => results, `Logged ${plural(ok, "entry", "entries")}${skipped ? `, skipped ${skipped} already done` : ""}.`);
    },
    item: (f, d) => act(() => api("POST", "/items", {
      id: state.forge.id, remix_id: state.forge.remix, name: d.name, slot: d.slot, rarity: d.rarity, color: d.color, accent: d.accent, pixels: forgePixels(state.forge),
    }).then((r) => finishDesign("forge", r)), (r) => `${r ? r.name : "Gear"} forged. Tap "Add to my inventory" to wear it.`),
    look: (f, d) => act(() => {
      const m = state.model;
      return api("POST", "/looks", { id: m.id, remix_id: m.remix, kind: m.kind, name: d.name, data: modelDef(m) })
        .then((r) => finishDesign("model", r));
    }, (r) => `${r ? r.name : "Look"} added. Heroes can pick it in Settings.`),
    furniture: (f, d) => act(() => api("POST", "/furniture", {
      id: state.furn.id, remix_id: state.furn.remix, name: d.name, slot: state.furn.slot, rarity: d.rarity,
      price: d.price === "" || d.price == null ? null : parseInt(d.price, 10),
      color: d.color, accent: d.accent, pixels: forgePixels(state.furn),
    }).then((r) => finishDesign("furn", r)), (r) => `${r ? r.name : "Furniture"} added to the Furniture shop.`),
    "item-swap": (f, d) => act(() => api("POST", "/items/swap", { inventory_id: +f.dataset.id, item_key: d.item_key })
      .then((r) => { state.swapItem = null; return r; }), (r) => (r ? `${r.name} took the place of ${r.replaced}.` : "Swapped.")),
    give: (f, d) => act(() => api("POST", "/items/give", { item_key: d.item_key, player_id: +d.player_id }), `Given to ${nameOf(+d.player_id)}.`),
    bonus: (f, d) => act(() => api("POST", "/bonus", { player_id: +d.player_id, xp: +d.xp || 0, gold: +d.gold || 0, stat_point: d.stat_point || null, reason: d.reason }), (r) => `Bonus given.${r && r.stat_point ? ` +1 ${r.stat_point}!` : ""}`),
    quest: (f, d) => act(() => api("POST", "/quest", {
      id: intOrNull(d.id), title: d.title, diff: d.diff, stat: d.stat, stats: [d.stat], repeats: parseInt(d.repeats, 10) || 1,
      party_id: intOrNull(d.party_id), assigned_to: ids(d.assigned_to), template: !!d.template,
      reopen_days: d.reopen_days ? parseInt(d.reopen_days, 10) : null,
    }).then((r) => { state.edit.quest = null; return r; }), (r) => (r && r.bounty ? "Posted on the bounty board." : "Quest saved.")),
    message: async (f, d) => {
      const to = d.to_player && d.to_player !== "party" ? parseInt(d.to_player, 10) : "party";
      const res = await act(() => api("POST", "/message", { to_player: to, body: d.body }), "Message sent.");
      if (res) {
        const list = document.querySelector(".msg-list");
        if (list && list.lastElementChild) list.lastElementChild.scrollIntoView({ block: "nearest" });
      }
      return res;
    },
    quote: (f, d) => act(() => api("POST", "/quote", { text: d.text, source: d.source, author: d.author }), "Added to the bookshelf."),
    habit: (f, d) => act(() => api("POST", "/habit", {
      id: intOrNull(d.id), title: d.title, stat: d.stat, week_aim: parseInt(d.week_aim, 10) || 7, trophy_enabled: !!d.trophy_enabled,
      trophy_item: d.trophy_item || "", trophy_title: "", party_id: intOrNull(d.party_id), assigned_to: ids(d.assigned_to), template: !!d.template,
      diff: d.diff || "easy", count_mode: d.count_mode || "tick", unit: d.unit || "", target: d.target === "" || d.target == null ? null : parseInt(d.target, 10),
    }).then((r) => { state.edit.habit = null; return r; }), "Habit saved."),
    reward: (f, d) => act(() => api("POST", "/reward", { title: d.title, price: parseInt(d.price, 10) || 0, party_id: intOrNull(d.party_id) }), "Reward added."),
    armory: (f, d) => act(() => api("POST", "/armory", { item_key: d.item_key, price: d.price === "" ? null : parseInt(d.price, 10), party_id: intOrNull(d.party_id) }), "Stocked."),
    player: (f, d) => {
      const body = { name: d.name, is_kid: !!d.is_kid, is_gm: !!d.is_gm, color: d.color, party_id: intOrNull(d.party_id) };
      if (d.id) body.id = parseInt(d.id, 10);
      if (d.pin) body.pin = d.pin;
      return act(() => api("POST", "/players", body).then((r) => { state.edit.player = null; return r; }), d.id ? "Player saved." : "Player added.");
    },
    settings: (f, d) => act(() => api("POST", "/settings", {
      backlog_days: parseInt(d.backlog_days, 10) || 0, kid_approval: !!d.kid_approval, pet_drawings: !!d.pet_drawings,
      habit_wait_easy: +d.habit_wait_easy, habit_wait_medium: +d.habit_wait_medium, habit_wait_hard: +d.habit_wait_hard,
      campaign_on: !!d.campaign_on, boss_on: !!d.boss_on, boss_hp_per_hero: parseInt(d.boss_hp_per_hero, 10) || 40,
      game_gold: !!d.game_gold, quiet_start: d.quiet_start, quiet_end: d.quiet_end,
      game_plays_per_day: Number.isFinite(parseInt(d.game_plays_per_day, 10)) ? parseInt(d.game_plays_per_day, 10) : 5,
    }), "Settings saved."),
    party: (f, d) => act(() => api("POST", "/parties", { name: d.name }), "Party added."),
  };

  // items.js and creatures.js add their own handlers here.
  Object.assign(actions, HH.pushActions, HH.storyActions);
  Object.assign(forms, HH.storyForms);
  HH.actions = actions;
  HH.forms = forms;
  HH.act = act;
  HH.api = api;
  HH.flash = flash;
  HH._roomState = () => ({ state });
  HH.rerender = render;

  root.addEventListener("click", (e) => {
    const el = e.target.closest("[data-act]");
    if (!el || !root.contains(el) || el.disabled) return;
    const fn = actions[el.dataset.act];
    if (fn) { e.preventDefault(); fn(el); }
  });
  actions["pick-skin"] = (el) => {
    const f = el.closest("form");
    const input = f && f.querySelector('input[name="skin"]');
    if (!input) return;
    input.value = el.dataset.color;
    previewLook(f);
  };
  actions["random-look"] = (el) => {
    const f = root.querySelector('[data-form="character"]');
    if (!f || !HH.AVATAR) return;
    const pick = (list) => list[Math.floor(Math.random() * list.length)];
    const set = (name, value) => { const i = f.querySelector(`[name="${name}"]`); if (i) i.value = value; };
    const race = pick(Object.keys(HH.AVATAR.RACES));
    const body = pick(["m", "f"]);
    const hairs = ["#2b2b2b", "#6b4226", "#a0522d", "#b5442a", "#e9c46a", "#d9d4cc", "#7692f9", "#f976e4"];
    const hair = pick(hairs);
    set("race", race);
    f.querySelector('[name="race"]').dispatchEvent(new Event("input", { bubbles: true }));
    set("body", body);
    set("hairStyle", pick(Object.keys(HH.AVATAR.HAIR_STYLES)));
    set("beardStyle", body === "m" && Math.random() < 0.35 ? pick(["short", "full"]) : "none");
    set("outfit", pick(Object.keys(HH.AVATAR.OUTFITS)));
    set("skin", pick(HH.AVATAR.RACES[race].skins));
    set("hair", hair);
    set("beard", hair);
    set("c2", pick(["#5d5878", "#3b3a4a", "#8f5a2f", "#226c77", "#962c4a"]));
    const colors = [...f.querySelectorAll('input[name="color"]')];
    const c = pick(colors);
    if (c) { c.checked = true; set("c1", c.value); }
    previewLook(f);
  };
  function previewLook(f) {
    const box = document.getElementById("look-preview");
    if (!box || !state.me) return;
    const look = lookFromForm(f);
    const chosen = f.querySelector('input[name="color"]:checked');
    box.innerHTML = heroAvatar({ ...state.me, color: chosen ? chosen.value : state.me.color }, look);
  }
  root.addEventListener("input", (e) => {
    const msgForm = e.target.closest('[data-form="message"]');
    if (msgForm && e.target.name === "body") {
      const counter = msgForm.querySelector(".msg-count");
      if (counter) counter.textContent = `${Array.from(e.target.value).length} / 200`;
    }
    const hf = e.target.closest('[data-form="habit"]');
    if (hf) {
      if (e.target.name === "count_mode") hf.dataset.count = e.target.value;
      if (e.target.name === "unit") { const l = hf.querySelector(".habit-unit-label"); if (l) l.textContent = `${e.target.value} a week`; }
    }
    const mf = e.target.closest('[data-form="look"]');
    if (mf && state.model) {
      const m = state.model, n = e.target.name;
      if (n === "kind") { state.model = { ...m, kind: e.target.value, paint: e.target.value === "race" ? "s" : "h", layer: "front" }; markDraft("model"); render(); return; }
      if (n === "name") { m.name = e.target.value; studioName(m.name); }
      if (n === "layer") { m.layer = e.target.value; dropSel("model"); }
      if (n === "accent") m.accent = e.target.value;
      if (n === "short" || n === "noEars") m[n] = e.target.checked;
      if (e.target.dataset.model === "mirror") m.mirror = e.target.checked;
      if (e.target.dataset.modelSkin) m.skins[+e.target.dataset.modelSkin] = e.target.value;
      if (["accent", "short", "noEars"].includes(n) || e.target.dataset.modelSkin) {
        const pal = HH.lookPalette(m.kind, modelBaseLook(m), { accent: m.accent });
        mf.querySelectorAll("[data-act=model-paint]").forEach((b) => { const i = b.querySelector(".chip"); if (i) i.style.background = pal[b.dataset.paint]; });
      }
      refreshModel(["short", "noEars"].includes(n) || !!e.target.dataset.modelSkin);
      return;
    }
    const ff = e.target.closest('[data-form="item"]');
    if (ff && state.forge) {
      const n = e.target.name, fs = state.forge;
      if (e.target.dataset.forge === "mirror") fs.mirror = e.target.checked;
      if (["name", "slot", "rarity", "color", "accent"].includes(n)) fs[n] = e.target.value; if (n === "name") studioName(fs.name);
      if (n === "color" || n === "accent") {
        const pal = HH.forgePalette(fs.color, fs.accent);
        ff.querySelectorAll("[data-act=forge-paint]").forEach((b) => { const i = b.querySelector(".chip"); if (i) i.style.background = pal[b.dataset.paint]; });
      }
      refreshForge();
      return;
    }
    const fu = e.target.closest('[data-form="furniture"]');
    if (fu && state.furn) {
      const n = e.target.name, fs = state.furn;
      if (n === "slot") {
        fs.slot = FURN_TYPES[e.target.value] ? e.target.value : "bed";
        const m = furnDims(fs);
        for (const key of [...fs.px.keys()]) {
          const [x, y] = key.split(",").map(Number);
          if (x >= m.cw || y >= m.ch) fs.px.delete(key);
        }
        fs.undo = [];
        fs.redo = [];
        fs.view = null;
        markDraft("furn");
        render();
        return;
      }
      if (["name", "rarity", "price", "color", "accent"].includes(n)) fs[n] = e.target.value; if (n === "name") studioName(fs.name);
      if (n === "color" || n === "accent") {
        const pal = HH.forgePalette(fs.color, fs.accent);
        fu.querySelectorAll("[data-act=furn-paint]").forEach((b) => { const i = b.querySelector(".chip"); if (i) i.style.background = pal[b.dataset.paint]; });
      }
      refreshFurn();
      return;
    }
    const f = e.target.closest('[data-form="character"]');
    if (!f) return;
    if (e.target.name === "race" && HH.AVATAR) {
      const race = allRaces()[e.target.value];
      const skin = f.querySelector('input[name="skin"]');
      const all = Object.values(allRaces()).flatMap((r) => r.skins);
      if (race && skin && (all.includes(skin.value) || !skin.value)) skin.value = race.skins[0];
      const wrap = f.querySelector(".skin-swatches");
      if (race && wrap) {
        wrap.querySelectorAll(".swatch-btn").forEach((b) => b.remove());
        wrap.insertAdjacentHTML("afterbegin", race.skins.map((c) => `<button type="button" class="swatch-btn" data-act="pick-skin" data-color="${c}" title="${c}" style="background:${c}"></button>`).join(""));
        const label = wrap.parentElement.querySelector(".field-label");
        if (label) label.textContent = e.target.value === "catfolk" ? "Fur" : "Skin";
      }
    }
    previewLook(f);
  });
  root.addEventListener("submit", (e) => {
    const f = e.target.closest("[data-form]");
    if (!f) return;
    const fn = forms[f.dataset.form];
    if (!fn) return;
    e.preventDefault();
    const btn = f.querySelector('[type="submit"]');
    if (btn) btn.disabled = true;
    Promise.resolve(fn(f, formData(f))).finally(() => { if (btn && document.body.contains(btn)) btn.disabled = false; });
  });

  // ------------------------------------------------------------------ weekly party boss UI

  // Stage tint behind a boss sprite (same mix as the mockup).
  function bossTint(b) { return HH.mix ? HH.mix(b.color || PILLS[2], "#fffcf6", 0.68) : PILLS[6]; }

  // The Party page "Party boss" panel. hurt=true plays the white frame + shake for one hit.
  function bossPanelHtml(payload, hurt) {
    const b = payload.boss;
    if (!b || !HH.bossSvg) return "";
    const defeated = !!b.defeated_on;
    const left = defeated ? 0 : b.left;
    const pct = b.hp ? Math.max(0, Math.min(100, Math.round(left / b.hp * 100))) : 0;
    const byId = Object.fromEntries((payload.players || []).map((p) => [p.id, p]));
    const hits = Object.keys(b.by_player || {}).map((id) => ({ p: byId[id], damage: b.by_player[id] || 0 })).filter((x) => x.p)
      .sort((a, c) => c.damage - a.damage || a.p.id - c.p.id);
    const maxD = Math.max(1, ...hits.map((x) => x.damage));
    const hitters = hits.map(({ p, damage }) => `<span class="boss-hitter"><i style="background:${esc(heroColor(p))}"></i>${esc(p.name)} <span class="boss-mini"><span style="width:${Math.round(damage / maxD * 100)}%;background:${esc(heroColor(p))}"></span></span><b class="num">${damage}</b></span>`).join("");
    const state = defeated ? "defeated" : hurt ? "hurt" : "normal";
    const days = b.days_left === 0 ? "Last day!" : `${b.days_left} day${b.days_left === 1 ? "" : "s"} left`;
    const foot = defeated
      ? `<span class="boss-days">Every helper: +10 gold and a treat</span><span class="boss-quip">Next boss Monday</span>`
      : `<span class="boss-days">${days}</span><span class="boss-quip">“${esc(b.line || b.intro || "")}”</span>`;
    const classes = ["panel", "party-boss", defeated ? "defeated" : "", b.rage ? "raging" : ""].filter(Boolean).join(" ");
    return `<section class="${classes}" id="party-boss">${titleBar("Party boss", PILLS[2], "")}
      ${defeated ? `<div class="boss-banner">Defeated!</div>` : ""}
      <div class="panel-body boss-body">
        <div class="boss-stage${hurt ? " hurt" : ""}" id="party-boss-stage" style="--boss-bg:${bossTint(b)}">${HH.bossSvg(b.sprite, { state, label: b.name })}</div>
        <div class="boss-info">
          <div class="boss-headline"><span class="boss-name">${esc(b.name)}</span><span class="boss-hp-num"><b>${left}</b> / ${b.hp} HP</span></div>
          <div class="bar boss-hp" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(b.name)} health"><div class="fill" style="width:${pct}%"></div></div>
          <div class="boss-hitters">${hitters}</div>
          <div class="boss-foot">${foot}</div>
        </div>
      </div>
    </section>`;
  }

  // Slim boss bar under "This week" on the character sheet.
  function bossSheetBar() {
    const b = state.payload && state.payload.boss;
    if (!b || !HH.bossSvg) return "";
    const defeated = !!b.defeated_on;
    const left = defeated ? 0 : b.left;
    const pct = b.hp ? Math.max(0, Math.min(100, Math.round(left / b.hp * 100))) : 0;
    const dealt = (b.by_player || {})[String(state.me.id)] || 0;
    return `<div class="sheet-boss${defeated ? " defeated" : ""}${b.rage ? " raging" : ""}">
      <div class="sheet-boss-sprite" style="--boss-bg:${bossTint(b)}">${HH.bossSvg(b.sprite, { state: defeated ? "defeated" : "normal", label: b.name })}</div>
      <div class="sheet-boss-info">
        <div class="boss-headline"><span class="boss-name">${esc(b.name)}</span>${defeated ? `<span class="pill tag boss-tag">Defeated!</span>` : ""}<span class="boss-hp-num"><b>${left}</b> / ${b.hp} HP</span></div>
        <div class="bar boss-hp" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${esc(b.name)} health"><div class="fill" style="width:${pct}%"></div></div>
        <div class="sheet-boss-foot"><span>You've dealt <b>${dealt}</b> damage</span><span class="boss-quip">${esc(defeated ? b.defeat_line : (b.line || b.intro || ""))}</span></div>
      </div>
    </div>`;
  }

  let bossFlashTimer = null;
  function bossFlash(msg) {
    let el = document.getElementById("flash-boss");
    if (!el) {
      el = document.createElement("div");
      el.id = "flash-boss";
      el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.className = "ok";
    clearTimeout(bossFlashTimer);
    bossFlashTimer = setTimeout(() => el.classList.add("hidden"), 3000);
  }

  // After an action: boss hits raise a toast, and the winning blow opens the level-up style moment.
  function showBossResult(prevBoss) {
    const next = state.payload && state.payload.boss;
    if (!prevBoss || !next || prevBoss.name !== next.name) return;
    const delta = Math.max(0, (next.damage || 0) - (prevBoss.damage || 0));
    if (delta > 0) bossFlash(`Hit the ${next.name} for ${delta}!`);
    if (!prevBoss.defeated_on && next.defeated_on) {
      showMoment({
        title: "Boss defeated!", color: PILLS[2],
        art: HH.bossSvg ? HH.bossSvg(next.sprite, { state: "defeated", label: next.name }) : "",
        headline: `${next.name} is defeated!`,
        sub: `${next.defeat_line || ""} Every hero who helped earned +10 gold and a treat.`.trim(),
        path: "~/boss/defeated.txt",
      });
    }
  }

  // ------------------------------------------------------------------ kitchen party view

  // The Party page doubles as the kitchen screen: a room spotlight that cycles
  // through the heroes, a card per hero, the bounty board, today's feed and the
  // party's week. It refetches every minute and moves the spotlight every 15 s.
  let partySpot = 0;
  let partyBossSeen = null, bossHurtTimer = null;
  function partyHeroInfo(payload, p) {
    const t = today();
    const week = p.week || {};
    const habits = (payload.habits || []).filter((h) => !h.template && (!jsonList(h.assigned_to).length || jsonList(h.assigned_to).includes(p.id)));
    const ticks = habits.filter((h) => (h.count_mode || "tick") === "tick");
    const doneToday = ticks.filter((h) => ((week.habits || {})[h.id] || []).includes(t));
    const quests = (payload.quests || []).filter((q) => !q.hidden && !q.bounty && !q.template && jsonList(q.assigned_to).includes(p.id));
    const questsLeft = quests.filter((q) => ((week.quests || {})[q.id] || 0) < q.repeats);
    const pet = (payload.pets || []).find((x) => x.player_id === p.id && x.active);
    return { week, ticks, doneToday, quests, questsLeft, pet };
  }

  function renderPartySpotlight(payload, players) {
    const box = document.getElementById("party-spot");
    if (!box || !players.length || !HH.roomSceneFor) return;
    const p = players[partySpot % players.length];
    const scene = HH.roomSceneFor({ payload }, p);
    box.innerHTML = `${titleBar(`${p.name}'s room`, heroColor(p), "")}
      <div class="party-room">${scene.svg}</div>
      <div class="panel-body party-room-foot"><p class="room-caption">${scene.caption}</p>
        <div class="party-dots">${players.map((x, k) => `<i class="${k === partySpot % players.length ? "on" : ""}" style="${k === partySpot % players.length ? `background:${esc(heroColor(x))}` : ""}"></i>`).join("")}</div></div>`;
  }

  function renderPartyQuote(payload) {
    const box = document.getElementById("party-quote");
    if (!box) return;
    const all = (HH.BOOK_QUOTES || []).concat(payload.quotes || []);
    if (!all.length) { box.innerHTML = ""; return; }
    const q = all[Math.floor(partySpot / 3) % all.length];
    box.innerHTML = `<blockquote class="party-quote-text">${esc(q.text)}</blockquote>
      <div class="party-quote-src">${esc(q.source || "")}${q.author ? `<span>, ${esc(q.author)}</span>` : ""}</div>`;
  }

  // Latest three party messages from the last three days for the kitchen screen. Private messages are
  // excluded even for a logged-in viewer (the wall-screen payload already leaves them out on the server).
  function partyMessagesHtml(payload) {
    const cutoff = Date.now() - 3 * 24 * 60 * 60 * 1000;
    const recent = (payload.messages || []).filter((m) => {
      if (m.to_player != null) return false;
      const d = parseServerTime(m.created);
      return !!(d && d.getTime() >= cutoff);
    });
    const shown = recent.slice(-3);
    if (!shown.length) return "";
    const byId = Object.fromEntries((payload.players || []).map((p) => [p.id, p]));
    const lines = shown.map((m) => {
      const sender = byId[m.from_player];
      const color = sender ? heroColor(sender) : PILLS[4];
      const name = m.from_name || (sender && sender.name) || "Someone";
      return `<div class="party-message"><span class="msg-from" style="background:${esc(color)}">${esc(name)}</span>` +
        `<span class="party-message-text">${esc(m.body)}</span><span class="party-message-time">${esc(messageTime(m.created))}</span></div>`;
    }).join("");
    return `<section class="panel party-messages" id="party-messages">${titleBar("Messages", PILLS[6], "")}` +
      `<div class="panel-body party-message-list">${lines}</div></section>`;
  }

  async function renderParty() {
    try {
      const payload = await api("GET", "/payload");
      state.payload = payload;
      state.me = payload.me;
      if (HH.setCustomLooks) HH.setCustomLooks(payload.custom_looks);
      const players = (payload.players || []).slice().sort((a, b) => (b.xp || 0) - (a.xp || 0));
      const byId = Object.fromEntries(players.map((p) => [p.id, p]));
      const now = new Date();
      const t = today();
      const cards = players.map((p) => {
        const lp = levelProgress(p.xp);
        const color = heroColor(p);
        const x = partyHeroInfo(payload, p);
        return `<section class="panel party-card">${titleBar(p.name, color, "")}
          <div class="panel-body">
            <div class="row"><div class="party-avatar">${heroAvatar(p)}</div>
              <div><div class="lvl">Lv ${lp.level}</div><div class="cls">${esc(p.cls || "Adventurer")}</div></div>
              ${x.pet && HH.creatureSvg ? `<div class="pet-mini" style="margin-left:auto" title="${esc(x.pet.name)}">${HH.creatureSvg(x.pet, { mood: x.pet.mood })}</div>` : ""}</div>
            ${bar(lp.pct, color)}
            <div class="meta"><span class="num">${p.xp || 0} XP</span>·<span class="num">${p.gold || 0} gold</span>${x.pet ? `·<span>${x.pet.stage === "egg" ? "an egg is warming up" : `${esc(x.pet.name)} is ${esc(x.pet.mood || "happy")}`}</span>` : ""}</div>
            <div class="party-today">
              <div><b>${x.doneToday.length}/${x.ticks.length}</b> habits today</div>
              ${x.ticks.length ? `<div class="habit-dots">${x.ticks.map((h) => { const on = x.doneToday.includes(h); return `<i class="${on ? "on" : ""}" style="${on ? `background:${esc(color)}` : ""}" title="${esc(h.title)}"></i>`; }).join("")}</div>` : ""}
              ${x.questsLeft.length ? `<div class="party-left">Quests left: ${x.questsLeft.slice(0, 3).map((q) => esc(q.title)).join(", ")}${x.questsLeft.length > 3 ? ` +${x.questsLeft.length - 3}` : ""}</div>`
                : x.quests.length ? `<div class="party-left">All quests done this week!</div>` : ""}
            </div>
          </div></section>`;
      }).join("");

      // Boss panel: play the hurt frame when damage went up since the last refresh.
      const boss = payload.boss;
      let bossHurt = false;
      if (boss) {
        bossHurt = !!(partyBossSeen && partyBossSeen.name === boss.name && !partyBossSeen.defeated && !boss.defeated_on
          && (boss.damage || 0) > partyBossSeen.damage);
        partyBossSeen = { name: boss.name, damage: boss.damage || 0, defeated: !!boss.defeated_on };
      } else {
        partyBossSeen = null;
      }

      const bounties = (payload.quests || []).filter((q) => q.bounty && !q.hidden);
      const open = bounties.filter((q) => !q.claimed_by);
      const shown = open.slice(0, 3);
      const bountyBody = open.length ? `<ul class="party-bounties">
          ${shown.map((q) => `<li><b>${esc(q.title)}</b><span class="pill tag diff-${esc(q.diff)}">${esc(q.diff)}</span><span class="num">+${q.gold} gold</span></li>`).join("")}
          ${open.length > shown.length ? `<li class="muted">and ${open.length - shown.length} more on the board</li>` : ""}
        </ul>` : `<p class="empty">No bounties up right now.</p>`;

      const feed = (payload.ledger || []).filter((l) => !l.undone && l.log_date >= addDays(t, -1) && byId[l.player_id] && ["quest", "habit", "goal", "reward", "bonus"].includes(l.kind))
        .sort((a, b) => String(b.log_date).localeCompare(String(a.log_date)) || String(b.created).localeCompare(String(a.created))).slice(0, 4);
      const feedBody = feed.length ? `<ul class="party-feed">${feed.map((l) => {
        const p = byId[l.player_id];
        const what = l.kind === "reward" ? `cashed in ${esc(l.note || "a reward")}` : esc(l.note || l.kind);
        return `<li><i style="background:${esc(heroColor(p))}"></i><b>${esc(p.name)}</b> ${l.kind === "reward" ? what : `· ${what}`}${l.xp ? ` <span class="num">+${l.xp} XP</span>` : ""}${l.stat_point ? ` <span class="num">+1 ${esc(l.stat_point)}</span>` : ""}${l.pending ? ` <span class="pill tag">waiting</span>` : ""}<span class="when">${l.log_date === t ? "today" : "yesterday"}</span></li>`;
      }).join("")}</ul>` : `<p class="empty">Nothing yet today. Who's first?</p>`;

      const tot = players.reduce((a, p) => {
        const w = p.week || {};
        a.quests += Object.values(w.quests || {}).reduce((s, n) => s + n, 0);
        a.days += Object.values(w.habits || {}).reduce((s, d) => s + d.length, 0);
        a.minutes += w.fit_minutes || 0;
        return a;
      }, { quests: 0, days: 0, minutes: 0 });
      const weekBody = `<div class="big-numbers">
        <div><div class="n">${tot.quests}</div><div class="l">quests done</div></div>
        <div><div class="n">${tot.days}</div><div class="l">habit days</div></div>
        <div><div class="n">${tot.minutes}</div><div class="l">active minutes</div></div>
      </div>`;

      root.innerHTML = `
        <div class="party-head">
          <div class="brand"><span class="logo">${logoSvg()}</span> ${esc(((payload.parties || [])[0] || {}).name || "The party")}</div>
          <div class="clock">${now.toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric" })} · ${now.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</div>
        </div>
        <div class="party-grid party-top">${cards}</div>
        <div class="party-layout">
          <div class="party-main">
            <section class="panel party-spot" id="party-spot"></section>
            ${partyMessagesHtml(payload)}
          </div>
          <div class="party-side">
            ${bossPanelHtml(payload, bossHurt)}
            ${HH.partyStory(ctx()) || panel("From the bookshelf", PILLS[7], "", `<div id="party-quote"></div>`)}
            ${panel("This week", PILLS[6], "", weekBody)}
            ${panel("Today in the party", PILLS[1], "", feedBody)}
            ${panel("Bounty board", PILLS[3], "", bountyBody)}
          </div>
        </div>
        <p class="muted small-text party-foot">Updates every minute. <a href="/">Open the app</a></p>`;
      state.partyPlayers = players;
      renderPartySpotlight(payload, players);
      renderPartyQuote(payload);
      if (bossHurt && boss) {
        clearTimeout(bossHurtTimer);
        bossHurtTimer = setTimeout(() => {
          const stage = document.getElementById("party-boss-stage");
          const cur = state.payload && state.payload.boss;
          if (stage && stage.isConnected && cur && cur.name === boss.name) {
            stage.classList.remove("hurt");
            stage.innerHTML = HH.bossSvg(boss.sprite, { state: "normal", label: boss.name });
          }
        }, 450);
      }
    } catch (err) {
      if (err.status === 401) return showLogin(false, "Log in once on this screen to show the party.");
      root.innerHTML = `<p class="error">Could not load the party: ${esc(err.message)}</p>`;
    }
  }

  let partyTimer = null, spotTimer = null;
  function startParty() {
    renderParty();
    clearInterval(partyTimer);
    clearInterval(spotTimer);
    partyTimer = setInterval(renderParty, 60000);
    // Start on a different quote each time the screen loads.
    partySpot = Math.floor(Math.random() * 60) * 3;
    spotTimer = setInterval(() => {
      partySpot += 1;
      if (state.payload && state.partyPlayers) renderPartySpotlight(state.payload, state.partyPlayers);
      if (state.payload && partySpot % 3 === 0) renderPartyQuote(state.payload);
    }, 15000);
  }

  // ------------------------------------------------------------------ opening from an alert

  // An alert opens the page it is about: messages, the approval queue or Settings.
  function goTo(tab) {
    if (!["messages", "gm", "settings"].includes(tab)) return;
    if (HH.petCareLeave) HH.petCareLeave();
    state.tab = tab;
    state.menuOpen = false;
    state.playGame = null;
    if (tab === "gm") state.gmSection = "today";
  }
  if ("serviceWorker" in navigator && state.view === "app") {
    navigator.serviceWorker.addEventListener("message", async (e) => {
      if (!e.data || e.data.habitHeroOpen === undefined || !state.payload) return;
      goTo(e.data.habitHeroOpen);
      try { await loadPayload(); } catch (err) { if (err.status === 401) return logout(true); }
      render();
    });
  }

  // ------------------------------------------------------------------ boot

  async function boot() {
    let needsSetup = false;
    try { needsSetup = !!(await api("GET", "/setup")).needs_setup; } catch (e) { /* server down: fall through */ }
    if (needsSetup) {
      state.token = null;
      localStorage.removeItem(TOKEN_KEY);
      return showLogin(true);
    }
    if (state.view === "party") {
      if (!state.token && !SCREEN_KEY) return showLogin(false, "Log in once on this screen to show the party.");
      return startParty();
    }
    if (!state.token) return showLogin(false);
    try {
      await loadPayload();
      const wanted = new URLSearchParams(location.search).get("open");
      if (wanted) { goTo(wanted); history.replaceState(null, "", location.pathname); } else restoreStudio();
      render();
      checkLevelUp();
      if (HH.pushSync) HH.pushSync();
    } catch (err) {
      if (err.status === 401) return logout(true);
      showLogin(false, "Could not reach the server: " + err.message);
    }
  }

  // ------------------------------------------------------------ staying fresh
  // The Home Screen app has no reload button and can sit open for days, so it
  // checks for new data (and a new version of the app) when it comes back to the
  // front, every couple of minutes while open, and when Refresh is pressed.
  const loadedVersion = (document.querySelector('script[src*="app.js?v="]') || { src: "" }).src.split("v=")[1] || "";
  let lastFresh = Date.now();
  let freshening = false;
  async function newVersionOut() {
    try {
      const html = await (await fetch("/", { cache: "no-store" })).text();
      const m = html.match(/app\.js\?v=([\w.-]+)/);
      return !!(m && loadedVersion && m[1] !== loadedVersion);
    } catch (e) { return false; }
  }
  function busyTyping() {
    const a = document.activeElement;
    return !!(a && a !== document.body && a.matches && a.matches("input, textarea, select, [contenteditable]"));
  }
  async function freshen(manual) {
    if (freshening || state.view !== "app" || !state.token || !state.payload) return;
    // Don't wipe a half-filled form, a drawing, a pet game, a pet care session, an open field guide or a half-typed message.
    const msgDraft = document.querySelector('[data-form="message"] textarea');
    if (!manual && (busyTyping() || state.tab === "workshop" || document.querySelector(".game-full") ||
        document.querySelector(".pet-stage.brushing, .train-dock, .fg-overlay") || (msgDraft && msgDraft.value.trim()) ||
        (HH.storyDrafting && HH.storyDrafting()))) return;
    freshening = true;
    try {
      if (await newVersionOut()) { location.reload(); return; }
      await loadPayload();
      render();
      if (manual) flash("Up to date.");
    } catch (err) {
      if (err.status === 401) return logout(true);
      if (manual) flash(err.message, true);
    } finally {
      freshening = false;
    }
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && Date.now() - lastFresh > 15000) freshen(false);
  });
  window.addEventListener("pageshow", (e) => { if (e.persisted) freshen(false); });
  setInterval(() => {
    if (document.visibilityState === "visible" && Date.now() - lastFresh > 110000) freshen(false);
  }, 30000);

  boot();
})();
