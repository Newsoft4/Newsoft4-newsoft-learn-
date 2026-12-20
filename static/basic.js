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

// Slow connections: a form is sent once, however many times the button is
// pressed while waiting, and the page says that it is being sent.
document.addEventListener("submit", (e) => {
  const form = e.target;
  if (form.method.toLowerCase() !== "post" || form.dataset.sent) {
    if (form.dataset.sent) e.preventDefault();
    return;
  }
  form.dataset.sent = "1";
  form.setAttribute("aria-busy", "true");
  setTimeout(() => {
    for (const b of form.querySelectorAll("button")) b.setAttribute("aria-disabled", "true");
    const note = document.createElement("p");
    note.setAttribute("role", "status");
    note.className = "meta sending";
    note.textContent = "Sending. Please wait…";
    form.append(note);
  }, 0);
  // If the page is still here after a long wait, let the person try again.
  setTimeout(() => {
    delete form.dataset.sent;
    form.removeAttribute("aria-busy");
    for (const b of form.querySelectorAll("button")) b.removeAttribute("aria-disabled");
    form.querySelector(".sending")?.remove();
  }, 60000);
});
addEventListener("pageshow", () => {
  for (const form of document.querySelectorAll("form[data-sent]")) {
    delete form.dataset.sent;
    form.removeAttribute("aria-busy");
    for (const b of form.querySelectorAll("button")) b.removeAttribute("aria-disabled");
    form.querySelector(".sending")?.remove();
  }
});
// On a very slow or data-saving connection, point to the lightest pages.
document.addEventListener("DOMContentLoaded", () => {
  const net = navigator.connection;
  const slow = net && (net.saveData || /(^|-)2g$/.test(net.effectiveType || ""));
  const spot = document.querySelector("[data-slow]");
  if (slow && spot) spot.hidden = false;
});
