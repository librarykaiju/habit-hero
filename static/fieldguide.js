// "A Field Guide to Pets": the closed book on the Pet tab, and the open book.
// Wide screens get a two-page spread; phones turn one page at a time.
// Page 0 is the inside cover (wide screens only), page 1 is About pets, then
// one page per kind of pet. Kinds not found yet get a mystery photo and
// writing nobody can read.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});

  const LORE = {
    pebblepup: {
      text: "A Pebblepup hatches wearing a small stone cap and a big plan to carry everything. It warms up by trotting in circles, then waits by the door for someone to race. The cap gets heavier as the pup grows, which it considers good exercise. On a very old Pebblepup, grass takes root up top, and it could not be prouder.",
      loves: "Races to the mailbox",
      note: "Asked it to sit. It did ten squats instead.",
    },
    sproutle: {
      text: "A Sproutle hatches with a single sprout on its head and checks on it all day long. Water, sunshine and a good night's sleep turn that sprout into a proper bush. It likes its friends to grow well too. Leave a glass of water on the table and a Sproutle will stare at it until you remember to drink it.",
      loves: "Sunny windowsills",
      note: "It yawned at bedtime, and then so did I.",
    },
    dustbunny: {
      text: "Dust Bunnies live under beds and behind couches, but they can't stand a mess. One good roll across the floor leaves the room cleaner and the bunny fluffier. They keep lost buttons and single socks in tidy little piles, in case someone comes looking. An elder wears a tuft of the finest fluff it ever found.",
      loves: "The space under the couch",
      note: "Found my missing sock. It had been folded.",
    },
    bookwyrm: {
      text: "A Bookwyrm can read before it can walk. It curls around a good story and will not budge until the end of the chapter. No Bookwyrm has ever eaten a book, whatever you may have heard, though a few have chewed a bookmark. Its long ears are for listening, because being read to is even better than reading.",
      loves: "One more chapter",
      note: "It corrected my spelling twice on this page.",
    },
    moonmoth: {
      text: "Moonmoths come out when the house goes quiet. They drift toward soft lamps, warm blankets and anyone taking a slow, deep breath. Their feelers can sense a hard day from two rooms away, and they will sit beside you without saying a word about it. The pale marks they grow are said to be borrowed moonlight.",
      loves: "Quiet evenings",
      note: "Sat still with one for an hour. Best hour all week.",
    },
    emberkit: {
      text: "An Emberkit carries a small flame between its ears that never burns anyone. The flame burns brighter when somebody does something kind, so an Emberkit follows helpful people around to keep warm. It greets every stranger as a friend it forgot to meet. On cold nights the whole party wants to sit next to it.",
      loves: "Holding the door open",
      note: "I shared my lunch and could read by its light.",
    },
    slime: {
      text: "Slime Buddies are not hatched. They are found in treasure, usually because they have decided the treasure chest is their house. They can squeeze under any door and have never once been in a hurry. Hug one and it hugs back from every side at once. Nobody has worked out what they are made of, and it seems rude to ask.",
      loves: "Being a pillow",
      note: "Jiggles when it laughs. Laughs when it jiggles.",
    },
    kaiju: {
      text: "Someday a Kaiju Hatchling will be taller than a city. Today it is about as big as a loaf of bread. It practices by stomping through towers of blocks, then helps build them back up, because that is the polite way to do it. Its roar is mostly a squeak. Tell it that it was terrifying. It has been working very hard.",
      loves: "Cardboard cities",
      note: "The rarest page in this book. Bring snacks.",
    },
  };
  const ORDER = ["pebblepup", "sproutle", "dustbunny", "bookwyrm", "moonmoth", "emberkit", "slime", "kaiju"];
  const LAST = ORDER.length + 1;
  const TURN_MS = 600;
  const wide = window.matchMedia("(min-width: 800px)");
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");

  let data = null;   // refreshed every time the Pet tab renders
  let book = null;   // the open book: { el, page, busy }

  // ------------------------------------------------------------------ mystery writing

  // A made-up alphabet, 3x5 pixels a letter. The words are random (the same
  // ones each time for a page), so there is no hidden text to peek at.
  const RUNES = [
    "111101101101111", "010111010010011", "110010011010110", "101101111001001",
    "111100110100111", "100110101001011", "011001111100110", "101010111010101",
    "111001010100100", "001011101110001", "110101100101011", "010101111000111",
  ];
  function runes(seed, lines, cols, cls) {
    let s = seed * 7919 + 17;
    const rnd = (n) => { s = (s * 48271) % 2147483647; return s % n; };
    let d = "";
    for (let row = 0; row < lines; row++) {
      const end = row === lines - 1 && lines > 1 ? Math.ceil(cols * 0.6) : cols;
      let left = 2 + rnd(5);
      for (let col = 0; col < end; col++) {
        if (left-- === 0) { left = 2 + rnd(6); continue; }
        const g = RUNES[rnd(RUNES.length)];
        for (let i = 0; i < 15; i++) if (g[i] === "1") d += `M${col * 4 + (i % 3)} ${row * 9 + Math.floor(i / 3)}h1v1h-1z`;
      }
    }
    return `<svg class="fg-runes ${cls || ""}" viewBox="0 0 ${cols * 4} ${lines * 9 - 4}" shape-rendering="crispEdges" aria-hidden="true"><path d="${d}"/></svg>`;
  }

  // ------------------------------------------------------------------ pages

  function petFor(line) {
    const all = data.mine.filter((p) => p.line === line && p.stage !== "egg");
    return all.find((p) => p.active) || all[0] || null;
  }
  function foundCount() { return ORDER.filter(petFor).length; }

  function coverHtml() {
    return `<span class="fg-cover-in"><span class="fg-title"><small>A</small> Field Guide <small>to</small> Pets</span>
      <span class="fg-emblem">${HH.creatureSvg({ stage: "egg", name: "Egg" })}</span>
      <span class="fg-count">${foundCount()} of ${ORDER.length} found</span></span>`;
  }

  function pageHtml(n) {
    const esc = HH.esc;
    if (n === 0) {
      return `<div class="fg-page fg-endpaper"><div class="fg-plate"><span>This book belongs to</span><strong>${esc(data.owner)}</strong>
        <span>${foundCount()} of ${ORDER.length} pets found</span></div></div>`;
    }
    const foot = `<span class="fg-folio">${n}</span>`;
    if (n === 1) return `<div class="fg-page fg-about"><h2>About pets</h2>${data.about}${foot}</div>`;
    const line = ORDER[n - 2], info = data.lines[line] || {}, pet = petFor(line);
    const from = info.stat ? `${data.statNames[info.stat] || info.stat} (${info.stat})` : "Rare loot";
    if (!pet) {
      const pic = HH.creatureSvg({ line, stage: "grown", name: "Mystery pet" }, { silhouette: true });
      return `<div class="fg-page fg-unfound">
        <div class="fg-photo">${pic}<span class="fg-caption">???</span></div>
        <h2><span class="fg-sr">A pet you haven't found yet. The writing can't be read.</span>${runes(n + 40, 1, 11, "big")}</h2>
        ${runes(n, 5, 44)}${runes(n + 20, 2, 44)}
        <p class="fg-pencil">${info.stat ? `Penciled in: "Hatches from ${esc(from)}?"` : `Penciled in: "Check the rare loot!"`}</p>${foot}</div>`;
    }
    const lore = LORE[line];
    return `<div class="fg-page">
      <div class="fg-photo" style="--photo:${HH.mix(pet.color || info.color || "#f9c076", "#fffcf6", 0.6)}">${HH.creatureSvg(pet, { mood: "happy" })}<span class="fg-caption">${esc(pet.name)}, ${esc(pet.stage)}</span></div>
      <h2>${esc(info.name || line)}</h2>
      <p>${lore.text}</p>
      <dl><div><dt>Comes from</dt><dd>${esc(from)}</dd></div><div><dt>Loves</dt><dd>${lore.loves}</dd></div></dl>
      <p class="fg-pencil">${lore.note}</p>${foot}</div>`;
  }

  // The closed book on the Pet tab.
  HH.fieldGuideCard = function (c, mine, aboutHtml) {
    data = { mine, about: aboutHtml, lines: c.state.payload.pet_lines || {}, owner: c.state.me.name, statNames: c.STAT_NAMES };
    return c.panel("A Field Guide to Pets", c.PILLS[7], "~/pets/field-guide.book", `
      <div class="fg-desk"><button type="button" class="fg-closed fg-cover" data-act="guide-open" aria-label="Open A Field Guide to Pets. ${foundCount()} of ${ORDER.length} found.">${coverHtml()}</button></div>
      <p class="muted small-text fg-hint">Tap the book to open it. Every pet you find fills in a page.</p>`, "fg-panel");
  };

  // ------------------------------------------------------------------ the open book

  // What lies flat on each side when the book rests at `page` (-1 is shut).
  function sides(page) {
    if (page < 0) return { left: "", right: `<div class="fg-cover">${coverHtml()}</div>` };
    if (!wide.matches) return { left: "", right: pageHtml(Math.max(1, page)) };
    const l = page - (page % 2);
    return { left: pageHtml(l), right: pageHtml(l + 1) };
  }
  function step(page, dir) {
    if (page < 0) return dir > 0 ? (wide.matches ? 0 : 1) : null;
    if (!wide.matches) {
      const n = Math.max(1, page) + dir;
      return n > LAST ? null : n < 1 ? -1 : n;
    }
    const n = page - (page % 2) + dir * 2;
    return n > LAST ? null : n < 0 ? -1 : n;
  }

  function settle() {
    const { el, page } = book, s = sides(page);
    el.querySelector(".fg-leaf")?.remove();
    el.querySelector(".fg-left").innerHTML = s.left;
    el.querySelector(".fg-right").innerHTML = s.right;
    el.classList.toggle("shut", page < 0);
    const l = page - (page % 2);
    el.querySelector(".fg-where").textContent = page < 0 ? "" : !wide.matches ? `Page ${Math.max(1, page)} of ${LAST}`
      : l === 0 ? `Page 1 of ${LAST}` : `Pages ${l} and ${l + 1} of ${LAST}`;
    const next = el.querySelector('[data-fg="next"]');
    next.setAttribute("aria-disabled", String(step(page, 1) === null));
    el.querySelector('[data-fg="prev"]').textContent = step(page, -1) === -1 ? "Shut book" : "Back";
  }

  function turn(dir) {
    if (!book || book.busy) return;
    const from = book.page, to = step(from, dir);
    if (to === null) return;
    const done = () => {
      if (!book) return;
      book.busy = false;
      book.page = to;
      if (to < 0) return shut();
      settle();
    };
    if (calm.matches) return done();
    book.busy = true;
    const a = sides(from), b = sides(to), el = book.el;
    // One leaf swings over the spine. Going back is the same swing in reverse.
    const lo = dir > 0 ? a : b, hi = dir > 0 ? b : a;
    el.querySelector(".fg-left").innerHTML = lo.left;
    el.querySelector(".fg-right").innerHTML = hi.right;
    const leaf = document.createElement("div");
    leaf.className = "fg-leaf";
    leaf.setAttribute("aria-hidden", "true");
    leaf.innerHTML = `<div class="fg-face">${lo.right}</div><div class="fg-face fg-back">${hi.left || '<div class="fg-page"></div>'}</div>`;
    el.querySelector(".fg-book").appendChild(leaf);
    el.classList.toggle("shut", to < 0);
    const frames = [{ transform: "rotateY(0deg)" }, { transform: "rotateY(-180deg)" }];
    leaf.animate(dir > 0 ? frames : frames.reverse(), { duration: TURN_MS, easing: "ease-in-out", fill: "both" });
    const mine = book;
    setTimeout(() => { if (book === mine) done(); }, TURN_MS);
  }

  function shut() {
    if (!book) return;
    document.removeEventListener("keydown", onKey, true);
    document.body.classList.remove("fg-reading");
    book.el.remove();
    book = null;
    const card = document.querySelector(".fg-closed");
    if (card) card.focus({ preventScroll: true });
  }

  function onKey(e) {
    const dir = { ArrowRight: 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 }[e.key];
    if (dir || e.key === "Escape") {
      // Stop here so a trick practice behind the book doesn't hear the arrows.
      e.preventDefault();
      e.stopImmediatePropagation();
      if (dir) turn(dir); else shut();
    } else if (e.key === "Tab") {
      const stops = [...book.el.querySelectorAll("button")];
      const i = stops.indexOf(document.activeElement);
      e.preventDefault();
      stops[(i + (e.shiftKey ? -1 : 1) + stops.length) % stops.length].focus();
    }
  }

  function open() {
    if (book || !data) return;
    const el = document.createElement("div");
    el.className = "fg-overlay shut";
    el.setAttribute("role", "dialog");
    el.setAttribute("aria-modal", "true");
    el.setAttribute("aria-label", "A Field Guide to Pets");
    el.innerHTML = `<div class="fg-book"><div class="fg-side fg-left"></div><div class="fg-side fg-right"></div></div>
      <div class="fg-nav"><button type="button" data-fg="prev">Back</button><span class="fg-where" aria-live="polite"></span>
        <button type="button" class="primary" data-fg="next">Next</button><button type="button" data-fg="close">Close</button></div>`;
    book = { el, page: -1, busy: false };
    let downX = null, downY = 0, swiped = false;
    el.addEventListener("pointerdown", (e) => { downX = e.clientX; downY = e.clientY; swiped = false; });
    el.addEventListener("pointerup", (e) => {
      if (downX === null || e.target.closest("button")) return;
      const dx = e.clientX - downX;
      downX = null;
      if (Math.abs(dx) > 45 && Math.abs(dx) > Math.abs(e.clientY - downY) * 1.5) { swiped = true; turn(dx < 0 ? 1 : -1); }
    });
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-fg]");
      if (b) return b.dataset.fg === "close" ? shut() : turn(b.dataset.fg === "next" ? 1 : -1);
      if (swiped || String(window.getSelection())) return;
      if (e.target === el) return shut();
      if (wide.matches && e.target.closest(".fg-right")) turn(1);
      else if (wide.matches && e.target.closest(".fg-left")) turn(-1);
    });
    document.body.appendChild(el);
    document.body.classList.add("fg-reading");
    document.addEventListener("keydown", onKey, true);
    settle();
    el.querySelector('[data-fg="next"]').focus({ preventScroll: true });
    void el.offsetWidth; // start the slide from the shut position
    turn(1);
  }

  // Turning a tablet switches between one page and two.
  wide.addEventListener("change", () => { if (book && !book.busy && book.page >= 0) settle(); });

  function boot() {
    if (!HH.actions) return setTimeout(boot, 0);
    HH.actions["guide-open"] = open;
    const leave = HH.petCareLeave;
    HH.petCareLeave = () => { if (leave) leave(); shut(); };
  }
  boot();
})();
