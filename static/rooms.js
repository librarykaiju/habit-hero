// Habit Hero: Hero rooms tab (fixed-spot room, furniture shop, colors).
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const INK = "#232136";
  const SPOTS = ["bed", "desk", "rug", "rug2", "window", "wall1", "wall2", "wall3", "wall4", "corner", "corner2"];
  const SPOT_LABELS = {
    bed: "Bed", desk: "Desk", rug: "Rug", rug2: "Second rug", window: "Window",
    wall1: "Back wall left", wall2: "Back wall right", wall3: "Left wall", wall4: "Right wall",
    corner: "Back-right corner", corner2: "Front-right corner",
  };
  // Animal-Crossing-style 3/4 cutaway room: back wall plus angled left and right walls.
  const WALL_SPOTS = new Set(["window", "wall1", "wall2", "wall3", "wall4"]);
  const BACK_SPOTS = new Set(["window", "wall1", "wall2"]);
  const BACK_RECTS = {
    wall1: [84, 36, 38, 38],
    window: [148, 32, 44, 42],
    wall2: [218, 36, 38, 38],
  };
  const SIDE_SPOTS = {
    wall3: { side: "left", t0: 0.20, t1: 0.64, bottom: 28, height: 44 },
    wall4: { side: "right", t0: 0.20, t1: 0.64, bottom: 28, height: 44 },
  };
  const SPOT_RECTS = {
    rug: [78, 136, 184, 104],
    rug2: [132, 204, 88, 40],
    bed: [62, 150, 86, 90],
    desk: [146, 124, 82, 64],
    corner: [238, 122, 44, 44],
    corner2: [252, 198, 46, 46],
  };
  const DRAW_ORDER = ["rug", "rug2", "bed", "desk", "corner", "corner2", "wall1", "window", "wall2", "wall3", "wall4"];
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

  // Back-wall pieces are wider at the top (closer) and narrower at the bottom (further away).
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

  function backOutlinePoints(x, y, w, h) {
    return `${(x - w * 0.04).toFixed(1)},${y} ${(x + w * 1.04).toFixed(1)},${y} ${(x + w * 0.96).toFixed(1)},${y + h} ${(x + w * 0.04).toFixed(1)},${y + h}`;
  }

  // Affine placement on the angled left/right wall planes.
  function sideWallPlacement(spec) {
    const t0 = spec.t0, t1 = spec.t1;
    const left = spec.side === "left";
    const bx = (t) => (left ? 72 - 54 * t : 268 + 54 * t);
    const by = (t) => 122 + 130 * t;
    const p0 = [bx(t0), by(t0) - spec.bottom - spec.height];
    const p1 = [bx(t1), by(t1) - spec.bottom - spec.height];
    const p3 = [bx(t0), by(t0) - spec.bottom];
    const a = (p1[0] - p0[0]) / 24, b = (p1[1] - p0[1]) / 24;
    const d = (p3[1] - p0[1]) / 24;
    const poly = [[p0[0], p0[1]], [p1[0], p1[1]], [p1[0], p1[1] + spec.height], [p3[0], p3[1]]];
    return { a, b, d, e: p0[0], f: p0[1], poly };
  }

  function sideWallArt(f, spec) {
    const pl = sideWallPlacement(spec), pal = palette(f);
    const rects = (f.pixels || []).map(([x, y, p]) =>
      `<rect x="${x}" y="${y}" width="1" height="1" fill="${pal[p] || pal.m}"/>`).join("");
    return `<g transform="matrix(${pl.a.toFixed(5)},${pl.b.toFixed(5)},0,${pl.d.toFixed(5)},${pl.e.toFixed(2)},${pl.f.toFixed(2)})">${rects}</g>`;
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
    const floorPoly = "72,122 268,122 322,252 18,252";
    let out = `<defs>
      <pattern id="${pid}" width="14" height="14" patternUnits="userSpaceOnUse">
        <rect width="14" height="14" fill="${HH.esc(wall)}"/>
        <path d="M0 7h14M7 0v14" stroke="rgba(35,33,54,.055)" stroke-width="1"/>
      </pattern>
      <clipPath id="${fid}"><polygon points="${floorPoly}"/></clipPath>
    </defs>`;
    // three walls of the cutaway box
    out += `<rect x="72" y="24" width="196" height="98" fill="url(#${pid})" stroke="${INK}" stroke-width="3"/>`;
    out += `<polygon points="72,24 18,154 18,252 72,122" fill="url(#${pid})" stroke="${INK}" stroke-width="3"/>`;
    out += `<polygon points="72,24 18,154 18,252 72,122" fill="rgba(35,33,54,.10)"/>`;
    out += `<polygon points="268,24 322,154 322,252 268,122" fill="url(#${pid})" stroke="${INK}" stroke-width="3"/>`;
    out += `<polygon points="268,24 322,154 322,252 268,122" fill="rgba(35,33,54,.05)"/>`;
    // floor trapezoid
    out += `<polygon points="${floorPoly}" fill="${HH.esc(floor)}" stroke="${INK}" stroke-width="3"/>`;
    out += `<g clip-path="url(#${fid})" stroke="rgba(35,33,54,.12)" stroke-width="1">`;
    for (let y = 144; y < 252; y += 22) out += `<path d="M10 ${y}H330"/>`;
    for (let i = 1; i < 7; i++) {
      const bx = 72 + i * 28, fx = 18 + i * (304 / 7);
      out += `<path d="M${bx.toFixed(1)} 122L${fx.toFixed(1)} 252"/>`;
    }
    out += `</g><path d="M72 122H268M72 122L18 252M268 122L322 252" fill="none" stroke="#5d5878" stroke-width="4"/>`;
    // empty spot outlines
    for (const spot of SPOTS) {
      if (placed[spot]) continue;
      const label = SPOT_LABELS[spot] || spot;
      if (BACK_SPOTS.has(spot)) {
        const [x, y, w, h] = BACK_RECTS[spot];
        out += `<g opacity=".36"><polygon points="${backOutlinePoints(x, y, w, h)}" fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>
          <text x="${x + w / 2}" y="${y + h / 2 + 3}" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">${spot === "window" ? "window" : "wall"}</text></g>`;
      } else if (SIDE_SPOTS[spot]) {
        const pl = sideWallPlacement(SIDE_SPOTS[spot]);
        const pts = pl.poly.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
        const cx = pl.poly.reduce((s, p) => s + p[0], 0) / 4, cy = pl.poly.reduce((s, p) => s + p[1], 0) / 4;
        out += `<g opacity=".36"><polygon points="${pts}" fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>
          <text x="${cx.toFixed(1)}" y="${(cy + 2).toFixed(1)}" text-anchor="middle" font-family="Space Mono, monospace" font-size="6" fill="#5d5878">wall</text></g>`;
      } else {
        const [x, y, w, h] = SPOT_RECTS[spot];
        out += `<g opacity=".36"><rect x="${x}" y="${y}" width="${w}" height="${h}" fill="none" stroke="#5d5878" stroke-width="1.5" stroke-dasharray="4 4"/>
          <text x="${x + w / 2}" y="${y + h / 2 + 3}" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">${spot.replace("2", "")}</text></g>`;
      }
    }
    // wall items and floor furniture in depth order
    for (const spot of DRAW_ORDER) {
      const item = placed[spot];
      if (!item) continue;
      if (BACK_SPOTS.has(spot)) {
        const [x, y, w, h] = BACK_RECTS[spot];
        out += wallArtRects(item, x, y, w, h);
      } else if (SIDE_SPOTS[spot]) {
        out += sideWallArt(item, SIDE_SPOTS[spot]);
      } else {
        const [x, y, w, h] = SPOT_RECTS[spot];
        out += furnAt(item, x, y, w, h);
      }
    }
    // automatic trophy shelf on the back wall
    out += `<polygon points="140,84 200,84 196,90 144,90" fill="#8f5a2f" stroke="${INK}" stroke-width="1.5"/>`;
    const trophies = inventory.filter((i) => i.player_id === me.id && i.source === "trophy");
    if (trophies.length && HH.itemSvg) {
      trophies.slice(0, 6).forEach((t, i) => {
        const svg = HH.itemSvg(t);
        out += svg.replace("<svg ", `<svg x="${143 + i * 9}" y="70" width="9" height="13" `);
      });
      if (trophies.length > 6) out += `<text x="198" y="82" text-anchor="end" font-family="Space Mono, monospace" font-size="7" fill="${INK}">+${trophies.length - 6}</text>`;
    } else {
      out += `<text x="170" y="81" text-anchor="middle" font-family="Space Mono, monospace" font-size="7" fill="#5d5878">trophy shelf</text>`;
    }
    // clickable spots: tap any spot to choose what goes there
    for (const spot of SPOTS) {
      const label = SPOT_LABELS[spot] || spot;
      let shape = "";
      if (BACK_SPOTS.has(spot)) {
        const [x, y, w, h] = BACK_RECTS[spot];
        shape = `<polygon points="${backOutlinePoints(x, y, w, h)}" fill="transparent"/>`;
      } else if (SIDE_SPOTS[spot]) {
        const pl = sideWallPlacement(SIDE_SPOTS[spot]);
        const pts = pl.poly.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
        shape = `<polygon points="${pts}" fill="transparent"/>`;
      } else {
        const [x, y, w, h] = SPOT_RECTS[spot];
        shape = `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="transparent"/>`;
      }
      out += `<g class="room-spot-hit" data-act="room-spot" data-spot="${spot}"><title>${HH.esc(label)}</title>${shape}</g>`;
    }
    const petHtml = pet && HH.creatureSvg
      ? `<div class="room-pet" title="${HH.esc(pet.name || "Pet")}">${HH.creatureSvg(pet, { mood: pet.mood })}</div>` : "";
    return `<div class="room-scene"><svg class="room-svg" viewBox="0 0 340 276" shape-rendering="crispEdges" role="img" aria-label="${HH.esc(me.name)}'s room" xmlns="http://www.w3.org/2000/svg">${out}</svg>${petHtml}</div>`;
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
