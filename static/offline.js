"use strict";
// Offline copies: recordings and readings kept inside the app on this device
// for 365 days. Used by the Save buttons and by the Offline page.
(() => {
  const COPIES = "learn-offline-v1";
  const INDEX = "/_offline/index";
  const YEAR = 365 * 24 * 60 * 60 * 1000;
  const say = (text, bad) => {
    const box = document.getElementById("offline-status");
    if (!box) return;
    box.textContent = text;
    box.className = bad ? "warning" : "notice success";
    box.hidden = false;
  };
  const day = (ms) =>
    new Date(ms).toLocaleDateString("en-NG", { day: "numeric", month: "long", year: "numeric" });
  const supported = "caches" in window;

  async function list() {
    const cache = await caches.open(COPIES);
    const found = await cache.match(INDEX);
    let items = [];
    try {
      items = found ? await found.json() : [];
    } catch {
      items = [];
    }
    // Remove copies that are more than 365 days old.
    const now = Date.now();
    const keep = [];
    for (const item of items) {
      if (now - item.saved > YEAR) for (const key of item.keys || []) await cache.delete(key);
      else keep.push(item);
    }
    if (keep.length !== items.length) await write(cache, keep);
    return keep;
  }
  const write = (cache, items) =>
    cache.put(INDEX, new Response(JSON.stringify(items), { headers: { "Content-Type": "application/json" } }));

  async function remove(id) {
    const cache = await caches.open(COPIES);
    const items = await list();
    for (const item of items.filter((x) => x.id === id)) for (const key of item.keys) await cache.delete(key);
    await write(cache, items.filter((x) => x.id !== id));
  }

  async function save(button) {
    const want = JSON.parse(button.dataset.offline);
    button.disabled = true;
    say("Saving “" + want.title + "” on this device…");
    try {
      const cache = await caches.open(COPIES);
      const key = "/_offline/" + want.id;
      const response = await fetch(want.url, { credentials: "same-origin" });
      if (!response.ok) throw new Error("fetch");
      const blob = await response.blob();
      await cache.put(key, new Response(blob, { headers: { "Content-Type": blob.type || want.type || "application/octet-stream" } }));
      const item = {
        id: want.id,
        kind: want.kind,
        title: want.title,
        course: want.course,
        media: want.media || "",
        keys: [key],
        saved: Date.now(),
        size: blob.size,
      };
      const words = document.querySelector("[data-offline-text]");
      if (want.kind === "recording" && words) item.text = words.innerText.slice(0, 150000);
      const items = (await list()).filter((x) => x.id !== want.id);
      items.push(item);
      await write(cache, items);
      if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
      say("Saved on this device. Open it from the Offline page until " + day(item.saved + YEAR) + ", then it is removed automatically.");
      button.textContent = "Saved for offline use. Save again to refresh";
    } catch {
      say("This could not be saved. Check your connection and the free space on this device, then try again.", true);
    }
    button.disabled = false;
    document.getElementById("offline-status")?.focus();
  }

  function el(tag, text, attrs) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    return node;
  }

  async function open(item, box) {
    box.replaceChildren();
    const cache = await caches.open(COPIES);
    const found = await cache.match(item.keys[0]);
    if (!found) {
      box.append(el("p", "This copy is no longer on the device. Save it again when you are online."));
      return;
    }
    if (item.kind === "reading") {
      const book = await found.json();
      for (const s of book.sections) {
        box.append(el("h4", s.heading));
        for (const para of String(s.text).split(/\n\s*\n/)) if (para.trim()) box.append(el("p", para.trim()));
      }
    } else {
      const url = URL.createObjectURL(await found.blob());
      const player = el(item.media === "audio" ? "audio" : "video", "", { controls: "", "aria-label": item.title });
      if (item.media !== "audio") player.setAttribute("playsinline", "");
      player.src = url;
      box.append(player);
      if (item.text) {
        box.append(el("h4", "Transcript and description"));
        for (const para of item.text.split(/\n\s*\n/)) if (para.trim()) box.append(el("p", para.trim()));
      }
    }
    box.tabIndex = -1;
    box.focus();
  }

  async function draw() {
    const root = document.getElementById("offline-list");
    if (!root) return;
    if (!supported) {
      root.replaceChildren(el("p", "This browser cannot keep offline copies. Use Chrome, Safari, Edge or Firefox, and not a private window."));
      return;
    }
    const items = await list();
    root.replaceChildren();
    if (!items.length) {
      root.append(el("p", "Nothing is saved on this device yet. Open a recording or the Readings page of a course while you are online and select “Save for offline use”."));
      return;
    }
    const ul = el("ul", "", { class: "tiles books" });
    for (const item of items.sort((a, b) => b.saved - a.saved)) {
      const li = el("li", "", { class: "card" });
      li.append(el("h3", item.title));
      li.append(
        el(
          "p",
          (item.kind === "reading" ? "Reading" : item.media === "audio" ? "Audio recording" : "Video recording") +
            " · " + item.course + " · " + Math.max(Math.round(item.size / 100000) / 10, 0.1) + " MB",
          { class: "meta" },
        ),
      );
      li.append(el("p", "Saved " + day(item.saved) + ". Removed automatically after " + day(item.saved + YEAR) + "."));
      const box = el("div", "", { class: "offline-open" });
      const openIt = el("button", (item.kind === "reading" ? "Read " : "Play ") + item.title, { class: "primary" });
      openIt.addEventListener("click", () => open(item, box));
      const drop = el("button", "Remove " + item.title + " from this device", { class: "link" });
      drop.addEventListener("click", async () => {
        await remove(item.id);
        await draw();
        say("Removed from this device.");
        document.getElementById("offline-status")?.focus();
      });
      const row = el("p", "", { class: "actions" });
      row.append(openIt, drop);
      li.append(row, box);
      ul.append(li);
    }
    root.append(ul);
  }

  document.addEventListener("DOMContentLoaded", () => {
    for (const button of document.querySelectorAll("[data-offline]")) {
      if (!supported) {
        button.hidden = true;
        continue;
      }
      button.addEventListener("click", () => save(button));
    }
    draw();
    const net = document.getElementById("offline-net");
    if (net) {
      const show = () => (net.textContent = navigator.onLine ? "You are online." : "You are offline. Saved copies below still open.");
      show();
      addEventListener("online", show);
      addEventListener("offline", show);
    }
  });
})();
