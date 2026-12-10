/* Service worker for phone alerts (Web Push).
   Push payload (JSON from supabase/functions/notify): { title, body, id } */
importScripts("config.js");

var cfg = self.ACR_CONFIG || {};

self.addEventListener("install", function () { self.skipWaiting(); });
self.addEventListener("activate", function (event) { event.waitUntil(self.clients.claim()); });

self.addEventListener("push", function (event) {
  var data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = { body: event.data && event.data.text() }; }
  var title = data.title || "agent control room";
  var options = {
    body: data.body || "",
    icon: "icons/icon-192.png",
    badge: "icons/icon-192.png",
    tag: data.id ? "approval-" + data.id : undefined,
    data: { id: data.id, url: "./" },
    // Android/desktop only; iOS ignores action buttons and just opens the app on tap.
    actions: data.id ? [{ action: "allow", title: "Allow once" }, { action: "deny", title: "Deny" }] : [],
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

function decide(id, status) {
  var url = (cfg.SUPABASE_URL || "").replace(/\/$/, "");
  var key = cfg.SUPABASE_ANON_KEY || "";
  if (!url || !key || !id) return Promise.resolve();
  // same PATCH index.html sends for Allow once / Deny
  return fetch(url + "/rest/v1/approvals?id=eq." + encodeURIComponent(id) + "&status=eq.pending", {
    method: "PATCH",
    headers: { apikey: key, "Content-Type": "application/json", Prefer: "return=minimal" },
    body: JSON.stringify({ status: status, decided_at: new Date().toISOString() }),
  }).catch(function () {});
}

function openApp(url) {
  return self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(function (list) {
    for (var i = 0; i < list.length; i++) {
      if ("focus" in list[i]) return list[i].focus();
    }
    return self.clients.openWindow(url);
  });
}

self.addEventListener("notificationclick", function (event) {
  var n = event.notification;
  var id = n.data && n.data.id;
  n.close();
  if (event.action === "allow") event.waitUntil(decide(id, "approved"));
  else if (event.action === "deny") event.waitUntil(decide(id, "denied"));
  else event.waitUntil(openApp((n.data && n.data.url) || "./"));
});
