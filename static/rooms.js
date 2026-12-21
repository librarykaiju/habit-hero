// Habit Hero: Hero rooms tab (fixed-spot room, furniture shop, colors).
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  const SPOTS = ["bed", "desk", "rug", "window", "wall1", "wall2", "corner"];
  const SPOT_LABELS = {
    bed: "Bed", desk: "Desk", rug: "Rug", window: "Window",
    wall1: "Wall spot 1", wall2: "Wall spot 2", corner: "Corner",
  };
  // Top-down square room. Wall items draw on the tapered back wall strip.
  const WALL_SPOTS = new Set(["window", "wall1", "wall2"]);
  const SPOT_RECTS = {
    wall1: [42, 18, 40, 36],
    window: [148, 18, 46, 36],
    wall2: [218, 18, 42, 36],
    rug: [70, 110, 188, 136],
    bed: [42, 74, 112, 112],
    desk: [170, 76, 96, 96],
    corner: [228, 214, 64, 64],
  };
  const DRAW_ORDER = ["rug", "bed", "desk", "corner", "wall1", "window", "wall2"];
  const SLOT_LABELS = { bed: "Bed", desk: "Desk", rug: "Rug", window: "Window", wall: "Wall decor", corner: "Corner" };
  const WALLPAPERS = ["#fbf3e6", "#f9e0c0", "#f9c0d0", "#c8e8f9", "#c9f2d4", "#e6d4f9", "#f6e6a8", "#d9d4cc"];
  const FLOORS = ["#e8d8bf", "#c9a77c", "#a8743e", "#8f5a2f", "#b9c6d9", "#9fd6c4", "#e0b6a8", "#5d5878"];
  const DEFAULT_WALL = "#fbf3e6", DEFAULT_FLOOR = "#e8d8bf";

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
    return `<svg x="${x}" y="${y}" width="${w || 48}" height="${h || 48}" viewBox="0 0 24 24" shape-rendering="crispEdges" overflow="visible">${pixelRects(f, pal)}</svg>`;
  }

  // Wall-mounted pieces are wider at the top (closer) and narrower at the bottom (further away).
  function wallArtRects(f, x, y, w, h) {
    const pal = palette(f);
    const topScale = 1.08, bottomScale = 0.92;
    let out = "";
    for (const [px, py, p] of (f.pixels || [])) {
      const t = (py + 0.5) / 24;
      const sc = topScale + (bottomScale - topScale) * t;
      const localCenter = 12 + ((px + 0.5) - 12) * sc;
      const left = localCenter - 0.5 * sc;
      const rx = x + (left / 24) * w;
      const rw = Math.max(0.1, (sc / 24) * w);
      const ry = y + (py / 24) * h;
      out += `<rect x="${rx.toFixed(2)}" y="${ry.toFixed(2)}" width="${rw.toFixed(2)}" height="${(h / 24).toFixed(2)}" fill="${pal[p] || pal.m}"/>`;
    }
    return out;
  }

  function furnIcon(f) {
    const pal = palette(f);
    return `<svg viewBox="0 0 24 24" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(f.name || "furniture")}" xmlns="http://www.w3.org/2000/svg">${pixelRects(f, pal)}</svg>`;
  }
  HH.furnIcon = furnIcon;

  function roomFor(state, playerId) {
    return (state.payload.rooms || []).find((r) => r.player_id === playerId) || { wallpaper: DEFAULT_WALL, floor: DEFAULT_FLOOR };
  }

  function sceneSvg(state, me, room, placed, inventory, pet) {
    const wall = room.wallpaper || DEFAULT_WALL;
    const floor = room.floor || DEFAULT_FLOOR;
    const pid = "room-wall-" + me.id;
    let out = `<defs><pattern id="${pid}" width="14" height="14" patternUnits="userSpaceOnUse">
      <rect width="14" height="14" fill="${HH.esc(wall)}"/>
      <path d="M0 7h14M7 0v14" stroke="rgba(35,33,54,.055)" stroke-width="1"/>
    </pattern></defs>
    <rect x="20" y="14" width="280" height="272" fill="#c4e3f4" stroke="${INK}" stroke-width="3"/>
    <rect x="24" y="16" width="272" height="42" fill="url(#${pid})"/>
    <rect x="24" y="58" width="272" height="226" fill="${HH.esc(floor)}" stroke="${INK}" stroke-width="3"/>`;
    for (let y = 94; y < 284; y += 36) out += `<path d="M24 ${y}H296" stroke="rgba(35,33,54,.12)" stroke-width="1"/>`;
    for (let x = 58; x < 296; x += 36) out += `<path d="M${x} 58V284" stroke="rgba(35,33,54,.09)" stroke-width="1"/>`;
    // empty spot outlines
    for (const spot of SPOTS) {
      if (placed[spot]) continue;
      const [x, y, w, h] = SPOT_RECTS[spot];
      const label = spot.startsWith("wall") ? "wall spot" : spot;
      const poly = WALL_SPOTS.has(spot)
        ? `points="${x},${y} ${x + w},${y} ${x + w * 0.96},${y + h} ${x + w * 0.04},${y + h}"`
        : null;
      out += `<g opacity=".38">${poly
        ? `<polygon ${poly} fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>`
        : `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>`}
        <text x="${x + w / 2}" y="${y + h / 2 + 3}" text-anchor="middle" font-family="Space Mono, monospace" font-size="8" fill="#5d5878">${label}</text></g>`;
    }
    // floor items first (rug under the rest), then the back-wall items
    for (const spot of DRAW_ORDER) {
      const item = placed[spot];
      if (!item) continue;
      const [x, y, w, h] = SPOT_RECTS[spot];
      if (WALL_SPOTS.has(spot)) out += wallArtRects(item, x, y, w, h);
      else out += furnAt(item, x, y, w, h);
    }
    // automatic trophy shelf on the back wall
    out += `<polygon points="84,47 144,47 140,52 88,52" fill="#8f5a2f" stroke="${INK}" stroke-width="1.5"/>`;
    const trophies = inventory.filter((i) => i.player_id === me.id && i.source === "trophy");
    if (trophies.length && HH.itemSvg) {
      trophies.slice(0, 6).forEach((t, i) => {
        const svg = HH.itemSvg(t);
        out += svg.replace("<svg ", `<svg x="${86 + i * 10}" y="34" width="10" height="13" `);
      });
      if (trophies.length > 6) out += `<text x="144" y="45" text-anchor="end" font-family="Space Mono, monospace" font-size="7" fill="${INK}">+${trophies.length - 6}</text>`;
    } else {
      out += `<text x="114" y="43" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">trophy shelf</text>`;
    }
    const petHtml = pet && HH.creatureSvg
      ? `<div class="room-pet" title="${HH.esc(pet.name || "Pet")}">${HH.creatureSvg(pet, { mood: pet.mood })}</div>` : "";
    return `<div class="room-scene"><svg class="room-svg" viewBox="0 0 320 300" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(me.name)}'s room" xmlns="http://www.w3.org/2000/svg">${out}</svg>${petHtml}</div>`;
  }

  function furnitureTile(c, f, opts) {
    const credit = f.official ? ` · by ${c.esc(f.artist || "Unknown artist")}` : "";
    return `<div class="item-tile rarity-${c.esc(f.rarity)} ${opts && opts.placed ? "equipped" : ""}">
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
    const room = roomFor(st, me.id);
    const placed = {};
    owned.forEach((o) => { if (o.spot) placed[o.spot] = o; });
    const pet = (st.payload.pets || []).find((p) => p.player_id === me.id && p.active);
    const scene = sceneSvg(st, me, room, placed, st.payload.inventory || [], pet);

    const colorRow = (label, colors, current, act) => `
      <div class="form-row"><span class="field-label">${label}</span><div class="swatches">
        ${colors.map((col) => `<button type="button" class="swatch-btn ${col === current ? "on" : ""}" data-act="${act}" data-color="${col}" title="${col}" style="background:${col};${col === current ? "outline:3px solid var(--ink);outline-offset:2px" : ""}"></button>`).join("")}
      </div></div>`;

    const roomPanel = `<section class="panel room-panel">
      ${c.titleBar("Your room", c.heroColor(me), "")}
      ${scene}
      <div class="panel-body">
        <div class="form">
          ${colorRow("Wallpaper", WALLPAPERS, room.wallpaper, "room-wall")}
          ${colorRow("Floor", FLOORS, room.floor, "room-floor")}
        </div>
        <p class="muted small-text" style="margin-top:.4rem">Pick furniture below to fill each spot. Your pet wanders around and earned trophies fill the shelf.</p>
      </div>
    </section>`;

    const spotCards = SPOTS.map((spot) => {
      const cur = placed[spot];
      const needed = spot.startsWith("wall") ? "wall" : spot;
      const opts = owned.filter((o) => o.slot === needed && (!o.spot || o.spot === spot));
      return `<div class="card">
        <div class="card-head"><h5>${SPOT_LABELS[spot]}</h5>${cur ? `<span class="pill tag">${c.esc(cur.name)}</span>` : `<span class="muted small-text">empty</span>`}</div>
        <form class="actions" data-form="room-place" data-spot="${spot}">
          <select name="owned_id" aria-label="Piece for ${SPOT_LABELS[spot]}">
            <option value="">${opts.length ? "Pick furniture..." : "Nothing fits yet"}</option>
            ${opts.map((o) => `<option value="${o.id}" ${cur && cur.id === o.id ? "selected" : ""}>${c.esc(o.name)}</option>`).join("")}
          </select>
          <button class="small primary" type="submit" ${opts.length ? "" : "disabled"}>Place</button>
          ${cur ? `<button type="button" class="small ghost" data-act="room-remove" data-id="${cur.id}">Put away</button>` : ""}
        </form>
      </div>`;
    }).join("");
    const spotsPanel = c.panel("Room spots", c.PILLS[3], "", `<div class="list">${spotCards}</div>`);

    const ownedGrid = owned.length
      ? `<div class="item-grid">${owned.map((o) => furnitureTile(c, o, {
          placed: !!o.spot,
          actions: o.spot
            ? `<div class="actions"><span class="pill tag">in room: ${c.esc(SPOT_LABELS[o.spot] || o.spot)}</span><button class="small ghost" data-act="room-remove" data-id="${o.id}">Put away</button></div>`
            : `<div class="actions"><span class="pill tag">in storage</span></div>`,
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

    return `<div class="grid two">
      <div class="stack">${roomPanel}${ownedPanel}</div>
      <div class="stack">${spotsPanel}${shopPanel}</div>
    </div>`;
  };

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
    HH.actions["room-remove"] = (el) => HH.act(() => HH.api("POST", "/room/remove", { owned_id: +el.dataset.id }), "Put away.");
    HH.forms["room-place"] = (f, d) => {
      if (!d.owned_id) return HH.flash("Pick a piece first.", true);
      return HH.act(() => HH.api("POST", "/room/place", { owned_id: +d.owned_id, spot: f.dataset.spot }), "Placed!");
    };
  }
  boot();
})();
