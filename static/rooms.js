// Habit Hero: Hero rooms tab (fixed-spot room, furniture shop, colors).
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  const SPOTS = ["bed", "desk", "rug", "rug2", "window", "wall1", "wall2", "wall3", "wall4", "corner", "corner2"];
  const SPOT_LABELS = {
    bed: "Bed", desk: "Desk", rug: "Rug", rug2: "Second rug", window: "Window",
    wall1: "Wall spot 1", wall2: "Wall spot 2", wall3: "Wall spot 3", wall4: "Wall spot 4",
    corner: "Back-left corner", corner2: "Front-right corner",
  };
  // Classic cozy room: flat back wall over a plank floor; everything faces the viewer.
  const WALL_SPOTS = new Set(["window", "wall1", "wall2", "wall3", "wall4"]);
  const SPOT_RECTS = {
    wall3: [30, 22, 48, 44],
    wall1: [88, 24, 44, 42],
    window: [148, 18, 46, 52],
    wall2: [208, 24, 44, 42],
    wall4: [262, 22, 48, 44],
    corner: [24, 132, 48, 48],
    bed: [92, 111, 78, 84],
    desk: [212, 111, 78, 72],
    rug: [110, 196, 140, 68],
    rug2: [30, 226, 82, 42],
    corner2: [264, 218, 50, 50],
  };
  const DRAW_ORDER = ["rug", "rug2", "bed", "desk", "corner", "corner2", "wall1", "wall2", "wall3", "window", "wall4"];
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

  function sceneSvg(state, me, room, placed, inventory, pet) {
    const wall = room.wallpaper || DEFAULT_WALL;
    const floor = room.floor || DEFAULT_FLOOR;
    const pid = "room-wall-" + me.id, fid = "room-floor-" + me.id;
    let out = `<defs>
      <pattern id="${pid}" width="16" height="16" patternUnits="userSpaceOnUse">
        <rect width="16" height="16" fill="${HH.esc(wall)}"/>
        <path d="M0 8h16M8 0v16" stroke="rgba(35,33,54,.055)" stroke-width="1"/>
      </pattern>
      <clipPath id="${fid}"><rect x="14" y="122" width="312" height="166"/></clipPath>
    </defs>`;
    // flat back wall with a soft ceiling shadow
    out += `<rect x="14" y="14" width="312" height="100" fill="url(#${pid})" stroke="${INK}" stroke-width="3"/>`;
    out += `<rect x="16" y="16" width="308" height="7" fill="rgba(35,33,54,.10)"/>`;
    // baseboard between wall and floor
    out += `<rect x="14" y="114" width="312" height="8" fill="rgba(35,33,54,.16)" stroke="${INK}" stroke-width="3"/>`;
    // plank floor
    out += `<rect x="14" y="122" width="312" height="166" fill="${HH.esc(floor)}" stroke="${INK}" stroke-width="3"/>`;
    out += `<g clip-path="url(#${fid})" stroke="rgba(35,33,54,.14)" stroke-width="1">`;
    for (let y = 146; y < 288; y += 24) out += `<path d="M14 ${y}H326"/>`;
    let row = 0;
    for (let y = 122; y < 288; y += 24, row++) {
      for (let x = 14 + (row % 2 ? 36 : 12); x < 326; x += 64) {
        out += `<path d="M${x} ${y}V${Math.min(y + 24, 288)}"/>`;
      }
    }
    out += `</g>`;
    // empty spot outlines
    for (const spot of SPOTS) {
      if (placed[spot]) continue;
      const [x, y, w, h] = SPOT_RECTS[spot];
      const tag = WALL_SPOTS.has(spot) ? (spot === "window" ? "window" : "wall") : spot.replace("2", "");
      const fs = tag === "corner" || tag === "window" ? 6.5 : 8;
      out += `<g opacity=".36"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>
        <text x="${x + w / 2}" y="${y + h / 2 + 3}" text-anchor="middle" font-family="Space Mono, monospace" font-size="${fs}" fill="#5d5878">${tag}</text></g>`;
    }
    // rugs and floor furniture first, then wall pieces
    for (const spot of DRAW_ORDER) {
      const item = placed[spot];
      if (!item) continue;
      const [x, y, w, h] = SPOT_RECTS[spot];
      out += furnAt(item, x, y, w, h);
    }
    // automatic trophy shelf on the back wall
    out += `<polygon points="138,92 202,92 198,100 142,100" fill="#8f5a2f" stroke="${INK}" stroke-width="1.5"/>`;
    const trophies = inventory.filter((i) => i.player_id === me.id && i.source === "trophy");
    if (trophies.length && HH.itemSvg) {
      trophies.slice(0, 6).forEach((t, i) => {
        const svg = HH.itemSvg(t);
        out += svg.replace("<svg ", `<svg x="${142 + i * 9}" y="78" width="9" height="13" `);
      });
      if (trophies.length > 6) out += `<text x="198" y="90" text-anchor="end" font-family="Space Mono, monospace" font-size="7" fill="${INK}">+${trophies.length - 6}</text>`;
    } else {
      out += `<text x="170" y="89" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">trophy shelf</text>`;
    }
    // clickable spots: tap any spot to choose what goes there
    for (const spot of SPOTS) {
      const label = SPOT_LABELS[spot] || spot;
      const [x, y, w, h] = SPOT_RECTS[spot];
      out += `<g class="room-spot-hit" data-act="room-spot" data-spot="${spot}"><title>${HH.esc(label)}</title><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="transparent"/></g>`;
    }
    const petHtml = pet && HH.creatureSvg
      ? `<div class="room-pet" title="${HH.esc(pet.name || "Pet")}">${HH.creatureSvg(pet, { mood: pet.mood })}</div>` : "";
    return `<div class="room-scene"><svg class="room-svg" viewBox="0 0 340 300" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(me.name)}'s room" xmlns="http://www.w3.org/2000/svg">${out}</svg>${petHtml}</div>`;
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
        <p class="muted small-text" style="margin-top:.4rem">Tap a spot in the room to change what goes there. Your pet wanders around and earned trophies fill the shelf.</p>
      </div>
    </section>`;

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

    return `<div class="stack">
      ${roomPanel}
      <div class="grid two">
        <div class="stack">${ownedPanel}</div>
        <div class="stack">${shopPanel}</div>
      </div>
    </div>`;
  };

  function slotForSpot(spot) {
    return spot.startsWith("wall") ? "wall" : spot === "corner" || spot === "corner2" ? "corner"
      : spot === "rug" || spot === "rug2" ? "rug" : spot;
  }

  // Tap a room spot to choose from the furniture that fits it.
  function openSpotPicker(spot) {
    const holder = HH._roomState ? HH._roomState() : null;
    if (!holder) return;
    const st = holder.state, me = st.me;
    const owned = (st.payload.player_furniture || []).filter((o) => o.player_id === me.id);
    const cur = owned.find((o) => o.spot === spot);
    const needed = slotForSpot(spot);
    const fitting = owned.filter((o) => o.slot === needed);
    document.getElementById("room-picker")?.remove();
    const wrap = document.createElement("div");
    wrap.id = "room-picker";
    wrap.className = "modal-backdrop";
    const cards = fitting.length ? `<div class="item-grid">${fitting.map((o) => `
      <div class="item-tile rarity-${HH.esc(o.rarity)} ${o.spot === spot ? "equipped" : ""}">
        <div class="icon">${HH.furnIcon(o)}</div>
        <div class="nm">${HH.esc(o.name)}</div>
        <div class="rar">${HH.esc(SLOT_LABELS[o.slot] || o.slot)}${o.spot ? ` · in ${HH.esc(SPOT_LABELS[o.spot] || o.spot)}` : " · storage"}</div>
        <div class="actions">${o.spot === spot ? `<span class="pill tag">here</span>` : `<button class="small primary" data-place="${o.id}">Place</button>`}</div>
      </div>`).join("")}</div>` : `<p class="empty">Nothing in your furniture list fits here yet. Check the Furniture shop below.</p>`;
    wrap.innerHTML = `
      <div class="modal panel" role="dialog" aria-modal="true" aria-label="Choose furniture for ${HH.esc(SPOT_LABELS[spot] || spot)}">
        <div class="panel-title" style="background:#f9c076">
          <span class="name">${HH.esc(SPOT_LABELS[spot] || spot)}</span>
          <span class="dots" aria-hidden="true"><span class="dot"></span><span class="dot"></span><span class="dot"></span></span>
        </div>
        <div class="panel-body">
          ${cards}
          <div class="actions" style="justify-content:center;margin-top:.8rem">
            ${cur ? `<button class="small ghost" data-remove="${cur.id}">Put away</button>` : ""}
            <button class="small" data-close>Close</button>
          </div>
        </div>
      </div>`;
    const close = () => { wrap.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") { e.preventDefault(); close(); } };
    wrap.addEventListener("click", (e) => {
      if (e.target === wrap || e.target.hasAttribute("data-close")) { close(); return; }
      const place = e.target.closest("[data-place]");
      if (place) {
        const ownedId = +place.dataset.place;
        close();
        HH.act(() => HH.api("POST", "/room/place", { owned_id: ownedId, spot }), "Placed!");
        return;
      }
      const rem = e.target.closest("[data-remove]");
      if (rem) {
        const ownedId = +rem.dataset.remove;
        close();
        HH.act(() => HH.api("POST", "/room/remove", { owned_id: ownedId }), "Put away.");
      }
    });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(wrap);
    wrap.querySelector("[data-close]")?.focus();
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
    HH.actions["room-remove"] = (el) => HH.act(() => HH.api("POST", "/room/remove", { owned_id: +el.dataset.id }), "Put away.");
    HH.actions["room-spot"] = (el) => openSpotPicker(el.dataset.spot);
  }
  boot();
})();
