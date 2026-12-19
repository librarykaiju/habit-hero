// Habit Hero front-end (Phase 1 functional UI)
(function () {
  "use strict";

  const API = "/api";
  const TOKEN_KEY = "habit_hero_token";
  const TAB_KEY = "habit_hero_tab";
  const STATS = ["STR", "CON", "DEX", "INT", "WIS", "CHA"];
  const STAT_NAMES = {
    STR: "Fitness",
    CON: "Healthy habits",
    DEX: "Chores",
    INT: "Reading and learning",
    WIS: "Self-care",
    CHA: "Kindness and helping",
  };
  const DIFFS = ["easy", "medium", "hard", "epic"];
  const GOAL_SIZES = ["small", "big", "huge", "legendary"];
  const STAT_OPTIONS = ["STR", "CON", "DEX", "INT", "WIS", "CHA"];
  const CLASSES = [
    "Adventurer", "Ranger", "Bard", "Paladin", "Wizard", "Rogue",
    "Cleric", "Druid", "Monk", "Barbarian", "Artificer",
  ];
  const PILL_COLORS = [
    "#f976e4", "#f9769b", "#f99176", "#f9c076",
    "#76f9af", "#76e9f9", "#76d4f9", "#7692f9",
  ];
  const LOOK_DEFAULTS = {
    hair: "#6b4226",
    eyes: "#3b82f6",
    beard: "#6b4226",
    skin: "#f5d0a9",
  };

  let state = {
    me: null,
    payload: null,
    token: localStorage.getItem(TOKEN_KEY),
    view: document.body.dataset.view || "app",
    tab: localStorage.getItem(TAB_KEY) || "character",
    message: null,
    error: null,
  };

  const app = document.getElementById("app");
  const partyEl = document.getElementById("party");

  function esc(s) {
    if (s == null) return "";
    return String(s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtDate(d) {
    const date = new Date(d + "T00:00:00");
    return date.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  }

  function isoToday() {
    return new Date().toISOString().slice(0, 10);
  }

  function levelOf(xp) {
    if (xp <= 0) return 1;
    let lo = 1, hi = 1;
    while (50 * hi * (hi - 1) <= xp) hi *= 2;
    while (lo < hi) {
      const mid = Math.floor((lo + hi + 1) / 2);
      if (50 * mid * (mid - 1) <= xp) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  function xpForLevel(l) {
    return 50 * l * (l - 1);
  }

  function statScore(xp) {
    return Math.min(30, 10 + Math.floor(Math.sqrt((xp || 0) / 25)));
  }

  function statMod(score) {
    return Math.floor((score - 10) / 2);
  }

  function playerColor(p) {
    return p && p.color ? p.color : "#76f9af";
  }

  function backlogDates() {
    const out = [];
    const today = new Date();
    for (let i = 0; i < 14; i++) {
      const d = new Date(today);
      d.setDate(today.getDate() - i);
      out.push(d.toISOString().slice(0, 10));
    }
    return out;
  }

  async function api(method, path, body) {
    const opts = {
      method,
      headers: { "Content-Type": "application/json" },
    };
    if (state.token) {
      opts.headers["Authorization"] = "Bearer " + state.token;
    }
    if (body !== undefined) {
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(API + path, opts);
    let data = null;
    const text = await res.text();
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (e) {
        data = { error: text };
      }
    }
    if (!res.ok) {
      const err = new Error((data && data.error) || "HTTP " + res.status);
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function setMessage(msg, isError) {
    state.message = msg;
    state.error = isError;
    renderFlash();
  }

  function clearFlash() {
    state.message = null;
    state.error = null;
    renderFlash();
  }

  function renderFlash() {
    let el = document.getElementById("flash");
    if (!el) {
      el = document.createElement("div");
      el.id = "flash";
      document.body.insertBefore(el, document.body.firstChild);
    }
    if (state.message) {
      el.className = state.error ? "error" : "success";
      el.textContent = state.message;
      el.style.cssText = "padding:0.75rem;border:3px solid #232136;background:#fffcf6;margin:0 1rem 1rem;box-shadow:8px 8px 0 0 #232136;";
      el.classList.remove("hidden");
    } else {
      el.classList.add("hidden");
    }
  }

  async function loadPayload() {
    state.payload = await api("GET", "/payload");
    state.me = state.payload.me;
  }

  async function init() {
    if (state.view === "party") {
      renderParty();
      setInterval(renderParty, 30000);
      return;
    }

    try {
      await loadPayload();
      renderTabs();
    } catch (err) {
      if (err.status === 401) {
        showLogin();
      } else {
        setMessage("Server error: " + err.message, true);
        showLogin();
      }
    }
  }

  function showLogin(isFirstRun) {
    if (!app) return;
    app.innerHTML = `
      <div class="panel" style="max-width:420px;margin:2rem auto;">
        <div class="panel-title" style="background:#f9c076;">
          <span>${isFirstRun ? "Create first GM" : "Habit Hero"}</span>
          <span class="path">~/heroes/login.txt</span>
        </div>
        <div class="panel-body">
          ${isFirstRun ? `<p class="muted">Database is empty. Create the first Game Master account.</p>` : ""}
          <form id="login-form">
            <div class="form-row"><label for="name">Name</label><input id="name" name="name" required autofocus></div>
            <div class="form-row"><label for="secret">${isFirstRun ? "Password" : "PIN / Password"}</label><input id="secret" name="secret" type="password" required></div>
            ${isFirstRun ? `
              <div class="form-row"><label>Adult</label><input type="checkbox" checked disabled> <span class="muted">First account is always an adult GM.</span></div>
            ` : ""}
            <div class="form-row" style="margin-top:1rem;">
              <button type="submit" class="primary">${isFirstRun ? "Create GM" : "Log in"}</button>
            </div>
          </form>
          <div id="login-error" class="error" style="margin-top:0.75rem;"></div>
        </div>
      </div>
    `;
    document.getElementById("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const name = document.getElementById("name").value.trim();
      const secret = document.getElementById("secret").value;
      const errEl = document.getElementById("login-error");
      errEl.textContent = "";
      try {
        let res;
        if (isFirstRun) {
          // First-run endpoint creates the GM and returns a session token.
          res = await api("POST", "/players", { name, pin: secret, is_kid: false, color: PILL_COLORS[0], device: "web" });
        } else {
          // Login accepts either a PIN or a password.
          res = await api("POST", "/login", { name, pin: secret, device: "web" });
        }
        state.token = res.token;
        localStorage.setItem(TOKEN_KEY, res.token);
        await loadPayload();
        renderTabs();
      } catch (err) {
        errEl.textContent = err.message;
      }
    });
  }

  function renderTabs() {
    if (!app || !state.payload) return;
    const p = state.me;
    const level = levelOf(p.xp || 0);
    const nextXp = xpForLevel(level + 1);
    const prevXp = xpForLevel(level);
    const pct = Math.max(0, Math.min(100, Math.round(((p.xp || 0) - prevXp) / (nextXp - prevXp) * 100)));
    const color = playerColor(p);

    app.innerHTML = `
      <header class="app-header">
        <h1>Habit Hero</h1>
        <div class="player-summary">
          <div class="pill" style="border-color:var(--ink);"><strong>${esc(p.name)}</strong> — Lv ${level}</div>
          <div>
            <div class="xp-bar"><div class="fill" style="width:${pct}%;background:${color};"></div></div>
            <div class="muted" style="font-size:0.8rem;">${p.xp || 0} / ${nextXp} XP</div>
          </div>
          <div class="pill">${p.gold || 0} gold</div>
          <button id="logout-btn" class="small">Log out</button>
        </div>
      </header>
      <nav class="tab-bar" id="tab-bar">
        <button data-tab="character" class="${state.tab === "character" ? "active" : ""}">Character Sheet</button>
        <button data-tab="bounty" class="${state.tab === "bounty" ? "active" : ""}">Bounty Board</button>
        <button data-tab="inventory" class="${state.tab === "inventory" ? "active" : ""}">Inventory</button>
        <button data-tab="pet" class="${state.tab === "pet" ? "active" : ""}">Pet</button>
        ${p.is_gm ? `<button data-tab="gm" class="${state.tab === "gm" ? "active" : ""}">Game Master</button>` : ""}
      </nav>
      <div id="tab-content"></div>
    `;

    document.getElementById("logout-btn").addEventListener("click", logout);
    document.getElementById("tab-bar").addEventListener("click", (e) => {
      if (e.target.dataset.tab) {
        state.tab = e.target.dataset.tab;
        localStorage.setItem(TAB_KEY, state.tab);
        renderTabs();
      }
    });

    const content = document.getElementById("tab-content");
    if (state.tab === "character") content.innerHTML = renderCharacter();
    else if (state.tab === "bounty") content.innerHTML = renderBounty();
    else if (state.tab === "inventory") content.innerHTML = renderInventory();
    else if (state.tab === "pet") content.innerHTML = renderPet();
    else if (state.tab === "gm") content.innerHTML = renderGM();

    attachTabListeners();
  }

  async function logout() {
    try { await api("POST", "/logout", {}); } catch (e) {}
    state.token = null;
    state.me = null;
    state.payload = null;
    localStorage.removeItem(TOKEN_KEY);
    showLogin();
  }

  function panel(title, color, path, body) {
    return `
      <div class="panel">
        <div class="panel-title" style="background:${color};">
          <div class="dots"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>
          <span>${esc(title)}</span>
          <span class="path">${esc(path)}</span>
        </div>
        <div class="panel-body">${body}</div>
      </div>
    `;
  }

  function getLook(p) {
    if (p && p.look && typeof p.look === "object") return { ...LOOK_DEFAULTS, ...p.look };
    return { ...LOOK_DEFAULTS };
  }

  function classOptions(current) {
    const known = new Set(CLASSES);
    if (current && !known.has(current)) {
      return `<option value="${esc(current)}" selected>${esc(current)} (custom)</option>` + CLASSES.map((c) => `<option value="${esc(c)}" ${c === current ? "selected" : ""}>${esc(c)}</option>`).join("");
    }
    return CLASSES.map((c) => `<option value="${esc(c)}" ${c === current ? "selected" : ""}>${esc(c)}</option>`).join("");
  }

  function colorSwatchesHtml(name, current) {
    return PILL_COLORS.map((c) => `
      <label style="display:inline-block;cursor:pointer;margin:2px;">
        <input type="radio" name="${name}" value="${esc(c)}" ${c === current ? "checked" : ""} style="display:none;">
        <span style="display:inline-block;width:28px;height:28px;background:${esc(c)};border:3px solid var(--ink);box-shadow:2px 2px 0 0 var(--ink);"></span>
      </label>
    `).join("");
  }

  function renderCharacter() {
    const p = state.me;
    const level = levelOf(p.xp || 0);
    const nextXp = xpForLevel(level + 1);
    const prevXp = xpForLevel(level);
    const pct = Math.max(0, Math.min(100, Math.round(((p.xp || 0) - prevXp) / (nextXp - prevXp) * 100)));
    const color = playerColor(p);
    const cls = p.cls || "Adventurer";
    const look = getLook(p);

    const stats = STATS.map((s) => {
      const xp = (p.stats && p.stats[s]) || 0;
      const score = statScore(xp);
      const mod = statMod(score);
      const modStr = mod >= 0 ? `+${mod}` : `${mod}`;
      return `
        <div class="stat-box">
          <div style="font-size:0.75rem;color:var(--muted);">${esc(s)}</div>
          <div style="font-size:0.7rem;">${esc(STAT_NAMES[s])}</div>
          <div class="score">${score}</div>
          <div class="mod">${modStr}</div>
        </div>
      `;
    }).join("");

    return `
      <div class="row">
        <div class="col" style="flex:0 0 auto;">
          ${panel("Hero", color, "~/heroes/" + p.name.toLowerCase() + ".sheet", `
            <div class="avatar-placeholder" style="background:${color};">
              <span>${esc(p.name)}<br>${esc(cls)}</span>
            </div>
            <p class="muted" style="text-align:center;margin:0.5rem 0 0;">${esc(cls)} — Lv ${level}</p>
          `)}
        </div>
        <div class="col">
          ${panel("Stats", color, "~/heroes/stats.txt", `
            <div class="stat-grid">${stats}</div>
            <p class="muted">Stat XP is tracked per hero in future phases. For now scores start at 10.</p>
          `)}
        </div>
      </div>
      ${panel("Character", color, "~/heroes/edit.sheet", `
        <form id="char-form">
          <div class="form-row"><label>Class</label><select name="cls">${classOptions(cls)}</select></div>
          <div class="form-row"><label>Hero color</label><div>${colorSwatchesHtml("color", color)}</div></div>
          <div class="form-row"><label>Hair</label><input type="color" name="hair" value="${esc(look.hair)}"></div>
          <div class="form-row"><label>Eyes</label><input type="color" name="eyes" value="${esc(look.eyes)}"></div>
          <div class="form-row"><label>Beard</label><input type="color" name="beard" value="${esc(look.beard)}"></div>
          <div class="form-row"><label>Skin</label><input type="color" name="skin" value="${esc(look.skin)}"></div>
          <div class="form-row"><button type="submit" class="primary">Save hero</button></div>
        </form>
      `)}
      ${panel("Progress", color, "~/heroes/xp.txt", `
        <p><strong>Level ${level}</strong></p>
        <div class="xp-bar" style="width:100%;max-width:320px;"><div class="fill" style="width:${pct}%;background:${color};"></div></div>
        <p class="muted">${p.xp || 0} / ${nextXp} XP to level ${level + 1}</p>
        <p><strong>${p.gold || 0} gold</strong></p>
      `)}
    `;
  }

  async function saveCharacter(ev) {
    ev.preventDefault();
    const form = ev.target;
    const fd = new FormData(form);
    const cls = fd.get("cls");
    const color = fd.get("color");
    const look = {
      hair: fd.get("hair"),
      eyes: fd.get("eyes"),
      beard: fd.get("beard"),
      skin: fd.get("skin"),
    };
    try {
      const updated = await api("POST", "/character", { cls, color, look });
      state.me = { ...state.me, ...updated, cls, look };
      state.payload.players = (state.payload.players || []).map((pl) =>
        pl.id === updated.id ? { ...pl, ...updated, cls, look } : pl
      );
      setMessage("Hero saved", false);
      renderTabs();
    } catch (err) {
      setMessage(err.message, true);
    }
  }

  function renderBounty() {
    const sections = [];
    sections.push(renderQuestSection());
    sections.push(renderHabitSection());
    sections.push(renderGoalSection());
    sections.push(renderFitnessSection());
    return `<div class="list">${sections.join("")}</div>`;
  }

  function getMyQuests() {
    const id = state.me.id;
    return (state.payload.quests || []).filter((q) => {
      const assigned = JSON.parse(q.assigned_to || "[]");
      return assigned.includes(id);
    });
  }

  function getMyHabits() {
    const id = state.me.id;
    return (state.payload.habits || []).filter((h) => {
      const assigned = JSON.parse(h.assigned_to || "[]");
      return assigned.includes(id);
    });
  }

  function getMyGoals() {
    return (state.payload.goals || []).filter((g) => g.player_id === state.me.id);
  }

  function getMyFitnessTarget() {
    return (state.payload.settings || {}).fitness_target || 150;
  }

  function dateSelectHtml(name, defaultValue) {
    const dates = backlogDates();
    return `<select name="${name}" class="date-select">
      ${dates.map((d) => `<option value="${d}" ${d === defaultValue ? "selected" : ""}>${fmtDate(d)}</option>`).join("")}
    </select>`;
  }

  function renderQuestSection() {
    const quests = getMyQuests();
    if (!quests.length) {
      return panel("Quests", "#f9c076", "~/bounty/quests.txt", "<p class=\"muted\">No quests assigned. Ask your GM to add some.</p>");
    }
    const list = quests.map((q) => {
      const diff = q.diff || "easy";
      return `
        <div class="card">
          <h5>${esc(q.title)}</h5>
          <div class="meta">${esc(diff)} • ${q.xp} XP, ${q.gold} gold • repeats ${q.repeats}/week</div>
          <div class="actions">
            ${dateSelectHtml(`quest-date-${q.id}`, isoToday())}
            <button class="small primary do-quest" data-id="${q.id}">Done</button>
          </div>
        </div>
      `;
    }).join("");
    return panel("Quests", "#f9c076", "~/bounty/quests.txt", `<div class="list">${list}</div>`);
  }

  function renderHabitSection() {
    const habits = getMyHabits();
    if (!habits.length) {
      return panel("Habits", "#76f9af", "~/bounty/habits.txt", "<p class=\"muted\">No habits assigned yet.</p>");
    }
    const list = habits.map((h) => {
      return `
        <div class="card">
          <h5>${esc(h.title)}</h5>
          <div class="meta">${esc(h.stat)} • aim ${h.week_aim}/week</div>
          <div class="actions">
            ${dateSelectHtml(`habit-date-${h.id}`, isoToday())}
            <button class="small primary tick-habit" data-id="${h.id}">Tick</button>
          </div>
        </div>
      `;
    }).join("");
    return panel("Habits", "#76f9af", "~/bounty/habits.txt", `<div class="list">${list}</div>`);
  }

  function renderGoalSection() {
    const goals = getMyGoals();
    if (!goals.length) {
      return panel("Goals", "#7692f9", "~/bounty/goals.txt", "<p class=\"muted\">No goals yet.</p>");
    }
    const list = goals.map((g) => {
      const status = g.status || "active";
      const proposed = g.proposed;
      let actions = "";
      if (status === "completed") {
        actions = `<span class="muted">Completed</span>`;
      } else if (proposed) {
        actions = `<span class="muted">Waiting for GM approval</span>`;
      } else {
        actions = `<button class="small primary progress-goal" data-id="${g.id}" data-amount="1">Mark done</button>`;
      }
      return `
        <div class="card">
          <h5>${esc(g.title)}</h5>
          <div class="meta">${esc(g.size)} • ${esc(g.stat)} • ${g.progress * 100}%</div>
          <div class="actions">${actions}</div>
        </div>
      `;
    }).join("");
    return panel("Goals", "#7692f9", "~/bounty/goals.txt", `<div class="list">${list}</div>`);
  }

  function renderFitnessSection() {
    const today = isoToday();
    return panel("Fitness", "#f9769b", "~/bounty/fitness.txt", `
      <p class="muted">1 XP per 3 active minutes. Daily cap 60 XP. Weekly target bonus 50 XP, 10 gold.</p>
      <form id="fit-form" class="form-row">
        <label>Minutes</label>
        <input type="number" name="minutes" min="1" value="30" style="width:80px;">
        ${dateSelectHtml("fit-date", today)}
        <button type="submit" class="primary">Log</button>
      </form>
    `);
  }

  function renderInventory() {
    return panel("Inventory", "#76d4f9", "~/loot/inventory.txt", `
      <p class="muted">Loot, gear and trophies coming in Phase 4.</p>
    `);
  }

  function renderPet() {
    return panel("Pet", "#f976e4", "~/pets/stable.txt", `
      <p class="muted">Pets coming in Phase 4.</p>
    `);
  }

  function renderGM() {
    if (!state.me.is_gm) return "";
    const parties = state.payload.parties || [];
    const players = state.payload.players || [];
    return `
      ${renderGMPartySection(parties)}
      ${renderGMPlayerSection(parties, players)}
      ${renderGMQuestSection(parties, players)}
      ${renderGMHabitSection(parties, players)}
      ${renderGMRewardSection(parties)}
      ${renderGMApprovalSection()}
      ${renderGMLogForPartySection(parties, players)}
      ${renderGMBonusSection(players)}
    `;
  }

  function renderGMPartySection(parties) {
    const rows = parties.map((pt) => `
      <tr>
        <td>${esc(pt.name)}</td>
        <td><button class="small danger delete-party" data-id="${pt.id}">Delete</button></td>
      </tr>
    `).join("");
    return panel("Parties", "#f9c076", "~/gm/parties.txt", `
      <form id="party-form" class="form-row">
        <label>New party</label>
        <input name="name" placeholder="Party name" required>
        <button type="submit" class="primary">Create</button>
      </form>
      ${parties.length ? `<table><thead><tr><th>Name</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
    `);
  }

  function renderGMPlayerSection(parties, players) {
    const rows = players.map((pl) => `
      <tr>
        <td>${esc(pl.name)}</td>
        <td>${pl.is_kid ? "kid" : "adult"} ${pl.is_gm ? "• GM" : ""}</td>
        <td>${esc((parties.find((p) => p.id === pl.party_id) || {}).name || "—")}</td>
        <td>
          <button class="small edit-player" data-id="${pl.id}">Edit</button>
          <button class="small danger delete-player" data-id="${pl.id}">Delete</button>
        </td>
      </tr>
    `).join("");
    const partyOpts = parties.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    return panel("Players", "#76f9af", "~/gm/players.txt", `
      <form id="player-form" class="inline-form">
        <h4 id="player-form-title">New player</h4>
        <input type="hidden" name="id" value="">
        <div class="form-row"><label>Name</label><input name="name" required></div>
        <div class="form-row"><label>Party</label><select name="party_id">${partyOpts}</select></div>
        <div class="form-row"><label>Kid</label><input type="checkbox" name="is_kid" checked></div>
        <div class="form-row"><label>GM</label><input type="checkbox" name="is_gm"></div>
        <div class="form-row"><label>PIN</label><input name="pin" type="password" placeholder="4+ digits; required to log in" required></div>
        <div class="form-row"><label>Color</label><input type="color" name="color" value="${PILL_COLORS[0]}"></div>
        <div class="form-row"><button type="submit" class="primary">Save player</button> <button type="button" id="player-cancel" class="small">Cancel</button></div>
      </form>
      ${players.length ? `<table><thead><tr><th>Name</th><th>Type</th><th>Party</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
    `);
  }

  function renderGMQuestSection(parties, players) {
    const quests = state.payload.quests || [];
    const rows = quests.map((q) => `
      <tr>
        <td>${esc(q.title)}</td>
        <td>${esc(q.diff)}</td>
        <td>${q.xp}/${q.gold}</td>
        <td>${esc(JSON.parse(q.assigned_to || "[]").map((id) => (players.find((p) => p.id === id) || {}).name).filter(Boolean).join(", "))}</td>
        <td>
          <button class="small edit-quest" data-id="${q.id}">Edit</button>
          <button class="small danger delete-quest" data-id="${q.id}">Delete</button>
        </td>
      </tr>
    `).join("");
    const partyOpts = `<option value="">Shared</option>` + parties.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    const playerChecks = players.map((pl) => `
      <label style="margin-right:0.75rem;"><input type="checkbox" name="assigned_to" value="${pl.id}"> ${esc(pl.name)}</label>
    `).join("");
    const diffOpts = DIFFS.map((d) => `<option value="${d}">${d}</option>`).join("");
    return panel("Quests", "#f99176", "~/gm/quests.txt", `
      <form id="quest-form" class="inline-form">
        <h4 id="quest-form-title">Create quest</h4>
        <input type="hidden" name="id" value="">
        <div class="form-row"><label>Title</label><input name="title" required></div>
        <div class="form-row"><label>Diff</label><select name="diff">${diffOpts}</select></div>
        <div class="form-row"><label>Repeats</label><input type="number" name="repeats" value="1" min="1" style="width:70px;"></div>
        <div class="form-row"><label>Party</label><select name="party_id">${partyOpts}</select></div>
        <div class="form-row" style="align-items:flex-start;"><label>Assign</label><div>${playerChecks}</div></div>
        <div class="form-row"><button type="submit" class="primary">Save quest</button> <button type="button" id="quest-cancel" class="small">Cancel</button></div>
      </form>
      ${quests.length ? `<table><thead><tr><th>Title</th><th>Diff</th><th>XP/Gold</th><th>Assigned</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
    `);
  }

  function renderGMHabitSection(parties, players) {
    const habits = state.payload.habits || [];
    const rows = habits.map((h) => `
      <tr>
        <td>${esc(h.title)}</td>
        <td>${esc(h.stat)}</td>
        <td>${h.week_aim}</td>
        <td>${esc(JSON.parse(h.assigned_to || "[]").map((id) => (players.find((p) => p.id === id) || {}).name).filter(Boolean).join(", "))}</td>
        <td>
          <button class="small edit-habit" data-id="${h.id}">Edit</button>
          <button class="small danger delete-habit" data-id="${h.id}">Delete</button>
        </td>
      </tr>
    `).join("");
    const partyOpts = `<option value="">Shared</option>` + parties.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    const playerChecks = players.map((pl) => `
      <label style="margin-right:0.75rem;"><input type="checkbox" name="assigned_to" value="${pl.id}"> ${esc(pl.name)}</label>
    `).join("");
    const statOpts = STAT_OPTIONS.map((s) => `<option value="${s}">${s}</option>`).join("");
    return panel("Habits", "#76e9f9", "~/gm/habits.txt", `
      <form id="habit-form" class="inline-form">
        <h4 id="habit-form-title">Create habit</h4>
        <input type="hidden" name="id" value="">
        <div class="form-row"><label>Title</label><input name="title" required></div>
        <div class="form-row"><label>Stat</label><select name="stat">${statOpts}</select></div>
        <div class="form-row"><label>Aim</label><input type="number" name="week_aim" value="7" min="1" style="width:70px;"></div>
        <div class="form-row"><label>Party</label><select name="party_id">${partyOpts}</select></div>
        <div class="form-row" style="align-items:flex-start;"><label>Assign</label><div>${playerChecks}</div></div>
        <div class="form-row"><button type="submit" class="primary">Save habit</button> <button type="button" id="habit-cancel" class="small">Cancel</button></div>
      </form>
      ${habits.length ? `<table><thead><tr><th>Title</th><th>Stat</th><th>Aim</th><th>Assigned</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
    `);
  }

  function renderGMRewardSection(parties) {
    const rewards = state.payload.rewards || [];
    const armory = state.payload.armory || [];
    const rows = rewards.map((r) => `
      <tr>
        <td>${esc(r.title)}</td>
        <td>${r.price} gold</td>
        <td><button class="small danger delete-reward" data-id="${r.id}">Delete</button></td>
      </tr>
    `).join("");
    const arows = armory.map((r) => `
      <tr>
        <td>${esc(r.title)}</td>
        <td>${r.price} gold</td>
        <td><button class="small danger delete-armory" data-id="${r.id}">Delete</button></td>
      </tr>
    `).join("");
    const partyOpts = `<option value="">Shared</option>` + parties.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("");
    return panel("Rewards & Armory", "#7692f9", "~/gm/rewards.txt", `
      <form id="reward-form" class="inline-form">
        <h4>New reward</h4>
        <div class="form-row"><label>Title</label><input name="title" required></div>
        <div class="form-row"><label>Price</label><input type="number" name="price" value="50" min="0" style="width:80px;"></div>
        <div class="form-row"><label>Party</label><select name="party_id">${partyOpts}</select></div>
        <div class="form-row"><button type="submit" class="primary">Add reward</button></div>
      </form>
      ${rewards.length ? `<table><thead><tr><th>Reward</th><th>Price</th><th></th></tr></thead><tbody>${rows}</tbody></table>` : ""}
      <form id="armory-form" class="inline-form">
        <h4>New armory item</h4>
        <div class="form-row"><label>Title</label><input name="title" required></div>
        <div class="form-row"><label>Price</label><input type="number" name="price" value="100" min="0" style="width:80px;"></div>
        <div class="form-row"><label>Party</label><select name="party_id">${partyOpts}</select></div>
        <div class="form-row"><button type="submit" class="primary">Add armory item</button></div>
      </form>
      ${armory.length ? `<table><thead><tr><th>Item</th><th>Price</th><th></th></tr></thead><tbody>${arows}</tbody></table>` : ""}
    `);
  }

  function renderGMApprovalSection() {
    const pending = state.payload.pending || [];
    const players = state.payload.players || [];
    if (!pending.length) {
      return panel("Approval Queue", "#f976e4", "~/gm/pending.txt", "<p class=\"muted\">Nothing pending.</p>");
    }
    const rows = pending.map((a) => {
      const pl = players.find((p) => p.id === a.player_id) || { name: "?" };
      return `
        <div class="card">
          <h5>${esc(a.note || a.kind)}</h5>
          <div class="meta">${esc(pl.name)} • ${esc(a.log_date)} • ${esc(a.kind)}</div>
          <div class="actions">
            <button class="small primary approve-btn" data-id="${a.ledger_id}">Approve</button>
            <button class="small danger reject-btn" data-id="${a.ledger_id}">Reject</button>
          </div>
        </div>
      `;
    }).join("");
    return panel("Approval Queue", "#f976e4", "~/gm/pending.txt", `<div class="list">${rows}</div>`);
  }

  function renderGMLogForPartySection(parties, players) {
    const quests = state.payload.quests || [];
    const habits = state.payload.habits || [];
    const qhOptions = [
      ...quests.map((q) => `<option value="quest:${q.id}">${esc(q.title)} (quest)</option>`),
      ...habits.map((h) => `<option value="habit:${h.id}">${esc(h.title)} (habit)</option>`),
    ].join("");
    const playerChecks = players.map((pl) => `
      <label style="margin-right:0.75rem;"><input type="checkbox" name="players" value="${pl.id}"> ${esc(pl.name)}</label>
    `).join("");
    const dateChecks = backlogDates().map((d) => `
      <label style="margin-right:0.75rem;"><input type="checkbox" name="dates" value="${d}"> ${fmtDate(d)}</label>
    `).join("");
    return panel("Log for the party", "#f99176", "~/gm/batch.txt", `
      <form id="batch-form" class="inline-form">
        <div class="form-row"><label>Quest/Habit</label><select name="quest_habit">${qhOptions}</select></div>
        <div class="form-row" style="align-items:flex-start;"><label>Players</label><div>${playerChecks}</div></div>
        <div class="form-row" style="align-items:flex-start;"><label>Dates</label><div style="display:flex;flex-wrap:wrap;gap:0.5rem;">${dateChecks}</div></div>
        <div class="form-row"><button type="submit" class="primary">Log for party</button></div>
      </form>
    `);
  }

  function renderGMBonusSection(players) {
    const playerOpts = players.map((pl) => `<option value="${pl.id}">${esc(pl.name)}</option>`).join("");
    return panel("Bonus", "#f9c076", "~/gm/bonus.txt", `
      <form id="bonus-form" class="inline-form">
        <div class="form-row"><label>Player</label><select name="player_id">${playerOpts}</select></div>
        <div class="form-row"><label>XP</label><input type="number" name="xp" value="0" style="width:80px;"></div>
        <div class="form-row"><label>Gold</label><input type="number" name="gold" value="0" style="width:80px;"></div>
        <div class="form-row"><label>Reason</label><input name="reason" value="bonus"></div>
        <div class="form-row"><button type="submit" class="primary">Give bonus</button></div>
      </form>
    `);
  }

  function attachTabListeners() {
    if (state.tab === "character") attachCharacterListeners();
    else if (state.tab === "bounty") attachBountyListeners();
    else if (state.tab === "gm") attachGMListeners();
  }

  function attachCharacterListeners() {
    const form = document.getElementById("char-form");
    if (form) form.addEventListener("submit", saveCharacter);
  }

  function attachBountyListeners() {
    app.querySelectorAll(".do-quest").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = parseInt(e.target.dataset.id);
        const date = app.querySelector(`select[name="quest-date-${id}"]`).value;
        try {
          await api("POST", "/quest/done", { quest_id: id, player_id: state.me.id, date });
          await loadPayload();
          setMessage("Quest logged." + (state.me.is_kid ? " Waiting for GM approval." : ""));
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    app.querySelectorAll(".tick-habit").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = parseInt(e.target.dataset.id);
        const date = app.querySelector(`select[name="habit-date-${id}"]`).value;
        try {
          await api("POST", "/habit/tick", { habit_id: id, player_id: state.me.id, date });
          await loadPayload();
          setMessage("Habit ticked." + (state.me.is_kid ? " Waiting for GM approval." : ""));
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    app.querySelectorAll(".progress-goal").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const id = parseInt(e.target.dataset.id);
        try {
          await api("POST", "/goal/progress", { goal_id: id, amount: 1 });
          await loadPayload();
          setMessage("Goal progress logged.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    const fitForm = document.getElementById("fit-form");
    if (fitForm) {
      fitForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(fitForm);
        try {
          await api("POST", "/fit/log", {
            player_id: state.me.id,
            minutes: parseInt(fd.get("minutes")),
            date: fd.get("fit-date"),
          });
          await loadPayload();
          setMessage("Fitness logged.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    }
  }

  function attachGMListeners() {
    const partyForm = document.getElementById("party-form");
    if (partyForm) {
      partyForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(partyForm);
        try {
          await api("POST", "/parties", { name: fd.get("name") });
          await loadPayload();
          setMessage("Party created.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    }

    const playerForm = document.getElementById("player-form");
    if (playerForm) {
      playerForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(playerForm);
        const body = {
          name: fd.get("name"),
          party_id: fd.get("party_id") ? parseInt(fd.get("party_id")) : null,
          is_kid: !!fd.get("is_kid"),
          is_gm: !!fd.get("is_gm"),
          color: fd.get("color"),
        };
        const id = fd.get("id");
        if (id) body.id = parseInt(id);
        const pin = fd.get("pin");
        if (pin) body.pin = pin;
        try {
          await api("POST", "/players", body);
          await loadPayload();
          setMessage(id ? "Player updated." : "Player created.");
          playerForm.reset();
          playerForm.querySelector('input[name="id"]').value = "";
          document.getElementById("player-form-title").textContent = "New / edit player";
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    }

    document.getElementById("player-cancel")?.addEventListener("click", () => {
      playerForm.reset();
      playerForm.querySelector('input[name="id"]').value = "";
      document.getElementById("player-form-title").textContent = "New / edit player";
    });

    app.querySelectorAll(".edit-player").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pl = state.payload.players.find((x) => x.id === parseInt(btn.dataset.id));
        if (!pl) return;
        const form = document.getElementById("player-form");
        form.querySelector('input[name="id"]').value = pl.id;
        form.querySelector('input[name="name"]').value = pl.name;
        form.querySelector('select[name="party_id"]').value = pl.party_id || "";
        form.querySelector('input[name="is_kid"]').checked = !!pl.is_kid;
        form.querySelector('input[name="is_gm"]').checked = !!pl.is_gm;
        form.querySelector('input[name="color"]').value = pl.color || PILL_COLORS[0];
        document.getElementById("player-form-title").textContent = `Edit ${esc(pl.name)}`;
        form.scrollIntoView({ behavior: "smooth" });
      });
    });

    const questForm = document.getElementById("quest-form");
    if (questForm) {
      questForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(questForm);
        const body = {
          title: fd.get("title"),
          diff: fd.get("diff"),
          repeats: parseInt(fd.get("repeats")),
          party_id: fd.get("party_id") ? parseInt(fd.get("party_id")) : null,
          assigned_to: Array.from(questForm.querySelectorAll('input[name="assigned_to"]:checked')).map((cb) => parseInt(cb.value)),
        };
        const id = fd.get("id");
        if (id) body.id = parseInt(id);
        try {
          await api("POST", "/quest", body);
          await loadPayload();
          setMessage("Quest saved.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
      document.getElementById("quest-cancel").addEventListener("click", () => {
        questForm.reset();
        questForm.querySelector('input[name="id"]').value = "";
        document.getElementById("quest-form-title").textContent = "Create quest";
      });
    }

    app.querySelectorAll(".edit-quest").forEach((btn) => {
      btn.addEventListener("click", () => {
        const q = state.payload.quests.find((x) => x.id === parseInt(btn.dataset.id));
        if (!q) return;
        const form = document.getElementById("quest-form");
        form.querySelector('input[name="id"]').value = q.id;
        form.querySelector('input[name="title"]').value = q.title;
        form.querySelector('select[name="diff"]').value = q.diff;
        form.querySelector('input[name="repeats"]').value = q.repeats;
        form.querySelector('select[name="party_id"]').value = q.party_id || "";
        form.querySelectorAll('input[name="assigned_to"]').forEach((cb) => {
          cb.checked = JSON.parse(q.assigned_to || "[]").includes(parseInt(cb.value));
        });
        document.getElementById("quest-form-title").textContent = "Edit quest";
        form.scrollIntoView({ behavior: "smooth" });
      });
    });

    app.querySelectorAll(".delete-quest").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Delete this quest?")) return;
        try {
          await api("POST", "/quest/delete", { quest_id: parseInt(btn.dataset.id) });
          await loadPayload();
          setMessage("Quest deleted.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    const habitForm = document.getElementById("habit-form");
    if (habitForm) {
      habitForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(habitForm);
        const body = {
          title: fd.get("title"),
          stat: fd.get("stat"),
          week_aim: parseInt(fd.get("week_aim")),
          party_id: fd.get("party_id") ? parseInt(fd.get("party_id")) : null,
          assigned_to: Array.from(habitForm.querySelectorAll('input[name="assigned_to"]:checked')).map((cb) => parseInt(cb.value)),
        };
        const id = fd.get("id");
        if (id) body.id = parseInt(id);
        try {
          await api("POST", "/habit", body);
          await loadPayload();
          setMessage("Habit saved.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
      document.getElementById("habit-cancel").addEventListener("click", () => {
        habitForm.reset();
        habitForm.querySelector('input[name="id"]').value = "";
        document.getElementById("habit-form-title").textContent = "Create habit";
      });
    }

    app.querySelectorAll(".edit-habit").forEach((btn) => {
      btn.addEventListener("click", () => {
        const h = state.payload.habits.find((x) => x.id === parseInt(btn.dataset.id));
        if (!h) return;
        const form = document.getElementById("habit-form");
        form.querySelector('input[name="id"]').value = h.id;
        form.querySelector('input[name="title"]').value = h.title;
        form.querySelector('select[name="stat"]').value = h.stat;
        form.querySelector('input[name="week_aim"]').value = h.week_aim;
        form.querySelector('select[name="party_id"]').value = h.party_id || "";
        form.querySelectorAll('input[name="assigned_to"]').forEach((cb) => {
          cb.checked = JSON.parse(h.assigned_to || "[]").includes(parseInt(cb.value));
        });
        document.getElementById("habit-form-title").textContent = "Edit habit";
        form.scrollIntoView({ behavior: "smooth" });
      });
    });

    app.querySelectorAll(".delete-habit").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Delete this habit?")) return;
        try {
          await api("POST", "/habit/delete", { habit_id: parseInt(btn.dataset.id) });
          await loadPayload();
          setMessage("Habit deleted.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    const rewardForm = document.getElementById("reward-form");
    if (rewardForm) {
      rewardForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(rewardForm);
        try {
          await api("POST", "/reward", {
            title: fd.get("title"),
            price: parseInt(fd.get("price")),
            party_id: fd.get("party_id") ? parseInt(fd.get("party_id")) : null,
          });
          await loadPayload();
          setMessage("Reward added.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    }

    const armoryForm = document.getElementById("armory-form");
    if (armoryForm) {
      armoryForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(armoryForm);
        try {
          await api("POST", "/reward", {
            title: fd.get("title"),
            price: parseInt(fd.get("price")),
            party_id: fd.get("party_id") ? parseInt(fd.get("party_id")) : null,
          });
          await loadPayload();
          setMessage("Armory item added.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    }

    app.querySelectorAll(".delete-reward").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Delete this reward?")) return;
        try {
          await api("POST", "/reward/delete", { id: parseInt(btn.dataset.id) });
          await loadPayload();
          setMessage("Reward deleted.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    app.querySelectorAll(".delete-armory").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Delete this armory item?")) return;
        try {
          await api("POST", "/reward/delete", { id: parseInt(btn.dataset.id) });
          await loadPayload();
          setMessage("Armory item deleted.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    app.querySelectorAll(".approve-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api("POST", "/approve", { ledger_id: parseInt(btn.dataset.id) });
          await loadPayload();
          setMessage("Approved.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    app.querySelectorAll(".reject-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Reject this entry?")) return;
        try {
          await api("POST", "/reject", { ledger_id: parseInt(btn.dataset.id) });
          await loadPayload();
          setMessage("Rejected.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    });

    const batchForm = document.getElementById("batch-form");
    if (batchForm) {
      batchForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(batchForm);
        const [kind, idStr] = fd.get("quest_habit").split(":");
        const id = parseInt(idStr);
        const playerIds = Array.from(batchForm.querySelectorAll('input[name="players"]:checked')).map((cb) => parseInt(cb.value));
        const dates = Array.from(batchForm.querySelectorAll('input[name="dates"]:checked')).map((cb) => cb.value);
        let done = 0, failed = 0;
        for (const pid of playerIds) {
          for (const d of dates) {
            try {
              if (kind === "quest") {
                await api("POST", "/quest/done", { quest_id: id, player_id: pid, date: d });
              } else {
                await api("POST", "/habit/tick", { habit_id: id, player_id: pid, date: d });
              }
              done++;
            } catch (err) {
              failed++;
            }
          }
        }
        await loadPayload();
        setMessage(`Batch log: ${done} entries logged, ${failed} failed.` + (failed ? " Some dates may already be done." : ""));
        renderTabs();
      });
    }

    const bonusForm = document.getElementById("bonus-form");
    if (bonusForm) {
      bonusForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(bonusForm);
        try {
          await api("POST", "/bonus", {
            player_id: parseInt(fd.get("player_id")),
            xp: parseInt(fd.get("xp")),
            gold: parseInt(fd.get("gold")),
            reason: fd.get("reason"),
          });
          await loadPayload();
          setMessage("Bonus given.");
          renderTabs();
        } catch (err) {
          setMessage(err.message, true);
        }
      });
    }

    app.querySelectorAll(".delete-party").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Delete this party?")) return;
        setMessage("Parties cannot be deleted via the API in Phase 1.", true);
      });
    });

    app.querySelectorAll(".delete-player").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!confirm("Delete this player?")) return;
        setMessage("Players cannot be deleted via the API in Phase 1.", true);
      });
    });
  }

  async function renderParty() {
    if (!partyEl) return;
    try {
      const payload = await api("GET", "/payload");
      const players = payload.players || [];
      const cards = players.map((p) => {
        const level = levelOf(p.xp || 0);
        const nextXp = xpForLevel(level + 1);
        const prevXp = xpForLevel(level);
        const pct = Math.max(0, Math.min(100, Math.round(((p.xp || 0) - prevXp) / (nextXp - prevXp) * 100)));
        const color = playerColor(p);
        return `
          <div class="party-card">
            <div class="panel-title" style="background:${color};">
              <span>${esc(p.name)}</span>
              <span>Lv ${level}</span>
            </div>
            <div class="panel-body">
              <div class="bar"><div class="fill" style="width:${pct}%;background:${color};"></div></div>
              <p>${p.xp || 0} / ${nextXp} XP • ${p.gold || 0} gold</p>
            </div>
          </div>
        `;
      }).join("");
      partyEl.innerHTML = `
        <h1>Habit Hero — Party</h1>
        <div class="party-grid">${cards}</div>
        <p class="muted">Refreshes every 30 seconds.</p>
      `;
    } catch (err) {
      partyEl.innerHTML = `<p class="error">Could not load party: ${esc(err.message)}</p>`;
    }
  }

  // Bootstrap: try /api/me; if it fails because DB empty, offer first-run GM creation.
  async function bootstrap() {
    try {
      await loadPayload();
      renderTabs();
    } catch (err) {
      if (err.status === 401 && !state.token) {
        // Check if database is empty by attempting to create first GM
        showLogin(false);
      } else if (err.status === 401) {
        // token invalid, try first run or clear
        state.token = null;
        localStorage.removeItem(TOKEN_KEY);
        showLogin(false);
      } else {
        setMessage("Server error: " + err.message, true);
        showLogin(false);
      }
    }
  }

  // First run is decided by the server, not by guessing from a failed login:
  // GET /api/setup is public and says whether any player exists yet.
  async function detectFirstRun() {
    try {
      const res = await api("GET", "/setup");
      return !!(res && res.needs_setup);
    } catch (err) {
      return false;
    }
  }

  async function runInit() {
    if (state.view === "party") {
      renderParty();
      setInterval(renderParty, 30000);
      return;
    }

    if (await detectFirstRun()) {
      state.token = null;
      localStorage.removeItem(TOKEN_KEY);
      showLogin(true);
      return;
    }
    if (!state.token) {
      showLogin(false);
      return;
    }
    try {
      await loadPayload();
      renderTabs();
    } catch (err) {
      if (err.status === 401) {
        state.token = null;
        localStorage.removeItem(TOKEN_KEY);
      } else {
        setMessage("Server error: " + err.message, true);
      }
      showLogin(false);
    }
  }

  runInit();
})();
