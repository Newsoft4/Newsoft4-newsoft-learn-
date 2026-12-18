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
