const CACHE_NAME = "freshlog-pwa-v20261212";
const STATIC_ASSETS = [
  "/",
  "/index.html",
  "/manifest.json",
  "/logo.png",
  "/logo-icon.png",
  "/Freshlog.css?v=20261212_v8",
  "/Freshlog.js?v=20261212_v8",
  "/js/auth-client.js?v=20261212_v8",
  "/js/offline-queue.js?v=20261212_v8",
  "/js/ocr-upgrade.js?v=20261212_v8",
  "/js/pos-upgrades.js?v=20261212_v8",
  "/js/telegram-scheduler-ui.js?v=20261212_v8",
  "/js/pwa-init.js?v=20261212_v8",
  "/js/ux-polish.js?v=20261212_v8"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

function isApiRequest(url) {
  const apiPaths = [
    "/login",
    "/auth/",
    "/risiko",
    "/restock",
    "/riwayat",
    "/rekomendasi-ai",
    "/baca-nota",
    "/dampak-pangan",
    "/kirim-notifikasi",
    "/notifikasi/",
    "/api/",
    "/health"
  ];
  if (url.origin !== self.location.origin) {
    return true;
  }
  return apiPaths.some((p) => url.pathname.startsWith(p));
}

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") {
    return;
  }
  const url = new URL(req.url);

  // Network-first untuk panggilan API & sumber eksternal
  if (isApiRequest(url)) {
    event.respondWith(
      fetch(req).catch(() => caches.match(req))
    );
    return;
  }

  // Stale-while-revalidate untuk aset statis lokal (app shell)
  event.respondWith(
    caches.match(req).then((cached) => {
      const networkFetch = fetch(req)
        .then((res) => {
          if (res && res.status === 200 && res.type === "basic") {
            const copy = res.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
          }
          return res;
        })
        .catch(() => cached || caches.match("/index.html"));
      return cached || networkFetch;
    })
  );
});
