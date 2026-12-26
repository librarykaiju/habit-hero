// Habit Hero item icons and the Inventory tab.
// Icons are 12x12 pixel sprites authored as letter strings and drawn as
// SVG <rect> runs. o = ink, m = material, l = light, d = dark, w = wood,
// g = shine, p = paper.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});

  const ICONS = {
    cap: [
      "............", "............", "............", "....oooo....", "...ollmmo...", "..olmmmmmo..",
      "..ommmmmmo..", "..ommmmmmo..", ".oddddddddo.", ".oooooooooo.", "............", "............",
    ],
    helm: [
      "............", "....oooo....", "...ollmmo...", "..olmmmmmo..", "..ommmmmmo..", "..omoooomo..",
      "..omo..omo..", "..omo..omo..", "..odo..odo..", "..ooo..ooo..", "............", "............",
    ],
    tunic: [
      "............", "..ooo..ooo..", ".olmmoommmo.", "ommmmmmmmmmo", "ooommmmmmooo", "..ommmmmmo..",
      "..ommddmmo..", "..ommmmmmo..", "..ommmmmmo..", "..oddddddo..", "..oooooooo..", "............",
    ],
    sword: [
      "..........oo", ".........olo", "........olmo", ".......olmo.", "......olmo..", ".....olmo...",
      "..o.olmo....", "..oolmo.....", "...owo......", "..owoo......", ".owo.o......", ".oo.........",
    ],
    staff: [
      "........ooo.", ".......ommo.", ".......olmo.", ".......ooo..", "......owo...", ".....owo....",
      "....owo.....", "...owo......", "..owo.......", ".owo........", ".oo.........", "............",
    ],
    shield: [
      "............", ".oooooooooo.", ".ollmmmmmmo.", ".olmmmmmmmo.", ".ommmggmmmo.", ".ommmggmmmo.",
      ".ommmmmmmdo.", "..ommmmmdo..", "..ommmmmdo..", "...ommmdo...", "....oddo....", ".....oo.....",
    ],
    tome: [
      "............", "..oooooooo..", ".odmmmmmmmo.", ".odmllmmmmo.", ".odmmmmmmmo.", ".odmmggmmmo.",
      ".odmmggmmmo.", ".odmmmmmmmo.", ".odmmmmmmmo.", ".odpppppppo.", "..oooooooo..", "............",
    ],
    cape: [
      "............", "...oooooo...", "..ommmmmmo..", ".olmmmmmmmo.", ".olmmmmmmmo.", ".ommmmmmmmo.",
      ".ommmmmmmmo.", "ommmmmmmmmmo", "ommmmmmmmmmo", "omdmmdmmdmmo", "oo.oo.oo.ooo", "............",
    ],
    boots: [
      "............", "...oooo.....", "...ommo.....", "...olmo.....", "...ommo.....", "...ommo.....",
      "...ommo.....", "...ommooo...", "..olmmmmmo..", "..ommmmmmmo.", "..oddddddddo", "..oooooooooo",
    ],
    gloves: [
      "............", "...o.o.o....", "..omomomo...", "..omomomo...", "..omomomoo..", "..ommmmmomo.",
      "..ommmmmmmo.", "..ommmmmmo..", "..olmmmmmo..", "..oddddddo..", "..oooooooo..", "............",
    ],
    broom: [
      ".oo.........", ".owo........", "..owo.......", "...owo......", "....owo.....", ".....owo....",
      ".....oowo...", "....ommmoo..", "...ommmmmmo.", "..ommmmmmo..", "..odmdmdo...", "...ooooo....",
    ],
    circlet: [
      "............", "............", "............", "............", ".....oo.....", "....oggo....",
      ".oooommoooo.", "ommmmmmmmmmo", "ommllmmmmmmo", ".oooooooooo.", "............", "............",
    ],
  };

  function mix(hex, other, t) {
    const a = parseInt(hex.slice(1), 16), b = parseInt(other.slice(1), 16);
    const ch = (v, s) => (v >> s) & 255;
    const m = (s) => Math.round(ch(a, s) * (1 - t) + ch(b, s) * t);
    return "#" + [m(16), m(8), m(0)].map((v) => v.toString(16).padStart(2, "0")).join("");
  }
  HH.mix = mix;

  // Draw letter rows as an SVG of horizontal color runs.
  function pixels(rows, palette, label) {
    const h = rows.length, w = rows[0].length;
    let rects = "";
    rows.forEach((row, y) => {
      let x = 0;
      while (x < w) {
        const c = row[x];
        let run = 1;
        while (x + run < w && row[x + run] === c) run++;
        if (palette[c]) rects += `<rect x="${x}" y="${y}" width="${run}" height="1" fill="${palette[c]}"/>`;
        x += run;
      }
    });
    return `<svg viewBox="0 0 ${w} ${h}" shape-rendering="crispEdges" role="img" aria-label="${HH.esc ? HH.esc(label || "") : ""}" xmlns="http://www.w3.org/2000/svg">${rects}</svg>`;
  }
  HH.pixels = pixels;

  function itemSvg(item) {
    if (!item) return "";
    if (item.pixels && HH.forgedIconSvg) return HH.forgedIconSvg(item, item.name);
    if (item.slot === "pet" && HH.creatureSvg) return HH.creatureSvg({ line: item.line || item.material, stage: "baby" }, { mood: "happy" });
    const rows = ICONS[item.shape] || ICONS[(item.item_key || item.key || "").split(":")[0]] || ICONS.cap;
    const m = item.color || "#a7b1bb";
    return pixels(rows, {
      o: "#232136", m, l: mix(m, "#ffffff", 0.45), d: mix(m, "#232136", 0.35),
      w: "#8f5a2f", g: "#fffcf6", p: "#fffcf6",
    }, item.name);
  }
  HH.itemSvg = itemSvg;

  // A habit trophy on its wooden stand, so it never looks like the same gear
  // from loot. Only for pictures: on the hero a trophy looks like normal gear.
  function trophySvg(item) {
    const svg = itemSvg(item);
    const size = +(/viewBox="0 0 (\d+)/.exec(svg) || [])[1];
    if (!size) return svg;
    // Drop the item until its lowest pixel touches the stand.
    const bottom = Math.max(...[...svg.matchAll(/ y="(\d+)"/g)].map((m) => +m[1])) + 1;
    const drop = ((size - bottom) * 12) / size;
    const ink = "#232136";
    const box = (x, y, w, h, c) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${c}"/>`;
    const stand = box(3, 12, 12, 3, ink) + box(4, 13, 10, 1, "#a8743e")
      + box(1, 14, 16, 4, ink) + box(2, 15, 14, 2, "#8f5a2f")
      + box(6, 15, 6, 1, "#f8e08a") + box(6, 16, 6, 1, "#e9b82f");
    return `<svg viewBox="0 0 18 18" shape-rendering="crispEdges" role="img" aria-label="${HH.esc ? HH.esc(`${item.name}, trophy`) : ""}" xmlns="http://www.w3.org/2000/svg">${stand}`
      + `<svg x="3" y="${drop}" width="12" height="12" viewBox="0 0 ${size} ${size}">${svg.replace(/^<svg[^>]*>|<\/svg>$/g, "")}</svg></svg>`;
  }
  HH.trophySvg = trophySvg;

  // ------------------------------------------------------------------ Inventory tab

  const SLOT_LABELS = { head: "Head", body: "Body", weapon: "Weapon", offhand: "Off-hand", back: "Back", feet: "Feet", gloves: "Gloves" };

  function tile(c, i, opts) {
    return `<div class="item-tile rarity-${c.esc(i.rarity)} ${i.equipped ? "equipped" : ""}">
      <div class="icon">${i.trophy ? trophySvg(i) : itemSvg(i)}</div>
      <div class="nm">${c.esc(i.name)}</div>
      <div class="rar">${c.esc(i.rarity)} · ${c.esc(SLOT_LABELS[i.slot] || i.slot)}</div>
      ${opts && opts.actions ? opts.actions : ""}
    </div>`;
  }

  // Drawn gear that was added or given for free can be broken, or swapped for
  // another of your designs worn in the same place (a remix, say).
  function drawnActions(c, i, mine) {
    const st = c.state, me = st.me, designs = st.payload.custom_items || [];
    const design = designs.find((d) => d.key === i.item_key);
    if (!design || design.official || !["workshop", "gift"].includes(i.source)) return "";
    const choices = designs.filter((d) => !d.official && d.slot === i.slot && (me.is_gm || d.created_by === me.id)
      && !mine.some((x) => x.item_key === d.key));
    if (st.swapItem === i.id && choices.length) {
      return `<form class="swap-form" data-form="item-swap" data-id="${i.id}">
        <label for="swap-${i.id}">Swap for</label>
        <select id="swap-${i.id}" name="item_key">${choices.map((d) => `<option value="${c.esc(d.key)}">${c.esc(d.name)}</option>`).join("")}</select>
        <button class="small primary" type="submit">Swap</button>
        <button class="small" type="button" data-act="item-swap-open" data-id="">Cancel</button></form>`;
    }
    return `${choices.length ? `<button class="small" data-act="item-swap-open" data-id="${i.id}">Swap</button>` : ""}<button class="small danger" data-act="item-break" data-id="${i.id}" data-name="${c.esc(i.name)}">Break</button>`;
  }

  HH.renderInventory = function (c) {
    const st = c.state, me = st.me;
    const mine = (st.payload.inventory || []).filter((i) => i.player_id === me.id);
    const equipped = {};
    mine.filter((i) => i.equipped).forEach((i) => { equipped[i.slot] = i; });
    const slots = Object.keys(SLOT_LABELS).map((s) => {
      const i = equipped[s];
      return `<div class="slot ${i ? "filled" : ""}" title="${c.esc(i ? i.name : SLOT_LABELS[s])}">${i ? itemSvg(i) : ""}<span>${c.esc(SLOT_LABELS[s])}</span></div>`;
    }).join("");
    const groups = [["Trophies", mine.filter((i) => i.source === "trophy")], ["Gear", mine.filter((i) => i.source !== "trophy")]];
    const trophies = (st.payload.trophies || []).filter((t) => t.player_id === me.id);
    const shelfPic = (t) => {
      const i = mine.find((x) => x.source === "trophy" && x.source_ref === t.habit_id);
      return i ? trophySvg(i) : "";
    };
    const bag = mine.length ? groups.filter(([, list]) => list.length).map(([label, list]) => `
      <div class="section-head"><h4>${label}</h4><span class="muted small-text">${c.plural(list.length, "item")}</span></div>
      <div class="item-grid">${list.map((i) => tile(c, i, {
        actions: `<div class="actions"><button class="small ${i.equipped ? "ghost" : "primary"}" data-act="equip" data-id="${i.id}" data-equip="${i.equipped ? 0 : 1}">${i.equipped ? "Take off" : "Wear"}</button>${drawnActions(c, i, mine)}</div>`,
      })).join("")}</div>`).join("")
      : `<p class="empty">No items yet. Quests can drop loot (harder quests drop more), every level opens a chest, and habit weeks earn trophies.</p>`;

    return `<div class="grid two">
      <div class="stack">
        ${c.panel("Equipped", c.PILLS[6], `~/heroes/${c.slug(me.name)}.gear`, `<div class="slot-grid">${slots}</div>
          <p class="muted small-text" style="margin-top:.6rem">Gear is just for looks. It never changes XP, gold or stats.</p>`)}
        ${c.panel("Trophy shelf", c.PILLS[3], "~/trophies/shelf.txt", trophies.length ? `<div class="table-wrap"><table><thead><tr><th aria-label="Trophy"></th><th>Habit</th><th>Weeks</th><th>Tier</th></tr></thead><tbody>
          ${trophies.map((t) => `<tr><td class="shelf-pic">${shelfPic(t)}</td><td>${c.esc(t.habit)}</td><td class="num">${t.weeks}</td><td>${c.esc(t.material || "")}</td></tr>`).join("")}</tbody></table></div>
          <p class="muted small-text">Trophies upgrade at 4, 10, 25 and 52 total weeks: leather, iron, gold, crystal, ember.</p>`
          : `<p class="empty">Reach a habit's weekly aim to earn its trophy.</p>`)}
      </div>
      <div class="stack">
        ${c.panel("Bag", c.PILLS[7], "~/loot/inventory.txt", bag)}
      </div>
    </div>`;
  };

  // Gear for gold. Shown in the Reward shop, next to the rewards.
  HH.renderArmory = function (c) {
    const st = c.state, me = st.me;
    const armory = st.payload.armory || [];
    const catalog = st.payload.catalog || [];
    const gold = me.gold || 0;
    const shop = armory.length ? `<div class="item-grid">${armory.map((a) => {
      const item = catalog.concat(st.payload.custom_items || []).find((x) => x.key === a.item_key);
      if (!item) return "";
      return tile(c, { ...item, name: a.title || item.name }, {
        actions: `<button class="small gold" data-act="buy" data-id="${a.id}" ${gold < a.price ? "disabled" : ""}>${a.price} gold</button>`,
      });
    }).join("")}</div><p class="muted small-text" style="margin-top:.6rem">Bought gear goes to your Inventory. It is just for looks.</p>` : `<p class="empty">Nothing in the armory yet. A game master can stock it.</p>`;
    return c.panel("Armory", c.PILLS[4], "~/shop/armory.txt", shop);
  };

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions.equip = (el) => HH.act(() => HH.api("POST", "/equip", { inventory_id: +el.dataset.id, equip: el.dataset.equip === "1" }), el.dataset.equip === "1" ? "Looking sharp." : "Taken off.");
    HH.actions["item-break"] = (el) => confirm(`Break ${el.dataset.name}? It leaves your inventory, but the design stays in the Workshop.`)
      && HH.act(() => HH.api("POST", "/items/break", { inventory_id: +el.dataset.id }), (r) => `${r ? r.name : "Item"} broken.`);
    HH.actions["item-swap-open"] = (el) => { HH._roomState().state.swapItem = +el.dataset.id || null; HH.rerender(); };
    HH.actions.buy = (el) => HH.act(() => HH.api("POST", "/armory/buy", { armory_id: +el.dataset.id }), "Bought!");
  }
  boot();
})();
