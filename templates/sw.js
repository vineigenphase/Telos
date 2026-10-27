// Telos service worker. Kept deliberately simple — see TELOS_V2_ADDENDUM.md
// Phase 2.5b for the rules this follows.
//
// CACHE_VERSION is injected server-side from the deployed git commit, so a
// new deploy always gets a fresh cache name and stale assets get evicted on
// activate. Never bump this by hand.
const CACHE_VERSION = "{{ cache_version }}";
const CACHE_NAME = "telos-" + CACHE_VERSION;

// /logout is a GET that redirects to the login page. Caching it would store
// that redirect as the answer, and the stale-while-slow path below could then
// hand back the login page without the server ever ending the session.
//
// /exam is here for a harder reason. A cached player page is a cached EXAM:
// refresh mid-paper and the service worker hands back the state as it was when
// the page was first opened — answers apparently gone, and the timer wound
// back to whatever remaining_sec was baked in at that moment. Every answer is
// still safe on the server, but a candidate mid-exam has no way to know that
// and every reason to panic.
//
// Found in phase 5 QA: the state restored correctly from the server while the
// page in the browser showed none of it.
// /mocks is here for both of the reasons above at once, found 2026-09-18.
//
// The page shows what you own, and ownership changes the moment you buy. Coming
// back to a cached copy shows "Buy" against a paper already paid for, which
// reads as the payment having failed.
//
// And /mocks/<id>/download shares the prefix. A click on it is a NAVIGATION, so
// the code below was intercepting it, fetching the whole PDF, cloning it, and
// writing the clone into the cache before handing any of it to the browser —
// a multi-megabyte round trip through the cache API on every download, which is
// what made going back to the page feel broken.
const NEVER_CACHE_PREFIXES = ["/admin", "/subscription", "/stripe", "/logout",
                              "/exam", "/mocks",
                              // Every word on these is a function of the
                              // clock. A cached copy would show a countdown
                              // frozen at whenever it was stored, or offer
                              // "Register free" an hour after the window
                              // opened.
                              "/national-mock", "/nm",
                              // Telos Interview. The API is POSTs and a
                              // streamed reply, and a cached room is a room
                              // whose transcript and clock are both stale. The
                              // pass page, like /mocks, changes on purchase.
                              "/interview"];

// How long a navigation waits for the network before falling back to the copy
// we already have. This is the fix for the cold open: Railway may be starting a
// container and Neon may be waking from scale-to-zero, and until now a slow
// backend produced the same blank screen as a broken one — a good cached page
// sat unused because the old code only reached for it when fetch REJECTED.
// Standalone PWAs make it worse: iOS holds the manifest's background_color over
// the whole wait, so "slow" reads as "black screen for ages".
// Measured, not guessed: warm production TTFB is 70-235ms, so 2500 was about
// ten times longer than the network ever needs when it is healthy. All that
// extra patience bought was a longer black screen on the one occasion the
// fallback matters — a cold open. At 800ms a healthy request still wins the
// race comfortably and a sleeping backend gives up the wait in under a second.
const NAV_NETWORK_TIMEOUT = 800;

// A prefetch is a same-origin GET the page fires while a finger is still down
// on a link. It is stored under the URL so the navigation that follows finds a
// response that is a few hundred milliseconds old rather than making its own
// request. Authenticated pages are sent no-store, so the HTTP cache will not
// hold them and this is the only place a prefetch can live.
const PREFETCH_HEADER = "X-Telos-Prefetch";

const PRECACHE_URLS = [
  "/offline",
  "/static/css/telos.css",
  "/static/js/telos.js",
  "/static/manifest.webmanifest",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png",
];

function neverCache(url) {
  return NEVER_CACHE_PREFIXES.some(p => url.pathname.startsWith(p));
}

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(names => Promise.all(
        names.filter(n => n.startsWith("telos-") && n !== CACHE_NAME)
             .map(n => caches.delete(n))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", event => {
  const req = event.request;
  const url = new URL(req.url);

  // Cross-origin (Stripe.js, fonts CDNs, etc.) and any non-GET request
  // (mark-entry saves, forms, webhooks) always go straight to the network.
  // The page's own retry/queue logic owns failure handling for those.
  if (url.origin !== self.location.origin || req.method !== "GET") return;
  if (neverCache(url)) return;

  // A prefetch: fetch it, keep it, and hand it back to whoever asked.
  if (req.headers.get(PREFETCH_HEADER)) {
    event.respondWith(
      fetch(req).then(res => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(req.url, copy));
        }
        return res;
      }).catch(() => new Response("", { status: 204 }))
    );
    return;
  }

  // HTML navigations: network-first, but only for as long as the network is
  // actually being quick about it. See navigate() below.
  if (req.mode === "navigate") {
    event.respondWith(navigate(req));
    return;
  }

  // Static assets: cache-first, populate on miss.
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      caches.match(req).then(cached => cached || fetch(req).then(res => {
        const copy = res.clone();
        caches.open(CACHE_NAME).then(cache => cache.put(req, copy));
        return res;
      }))
    );
  }
});

// A navigation, in three cases.
//
//   nothing cached  -> wait for the network however long it takes, then the
//                      offline shell. A blank wait beats a wrong page.
//   cached, network wins the race -> fresh page, cache updated.
//   cached, network too slow or failed -> the cached page, now, while the
//                      request continues in the background and refreshes the
//                      cache for next time.
//
// The third case is the whole point. A study tracker showing last-known state
// for one navigation is worth far more than a correct page nobody waited for.
async function navigate(req) {
  const cache = await caches.open(CACHE_NAME);
  // Matched by URL, not by Request: a prefetch is stored under its URL and a
  // navigation is a different Request object for the same page.
  const cached = (await cache.match(req)) || (await cache.match(req.url));

  // Kept alive past the race so the cache still refreshes when the slow
  // response finally lands. Its rejection is handled here, not left dangling.
  const network = fetch(req)
    .then(res => {
      if (res && res.ok) cache.put(req, res.clone());
      return res;
    })
    .catch(() => null);

  if (!cached) {
    return (await network) || (await cache.match("/offline")) || Response.error();
  }

  const raced = await Promise.race([
    network,
    new Promise(resolve => setTimeout(() => resolve(null), NAV_NETWORK_TIMEOUT)),
  ]);
  return raced || cached;
}

// Signing out must not leave the previous account's pages on the device, where
// the stale-while-slow path could serve them back to whoever opens the app
// next. The page asks for this before it navigates away.
self.addEventListener("message", event => {
  if (!event.data || event.data.type !== "telos-signout") return;
  event.waitUntil(
    caches.keys().then(names => Promise.all(
      names.filter(n => n.startsWith("telos-")).map(n => caches.delete(n))
    ))
  );
});
