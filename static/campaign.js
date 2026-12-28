// Habit Hero campaign: the Story tab, the game master's Story section, the story
// lines under quests and habits, and the Party page's chapter panel.
// app.js passes its helpers in as `c` (see ctx() there).
(function () {
  const HH = (window.HH = window.HH || {});
  const chapterOf = (payload) => (payload && payload.campaign && payload.campaign.chapter) || null;
  let book = null;     // finished chapters, once someone opens the storybook
  let bookFor = null;  // whose sign-in loaded it
  let replyTo = null;  // the action being added to

  // The line a game master gave this quest or habit in the open chapter.
  HH.storyLine = function (payload, kind, id) {
    const ch = chapterOf(payload);
    const link = ch && ch.links.find((l) => l.kind === kind && l.id === id);
    return link && link.line ? `<div class="story-line">${HH.esc(link.line)}</div>` : "";
  };

  // A player who hasn't acted in the open chapter gets a badge on the Story tab.
  HH.storyWaiting = function (state) {
    const ch = chapterOf(state.payload);
    return !!ch && !state.me.is_gm && !ch.actions.some((a) => a.player_id === state.me.id);
  };

  // Text typed into a story form that a refresh would wipe.
  HH.storyDrafting = () => [...document.querySelectorAll("[data-story-form]")].some((f) =>
    [...f.elements].some((el) => (el.type === "checkbox" ? el.checked !== el.defaultChecked : "defaultValue" in el && el.type !== "hidden" && el.value !== el.defaultValue)));

  function deedBar(c, ch) {
    const pct = Math.min(100, Math.round(ch.deeds / ch.goal * 100));
    return `<div class="story-deeds">${c.bar(ch.filled ? 100 : pct, c.PILLS[4])}
      <div class="bar-label">${ch.filled && !ch.ended_on ? "The bar is full!" : `${ch.deeds} of ${ch.goal} deeds done together`}</div></div>`;
  }

  function actionList(c, ch, canAct) {
    const one = (a) => {
      const p = (c.state.payload.players || []).find((x) => x.id === a.player_id);
      return `<article class="story-action">
        <div class="msg-head"><span class="msg-from" style="background:${c.esc(p ? c.heroColor(p) : c.PILLS[4])}">${c.esc(a.name)}</span><time class="msg-time">${c.esc(c.messageTime(a.created))}</time></div>
        <div class="msg-body">${c.esc(a.body)}</div>
        ${canAct || a.can_delete ? `<div class="story-action-foot">${canAct ? `<button type="button" class="small" data-act="story-reply" data-id="${a.id}">Add to this</button>` : ""}${a.can_delete ? `<button type="button" class="small ghost" data-act="story-unact" data-id="${a.id}">Delete</button>` : ""}</div>` : ""}
      </article>`;
    };
    return ch.actions.filter((a) => !a.reply_to).map((a) => {
      const more = ch.actions.filter((b) => b.reply_to === a.id);
      return `<div class="story-thread">${one(a)}${more.length ? `<div class="story-more">${more.map(one).join("")}</div>` : ""}</div>`;
    }).join("");
  }

  const passage = (c, text) => `<div class="story-text">${c.esc(text)}</div>`;

  // ------------------------------------------------------------------ Story tab

  HH.renderStory = function (c) {
    const data = c.state.payload.campaign, ch = data.chapter, gm = c.state.me.is_gm;
    const parts = [];
    if (!ch) {
      parts.push(c.panel("Story", c.PILLS[7], "~/story/next.txt", `<p class="empty">${gm ? "No chapter is open." : "No chapter is open right now. Your game master is planning the next one."}</p>
        ${gm ? `<div class="actions"><button class="primary" data-act="story-write">Write a chapter</button></div>` : ""}`));
    } else {
      const to = ch.actions.find((a) => a.id === replyTo);
      parts.push(c.panel(ch.title, c.PILLS[7], "~/story/chapter.txt", `
        ${passage(c, ch.scene)}
        ${ch.next_scene ? `<div class="section-head story-next"><h4>What happens next</h4></div>${passage(c, ch.next_scene)}` : ""}
        ${deedBar(c, ch)}
        <details class="story-links"><summary>What counts as a deed (${ch.links.length})</summary>
          <ul>${ch.links.map((l) => `<li><b>${c.esc(l.title)}</b>${l.line ? `<span class="story-line">${c.esc(l.line)}</span>` : ""}<span class="muted small-text">${l.kind}, done ${c.plural(l.deeds, "time")}</span></li>`).join("")}</ul>
          <p class="muted small-text">Everyone's count together. Entries waiting for a game master count once they're approved.</p></details>
        ${gm ? `<div class="actions story-gm"><button class="small" data-act="story-write">${ch.filled ? "Write the ending" : "Edit or finish this chapter"}</button></div>` : ""}`));
      parts.push(c.panel("What the party does", c.PILLS[5], "~/story/actions.txt", `
        <form class="form story-act" data-form="story-act" data-story-form data-chapter="${ch.id}" data-reply="${to ? to.id : ""}">
          ${to ? `<div class="story-to"><span>Adding to ${c.esc(to.name)}: “${c.esc(to.body)}”</span><button type="button" class="small ghost" data-act="story-reply" data-id="">Cancel</button></div>` : ""}
          <label class="field-label" for="story-body">${to ? "What does your hero add?" : `What does ${c.esc(c.state.me.name)} do?`}</label>
          <textarea id="story-body" name="body" rows="2" maxlength="200" required placeholder="${to ? "I sneak behind while..." : "I..."}"></textarea>
          <div class="actions"><button class="primary" type="submit">${to ? "Add to it" : "Do it"}</button></div>
        </form>
        ${ch.actions.length ? `<div class="story-actions">${actionList(c, ch, true)}</div>` : `<p class="empty">Nobody has acted yet. Go first!</p>`}`));
    }
    parts.push(storybook(c, data));
    return `<div class="stack story-page">${parts.join("")}</div>`;
  };

  function storybook(c, data) {
    if (!data.finished) return "";
    const gm = c.state.me.is_gm;
    let body;
    if (!book || bookFor !== c.state.me.id || book.length !== data.finished) body = `<div class="actions"><button data-act="story-book">Open the storybook (${c.plural(data.finished, "chapter")})</button></div>`;
    else body = book.map((ch) => `<details class="story-chapter"><summary>${c.esc(ch.title)} <span class="muted small-text">${c.esc(c.fmtDay(ch.ended_on))}</span></summary>
      ${passage(c, ch.scene)}
      ${ch.next_scene ? passage(c, ch.next_scene) : ""}
      ${ch.actions.length ? `<div class="story-actions">${actionList(c, ch, false)}</div>` : ""}
      <div class="section-head"><h4>How it ended</h4></div>${passage(c, ch.ending)}
      <p class="muted small-text">${c.plural(ch.deeds, "deed")} done together.</p>
      ${gm ? `<details class="story-fix"><summary>Edit or delete</summary>${wordsForm(c, ch)}</details>` : ""}
    </details>`).join("");
    return c.panel("Storybook", c.PILLS[3], "~/story/book.txt", body);
  }

  function wordsForm(c, ch) {
    return `<form class="form" data-form="story-words" data-story-form data-chapter="${ch.id}">
      ${field(c, "title", "Title", ch.title)}
      ${area(c, "scene", "Scene", ch.scene, true)}
      ${area(c, "next_scene", "Next scene", ch.next_scene, false)}
      ${area(c, "ending", "Ending", ch.ending, true)}
      <div class="actions"><button class="primary" type="submit">Save</button><button type="button" class="small danger" data-act="story-delete" data-id="${ch.id}">Delete chapter</button></div></form>`;
  }

  // ------------------------------------------------------------------ Game master > Story

  const field = (c, name, label, value) =>
    `<label class="story-field"><span class="field-label">${label}</span><input name="${name}" maxlength="80" required value="${c.esc(value || "")}"></label>`;
  const area = (c, name, label, value, required, hint) =>
    `<label class="story-field"><span class="field-label">${label}</span><textarea name="${name}" rows="4" maxlength="2000" ${required ? "required" : ""}>${c.esc(value || "")}</textarea>${hint ? `<span class="muted small-text">${hint}</span>` : ""}</label>`;

  function linkPicker(c, ch, partyId) {
    const p = c.state.payload;
    const mine = (x) => !x.template && !x.hidden && (x.party_id == null || x.party_id === partyId);
    const linked = (kind, id) => ch && ch.links.find((l) => l.kind === kind && l.id === id);
    const group = (kind, label, list) => {
      // Something already linked stays listed even if it has since been put away.
      const rows = list.filter((x) => mine(x) || linked(kind, x.id)).map((x) => {
        const l = linked(kind, x.id);
        return `<div class="story-pick"><label><input type="checkbox" name="link" value="${kind}:${x.id}" ${l ? "checked" : ""}> ${c.esc(x.title)}</label>
          <input name="line-${kind}:${x.id}" maxlength="140" value="${c.esc(l ? l.line : "")}" placeholder="Story line (optional)" aria-label="Story line for ${c.esc(x.title)}"></div>`;
      }).join("");
      return `<fieldset><legend>${label}</legend>${rows || `<p class="empty">None yet.</p>`}</fieldset>`;
    };
    return group("quest", "Quests and bounties that count", p.quests || []) + group("habit", "Habits that count", p.habits || []);
  }

  HH.gmStory = function (c) {
    const data = c.state.payload.campaign, ch = data.chapter;
    const write = c.panel(ch ? "Edit the open chapter" : "Write a chapter", c.PILLS[7], "~/gm/chapter.txt", `
      <form class="form" data-form="story-chapter" data-story-form data-chapter="${ch ? ch.id : ""}" data-party="${data.party_id}">
        ${field(c, "title", "Title", ch && ch.title)}
        ${area(c, "scene", "Scene", ch && ch.scene, true, "End with a problem for the party to solve.")}
        ${area(c, "next_scene", "Next scene (optional)", ch && ch.next_scene_draft, false, "Players see this when the bar fills. Until then only game masters can.")}
        <div class="form-row"><label for="story-goal">Deeds needed</label><input id="story-goal" type="number" name="goal" min="1" max="500" required value="${ch ? ch.goal : 10}" ${ch && ch.filled ? "disabled" : ""}></div>
        <p class="muted small-text">A deed is one finished quest, or one habit on one day by one hero. The whole party fills one bar.</p>
        ${linkPicker(c, ch, data.party_id)}
        <div class="actions"><button class="primary" type="submit">${ch ? "Save changes" : "Open the chapter"}</button>${ch ? `<button type="button" class="small danger" data-act="story-delete" data-id="${ch.id}">Delete chapter</button>` : ""}</div>
      </form>`);
    if (!ch) return write;
    const finish = c.panel("Write the ending", c.PILLS[4], "~/gm/ending.txt", `
      ${deedBar(c, ch)}
      ${ch.actions.length ? `<div class="story-actions">${actionList(c, ch, false)}</div>` : `<p class="empty">Nobody has acted yet.</p>`}
      <form class="form" data-form="story-end" data-story-form data-chapter="${ch.id}">
        ${area(c, "ending", "Ending", "", true, "Use what the players did. This closes the chapter and puts it in the storybook.")}
        <div class="actions"><button class="primary" type="submit">Finish the chapter</button></div>
      </form>`);
    return `<div class="grid two"><div class="stack">${finish}</div><div class="stack">${write}</div></div>`;
  };

  // ------------------------------------------------------------------ Party page

  HH.partyStory = function (c) {
    const ch = chapterOf(c.state.payload);
    if (!ch) return "";
    return c.panel(ch.title, c.PILLS[7], "", `
      <div class="story-text">${c.esc(ch.next_scene || ch.scene)}</div>
      ${deedBar(c, ch)}
      ${ch.actions.slice(-2).map((a) => `<p class="party-action"><b>${c.esc(a.name)}:</b> ${c.esc(a.body)}</p>`).join("")}`, "party-story");
  };

  // ------------------------------------------------------------------ handlers

  // Saving redraws the page, so text half-typed in another story box is put back.
  async function post(path, body, msg, from) {
    const boxes = ["#story-body", '[data-form="story-end"] [name="ending"]'];
    const drafts = boxes.map((sel) => { const el = document.querySelector(sel); return el && (!from || !from.contains(el)) ? el.value : ""; });
    const res = await HH.act(() => HH.api("POST", path, body), msg);
    boxes.forEach((sel, i) => { const el = document.querySelector(sel); if (el && drafts[i] && !el.value) el.value = drafts[i]; });
    return res;
  }
  async function loadBook() { book = (await HH.api("GET", "/storybook")).chapters; bookFor = HH._roomState().state.me.id; }

  HH.storyActions = {
    "story-write": () => {
      const { state } = HH._roomState();
      state.tab = "gm";
      state.gmSection = "story";
      HH.rerender();
      window.scrollTo({ top: 0 });
    },
    "story-reply": (el) => {
      const box = document.getElementById("story-body"), draft = box ? box.value : "";
      replyTo = el.dataset.id ? +el.dataset.id : null;
      HH.rerender();
      const now = document.getElementById("story-body");
      if (now) { now.value = draft; now.focus(); now.scrollIntoView({ block: "center" }); }
    },
    "story-unact": (el) => confirm("Delete this action?") && post("/chapter/unact", { action_id: +el.dataset.id }, "Action deleted."),
    "story-delete": (el) => confirm("Delete this chapter and everything the players wrote in it? This cannot be undone.") &&
      HH.act(async () => {
        const res = await HH.api("POST", "/chapter/delete", { chapter_id: +el.dataset.id });
        if (book) await loadBook();
        return res;
      }, "Chapter deleted."),
    "story-book": () => HH.act(loadBook),
  };

  HH.storyForms = {
    "story-act": async (f, d) => {
      const res = await post("/chapter/act", { chapter_id: +f.dataset.chapter, body: d.body, reply_to: +f.dataset.reply || null }, "Your hero acts!", f);
      if (res && replyTo) { replyTo = null; HH.rerender(); }
    },
    "story-chapter": (f, d) => post("/chapter", {
      id: +f.dataset.chapter || null, party_id: +f.dataset.party, title: d.title, scene: d.scene, next_scene: d.next_scene,
      goal: +d.goal || null,
      links: [].concat(d.link || []).map((key) => {
        const [kind, id] = key.split(":");
        return { kind, id: +id, line: d[`line-${key}`] || "" };
      }),
    }, f.dataset.chapter ? "Chapter saved." : "The chapter is open. The party can see it now.", f),
    "story-end": (f, d) => confirm("Finish this chapter? Players can't add actions after this.") &&
      HH.act(async () => {
        const res = await HH.api("POST", "/chapter/end", { chapter_id: +f.dataset.chapter, ending: d.ending });
        if (book) await loadBook();
        return res;
      }, "The end! It's in the storybook."),
    "story-words": (f, d) => HH.act(async () => {
      const res = await HH.api("POST", "/chapter", { id: +f.dataset.chapter, title: d.title, scene: d.scene, next_scene: d.next_scene, ending: d.ending });
      await loadBook();
      return res;
    }, "Chapter saved."),
  };
})();
