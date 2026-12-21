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
  const SPOT_POS = {
    bed: [8, 112], desk: [104, 116], rug: [54, 128], window: [104, 8],
    wall1: [24, 18], wall2: [184, 18], corner: [196, 112],
  };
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
    return { m, l: mix(m, "#ffffff", 0.4), d: mix(m, INK, 0.35), a, k: m, w: "#fffcf6" };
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
    let out = `<defs><pattern id="${pid}" width="16" height="16" patternUnits="userSpaceOnUse">
      <rect width="16" height="16" fill="${HH.esc(wall)}"/>
      <path d="M0 8h16M8 0v16" stroke="rgba(35,33,54,.06)" stroke-width="1"/>
    </pattern></defs>
    <rect x="0" y="0" width="256" height="112" fill="url(#${pid})"/>
    <rect x="0" y="112" width="256" height="64" fill="${HH.esc(floor)}"/>`;
    // floor boards and baseboard
    for (let y = 124; y < 176; y += 13) out += `<path d="M0 ${y}H256" stroke="rgba(35,33,54,.12)" stroke-width="1"/>`;
    for (let x = 22; x < 256; x += 38) out += `<path d="M${x} 112V176" stroke="rgba(35,33,54,.08)" stroke-width="1"/>`;
    out += `<rect x="0" y="108" width="256" height="5" fill="#5d5878"/>`;
    // empty spot outlines
    for (const spot of SPOTS) {
      if (placed[spot]) continue;
      const [x, y] = SPOT_POS[spot];
      const label = spot.startsWith("wall") ? "wall spot" : spot;
      out += `<g opacity=".38"><rect x="${x}" y="${y}" width="48" height="48" fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>
        <text x="${x + 24}" y="${y + 27}" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">${label}</text></g>`;
    }
    // rug first (lies on floor), then walls, then floor furniture
    const drawOrder = ["rug", "window", "wall1", "wall2", "bed", "desk", "corner"];
    for (const spot of drawOrder) {
      const item = placed[spot];
      if (!item) continue;
      const [x, y] = SPOT_POS[spot];
      out += furnAt(item, x, y, 48, 48);
    }
    // automatic trophy shelf (under the window)
    out += `<rect x="86" y="96" width="84" height="6" fill="#8f5a2f" stroke="${INK}" stroke-width="1.5"/>`;
    const trophies = inventory.filter((i) => i.player_id === me.id && i.source === "trophy");
    if (trophies.length && HH.itemSvg) {
      trophies.slice(0, 6).forEach((t, i) => {
        const svg = HH.itemSvg(t);
        const placedSvg = svg.replace("<svg ", `<svg x="${90 + i * 12}" y="82" width="12" height="12" `);
        out += placedSvg;
      });
      if (trophies.length > 6) out += `<text x="162" y="92" text-anchor="end" font-family="Space Mono, monospace" font-size="7" fill="${INK}">+${trophies.length - 6}</text>`;
    } else {
      out += `<text x="128" y="90" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">trophy shelf</text>`;
    }
    const petHtml = pet && HH.creatureSvg
      ? `<div class="room-pet" title="${HH.esc(pet.name || "Pet")}">${HH.creatureSvg(pet, { mood: pet.mood })}</div>` : "";
    return `<div class="room-scene"><svg class="room-svg" viewBox="0 0 256 176" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(me.name)}'s room" xmlns="http://www.w3.org/2000/svg">${out}</svg>${petHtml}</div>`;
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

    const roomPanel = c.panel("Your room", c.heroColor(me), "", `
      ${scene}
      <div class="form" style="margin-top:.8rem">
        ${colorRow("Wallpaper", WALLPAPERS, room.wallpaper, "room-wall")}
        ${colorRow("Floor", FLOORS, room.floor, "room-floor")}
      </div>
      <p class="muted small-text" style="margin-top:.4rem">Pick furniture below to fill each spot. Your pet wanders around and earned trophies fill the shelf.</p>`);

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
