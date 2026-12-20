"use strict";
// Apply saved display preferences on pages that load before the full app.
try {
  const get = (k) => localStorage.getItem("learn:" + k);
  document.documentElement.className = [
    ["large", "xlarge"].includes(get("size")) ? get("size") : "",
    get("contrast") === "yes" ? "contrast" : get("theme") === "dark" ? "dark" : "",
    get("spacing") === "yes" ? "relaxed" : "",
  ].join(" ");
} catch {
  /* Preferences are optional. */
}
document.addEventListener("change", (e) => {
  const id = e.target.dataset?.reveal;
  if (id) document.getElementById(id).type = e.target.checked ? "text" : "password";
});
// Pages outside the full app: accessibility choices and moving focus to news.
document.addEventListener("DOMContentLoaded", () => {
  const read = (k) => {
    try {
      return localStorage.getItem("learn:" + k);
    } catch {
      return null;
    }
  };
  for (const el of document.querySelectorAll("[data-pref]")) {
    const key = el.dataset.pref;
    const now = read(key);
    if (el.type === "checkbox") el.checked = now === (key === "theme" ? "dark" : "yes");
    else if (now) el.value = now;
    el.addEventListener("change", () => {
      const value =
        el.type === "checkbox"
          ? key === "theme"
            ? el.checked ? "dark" : "light"
            : el.checked ? "yes" : "no"
          : el.value;
      try {
        localStorage.setItem("learn:" + key, value);
      } catch {
        /* Storage is optional. */
      }
      document.documentElement.className = [
        ["large", "xlarge"].includes(read("size")) ? read("size") : "",
        read("contrast") === "yes" ? "contrast" : read("theme") === "dark" ? "dark" : "",
        read("spacing") === "yes" ? "relaxed" : "",
      ].join(" ");
      const note = document.getElementById("saved");
      if (note) note.textContent = "Saved.";
    });
  }
  // After saving a form, start reading at the result or at the first problem.
  const first = document.querySelector("[data-focus]");
  if (first) first.focus();
  else if (location.hash.length > 1) document.getElementById(location.hash.slice(1))?.focus();
});

// Keeps the Offline page available without internet and expires old copies.
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "127.0.0.1" || location.hostname === "localhost")) {
  addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}
