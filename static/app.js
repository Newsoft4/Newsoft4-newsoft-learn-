"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const demo = typeof simulate === "function";
const csrf = $("input[name=csrfmiddlewaretoken]")?.value;
const main = $("#main"),
  dlg = $("#dialog");
let data,
  teacher = false,
  screen = "home",
  item = null,
  index = 0,
  seq = 0,
  pending = Promise.resolve();
const esc = (v) =>
  String(v ?? "").replace(
    /[<>&"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icon = (name, fill = false) =>
  `<svg aria-hidden="true" focusable="false" class="ico" viewBox="0 0 24 24" fill="${fill ? "currentColor" : "none"}" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${paths[name]}</svg>`;
const href = (route, name, ico = "", style = "btn link") =>
  `<a class="${style}" href="#${route}">${ico ? icon(ico) : ""}${name}</a>`;
const button = (act, label, ico = "", style = "", extra = "") =>
  `<button type="button" class="${style}" data-action="${act}" ${extra}>${ico ? icon(ico) : ""}${label}</button>`;
const initials = (s) =>
  s
    .replace(/^(Dr|Prof|Mr|Mrs|Ms)\.?\s+/i, "")
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p.charAt(0))
    .join("")
    .toUpperCase();
const avatar = (name, other = false) =>
  `<span class="avatar ${other ? "purple" : ""}" aria-hidden="true">${esc(initials(name))}</span>`;
const course = (id) => data.courses.find((c) => c.id === +id),
  book = (id) => data.books.find((b) => b.id === +id);
const fmt = (stamp, options) =>
  new Intl.DateTimeFormat("en-GB", {
    ...options,
    timeZone: "Africa/Lagos",
  }).format(new Date(stamp));
const date = () =>
  fmt(Date.now(), {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
const time = (stamp) =>
  fmt(stamp, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  });
const pref = (key, value) => {
  try {
    if (value !== undefined) localStorage.setItem("learn:" + key, value);
    return localStorage.getItem("learn:" + key);
  } catch {
    return null;
  }
};
// Unsent questions and replies survive a lost connection or a reload in this tab.
const draftKey = () =>
  screen === "thread"
    ? "reply:" + threadID
    : item
      ? "ask:" + item.id + ":" + index
      : "";
function draft(value) {
  try {
    const key = "learn:draft:" + draftKey();
    if (value === undefined) return sessionStorage.getItem(key) || "";
    if (value) sessionStorage.setItem(key, value);
    else sessionStorage.removeItem(key);
  } catch {
    /* Drafts are optional. */
  }
  return "";
}
function restoreDraft() {
  const box = $("#message");
  if (box && !box.value) box.value = draft();
}
function apply() {
  document.documentElement.className = [
    ["large", "xlarge"].includes(pref("size")) ? pref("size") : "",
    pref("contrast") === "yes"
      ? "contrast"
      : pref("theme") === "dark"
        ? "dark"
        : "",
    pref("spacing") === "yes" ? "relaxed" : "",
  ].join(" ");
}
apply();
function notify(text, bad = false) {
  const area = $(bad ? "#error" : "#status");
  if (dlg.open && bad) {
    $("#formError").textContent = text;
    $("#formError").focus();
    return;
  }
  clearTimeout(area.timer);
  area.textContent = text;
  area.timer = setTimeout(() => (area.textContent = ""), bad ? 9500 : 3400);
}
async function api(path, body) {
  if (demo) return simulate(path, body);
  const form = body instanceof FormData;
  let r;
  try {
    r = await fetch(
      "/api/" + path + "/",
      body === undefined
        ? { cache: "no-store" }
        : {
            method: "POST",
            headers: {
              "X-CSRFToken": csrf,
              ...(form ? {} : { "Content-Type": "application/json" }),
            },
            body: form ? body : JSON.stringify(body),
          },
    );
  } catch {
    throw Error(
      "Connection interrupted. Check your internet connection and try again.",
    );
  }
  if (r.status === 401) {
    location.replace("/login/");
    throw Error("Please sign in again.");
  }
  if (r.status === 403) {
    const reason = await r.json().catch(() => null);
    throw Error(
      reason?.error ||
        "Access denied. Sign in again or contact your institution.",
    );
  }
  if (r.status === 413) throw Error("Choose a file up to 5 MB.");
  if (!r.headers.get("content-type")?.includes("application/json"))
    throw Error("Could not complete the request. Refresh and try again.");
  const result = await r.json();
  if (!r.ok) throw Error(result.error || "Please try again.");
  return result;
}
function head(active) {
  const unread = data.threads.filter((t) => t.unread).length;
  const tabs = [
    ["home", "Home", "House"],
    ["library", "Library", "LibraryBig"],
    ["messages", "Messages", "MessagesSquare"],
  ];
  // Course tools (recordings, live classes, discussions, assignments, grades)
  // are ordinary pages outside this script.
  const courseTools = demo
    ? ""
    : `<a href="/courses/">${icon("GraduationCap")}Courses</a><a href="/books/">${icon("BookOpen")}Free books</a>`;
  $("#head").innerHTML =
    `<div class="wrap"><a class="brand" href="#home"><img src="/static/mark.svg" alt="" width="44" height="42"><span>Learn <strong>App</strong></span></a>
  <nav class="links" aria-label="Main">${tabs.map(([r, n, i]) => `<a href="#${r}" ${active === r ? 'aria-current="page"' : ""}>${icon(i)}${n}${r === "messages" && unread ? `<span class="count">${unread}<span class="sr"> unread conversations</span></span>` : ""}</a>`).join("")}${courseTools}</nav>
  <div class="tools">${button("access", "<span>Accessibility</span>", "Accessibility", "access", 'aria-haspopup="dialog"')}
  ${button("account", avatar(data.me.name) + icon("ChevronDown"), "", "identity", `aria-label="${esc(initials(data.me.name))} · Account for ${esc(data.me.name)}" aria-haspopup="dialog"`)}</div></div>`;
  const other = teacher ? "student" : "lecturer";
  $("#foot").innerHTML =
    `${data.me.demo ? '<p class="demoNote">Demonstration with fictional data. Your sample class is private to you and is removed after 24 hours.</p>' : ""}
  <div class="between"><span>Learn App &nbsp;·&nbsp; ${demo ? "Interactive demo · Sample data only" : esc(data.me.school)} &nbsp;·&nbsp; Powered by Newsoft</span><div class="row">
  ${
    demo
      ? button("switch", teacher ? "Try student view" : "Try lecturer view", "GraduationCap", "link")
      : (data.me.demo
          ? `<form method="post" action="/demo/"><input type="hidden" name="csrfmiddlewaretoken" value="${esc(csrf)}"><button class="link" name="role" value="${other}">${icon("GraduationCap")}Change to ${other} view</button></form>`
          : "") +
        '<a href="/help/">Help and manuals</a><a href="/guide/">Guide for blind users</a><a href="/offline/">Offline copies</a><a href="/install/">Install the app</a><a href="/text/">Text-only library</a><a href="/terms/">Terms of use</a> <a href="/privacy/">Privacy notice</a>'
  }
  ${button("help", "Reading help", "CircleHelp", "link")}</div></div>`;
}
dlg.addEventListener("close", () => {
  if (!dlg.open) dlg.replaceChildren();
});
function modal(title, content) {
  if (dlg.open) {
    dlg.close();
    dlg.replaceChildren();
  }
  dlg.innerHTML = `<div class="between"><h2 id="modalTitle">${esc(title)}</h2>${button("close", "", "X", "icon", 'aria-label="Close dialog"')}</div>
    <div tabindex="-1" class="warning" id="formError" role="alert"></div>${content}`;
  dlg.showModal();
  restoreDraft();
  (dlg.querySelector("[data-focus]") || dlg.querySelector("button")).focus();
}
function opts(list, selected) {
  return list
    .map(
      ([value, name]) =>
        `<option value="${esc(value)}" ${String(value) === String(selected) ? "selected" : ""}>${esc(name)}</option>`,
    )
    .join("");
}
function account() {
  modal(
    "Your account",
    `<h3>${esc(data.me.name)}</h3><p>${teacher ? "Lecturer" : "Student"} · ${esc(data.me.school)}</p>
  <div class="stack">${button(teacher ? "create" : "join", teacher ? "Create a course" : "Join a course", "Plus", "primary")}
  ${
    demo
      ? `<p>Try both roles with fictional data. Changes last until you reload this page. No messages leave this demo.</p>${button("switch", teacher ? "Try student view" : "Try lecturer view", "GraduationCap")}`
      : `${data.me.demo ? "" : `<a class="btn" href="/password/">${icon("KeyRound")} Change password</a>`}
  ${button("export", "Download my records", "Download")}
  <form method="post" action="/logout/"><input type="hidden" name="csrfmiddlewaretoken" value="${esc(csrf)}"><button class="wide">${icon("LogOut")} ${data.me.demo ? "Leave the demonstration" : "Sign out"}</button></form>`
  }</div>`,
  );
}
function access() {
  modal(
    "Accessibility",
    `<p>These preferences apply to this browser.</p>
  <label for="size">Text size</label><select class="wide" data-focus id="size">${opts(
    [
      ["normal", "Standard"],
      ["large", "Large (120%)"],
      ["xlarge", "Extra large (150%)"],
    ],
    pref("size"),
  )}</select>
  <label class="checkline"><input id="contrast" type="checkbox" ${pref("contrast") === "yes" ? "checked" : ""}> High contrast</label>
  <label class="checkline"><input id="theme" type="checkbox" ${pref("theme") === "dark" ? "checked" : ""}> Dark theme with softer colours</label>
  <label class="checkline"><input id="spacing" type="checkbox" ${pref("spacing") === "yes" ? "checked" : ""}> More space between words and lines</label>
  <p>Use your screen reader on its own or select <strong>Read aloud</strong> in a lesson. Audio never starts on sign-in.</p>
  <div class="row">${button("close", "Done", "Check", "primary")}${button("help", "Reading help", "", "link")}</div>`,
  );
}
function help() {
  modal(
    "Reading help",
    `<div class="stack"><p>Use Tab to move between controls and Enter to open links. Use the first link on each page to skip navigation. Escape closes a dialog.</p>
  <p>In the reader, use the section list or Previous and Next. Your last section is saved automatically. Save a bookmark to keep a second place.</p>
  <p>Choose Read aloud for optional speech. Select Pause or Stop to silence it. Automatic mode prefers a local English voice. Course audio uses a built-in English backup. In the live app it streams from the server and uses mobile data. Some device voices may use the internet.</p>
  <p>Use <strong>Ask lecturer</strong> to send a question about a section. Type or use your device’s dictation key. Look in Messages for replies.</p>
  <p>Download text for offline reading. Keep downloaded files private on shared devices.</p>${button("close", "Done", "Check", "primary")}</div>`,
  );
}
function entryForm(create) {
  modal(
    create ? "Create a course" : "Join a course",
    `<form id="enrol">
  <p>${create ? "Share the new join code privately with enrolled students." : "Enter the 12-character code from your lecturer."}</p>
  <label for="code">${create ? "Course code" : "Join code"}</label><input id="code" name="code" required data-focus maxlength="${create ? 20 : 12}" autocomplete="off" ${create ? "" : 'minlength="12"'}>
  ${create ? '<label for="title">Course title</label><input id="title" name="title" maxlength="150" required>' : ""}
  <div class="actions"><button class="primary">${create ? "Create course" : "Join course"}</button>${button("close", "Cancel")}</div></form>`,
  );
}
function list(books) {
  const styles = ["mint", "blue", "gold", "lilac", "rose"];
  const symbols = [
    "BookOpen",
    "PenLine",
    "GraduationCap",
    "LibraryBig",
    "FileText",
  ];
  return books.length
    ? `<ul class="card booklist">${books
        .map((b) => {
          const c = course(b.course),
            i = (b.id - 1) % 5;
          return `<li class="bookrow"><span class="cover ${styles[i]}" aria-hidden="true">${icon(symbols[i])}</span>
    <div class="flex"><h3>${href("read/" + b.id, esc(b.title), "", "booklink")}${b.withdrawn ? ' <span class="pill">Withdrawn</span>' : ""}</h3>
    <div class="meta">${esc(c.code)} &nbsp;·&nbsp; ${esc(teacher ? c.title : c.teacher)} &nbsp;·&nbsp; ${esc(
      teacher
        ? "Opened by " + (b.opened || 0) + ", completed by " + (b.done || 0)
        : b.finished
          ? "Completed"
          : b.touched
            ? "At section " + (b.section + 1) + " of " + b.count
            : "Not started",
    )}</div></div>
    <span class="statusLabel">${icon("FileText")}${b.count} section${b.count === 1 ? "" : "s"}</span>
    ${teacher ? "" : button("bookmark", "", b.bookmark === null ? "Bookmark" : "BookmarkCheck", "icon", `data-id="${b.id}" aria-pressed="${b.bookmark !== null}" aria-label="Bookmark ${esc(b.title)}"`)}
    ${icon("ChevronRight")}</li>`;
        })
        .join("")}</ul>`
    : '<p class="card empty">No materials to show here yet.</p>';
}
function latest() {
  const t = data.threads[0];
  return `<section class="card latest" aria-labelledby="latest"><div class="between"><h2 id="latest" class="inline">${icon("MessagesSquare")} Latest message</h2>${t?.unread ? '<span class="pill"><span class="dot"></span>New</span>' : ""}</div>
  ${
    t
      ? `<div class="sender">${avatar(t.person, true)}<div><strong>${esc(t.person)}</strong><div class="meta">${esc(course(book(t.book).course).code)} &nbsp;·&nbsp; ${time(t.updated)}</div></div></div>
  <p>${esc(t.last.length > 142 ? t.last.slice(0, 139) + "…" : t.last)}</p>
  ${href("thread/" + t.id, "Open conversation " + icon("ArrowRight"))}`
      : `<p>${teacher ? "Questions from your students will appear here." : "Open a reading and select Ask lecturer to send your first question."}</p>${href("messages", "Go to messages " + icon("ArrowRight"))}`
  }</section>`;
}
function home() {
  const first = data.me.name.split(" ")[0],
    b = [...data.books]
      .filter((b) => !b.finished)
      .sort((a, b) => new Date(b.touched) - new Date(a.touched))[0];
  const pct = b ? Math.round(((b.section + 1) / b.count) * 100) : 0;
  let hero;
  if (teacher) {
    hero = `<div class="tag">${icon("GraduationCap")} Lecturer workspace</div><h2>Share a reading</h2><p>Publish accessible course notes and answer questions from your students.</p>
    <div class="actions spacer">${data.courses.length ? href("publish", "Add material", "FilePlus2", "btn primary") : ""}${button("create", "Create course", "Plus", "outline")}</div>`;
  } else if (b) {
    const c = course(b.course);
    hero = `<div class="tag">${icon("BookOpen")} ${b.touched ? "Continue reading" : "Start reading"}</div>
    <h2>${esc(b.title)}</h2><p class="meta">${esc(c.code)} &nbsp;·&nbsp; ${esc(c.title)}</p>
    <div class="progress"><div class="between"><span>Section ${b.section + 1} of ${b.count}</span><strong>${pct}%</strong></div>
    <progress aria-label="Section position" value="${b.section + 1}" max="${b.count}"></progress></div>
    <div class="actions">${href("read/" + b.id, b.touched ? "Resume reading" : "Start reading", "BookOpen", "btn primary")}
    ${button("listen", "Listen", "Headphones", "outline", `data-id="${b.id}"`)}</div>`;
  } else {
    hero = `<div class="tag">${icon("BookOpen")} Your study space</div><h2>${data.books.length ? "All readings complete" : "Welcome to your library"}</h2><p>${data.books.length ? "Revisit your saved materials or join another course." : "Join a course with the code provided by your lecturer. Shared materials will appear here."}</p>
    <div class="actions spacer">${button("join", "Join a course", "Plus", "primary")}${href("library", "Library", "LibraryBig", "btn outline")}</div>`;
  }
  return `<div class="between welcome"><h1>Welcome back, ${esc(teacher ? data.me.name : first)}!</h1><span class="date">${icon("CalendarDays")}${date()}</span></div>
  <div class="overview"><section class="hero"><div class="copy">${hero}</div><img class="art" src="/static/study.svg" alt=""></section>${latest()}</div>
  <section><div class="sectionTitle"><h2>${teacher ? "My courses" : "My library"}</h2>${href("library", "View all " + icon("ArrowRight"))}</div>
  ${teacher ? courseCards() : list(data.books.slice(0, 3))}</section>`;
}
function courseCards() {
  return `<div class="stack">${
    data.courses
      .map(
        (
          c,
        ) => `<article class="card course"><div class="between"><div><div class="tag">${esc(c.code)}</div><h3>${esc(c.title)}</h3></div><div class="row">${demo ? "" : `<a class="btn primary" href="/c/${c.id}/">${icon("GraduationCap")}Course tools</a>`}${href("publish/" + c.id, "Add material", "Plus", "btn outline")}</div></div>
  <p class="spacer">Join code &nbsp; <code>${esc(c.invite)}</code></p>
  <div class="actions">${button("copy", "Copy code", "Copy", "", `data-code="${esc(c.invite)}"`)}${button("roster", "Students" + (c.students === undefined ? "" : " (" + c.students + ")"), "Users", "", `data-id="${c.id}"`)}${button("rotate", "Change code", "RefreshCw", "ghost", `data-id="${c.id}"`)}</div></article>`,
      )
      .join("") ||
    '<p class="card">Create your first course to start publishing.</p>'
  }</div>`;
}
function library() {
  return `<div class="between"><h1>My library</h1><div class="row">${teacher && data.courses.length ? href("publish", "Add material", "FilePlus2", "btn primary") : ""}${button(teacher ? "create" : "join", teacher ? "Create course" : "Join course", "Plus", teacher ? "outline" : "primary")}</div></div>
  <div class="filters row"><div class="search">${icon("Search")}<label class="sr" for="search">Search materials</label><input type="search" id="search" placeholder="Search title, course or lecturer"></div>
  <label class="sr" for="filter">Filter by course</label><select id="filter">${opts([["all", "All courses"], ...data.courses.map((c) => [c.id, c.code + " · " + c.title])], "all")}</select>
  ${teacher ? "" : button("saved", "Bookmarks", "Bookmark", "outline", 'id="saved" aria-pressed="false"')}</div>
  <p id="results" class="minor" role="status"></p><div id="items" class="spacer">${list(data.books)}</div>
  ${teacher ? '<h2 class="sectionTitle">Manage courses</h2>' + courseCards() : ""}`;
}
function filter() {
  const q = $("#search").value.toLowerCase().trim(),
    id = $("#filter").value,
    saved = $("#saved")?.getAttribute("aria-pressed") === "true";
  const matches = data.books.filter((b) => {
    const c = course(b.course);
    return (
      (!saved || b.bookmark !== null) &&
      (id === "all" || +id === b.course) &&
      [b.title, c.code, c.title, c.teacher].join(" ").toLowerCase().includes(q)
    );
  });
  $("#items").innerHTML = list(matches);
  $("#results").textContent =
    matches.length + " material" + (matches.length === 1 ? "" : "s") + " found";
}
function messages() {
  const due = data.threads.filter((t) => t.waiting).length;
  const shown = teacher && pref("due") === "yes" && due;
  return `<div class="between welcome"><h1>Messages</h1><div class="row">${teacher ? button("due", "Needs reply (" + due + ")", "MessageCircle", "outline", `aria-pressed="${!!shown}"`) : ""}${button("refresh", "Refresh", "RefreshCw")}</div></div>
  <p>${teacher ? "Reply to students individually." : "To start a private conversation, open a reading and select Ask lecturer."}</p>
  <div class="card booklist spacer">${
    data.threads
      .filter((t) => !shown || t.waiting)
      .map(
        (t) => `<article class="threadrow">
    <div class="between"><h2>${href("thread/" + t.id, esc(t.person), "", "threadlink")}</h2>${t.unread ? '<span class="pill">Unread</span>' : teacher && t.waiting ? '<span class="pill">Needs reply</span>' : ""}<small>${time(t.updated)}</small></div>
    <p><strong>${esc(book(t.book).title)} · ${esc(t.topic)}</strong></p><p>${esc(t.last)}</p></article>`,
      )
      .join("") || '<p class="empty">You have no messages yet.</p>'
  }</div>`;
}
function bubbles(t, ms) {
  return ms
    .map(
      (m) =>
        `<li class="bubble ${m.mine ? "mine" : ""}"><strong>${m.mine ? "You" : esc(t.person)}</strong> &nbsp; <small>${time(m.sent)}</small><p>${esc(m.text)}</p>${m.mine || demo ? "" : `<small><a href="/report/message/${m.id}/">Report<span class="sr"> this message</span></a></small>`}</li>`,
    )
    .join("");
}
function compose(type) {
  return `<form id="${type}"><label for="message">${type === "reply" ? "Your reply" : "Your question"}</label><textarea name="message" rows="4" id="message" maxlength="3000" required ${type === "ask" ? "data-focus" : ""}></textarea>
  <div class="actions spacer"><button class="primary">${icon("Send")} Send ${type === "reply" ? "reply" : "question"}</button>${type === "ask" ? button("close", "Cancel") : ""}</div></form>`;
}
function threadView(t, ms) {
  return `<section class="conversation">${href("messages", "Messages", "ArrowLeft")}<h1>${esc(t.person)}</h1>
   ${href("read/" + t.book + "/" + t.section, esc(book(t.book).title) + " · " + esc(t.topic), "BookOpen")}
   <div class="card spacer"><div class="between"><h2>Conversation</h2>${button("refreshThread", "Check replies", "RefreshCw", "ghost")}</div>
   <ol class="dialogue" id="chat" aria-label="Messages">${bubbles(t, ms)}</ol>${compose("reply")}${demo ? "" : `<p class="spacer"><a href="/block/thread/${t.id}/">Block ${esc(t.person)}</a></p>`}</div></section>`;
}
// The same rules as the server, so a lecturer hears the structure before publishing.
function outline(body) {
  const found = [];
  for (const group of body.split(/(?=^# +\S)/m)) {
    const text = group.trim();
    if (!text) continue;
    const lines = text.split("\n");
    const heading = text.startsWith("# ")
      ? lines.shift().slice(2).trim()
      : "Introduction";
    if (!lines.join("").trim())
      throw Error("Add at least one paragraph after the heading “" + heading + "”.");
    if (heading.length > 180)
      throw Error("Shorten the heading that begins “" + heading.slice(0, 40) + "”.");
    found.push({ heading, words: lines.join(" ").trim().split(/\s+/).length });
  }
  if (!found.length) throw Error("Add the reading text first.");
  if (found.length > 100) throw Error("Use no more than 100 sections.");
  return found;
}
function publish(id, edit) {
  return `<section class="editor">${edit ? href("read/" + edit.id, "Back to reading", "ArrowLeft") : href("library", "My library", "ArrowLeft")}<h1>${edit ? "Edit reading" : "Add material"}</h1>
  <form class="card" id="${edit ? "revise" : "publish"}">${
    edit
      ? `<p>${esc(course(edit.course).code)} · ${esc(course(edit.course).title)}. Students keep their place, bookmarks and conversations. Text already downloaded to a device does not change.</p>`
      : `<label for="course">Course</label><select id="course" name="course" class="wide">${opts(
          data.courses.map((c) => [c.id, c.code + " · " + c.title]),
          id,
        )}</select>`
  }
  <label for="title">Reading title</label><input id="title" name="title" required maxlength="150" value="${edit ? esc(edit.title) : ""}">
  <details><summary>Import text from a file</summary><p>${demo ? "The standalone demo imports UTF-8 text files only. The server also accepts DOCX and text PDFs." : "Choose a UTF-8 TXT, DOCX or text-based PDF up to 5 MB and 60 PDF pages. Scans require OCR first. Only the text you publish is stored in the library."}</p>
  <label for="upload">Choose a document</label><input id="upload" type="file" accept="${demo ? ".txt" : ".pdf,.docx,.txt"}"><div class="row spacer">${button("import", "Insert text", "Upload", "outline")}<span id="importStatus" role="status"></span></div></details>
  <label for="body">Reading text</label><p class="minor" id="hint">Begin each section with # followed by a space and its heading on a new line. Leave a blank line between paragraphs.</p>
  <textarea name="body" id="body" aria-describedby="hint" rows="12" maxlength="120000" required placeholder="# Introduction&#10;First paragraph.&#10;&#10;# Key ideas&#10;Next paragraph.">${edit ? esc(edit.sections.map((s) => "# " + s.heading + "\n" + s.text).join("\n\n")) : ""}</textarea>
  <div class="row spacer">${button("outline", "Check structure", "FileText", "outline")}</div>
  <div id="outline" tabindex="-1"></div>
  <label class="checkline"><input type="checkbox" required> I checked the reading order, corrected extraction errors and described essential images, tables and equations in words.</label>
  <div class="actions spacer"><button class="primary">${icon("BookOpen")} ${edit ? "Save changes" : "Publish to course"}</button>${edit ? href("read/" + edit.id, "Cancel") : href("library", "Cancel")}</div></form></section>`;
}
let voiceToken = 0,
  mode = "idle",
  unit = 0,
  parts = [],
  voiceTimer,
  speechRef,
  listenNext = false;
const synth = window.speechSynthesis;
function audioUI() {
  if (!$("#play")) return;
  $("#play").innerHTML =
    mode === "reading"
      ? icon("Pause") + " Pause"
      : icon("Play") + (mode === "paused" ? " Resume" : " Read aloud");
  $("#stop").disabled = mode === "idle";
}
let backup = null,
  clip = 0;
function canUseBackup() {
  return !demo || !!audioExamples[item?.id]?.[index];
}
function speakBackup() {
  const hint = $("#speechStatus");
  if (!canUseBackup()) {
    hint.textContent =
      "Audio is unavailable for this new demo reading. Use your screen reader or try an installed English voice.";
    return;
  }
  const token = ++voiceToken;
  mode = "reading";
  audioUI();
  const fail = () => {
    if (token !== voiceToken) return;
    stop();
    hint.textContent =
      "Could not start course audio. Check the connection, try Read aloud again or select a device voice.";
  };
  if (!backup) {
    backup = new Audio();
    backup.src = demo
      ? audioExamples[item.id][index]
      : "/speech/" + item.id + "/" + index + "/" + clip + "/";
  }
  const audio = backup;
  audio.playbackRate = Number($("#speed").value);
  hint.textContent = "Loading English course audio…";
  audio.onerror = fail;
  audio.onplaying = () => {
    if (token === voiceToken)
      hint.textContent = "Playing English course audio.";
  };
  audio.onended = () => {
    if (token !== voiceToken) return;
    backup = null;
    if (++clip < (item.sections[index].audioParts || 1)) {
      speakBackup();
      return;
    }
    if (index + 1 < item.count && $("#continuous").checked) {
      showSection(index + 1, false);
      speakBackup();
      return;
    }
    stop();
    hint.textContent =
      index === item.count - 1
        ? "End of reading."
        : "End of section. Select Next section to continue.";
  };
  audio.play().catch(fail);
}

function stop(modeAfter = "idle") {
  voiceToken++;
  clearTimeout(voiceTimer);
  if (synth && mode !== "idle") synth.cancel();
  if (backup) {
    backup.pause();
    if (modeAfter === "idle") {
      backup.removeAttribute("src");
      backup = null;
      clip = 0;
    }
  }
  if (modeAfter === "idle") clip = 0;
  mode = modeAfter;
  if (mode === "idle") unit = 0;
  $$(".current").forEach((p) => p.classList.remove("current"));
  audioUI();
}
function speak() {
  const hint = $("#speechStatus");
  const failure = () => {
    stop();
    if (canUseBackup()) {
      speakBackup();
      return;
    }
    hint.textContent =
      "Audio could not start. Try Read aloud again, install an English voice, or use your screen reader.";
  };
  if (mode === "reading") {
    stop("paused");
    hint.textContent = "Paused. Resume repeats the current phrase.";
    return;
  }
  if (
    backup ||
    $("#voice").value === "course" ||
    (!$("#voice").value &&
      canUseBackup() &&
      !synth
        ?.getVoices()
        .some((v) => v.localService && v.lang.toLowerCase().startsWith("en")))
  ) {
    speakBackup();
    return;
  }
  if (!synth || typeof SpeechSynthesisUtterance === "undefined") {
    failure();
    return;
  }
  hint.textContent = "";
  mode = "reading";
  audioUI();
  const token = ++voiceToken;
  function next() {
    if (token !== voiceToken) return;
    if (unit >= parts.length) {
      if (index + 1 < item.count && $("#continuous").checked) {
        showSection(index + 1, false);
        speak();
        return;
      }
      stop();
      hint.textContent =
        index === item.count - 1
          ? "End of reading."
          : "End of section. Select Next section to continue.";
      return;
    }
    const { text, el } = parts[unit];
    $$(".current").forEach((p) => p.classList.remove("current"));
    el.classList.add("current");
    const utter = new SpeechSynthesisUtterance(text);
    speechRef = utter;
    const voices = synth.getVoices();
    const voice =
      voices.find((v) => v.voiceURI === $("#voice").value) ||
      (!$("#voice").value &&
        voices.find(
          (v) => v.localService && v.lang.toLowerCase().startsWith("en"),
        ));
    utter.lang = voice?.lang || "en-NG";
    if (voice) utter.voice = voice;
    utter.rate = Number($("#speed").value);
    utter.onstart = () => {
      if (token === voiceToken) clearTimeout(voiceTimer);
    };
    utter.onend = () => {
      if (token !== voiceToken) return;
      clearTimeout(voiceTimer);
      unit++;
      next();
    };
    utter.onerror = () => {
      if (token === voiceToken) failure();
    };
    voiceTimer = setTimeout(() => {
      if (token === voiceToken) failure();
    }, 10000);
    try {
      synth.speak(utter);
    } catch {
      failure();
    }
  }
  next();
}
function voices() {
  if (!$("#voice") || !item) return;
  const available = synth ? synth.getVoices() : [];
  $("#voice").innerHTML = opts(
    [
      ["", "Automatic (prefer local English)"],
      ...(canUseBackup() ? [["course", "Course audio · English"]] : []),
      ...available.map((v) => [
        v.voiceURI,
        v.name +
          " · " +
          v.lang +
          (v.localService ? " · on device" : " · online"),
      ]),
    ],
    pref("voice"),
  );
}
synth?.addEventListener?.("voiceschanged", voices);
function updateProgress(b, change = {}) {
  if (teacher) return;
  Object.assign(b, change, { touched: new Date().toISOString() });
  const payload = { book: b.id, section: b.section, ...change };
  const task = pending.then(() => api("progress", payload));
  pending = task.catch(() =>
    notify("Reading position could not be saved. Check your connection.", true),
  );
  return "bookmark" in change || "finished" in change ? task : pending;
}
function reader() {
  const c = course(item.course);
  return `<article class="reading">${href("library", "My library", "ArrowLeft")}
    <h1>${esc(item.title)}</h1><p class="meta">${esc(c.code)} · ${esc(c.title)} · ${esc(c.teacher)}</p>
    <div class="controls" aria-label="Read aloud controls" role="group">
    <div class="row">${button("play", "Read aloud", "Play", "primary", 'id="play"')}${button("stop", "Stop", "Square", "", 'id="stop" disabled')}
    <label class="sr" for="speed">Reading speed</label><select id="speed">${opts(
      [0.5, 0.75, 1, 1.25, 1.5, 1.75, 2].map((n) => [n, n + "× speed"]),
      pref("speed") || 1,
    )}</select>
    ${button("voices", "Voice", "Volume2", "ghost", 'aria-expanded="false" aria-controls="voicebox" id="voiceBtn"')}
    </div><div id="voicebox" hidden><label for="voice">Speech voice</label><select id="voice"></select>
    <p class="minor">Online voices may send text to a speech provider. Choose an on-device voice for private reading.</p></div>
    <label class="checkline continuous"><input id="continuous" type="checkbox" ${pref("continuous") === "yes" ? "checked" : ""}> Keep reading across sections</label>
    <p id="speechStatus"  class="minor" role="status"></p></div>
    <nav class="readingNav" aria-label="Reading sections"><label class="sr" for="jump">Jump to section</label>
    <select id="jump">${opts(
      item.sections.map((s, i) => [i, i + 1 + ". " + s.heading]),
      index,
    )}</select>
    ${teacher ? "" : button("bookmark", "Bookmark", "Bookmark", "outline", `id="bookmark" data-id="${item.id}"`)}</nav>
    <div id="section" class="card"></div>
    <div class="actions readerBottom">${teacher ? href("edit/" + item.id, "Edit reading", "PenLine", "btn primary") + button("visibility", item.withdrawn ? "Restore reading" : "Withdraw reading", "Eye", "outline") : button("ask", "Ask lecturer", "MessageCircle", "primary")}
    ${button("download", "Download text", "Download", "outline")}${button("help", "Reading help", "CircleHelp", "link")}</div>
  </article>`;
}
function showSection(n, focus = true) {
  stop();
  index = n;
  const s = item.sections[n];
  $("#jump").value = n;
  $("#speechStatus").textContent = "";
  if (!teacher) {
    const pinned = item.bookmark === index;
    $("#bookmark").setAttribute("aria-pressed", String(pinned));
    $("#bookmark").innerHTML =
      icon(pinned ? "BookmarkCheck" : "Bookmark") +
      (pinned ? "Bookmarked" : "Bookmark");
    updateProgress(item, { section: n });
  }
  const paragraphs = s.text.split(/\n\s*\n/).filter((v) => v.trim());
  $("#section").innerHTML =
    `<div class="between"><span class="tag">Section ${n + 1} of ${item.count}</span>
    ${!teacher && item.bookmark !== null && item.bookmark !== n ? button("goBookmark", "Go to bookmark", "BookmarkCheck", "link") : ""}</div>
    <div class="prose"><h2 tabindex="-1" id="heading">${esc(s.heading)}</h2>${paragraphs.map((p) => "<p>" + esc(p) + "</p>").join("")}</div>
    <div class="readingNav">${button("previous", "Previous section", "ChevronLeft", "", n === 0 ? "disabled" : "")}
    ${n < item.count - 1 ? button("next", "Next section " + icon("ChevronRight"), "", "outline") : teacher ? href("library", "Return to library") : button("finish", item.finished ? "Completed · Undo" : "Mark complete", "Check", "outline")}</div>`;
  parts = [];
  unit = 0;
  $$(".prose h2,.prose p").forEach((el) => {
    const words = el.textContent.trim().split(/\s+/);
    let text = "";
    for (const word of words) {
      if (text && (text.length + word.length > 155 || /[?!\.]$/.test(text))) {
        parts.push({ text, el });
        text = "";
      }
      text += (text ? " " : "") + word;
    }
    if (text) parts.push({ text, el });
  });
  if (focus) {
    $("#heading").focus();
    $("#heading").scrollIntoView({ block: "center" });
  }
}
function save(name, text, type) {
  const u = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = u;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(u), 5000);
}
function download() {
  const title = item.title;
  const text =
    title +
    "\n" +
    course(item.course).code +
    "\n\n" +
    item.sections
      .map((s, i) => i + 1 + ". " + s.heading + "\n\n" + s.text)
      .join("\n\n");
  const u = URL.createObjectURL(
    new Blob(["\uFEFF", text], { type: "text/plain;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = u;
  a.download = title.replace(/[^a-z0-9 -]/gi, "_") + ".txt";
  a.click();
  setTimeout(() => URL.revokeObjectURL(u), 5000);
}
let threadID,
  latestID = 0,
  lastNotified = null;
async function markRead(t, ms) {
  if (!ms.length) return;
  latestID = ms.at(-1).id;
  if (ms.some((m) => !m.mine)) {
    await api("seen", { thread: t.id, through: latestID });
    t.unread = false;
  }
}
async function refreshThread(auto = false) {
  const n = seq,
    id = threadID,
    t = data.threads.find((t) => t.id === id);
  const { messages: ms } = await api("thread/" + id);
  if (n !== seq || !$("#chat") || !ms.length) return;
  if (ms.at(-1).id > latestID) {
    $("#chat").innerHTML = bubbles(t, ms);
    await markRead(t, ms);
    if (auto) notify("A new reply is available in this conversation.");
  } else if (!auto) notify("No new replies.");
}
async function route() {
  const n = ++seq;
  const auto = listenNext;
  listenNext = false;
  if (dlg.open) {
    dlg.close();
    dlg.replaceChildren();
  }
  stop();
  item = null;
  const [view, id, at] = location.hash.slice(1).split("/");
  screen = view || "home";
  try {
    await pending;
    const snapshot = await api("state");
    if (n !== seq) return;
    data = snapshot;
    teacher = data.me.role === "lecturer";
    let html = "";
    if (screen === "library") html = library();
    else if (screen === "messages") html = messages();
    else if (screen === "thread") {
      const t = data.threads.find((t) => t.id === +id);
      if (!t) throw Error("This conversation is unavailable.");
      const { messages: ms } = await api("thread/" + t.id);
      if (n !== seq) return;
      threadID = t.id;
      await markRead(t, ms);
      html = threadView(t, ms);
    } else if (screen === "read") {
      const b = book(id);
      if (!b) throw Error("This reading is unavailable.");
      const detail = await api("book/" + b.id);
      if (n !== seq) return;
      item = Object.assign(b, detail);
      index =
        Number.isInteger(+at) && +at >= 0 && +at < b.count
          ? +at
          : b.section || 0;
      html = reader();
    } else if (screen === "edit" && teacher) {
      const b = book(id);
      if (!b) throw Error("This reading is unavailable.");
      const detail = await api("book/" + b.id);
      if (n !== seq) return;
      item = Object.assign(b, detail);
      html = publish(b.course, item);
    } else if (screen === "publish" && teacher && data.courses.length)
      html = publish(id);
    else {
      screen = "home";
      html = home();
    }
    if (n !== seq) return;
    head(
      ["read", "publish", "edit"].includes(screen)
        ? "library"
        : screen === "thread"
          ? "messages"
          : screen,
    );
    main.innerHTML = html;
    if (screen === "read") {
      voices();
      showSection(index, false);
    }
    restoreDraft();
    const h = $("h1");
    document.title = h.textContent + " · Learn App";
    h.tabIndex = -1;
    if (n > 1) h.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    if (auto && screen === "read") speak();
  } catch (err) {
    if (n !== seq) return;
    main.innerHTML = `<h1>Unable to open this page</h1><p class="spacer" role="alert">${esc(err.message)}</p><div class="row spacer">${button("refresh", "Try again", "RefreshCw", "primary")}${href("home", "Home")}${demo ? "" : '<a href="/login/">Sign in</a>'}</div>`;
  }
}
function go(path) {
  if (location.hash === "#" + path) route();
  else location.hash = path;
}
async function run(action, el) {
  const id = Number(el.dataset.id);
  switch (action) {
    case "account":
      account();
      break;
    case "access":
      access();
      break;
    case "help":
      help();
      break;
    case "close":
      dlg.close();
      break;
    case "join":
      entryForm(false);
      break;
    case "create":
      entryForm(true);
      break;
    case "switch":
      if (demo) {
        await api("switch", {});
        go("home");
      }
      break;
    case "refresh":
      route();
      break;
    case "refreshThread":
      await refreshThread();
      break;
    case "saved":
      el.setAttribute(
        "aria-pressed",
        el.getAttribute("aria-pressed") !== "true",
      );
      filter();
      break;
    case "listen":
      listenNext = true;
      go("read/" + id);
      break;
    case "play":
      speak();
      break;
    case "stop":
      stop();
      $("#speechStatus").textContent = "Stopped.";
      $("#play").focus();
      break;
    case "voices":
      $("#voicebox").hidden = !$("#voicebox").hidden;
      el.setAttribute("aria-expanded", !$("#voicebox").hidden);
      break;
    case "download":
      download();
      break;
    case "export": {
      const records = await api("export");
      save(
        "Learn App records.json",
        JSON.stringify(records, null, 2),
        "application/json",
      );
      notify("Your records were downloaded. Keep the file private.");
      break;
    }
    case "copy":
      try {
        await navigator.clipboard.writeText(el.dataset.code);
        notify(
          el.dataset.what ||
            "Join code copied. Share it privately with enrolled students.",
        );
      } catch {
        notify("Copying is unavailable here. Select the code and copy it.", true);
      }
      break;
    case "due":
      pref("due", el.getAttribute("aria-pressed") === "true" ? "no" : "yes");
      route();
      break;
    case "outline": {
      const box = $("#outline");
      try {
        const found = outline($("#body").value);
        box.innerHTML = `<p><strong>${found.length} section${found.length === 1 ? "" : "s"} in reading order</strong></p><ol>${found.map((f) => `<li>${esc(f.heading)} <span class="minor">(${f.words} word${f.words === 1 ? "" : "s"})</span></li>`).join("")}</ol>`;
      } catch (e) {
        box.innerHTML = `<p class="warning">${esc(e.message)}</p>`;
      }
      box.focus();
      break;
    }
    case "previous":
      if (index > 0) showSection(index - 1);
      break;
    case "next":
      if (index < item.count - 1) showSection(index + 1);
      break;
    case "goBookmark":
      showSection(item.bookmark);
      break;
    case "finish":
      await updateProgress(item, { finished: !item.finished });
      el.innerHTML =
        icon("Check") + (item.finished ? "Completed · Undo" : "Mark complete");
      notify(item.finished ? "Reading completed." : "Marked as in progress.");
      break;
    case "bookmark": {
      const b = book(id);
      const mark =
        screen === "read"
          ? b.bookmark === index
            ? null
            : index
          : b.bookmark === null
            ? b.section
            : null;
      await updateProgress(b, { bookmark: mark });
      el.setAttribute("aria-pressed", mark !== null);
      el.innerHTML =
        icon(mark === null ? "Bookmark" : "BookmarkCheck") +
        (screen === "read" ? (mark === null ? "Bookmark" : "Bookmarked") : "");
      if (screen === "read") $("[data-action=goBookmark]")?.remove();
      if (
        $("#saved")?.getAttribute("aria-pressed") === "true" &&
        mark === null
      ) {
        filter();
        $("#saved").focus();
      }
      notify(
        mark === null
          ? "Bookmark removed."
          : "Bookmark saved at section " + (mark + 1) + ".",
      );
      break;
    }
    case "ask":
      if (mode === "reading") stop("paused");
      modal(
        "Ask your lecturer",
        `<p>To <strong>${esc(course(item.course).teacher)}</strong></p><p class="minor">${esc(item.title)} · ${esc(item.sections[index].heading)}</p>${compose("ask")}`,
      );
      break;
    case "import": {
      const file = $("#upload").files[0];
      if (!file || file.size > 5000000)
        throw Error("Select a file up to 5 MB.");
      const f = new FormData();
      f.append("file", file);
      $("#importStatus").textContent = "Reading document…";
      try {
        const r = await api("import", f);
        if (!$("#body")) return;
        if (($("#body").value + r.text).length > 119998)
          throw Error("Split the material into smaller readings.");
        $("#body").value += ($("#body").value ? "\n\n" : "") + r.text;
        $("#body").focus();
        $("#importStatus").textContent =
          "Text inserted. Check it before publishing.";
      } catch (e) {
        if ($("#importStatus")) $("#importStatus").textContent = e.message;
      }
      break;
    }
    case "visibility":
      stop();
      modal(
        item.withdrawn ? "Restore reading?" : "Withdraw reading?",
        `<p>${item.withdrawn ? "Enrolled students will regain access to the reading and their existing conversations." : "Students will lose access to the reading and related messages. You can restore them later. Previously downloaded copies remain on student devices."}</p><div class="row">${button("close", "Cancel", "", "", "data-focus")}${button("confirmVisibility", "Confirm", "Check", "primary")}</div>`,
      );
      break;
    case "confirmVisibility":
      await api("visibility", { book: item.id, withdrawn: !item.withdrawn });
      go("library");
      notify("Reading visibility updated.");
      break;
    case "roster": {
      const { people, invited = [] } = await api("roster/" + id);
      modal(
        "Students",
        `<h3>Enrolled</h3>${
          people.length
            ? people
                .map(
                  (p) =>
                    `<div class="between"><span>${esc(p.name)} (${esc(p.student_id || p.user)})${p.active ? "" : " · <strong>Waiting for activation</strong>"}</span>${button("remove", "Remove", "", "", `data-id="${id}" data-person="${p.id}" aria-label="Remove ${esc(p.name)}"`)}</div>`,
                )
                .join("")
            : "<p>No students have joined this course yet.</p>"
        }
        ${
          invited.length
            ? `<h3>Invited, not yet joined</h3>${invited
                .map(
                  (i) =>
                    `<div class="between"><span>${esc(i.name)}${i.student_id ? " · " + esc(i.student_id) : ""} <span class="minor">(until ${time(i.expires)})</span></span>${button("uninvite", "Cancel", "", "", `data-id="${id}" data-invite="${i.id}" aria-label="Cancel invitation for ${esc(i.name)}"`)}</div>`,
                )
                .join("")}`
            : ""
        }
        <h3>Invite a student</h3>
        <p><a href="/c/${id}/register/">Open the class register to activate students and download the list</a></p>
        <p>Learn App is by invitation only. Each invitation is a private link that works once and expires after 14 days. The student types the same registration number to create the account, and you or the Head of Department then activate it in the class register.</p>
        <form id="invite" data-course="${id}"><label for="inviteName">Student's name</label><input id="inviteName" name="name" maxlength="120" autocomplete="off" required>
        <label for="inviteEmail">Student's email address</label><input id="inviteEmail" name="email" type="email" maxlength="254" autocomplete="off" required>
        <label for="inviteId">Student registration number</label><input id="inviteId" name="student_id" maxlength="40" autocomplete="off" required>
        <button class="primary wide">${icon("Users")} Create invitation</button></form>
        <div id="inviteResult" tabindex="-1"></div>`,
      );
      break;
    }
    case "uninvite":
      await api("uninvite", { invitation: +el.dataset.invite });
      notify("Invitation cancelled.");
      await run("roster", el);
      break;
    case "remove":
    case "rotate":
      modal(
        action === "remove" ? "Remove this student?" : "Change join code?",
        `<p>${action === "remove" ? "The student will lose access to this course and its messages. " : ""}The old join code will stop working. Other enrolled students keep access.</p><div class="row">${button("close", "Cancel", "", "", "data-focus")}${button("confirm", "Confirm", "Check", "primary", `data-id="${id}" data-task="${action}" data-person="${+el.dataset.person || 0}"`)}</div>`,
      );
      break;
    case "confirm":
      await api(el.dataset.task, { course: id, student: +el.dataset.person });
      route();
      notify("Join code updated.");
      break;
  }
}
document.addEventListener("click", async (e) => {
  if (e.target.closest(".skip")) {
    e.preventDefault();
    main.focus();
    main.scrollIntoView();
    return;
  }
  const btn = e.target.closest("button[data-action]");
  if (!btn || btn.dataset.busy) return;
  btn.dataset.busy = "1";
  try {
    await run(btn.dataset.action, btn);
  } catch (e) {
    notify(e.message, true);
  } finally {
    delete btn.dataset.busy;
  }
});
document.addEventListener("change", (e) => {
  const el = e.target;
  if (["size", "contrast", "spacing", "theme"].includes(el.id)) {
    pref(
      el.id,
      el.id === "theme"
        ? el.checked
          ? "dark"
          : "light"
        : el.type === "checkbox"
          ? el.checked
            ? "yes"
            : "no"
          : el.value,
    );
    apply();
  }
  if (el.id === "jump") showSection(+el.value, false);
  if (el.id === "filter") filter();
  if (el.id === "continuous") pref("continuous", el.checked ? "yes" : "no");
  if (["speed", "voice"].includes(el.id)) {
    pref(el.id, el.value);
    const playing = mode === "reading";
    if (el.id === "voice") {
      stop();
      if (playing) speak();
    } else if (playing) {
      stop("paused");
      speak();
    }
  }
});
document.addEventListener("input", (e) => {
  if (e.target.id === "search") filter();
  if (e.target.id === "message") draft(e.target.value);
});
document.addEventListener("submit", async (e) => {
  const form = e.target;
  if (!form.id) return;
  e.preventDefault();
  if (form.dataset.busy) return;
  const input = Object.fromEntries(new FormData(form));
  form.dataset.busy = "1";
  form.setAttribute("aria-busy", "true");
  try {
    if (form.id === "enrol") {
      await api(teacher ? "create" : "join", input);
      go(teacher ? "home" : "library");
      notify(teacher ? "Course created." : "Course joined.");
    } else if (form.id === "publish") {
      const r = await api("publish", { ...input, course: +input.course });
      go("read/" + r.book);
      notify("Reading published.");
    } else if (form.id === "invite") {
      const r = await api("invite", { ...input, course: +form.dataset.course });
      form.reset();
      const box = $("#inviteResult");
      box.innerHTML = `<p><strong>Invitation created${r.emailed ? " and emailed" : ""}.</strong> ${r.emailed ? "You can also send the link yourself." : "Copy the link now and send it privately to the student."} It is shown only once.</p>
        <p class="linkbox">${esc(r.link)}</p>${button("copy", "Copy invitation link", "Copy", "outline", `data-code="${esc(r.link)}" data-what="Invitation link copied. Send it privately to the student."`)}`;
      box.focus();
      notify("Invitation created.");
    } else if (form.id === "revise") {
      await api("revise", { ...input, book: item.id });
      go("read/" + item.id);
      notify("Changes saved.");
    } else if (form.id === "ask") {
      const r = await api("ask", { ...input, book: item.id, section: index });
      draft("");
      go("thread/" + r.thread);
      notify("Question sent.");
    } else if (form.id === "reply") {
      await api("reply", { ...input, thread: threadID });
      draft("");
      form.reset();
      await refreshThread(true);
      notify("Reply sent.");
      $("#message")?.focus();
    }
  } catch (err) {
    notify(err.message, true);
  } finally {
    delete form.dataset.busy;
    form.removeAttribute("aria-busy");
  }
});
window.addEventListener("hashchange", route);
window.addEventListener("pagehide", () => stop());
window.addEventListener("pageshow", (e) => {
  if (e.persisted && !demo) location.reload();
});
setInterval(async () => {
  if (document.hidden || dlg.open || !data || demo) return;
  try {
    if (screen === "thread") await refreshThread(true);
    else if (!["publish", "read", "edit"].includes(screen)) {
      const before = seq;
      const snapshot = await api("unread");
      if (seq !== before) return;
      if (
        snapshot.total > data.threads.filter((t) => t.unread).length &&
        snapshot.latest !== lastNotified
      ) {
        lastNotified = snapshot.latest;
        notify("New message. Open Messages to read it.");
        const link = $('.links a[href="#messages"]');
        if (link)
          link.innerHTML =
            icon("MessagesSquare") +
            'Messages<span class="count">' +
            snapshot.total +
            '<span class="sr"> unread conversations</span></span>';
        if (screen === "messages" && !main.contains(document.activeElement))
          route();
      }
    }
  } catch {
    /* Explicit refresh surfaces errors without interrupting reading. */
  }
}, 45000);
route();
