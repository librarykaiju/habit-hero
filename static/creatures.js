// Habit Hero pets: creature sprites and the Pet tab.
// Sprites are original pixel art authored as half-width letter strings and
// mirrored. A creature is its line's top rows stacked on a stage body.
// o = ink, b = body, l = light, d = dark, e = eye, p = cheek/inner ear,
// a = line accent, g = leaf, s = stone, w = shine.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});

  const BODIES = {
    baby: [
      "....oooo", "..oolbbb", ".olbbbbb", ".obbbbbb", "obbbeebb", "obbbeebb",
      "obpbbbbb", "obbbbbbb", ".obbbbbb", "..oddddd", "...ooooo",
    ],
    grown: [
      "...ooooo", "..olllbb", ".olbbbbb", "obbbbbbb", "obbbeebb", "obbbeebb",
      "obpbbbbb", "obbbbbbb", "obbbbbbb", ".odddddd", ".obo.obo", ".ooo.ooo",
    ],
    elder: [
      "..oooooo", ".olllbbb", "olbbbbbb", "obbbbbbb", "obbdddbb", "obbbeebb", "obbbeebb",
      "obpbbbbb", "obbbbbbb", "obbbbbbb", ".odddddd", ".obbo.ob", ".oooo.oo",
    ],
  };

  const TOPS = {
    pebblepup: {
      baby: ["......oo", "..oo.oss"],
      grown: ["..oo.ooo", ".odo.oss", ".odoosss"],
      elder: [".g...ooo", "oggooggs", "osssssss"],
    },
    sproutle: {
      baby: [".....ogg", "......og", ".......o"],
      grown: ["...oo.og", "..oggoog", "..ogggog"],
      elder: ["..oggggo", ".ogggggg", "oggdgggg", ".ogo.ogo"],
    },
    dustbunny: {
      baby: ["....o.o.", "...olol."],
      grown: [".oo.....", ".opo....", ".opo....", "..opo..."],
      elder: [".oo.....", ".opo....", ".opo.ooo", "..opoaaa"],
    },
    bookwyrm: {
      baby: ["...ooooo", "..oppppp", "..oddddd"],
      grown: ["oo......", "opo....o", "oppo..ob", ".oppo.ob"],
      elder: ["ooo....o", "oppo..ob", "opppo.ob", ".oppoob."],
    },
    moonmoth: {
      baby: ["...o....", "....o...", ".....o.."],
      grown: ["..o.....", "...o....", "oo..o...", "oaao...."],
      elder: ["..oa....", "...o....", "ooo.o...", "oaaao..."],
    },
    emberkit: {
      baby: ["..o....a", "..oo..aa", "..obo.oo"],
      grown: [".o......", ".oo....a", ".obo..aa", ".obbo.oo"],
      elder: [".o.....a", ".oo...aa", ".obo.oaa", ".obbo.oo"],
    },
    kaiju: {
      baby: [".......o", "......oa"],
      grown: [".......o", "..o...oa", ".oao.oaa"],
      elder: ["..o....o", ".oao..oa", ".oaao.oa", "..oaooaa"],
    },
  };

  const SLIME = [
    "........", "......oo", "....oolb", "...olllb", "..olbbbb", ".obbbbbb", ".obbeebb",
    "obbbeebb", "obbbbbbb", "obpbbbbb", "obbbbbbb", "obdbbbbb", ".ooooooo",
  ];
  const EGG = [
    "......oo", ".....owl", "....olll", "...ollll", "...olbll", "..olllll", "..olllbl",
    "..olllll", "..ollbll", "..olllll", "...olllb", "....oooo",
  ];

  const LINE_COLORS = {
    pebblepup: "#f976e4", sproutle: "#76f9af", dustbunny: "#f9c076", bookwyrm: "#76d4f9",
    moonmoth: "#7692f9", emberkit: "#f99176", slime: "#76f9af", kaiju: "#76e9f9",
  };
  const ACCENTS = {
    pebblepup: "#a7b1bb", sproutle: "#3fae5a", dustbunny: "#fffcf6", bookwyrm: "#fffcf6",
    moonmoth: "#f9f3a0", emberkit: "#ff6b2c", slime: "#ffffff", kaiju: "#f9c076",
  };

  function mirror(rows) {
    return rows.map((r) => r + r.split("").reverse().join(""));
  }

  // Apply the mood to the eyes: sleeping eyes close to a line, awake eyes get a shine.
  function eyes(rows, mood) {
    const grid = rows.map((r) => r.split(""));
    const isE = (x, y) => grid[y] && grid[y][x] === "e";
    const out = grid.map((r) => r.slice());
    grid.forEach((r, y) => r.forEach((c, x) => {
      if (c !== "e") return;
      if (mood === "napping" && isE(x, y + 1)) out[y][x] = "b";
      else if (mood !== "napping" && !isE(x - 1, y) && !isE(x, y - 1)) out[y][x] = "w";
    }));
    return out.map((r) => r.join(""));
  }

  function rowsFor(pet) {
    const line = pet.line;
    if (!line || pet.stage === "egg") return { rows: mirror(EGG), egg: true };
    if (line === "slime") {
      const base = mirror(SLIME);
      if (pet.stage === "elder") return { rows: mirror(["...o.o.o", "...oaoao"]).concat(base) };
      return { rows: base };
    }
    const stage = BODIES[pet.stage] ? pet.stage : "baby";
    const top = (TOPS[line] || TOPS.sproutle)[stage] || [];
    return { rows: mirror(top.concat(BODIES[stage])) };
  }

  function creatureSvg(pet, opts) {
    if (!pet) return "";
    if (pet.drawing) {
      return `<img class="drawing-pet" src="${HH.esc(pet.drawing)}" alt="${HH.esc(pet.name || "drawing")}">`;
    }
    const mood = (opts && opts.mood) || pet.mood || "happy";
    const { rows, egg } = rowsFor(pet);
    const body = pet.color || LINE_COLORS[pet.line] || "#f9c076";
    const mix = HH.mix || ((c) => c);
    const palette = egg
      ? { o: "#232136", l: "#fffcf6", b: "#f9c076", w: "#ffffff" }
      : {
          o: "#232136", b: body, l: mix(body, "#ffffff", 0.45), d: mix(body, "#232136", 0.3), e: "#232136",
          w: "#ffffff", p: "#f9769b", a: ACCENTS[pet.line] || "#f9c076", g: "#3fae5a", s: "#a7b1bb",
        };
    // Pad to a common canvas so babies look small next to elders.
    const H = 18, W = 16;
    const drawn = egg ? rows : eyes(rows, mood);
    const padTop = Math.max(0, H - drawn.length);
    const canvas = Array.from({ length: padTop }, () => ".".repeat(W)).concat(drawn);
    return HH.pixels(canvas, palette, pet.name || "pet").replace("<svg ", '<svg class="creature" ');
  }
  HH.creatureSvg = creatureSvg;

  // ------------------------------------------------------------------ Pet tab

  function meter(c, label, value, color) {
    return `<div class="meter-row"><span>${label}</span>${c.bar(value, color, true)}<span class="num">${value}</span></div>`;
  }

  HH.renderPet = function (c) {
    const st = c.state, me = st.me;
    const mine = (st.payload.pets || []).filter((p) => p.player_id === me.id);
    const pet = mine.find((p) => p.active) || mine[0];
    const treats = me.treats || 0;
    const lines = st.payload.pet_lines || {};
    let main;
    if (!pet) {
      main = c.panel("Pet", c.PILLS[0], "~/pets/stable.txt", `<p class="empty">No pet yet.</p>`);
    } else if (pet.stage === "egg") {
      const have = Math.min(pet.hatch_days || 0, pet.hatch_need || 7), need = pet.hatch_need || 7;
      main = c.panel("A mysterious egg", c.PILLS[3], "~/pets/egg.txt", `
        <div class="pet-stage" style="--pet-bg:${HH.mix("#f9c076", "#fffcf6", 0.5)}">${creatureSvg(pet)}</div>
        <p style="margin-top:.75rem"><strong>${have} of ${need} habit days.</strong> Your egg hatches after a week of habit days, into a pet that matches the habits you did most.</p>
        ${c.bar(Math.round(have / need * 100), c.PILLS[3])}`);
    } else {
      const bubble = pet.mood === "hungry" ? "treat?" : pet.mood === "napping" ? "z Z" : "♥";
      const next = pet.next_stage_at;
      const lineInfo = lines[pet.line] || {};
      main = c.panel(pet.name, pet.color, `~/pets/${c.slug(pet.name)}.pet`, `
        <div class="pet-stage mood-${c.esc(pet.mood)}" style="--pet-bg:${HH.mix(pet.color, "#fffcf6", 0.55)}">
          <span class="bubble">${bubble}</span>${creatureSvg(pet)}<div class="hearts" id="hearts"></div>
        </div>
        <div class="card-head" style="margin-top:.75rem">
          <h3 style="margin:0">${c.esc(pet.name)}</h3>
          <span class="pill tag">${c.esc(pet.stage)} ${c.esc(lineInfo.name || pet.line_name || "")}</span>
        </div>
        <div class="meters" style="margin:.75rem 0">
          ${meter(c, "Full", pet.full, c.PILLS[4])}
          ${meter(c, "Happy", pet.happy, c.PILLS[1])}
          ${meter(c, "Bond", next ? Math.min(100, Math.round(pet.bond / next * 100)) : 100, c.PILLS[7]).replace(/<span class="num">\d+<\/span>/, `<span class="num">${pet.bond}</span>`)}
        </div>
        <div class="actions">
          <button class="primary" data-act="pet-feed" data-id="${pet.id}" ${treats < 1 ? "disabled" : ""}>Give a treat (${treats} left)</button>
          <button class="gold" data-act="pet-play" data-id="${pet.id}" ${pet.played_today ? "disabled" : ""}>${pet.played_today ? "Played today" : "Play"}</button>
        </div>
        <p class="muted small-text" style="margin-top:.6rem">Each habit day earns a treat, and every quest or bounty earns one (two if it's hard). Pets never get sick or run away; when meters are low they just nap. ${next ? `Bond ${pet.bond} of ${next} to grow.` : "Fully grown into an elder."}</p>
        <details><summary>Rename</summary><form class="actions" data-form="pet-rename" data-id="${pet.id}" style="margin-top:.5rem"><input name="name" maxlength="24" value="${c.esc(pet.name)}" aria-label="Pet name"><button class="small primary" type="submit">Save</button></form></details>`);
    }
    const stable = mine.length > 1 ? c.panel("Stable", c.PILLS[5], "~/pets/stable.txt", `
      <div class="stable">${mine.map((p) => `<button class="${p.active ? "active" : ""}" data-act="pet-active" data-id="${p.id}" ${p.active ? "disabled" : ""}>
        ${creatureSvg(p, { mood: p.active ? p.mood : "napping" })}<span>${c.esc(p.name)}</span><span class="muted">${p.active ? "out and about" : "resting"}</span></button>`).join("")}</div>
      <p class="muted small-text" style="margin-top:.6rem">Only the pet that's out has meters that move. Rare pets come from loot.</p>`) : "";
    const drawingsOn = ["1", "true", "on"].includes(String(c.setting("pet_drawings", "0")));
    const gm = me.is_gm && drawingsOn ? c.panel("Drawing to pet", c.PILLS[2], "~/gm/drawing.txt", `
      <form class="form" data-form="pet-drawing">
        <div class="form-row"><label>For</label><select name="player_id">${c.options((st.payload.players || []).map((p) => [p.id, p.name]))}</select></div>
        <div class="form-row"><label>Line</label><select name="line">${c.options(Object.entries(lines).filter(([, v]) => v.stat).map(([k, v]) => [k, `${v.name} (${v.stat})`]))}</select></div>
        <div class="form-row"><label>Name</label><input name="name" maxlength="24" placeholder="Doodle"></div>
        <div class="form-row"><label>Drawing</label><input type="file" name="image" accept="image/png,image/jpeg,image/webp" required></div>
        <div class="actions"><button class="primary" type="submit">Bring it to life</button></div>
      </form>`) : "";
    return `<div class="grid two"><div class="stack">${main}</div><div class="stack">${stable}${gm}${!stable && !gm ? c.panel("About pets", c.PILLS[5], "~/pets/readme.txt", `
      <p>Every hero starts with an egg. A week of habit days hatches it into one of six lines: Pebblepup (STR), Sproutle (CON), Dust Bunny (DEX), Bookwyrm (INT), Moonmoth (WIS) or Emberkit (CHA).</p>
      <p>Treats fill Full, play fills Happy, and care builds Bond, which only ever goes up. Rare pets like the Slime Buddy and the Kaiju Hatchling only come from loot.</p>`) : ""}</div></div>`;
  };

  function hearts() {
    const box = document.getElementById("hearts");
    if (!box) return;
    for (let i = 0; i < 6; i++) {
      const s = document.createElement("span");
      s.textContent = "♥";
      s.style.left = 20 + Math.random() * 60 + "%";
      s.style.animationDelay = i * 120 + "ms";
      box.appendChild(s);
    }
  }

  // Shrink a photo of a drawing so it stores small.
  function readDrawing(file) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      const url = URL.createObjectURL(file);
      img.onload = () => {
        const max = 320, scale = Math.min(1, max / Math.max(img.width, img.height));
        const cv = document.createElement("canvas");
        cv.width = Math.round(img.width * scale);
        cv.height = Math.round(img.height * scale);
        cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
        URL.revokeObjectURL(url);
        resolve(cv.toDataURL("image/webp", 0.85));
      };
      img.onerror = () => reject(new Error("Could not read that picture"));
      img.src = url;
    });
  }

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["pet-feed"] = (el) => HH.act(() => HH.api("POST", "/pet/feed", { pet_id: +el.dataset.id }), "Yum!");
    HH.actions["pet-play"] = async (el) => {
      const res = await HH.act(() => HH.api("POST", "/pet/play", { pet_id: +el.dataset.id }), "So much fun!");
      if (res) hearts();
    };
    HH.actions["pet-active"] = (el) => HH.act(() => HH.api("POST", "/pet/active", { pet_id: +el.dataset.id }), "Swapped pets.");
    HH.forms["pet-rename"] = (f, d) => HH.act(() => HH.api("POST", "/pet/rename", { pet_id: +f.dataset.id, name: d.name }), "Renamed.");
    HH.forms["pet-drawing"] = async (f, d) => {
      const file = f.querySelector('input[type="file"]').files[0];
      if (!file) return HH.flash("Pick a picture first.", true);
      try {
        const image = await readDrawing(file);
        return HH.act(() => HH.api("POST", "/pet/drawing", { player_id: +d.player_id, line: d.line, name: d.name || "Doodle", image }), "A drawing came to life!");
      } catch (e) {
        HH.flash(e.message, true);
      }
    };
  }
  boot();
})();
