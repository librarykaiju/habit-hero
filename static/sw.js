// Phone alerts only. This worker must never handle "fetch" or keep copies of
// pages: a cached page would bring back the stale-page problem.
// tests/test_push.py checks that.
self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("push", (event) => {
  let alert = {};
  try { alert = event.data.json(); } catch (e) { /* show the plain alert below */ }
  // Safari takes the permission away if a push doesn't show something.
  event.waitUntil(self.registration.showNotification(alert.title || "Habit Hero", {
    body: alert.body || "Something new is waiting for you.",
    icon: "/apple-touch-icon.png",
    tag: alert.tag || "habit-hero",
    renotify: true,
    data: { open: alert.open || "" },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const open = (event.notification.data && event.notification.data.open) || "";
  event.waitUntil((async () => {
    const pages = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const app = pages.find((c) => ["/", "/index.html"].includes(new URL(c.url).pathname));
    if (app) {
      app.postMessage({ habitHeroOpen: open });
      return app.focus();
    }
    return self.clients.openWindow(open ? `/?open=${encodeURIComponent(open)}` : "/");
  })());
});
