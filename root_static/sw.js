// Minimal service worker: decoding needs the server, so nothing is cached.
// It exists so the app is installable and can register as a share target.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", () => {
  // Intentionally empty: default network handling.
});
