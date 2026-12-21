// Habit Hero: Hero rooms tab (free-placement grid room, furniture shop, colors).
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  // Free-placement grid on the room canvas (viewBox 0 0 340 300). Must match rooms.py.
  const COLS = 13, WALL_ROWS = 2, FLOOR_ROWS = 7, CELL = 24;
  const WALL_X = 14, WALL_Y = 18, FLOOR_X = 14, FLOOR_Y = 122;
  const ROOM_W = 340, ROOM_H = 300;
  const FOOTPRINTS = { bed: [3, 4], desk: [3, 3], rug: [4, 2], corner: [2, 2], window: [2, 2], wall: [2, 2] };
  const WALL_SLOTS = new Set(["window", "wall"]);
  const SLOT_LABELS = { bed: "Bed", desk: "Desk", rug: "Rug", window: "Window", wall: "Wall decor", corner: "Corner" };
  const WALLPAPERS = ["#fbf3e6", "#fde7d6", "#f9d6e0", "#d7eefc", "#d9f5e0", "#e9dcfb", "#fbf0bf", "#e6e3dd"];
  const FLOORS = ["#f0e6d8", "#e8d4bd", "#d9b98c", "#b98a5e", "#d9e4ef", "#cfe8dd", "#eddcda", "#cfc9c2", "#6d6a86"];
  const DEFAULT_WALL = "#fbf3e6", DEFAULT_FLOOR = "#f0e6d8";

  // The owned furniture id currently picked up for placing/moving (null = none).
  let selId = null;

  function mix(a, b, t) {
    if (HH.mix) return HH.mix(a, b, t);
    return a || b;
  }

  function palette(f) {
    const m = f.color || "#8f5a2f", a = f.accent || "#f9c076";
    return { m, l: mix(m, "#ffffff", 0.4), d: mix(m, INK, 0.35), a, k: INK, w: "#fffcf6" };
  }

  function pixelRects(f, pal) {
    return (f.pixels || []).map(([x, y, p]) =>
      `<rect x="${x}" y="${y}" width="1" height="1" fill="${pal[p] || pal.m}"/>`).join("");
  }

  // A 24x24 furniture piece drawn in the room at scene coordinates.
  function furnAt(f, x, y, w, h) {
    const pal = palette(f);
    return `<svg x="${x}" y="${y}" width="${w || 48}" height="${h || 48}" viewBox="0 0 24 24" preserveAspectRatio="none" shape-rendering="crispEdges" overflow="visible">${pixelRects(f, pal)}</svg>`;
  }

  function furnIcon(f) {
    const pal = palette(f);
    return `<svg viewBox="0 0 24 24" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(f.name || "furniture")}" xmlns="http://www.w3.org/2000/svg">${pixelRects(f, pal)}</svg>`;
  }
  HH.furnIcon = furnIcon;

  function roomFor(state, playerId) {
    return (state.payload.rooms || []).find((r) => r.player_id === playerId) || { wallpaper: DEFAULT_WALL, floor: DEFAULT_FLOOR };
  }

  function footprint(slot) { return FOOTPRINTS[slot] || [2, 2]; }
  function isWall(slot) { return WALL_SLOTS.has(slot); }
  function gridRows(slot) { return isWall(slot) ? WALL_ROWS : FLOOR_ROWS; }
  function isPlaced(o) { return o.x != null && o.y != null; }

  function itemRect(o) {
    const [fw, fh] = footprint(o.slot);
    const wall = isWall(o.slot);
    return {
      x: (wall ? WALL_X : FLOOR_X) + o.x * CELL,
      y: (wall ? WALL_Y : FLOOR_Y) + o.y * CELL,
      w: fw * CELL, h: fh * CELL,
    };
  }

  function validPlace(owned, item, x, y) {
    const [fw, fh] = footprint(item.slot);
    if (x < 0 || y < 0 || x + fw > COLS || y + fh > gridRows(item.slot)) return false;
    if (item.slot === "rug") return true; // rugs are underlays and can overlap anything
    const wall = isWall(item.slot);
    for (const p of owned) {
      if (p.id === item.id || !isPlaced(p)) continue;
      if (isWall(p.slot) !== wall) continue;
      if (p.slot === "rug") continue;
      const [pw, ph] = footprint(p.slot);
      if (x < p.x + pw && p.x < x + fw && y < p.y + ph && p.y < y + fh) return false;
    }
    return true;
  }

  // Nearest valid tile around the tapped cell (makes small taps forgiving on phones).
  function bestCell(owned, item, cell) {
    const [fw, fh] = footprint(item.slot);
    const maxX = COLS - fw, maxY = gridRows(item.slot) - fh;
    let best = null, bestD = Infinity;
    for (let dy = -2; dy <= 2; dy++) {
      for (let dx = -2; dx <= 2; dx++) {
        const x = cell.x + dx, y = cell.y + dy;
        if (x < 0 || y < 0 || x > maxX || y > maxY) continue;
        if (!validPlace(owned, item, x, y)) continue;
        const d = dx * dx + dy * dy;
        if (d < bestD) { best = { x, y }; bestD = d; }
      }
    }
    return best;
  }

  function sceneSvg(state, me, room, owned, inventory, pet, selItem) {
    const wall = room.wallpaper || DEFAULT_WALL;
    const floor = room.floor || DEFAULT_FLOOR;
    const pid = "room-wall-" + me.id, fid = "room-floor-" + me.id, tid = "room-tiles-" + me.id;
    let out = `<defs>
      <pattern id="${pid}" width="16" height="16" patternUnits="userSpaceOnUse">
        <rect width="16" height="16" fill="${HH.esc(wall)}"/>
        <path d="M0 8h16M8 0v16" stroke="rgba(35,33,54,.055)" stroke-width="1"/>
      </pattern>
      <pattern id="${tid}" width="48" height="48" patternUnits="userSpaceOnUse">
        <rect width="24" height="24" fill="rgba(255,255,255,.05)"/>
        <rect x="24" y="24" width="24" height="24" fill="rgba(255,255,255,.05)"/>
      </pattern>
      <clipPath id="${fid}"><rect x="14" y="122" width="312" height="168"/></clipPath>
    </defs>`;
    // flat back wall with a soft ceiling shadow
    out += `<rect x="14" y="14" width="312" height="100" fill="url(#${pid})" stroke="${INK}" stroke-width="3"/>`;
    out += `<rect x="16" y="16" width="308" height="7" fill="rgba(35,33,54,.10)"/>`;
    // baseboard between wall and floor
    out += `<rect x="14" y="114" width="312" height="8" fill="rgba(35,33,54,.18)" stroke="${INK}" stroke-width="3"/>`;
    // tiled floor (the 24px tiles are the placement grid)
    out += `<rect x="14" y="122" width="312" height="168" fill="${HH.esc(floor)}" stroke="${INK}" stroke-width="3"/>`;
    out += `<rect x="14" y="122" width="312" height="168" fill="url(#${tid})"/>`;
    out += `<g clip-path="url(#${fid})" stroke="rgba(35,33,54,.11)" stroke-width="1">`;
    for (let k = 1; k < COLS; k++) out += `<path d="M${14 + k * CELL} 122V290"/>`;
    for (let k = 1; k < FLOOR_ROWS; k++) out += `<path d="M14 ${122 + k * CELL}H326"/>`;
    out += `</g>`;

    // placed furniture: rugs first (underlays), then wall pieces, then floor pieces
    const placed = owned.filter(isPlaced);
    const rugs = placed.filter((o) => o.slot === "rug").sort((a, b) => a.id - b.id);
    const wallItems = placed.filter((o) => isWall(o.slot)).sort((a, b) => a.id - b.id);
    const floorItems = placed.filter((o) => !isWall(o.slot) && o.slot !== "rug")
      .sort((a, b) => (a.y - b.y) || (a.id - b.id));
    const drawItem = (o) => {
      const r = itemRect(o);
      const ring = selItem && selItem.id === o.id
        ? `<rect x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" fill="none" stroke="#76f9af" stroke-width="2" stroke-dasharray="5 3"/>` : "";
      return `<g class="room-item${selItem && selItem.id === o.id ? " selected" : ""}" data-act="room-item" data-id="${o.id}" role="button" tabindex="0">
        <title>${HH.esc(o.name)}</title>
        <rect x="${r.x}" y="${r.y}" width="${r.w}" height="${r.h}" fill="transparent"/>
        ${furnAt(o, r.x, r.y, r.w, r.h)}${ring}</g>`;
    };
    for (const o of rugs) out += drawItem(o);
    for (const o of wallItems) out += drawItem(o);
    for (const o of floorItems) out += drawItem(o);

    // automatic trophy shelf on the back wall (below the 2 wall rows)
    out += `<polygon points="138,80 202,80 198,88 142,88" fill="#8f5a2f" stroke="${INK}" stroke-width="1.5"/>`;
    const trophies = inventory.filter((i) => i.player_id === me.id && i.source === "trophy");
    if (trophies.length && HH.itemSvg) {
      trophies.slice(0, 6).forEach((t, i) => {
        const svg = HH.itemSvg(t);
        out += svg.replace("<svg ", `<svg x="${142 + i * 9}" y="66" width="9" height="13" `);
      });
      if (trophies.length > 6) out += `<text x="198" y="78" text-anchor="end" font-family="Space Mono, monospace" font-size="7" fill="${INK}">+${trophies.length - 6}</text>`;
    } else {
      out += `<text x="170" y="76" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">trophy shelf</text>`;
    }

    // placement grid + ghost preview while a piece is picked up
    if (selItem) {
      const wallMode = isWall(selItem.slot);
      const x0 = wallMode ? WALL_X : FLOOR_X, y0 = wallMode ? WALL_Y : FLOOR_Y;
      const rows = gridRows(selItem.slot);
      out += `<g class="room-grid-guide" stroke="rgba(255,255,255,.45)" stroke-width="1" aria-hidden="true">`;
      for (let k = 0; k <= COLS; k++) out += `<path d="M${x0 + k * CELL} ${y0}V${y0 + rows * CELL}"/>`;
      for (let k = 0; k <= rows; k++) out += `<path d="M${x0} ${y0 + k * CELL}H${x0 + COLS * CELL}"/>`;
      out += `</g>`;
    }
    out += `<g id="room-ghost" class="room-ghost" pointer-events="none"></g>`;

    const petHtml = pet && HH.creatureSvg
      ? `<div class="room-pet" title="${HH.esc(pet.name || "Pet")}">${HH.creatureSvg(pet, { mood: pet.mood })}</div>` : "";
    return `<div class="room-scene"><svg class="room-svg" viewBox="0 0 ${ROOM_W} ${ROOM_H}" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(me.name)}'s room" xmlns="http://www.w3.org/2000/svg">${out}</svg>${petHtml}</div>`;
  }

  function furnitureTile(c, f, opts) {
    const credit = f.official ? ` · by ${c.esc(f.artist || "Unknown artist")}` : "";
    return `<div class="item-tile rarity-${c.esc(f.rarity)} ${opts && opts.placed ? "equipped" : ""} ${opts && opts.selected ? "selected" : ""}">
      <div class="icon">${furnIcon(f)}</div>
      <div class="nm">${c.esc(f.name)}</div>
      <div class="rar">${c.esc(SLOT_LABELS[f.slot] || f.slot)} · ${c.esc(f.rarity)}${opts && opts.price ? ` · ${opts.price} g` : ""}${credit}</div>
      ${opts && opts.actions ? opts.actions : ""}
    </div>`;
  }

  HH.renderRoom = function (c) {
    const st = c.state, me = st.me;
    const furniture = st.payload.furniture || [];
    const owned = (st.payload.player_furniture || []).filter((o) => o.player_id === me.id);
    if (selId != null && !owned.some((o) => o.id === selId)) selId = null;
    const selItem = selId != null ? owned.find((o) => o.id === selId) : null;
    const room = roomFor(st, me.id);
    const pet = (st.payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const scene = sceneSvg(st, me, room, owned, st.payload.inventory || [], pet, selItem);

    const colorRow = (label, colors, current, act) => `
      <div class="form-row"><span class="field-label">${label}</span><div class="swatches">
        ${colors.map((col) => `<button type="button" class="swatch-btn ${col === current ? "on" : ""}" data-act="${act}" data-color="${col}" title="${col}" style="background:${col};${col === current ? "outline:3px solid var(--ink);outline-offset:2px" : ""}"></button>`).join("")}
      </div></div>`;

    let selBar;
    if (selItem) {
      const [fw, fh] = footprint(selItem.slot);
      const where = isWall(selItem.slot) ? "on the wall" : "on the floor";
      selBar = `<div class="room-sel-bar">
        <span>Placing <b>${c.esc(selItem.name)}</b> (${fw}×${fh}) — tap a tile ${where}.</span>
        <span class="actions">
          ${isPlaced(selItem) ? `<button class="small ghost" data-act="room-remove" data-id="${selItem.id}">Put away</button>` : ""}
          <button class="small" data-act="room-cancel">Cancel</button>
        </span>
      </div>`;
    } else {
      selBar = `<p class="muted small-text" style="margin-top:.4rem">Pick a piece from Your furniture below, then tap a tile in the room to place it. Tap a placed piece to move or put it away. Your pet wanders around and earned trophies fill the shelf.</p>`;
    }

    const roomPanel = `<section class="panel room-panel">
      ${c.titleBar("Your room", c.heroColor(me), "")}
      ${scene}
      <div class="panel-body">
        <div class="form">
          ${colorRow("Wallpaper", WALLPAPERS, room.wallpaper, "room-wall")}
          ${colorRow("Floor", FLOORS, room.floor, "room-floor")}
        </div>
        ${selBar}
      </div>
    </section>`;

    const ownedGrid = owned.length
      ? `<div class="item-grid">${owned.map((o) => furnitureTile(c, o, {
          placed: isPlaced(o),
          selected: o.id === selId,
          actions: isPlaced(o)
            ? `<div class="actions"><span class="pill tag">in room</span><button class="small" data-act="room-pick" data-id="${o.id}">Move</button><button class="small ghost" data-act="room-remove" data-id="${o.id}">Put away</button></div>`
            : `<div class="actions"><span class="pill tag">in storage</span><button class="small primary" data-act="room-pick" data-id="${o.id}">Place</button></div>`,
        })).join("")}</div>`
      : `<p class="empty">No furniture yet. Buy some from the Furniture shop below or find a piece in loot.</p>`;
    const ownedPanel = c.panel("Your furniture", c.PILLS[4], "", ownedGrid);

    const ownedIds = new Set(owned.map((o) => o.furniture_id));
    const gold = me.gold || 0;
    const shopGrid = furniture.length
      ? `<div class="item-grid">${furniture.map((f) => {
          const own = ownedIds.has(f.id);
          const actions = own
            ? `<div class="actions"><span class="pill tag">owned</span></div>`
            : `<div class="actions"><button class="small gold" data-act="furniture-buy" data-id="${f.id}" ${gold < f.price ? "disabled" : ""}>${gold < f.price ? `Need ${f.price - gold} more` : `${f.price} gold`}</button></div>`;
          return furnitureTile(c, f, { price: f.price, actions });
        }).join("")}</div>`
      : `<p class="empty">The shop is empty right now.</p>`;
    const shopPanel = c.panel("Furniture shop", c.PILLS[5], "", shopGrid + `<p class="muted small-text" style="margin-top:.6rem">Furniture is just for your room. It never changes XP, gold or stats.</p>`);

    return `<div class="stack">
      ${roomPanel}
      <div class="grid two">
        <div class="stack">${ownedPanel}</div>
        <div class="stack">${shopPanel}</div>
      </div>
    </div>`;
  };

  // ---------------------------------------------------------------- placement

  function currentState() {
    const h = HH._roomState ? HH._roomState() : null;
    return h ? h.state : null;
  }

  function selectedContext() {
    const st = currentState();
    if (!st || !st.me || selId == null) return null;
    const owned = (st.payload.player_furniture || []).filter((o) => o.player_id === st.me.id);
    const item = owned.find((o) => o.id === selId);
    return item ? { st, owned, item } : null;
  }

  function eventToCell(ev, item) {
    const svg = document.querySelector(".room-svg");
    if (!svg) return null;
    const r = svg.getBoundingClientRect();
    const vx = ((ev.clientX - r.left) / r.width) * ROOM_W;
    const vy = ((ev.clientY - r.top) / r.height) * ROOM_H;
    const [fw, fh] = footprint(item.slot);
    const wall = isWall(item.slot);
    const ox = wall ? WALL_X : FLOOR_X, oy = wall ? WALL_Y : FLOOR_Y;
    let gx = Math.round((vx - ox) / CELL - fw / 2);
    let gy = Math.round((vy - oy) / CELL - fh / 2);
    gx = Math.max(0, Math.min(COLS - fw, gx));
    gy = Math.max(0, Math.min(gridRows(item.slot) - fh, gy));
    return { x: gx, y: gy };
  }

  function drawGhost(ev) {
    const ctx = selectedContext();
    const ghost = document.getElementById("room-ghost");
    if (!ghost) return;
    if (!ctx) { ghost.innerHTML = ""; return; }
    const svg = ghost.ownerSVGElement;
    const r = svg.getBoundingClientRect();
    if (ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom) {
      ghost.innerHTML = "";
      return;
    }
    const cell = eventToCell(ev, ctx.item);
    if (!cell) return;
    const ok = validPlace(ctx.owned, ctx.item, cell.x, cell.y);
    const [fw, fh] = footprint(ctx.item.slot);
    const wall = isWall(ctx.item.slot);
    const x = (wall ? WALL_X : FLOOR_X) + cell.x * CELL;
    const y = (wall ? WALL_Y : FLOOR_Y) + cell.y * CELL;
    ghost.innerHTML = `<g opacity=".85">
      <rect x="${x}" y="${y}" width="${fw * CELL}" height="${fh * CELL}" fill="${ok ? "rgba(118,249,175,.22)" : "rgba(249,118,118,.28)"}" stroke="${ok ? "#76f9af" : "#f97676"}" stroke-width="2" stroke-dasharray="5 3"/>
      ${furnAt(ctx.item, x, y, fw * CELL, fh * CELL)}
    </g>`;
  }

  function placeSelected(ev) {
    const ctx = selectedContext();
    if (!ctx) return;
    ev.preventDefault();
    ev.stopPropagation();
    const cell = eventToCell(ev, ctx.item);
    if (!cell) return;
    const target = validPlace(ctx.owned, ctx.item, cell.x, cell.y) ? cell : bestCell(ctx.owned, ctx.item, cell);
    if (!target) { HH.flash("That won't fit there.", true); return; }
    const ownedId = ctx.item.id;
    selId = null;
    HH.act(() => HH.api("POST", "/room/place", { owned_id: ownedId, x: target.x, y: target.y }), "Placed!");
  }

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["room-wall"] = (el) => {
      const st = HH._roomState ? HH._roomState() : null;
      const room = st ? roomFor(st.state, st.state.me.id) : { floor: DEFAULT_FLOOR };
      return HH.act(() => HH.api("POST", "/room/colors", { wallpaper: el.dataset.color, floor: room.floor }), "Wallpaper changed.");
    };
    HH.actions["room-floor"] = (el) => {
      const st = HH._roomState ? HH._roomState() : null;
      const room = st ? roomFor(st.state, st.state.me.id) : { wallpaper: DEFAULT_WALL };
      return HH.act(() => HH.api("POST", "/room/colors", { wallpaper: room.wallpaper, floor: el.dataset.color }), "Floor changed.");
    };
    HH.actions["furniture-buy"] = (el) => {
      const st = HH._roomState ? HH._roomState() : null;
      const item = st ? (st.state.payload.furniture || []).find((f) => f.id === +el.dataset.id) : null;
      if (!item) return null;
      if (!window.confirm(`Buy ${item.name} for ${item.price} gold?`)) return null;
      return HH.act(() => HH.api("POST", "/furniture/buy", { furniture_id: item.id }), "Bought! It's in your furniture list.");
    };
    const afterSelect = () => {
      if (HH.rerender) HH.rerender();
      const panel = document.querySelector(".room-panel");
      if (panel && panel.scrollIntoView) panel.scrollIntoView({ block: "center", behavior: "smooth" });
    };
    HH.actions["room-pick"] = (el) => {
      selId = +el.dataset.id;
      afterSelect();
    };
    HH.actions["room-cancel"] = () => {
      selId = null;
      if (HH.rerender) HH.rerender();
    };
    HH.actions["room-remove"] = (el) => {
      const id = +el.dataset.id;
      if (selId === id) selId = null;
      return HH.act(() => HH.api("POST", "/room/remove", { owned_id: id }), "Put away.");
    };
    HH.actions["room-item"] = (el) => {
      selId = +el.dataset.id;
      afterSelect();
    };

    // While a piece is picked up, taps on the room canvas place it (capture so
    // tapping another placed piece while placing doesn't just select that piece).
    document.addEventListener("click", (ev) => {
      if (selId == null) return;
      const t = ev.target;
      if (!t || !t.closest || !t.closest(".room-svg")) return;
      placeSelected(ev);
    }, true);

    document.addEventListener("pointermove", (ev) => {
      if (selId != null) drawGhost(ev);
    });

    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && selId != null) {
        ev.preventDefault();
        selId = null;
        if (HH.rerender) HH.rerender();
      }
    });

    // Keep keyboard activation working on placed pieces.
    document.addEventListener("keydown", (ev) => {
      if (ev.key !== "Enter" && ev.key !== " ") return;
      const t = ev.target;
      if (!t || !t.classList || !t.classList.contains("room-item")) return;
      ev.preventDefault();
      selId = +t.dataset.id;
      if (HH.rerender) HH.rerender();
    });
  }
  boot();
})();
