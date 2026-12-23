// Phone alerts: the Settings panel, and signing this device up or out.
// The server side is push.py; the alerts themselves are shown by sw.js.
(function () {
  "use strict";
  const HH = (window.HH = window.HH || {});
  const OWNER_KEY = "habit_hero_push_player"; // whose alerts this device gets
  const IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  let deviceOn = null; // null until checked

  const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const pushInfo = () => { const p = HH._roomState().state.payload; return (p && p.push) || {}; };

  function keyBytes(text) {
    const raw = atob(text.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (text.length % 4)) % 4));
    return Uint8Array.from(raw, (c) => c.charCodeAt(0));
  }

  async function currentSub() {
    if (!supported()) return null;
    const reg = await navigator.serviceWorker.getRegistration("/");
    return reg && reg.pushManager ? reg.pushManager.getSubscription() : null;
  }

  function sameKey(sub, bytes) {
    const used = sub.options && sub.options.applicationServerKey;
    if (!used) return true; // the browser doesn't say
    const a = new Uint8Array(used);
    return a.length === bytes.length && a.every((v, i) => v === bytes[i]);
  }

  // Sign this device up for the logged-in player.
  async function enroll(me) {
    const key = keyBytes(pushInfo().public_key);
    await navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" });
    const reg = await navigator.serviceWorker.ready;
    let sub = await reg.pushManager.getSubscription();
    if (sub && !sameKey(sub, key)) { await sub.unsubscribe(); sub = null; }
    if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
    const { endpoint, keys } = sub.toJSON();
    try {
      await HH.api("POST", "/push/subscribe", { endpoint, keys });
    } catch (err) {
      await sub.unsubscribe().catch(() => {});
      throw err;
    }
    localStorage.setItem(OWNER_KEY, String(me.id));
    deviceOn = true;
  }

  // Stop alerts on this device. Works after a login has ended, too: once the
  // browser drops the address, the push service refuses it and the server forgets it.
  HH.pushLeave = async function (tellServer) {
    localStorage.removeItem(OWNER_KEY);
    deviceOn = false;
    try {
      const sub = await currentSub();
      if (!sub) return;
      if (tellServer) await HH.api("POST", "/push/unsubscribe", { endpoint: sub.endpoint }).catch(() => {});
      await sub.unsubscribe();
    } catch (e) { /* nothing to sign out */ }
  };

  // Once per login: renew this device's sign-up, or end one left by another player.
  HH.pushSync = async function () {
    const me = HH._roomState().state.me;
    try {
      const mine = !!me && localStorage.getItem(OWNER_KEY) === String(me.id);
      if (supported() && mine && Notification.permission === "granted" && pushInfo().available) await enroll(me);
      else if (await currentSub()) await HH.pushLeave(false);
      else deviceOn = false;
    } catch (e) { deviceOn = false; }
    refreshPanel();
  };

  function timeLabel(t) {
    const [h, m] = String(t).split(":").map(Number);
    return `${h % 12 || 12}${m ? ":" + String(m).padStart(2, "0") : ""} ${h < 12 ? "AM" : "PM"}`;
  }

  function deviceHtml() {
    if (!pushInfo().available) return `<p class="muted">Alerts aren't set up on this server yet.</p>`;
    if (!window.isSecureContext) return `<p class="muted">Alerts need the secure address (the one that starts with https).</p>`;
    if (!supported()) {
      return IOS
        ? `<p>On an iPhone or iPad, alerts only work from the Home Screen. Tap Share, then Add to Home Screen, and open Habit Hero from there. It needs iOS 16.4 or later.</p>`
        : `<p class="muted">This browser can't show alerts.</p>`;
    }
    if (Notification.permission === "denied") return `<p>Alerts are blocked for Habit Hero on this device. Allow notifications for it in the device's settings, then come back.</p>`;
    if (deviceOn === null) return `<p class="muted">Checking this device...</p>`;
    return deviceOn
      ? `<p>Alerts are <strong>on</strong> for this device.</p>
         <div class="actions"><button type="button" class="small" data-act="push-test">Send a test alert</button><button type="button" class="small ghost" data-act="push-off">Turn off on this device</button></div>`
      : `<p>Get an alert on this device even when Habit Hero is closed.</p>
         <div class="actions"><button type="button" class="primary" data-act="push-on">Turn on alerts</button></div>`;
  }

  function bodyHtml(c) {
    const p = pushInfo();
    const start = c.setting("quiet_start", "21:00"), end = c.setting("quiet_end", "07:00");
    const check = (name, label) => `<label><input type="checkbox" data-push-pref="${name}" ${p[name] ? "checked" : ""}> ${label}</label>`;
    return `${deviceHtml()}
      ${p.available ? `<div class="section-head" style="margin-top:.8rem"><h4>Alert me about</h4></div>
      <div class="checks">${check("messages", "New messages")}${c.state.me.is_gm ? check("approvals", "Things to approve") : ""}</div>
      <p class="muted small-text" style="margin-top:.6rem">These choices cover all your devices. Alerts say who a message is from, never what it says.${start === end ? "" : ` Quiet hours are ${timeLabel(start)} to ${timeLabel(end)}; anything new waits until they end.`}</p>` : ""}`;
  }

  let lastCtx = null;
  HH.renderPushPanel = (c) => {
    lastCtx = c;
    return c.panel("Alerts", c.PILLS[3], "", `<div id="push-panel">${bodyHtml(c)}</div>`);
  };
  function refreshPanel() {
    const el = document.getElementById("push-panel");
    if (el && lastCtx) el.innerHTML = bodyHtml(lastCtx);
  }

  HH.pushActions = {
    "push-on": async (el) => {
      el.disabled = true;
      try {
        // Must come first: phones only show the question straight after a tap.
        const answer = await Notification.requestPermission();
        if (answer === "granted") {
          await enroll(HH._roomState().state.me);
          HH.flash("Alerts are on for this device.");
        } else HH.flash("Alerts stay off until you allow notifications.", true);
      } catch (err) {
        deviceOn = false;
        HH.flash(err.message || "Couldn't turn on alerts.", true);
      }
      refreshPanel();
    },
    "push-off": async () => { await HH.pushLeave(true); refreshPanel(); HH.flash("Alerts are off for this device."); },
    "push-test": async () => {
      try { await HH.api("POST", "/push/test", {}); HH.flash("Test alert on its way."); } catch (err) { HH.flash(err.message, true); }
    },
  };

  document.addEventListener("change", async (e) => {
    const box = e.target.closest && e.target.closest("[data-push-pref]");
    if (!box) return;
    const name = box.dataset.pushPref;
    try {
      const saved = await HH.api("POST", "/push/prefs", { [name]: box.checked });
      pushInfo()[name] = saved[name];
      HH.flash("Saved.");
    } catch (err) {
      box.checked = !box.checked;
      HH.flash(err.message, true);
    }
  });
})();
