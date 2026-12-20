"use strict";
// Learn App service worker. It does two things only:
// 1. keeps the Offline page and its few files, so that page opens without internet;
// 2. removes offline copies that are more than 365 days old.
// It never keeps course pages, messages, marks or any signed-in page.
const SHELL = "learn-shell-v1";
const COPIES = "learn-offline-v1";
const INDEX = "/_offline/index";
const YEAR = 365 * 24 * 60 * 60 * 1000;
const FILES = [
  "/offline/",
  "/static/style.css",
  "/static/basic.js",
  "/static/offline.js",
  "/static/mark.svg",
  "/static/dm.woff2",
];

async function expire() {
  const cache = await caches.open(COPIES);
  const found = await cache.match(INDEX);
  if (!found) return;
  let items = [];
  try {
    items = await found.json();
  } catch {
    items = [];
  }
  const now = Date.now();
  const keep = [];
  for (const item of items) {
    if (now - item.saved > YEAR) {
      for (const key of item.keys || []) await cache.delete(key);
    } else keep.push(item);
  }
  if (keep.length !== items.length)
    await cache.put(INDEX, new Response(JSON.stringify(keep), { headers: { "Content-Type": "application/json" } }));
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(SHELL)
      .then((cache) => cache.addAll(FILES))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(expire().then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (FILES.includes(url.pathname)) {
    // Newest copy when online, kept copy when not.
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(SHELL).then((cache) => cache.put(url.pathname, copy));
          }
          return response;
        })
        .catch(() => caches.match(url.pathname, { cacheName: SHELL })),
    );
    return;
  }
  if (request.mode === "navigate") {
    // Any other page: the network as usual; without internet, the Offline page.
    event.respondWith(
      fetch(request).catch(() => {
        expire();
        return caches.match("/offline/", { cacheName: SHELL });
      }),
    );
  }
});
