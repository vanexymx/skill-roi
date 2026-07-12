/* skill-roi front end: search data/index.json, render data/roles/<slug>.json,
   match your own skills via data/skills.json, link courses from
   data/courses.json. Static only — every fetch is relative so it works
   from any base path. */
"use strict";

const $ = (sel) => document.querySelector(sel);
let INDEX = [];
let ALIASES = {};   // lowercase alias -> canonical skill name
let COURSES = {};   // canonical skill name -> [{platform, name, url, free}]
let currentRole = null;
let mySkills = new Set();
let activeSuggestion = -1;

const esc = (s) => String(s).replace(/[&<>"']/g,
  (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function loadJSON(path) {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

function showStatus(msg) {
  const el = $("#status");
  el.textContent = msg;
  el.hidden = !msg;
}

/* ---------- search ---------- */

function matches(query) {
  const terms = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  return INDEX
    .filter((e) => terms.every((t) => e.title.includes(t)))
    .slice(0, 12);
}

function renderSuggestions(items) {
  const box = $("#suggestions");
  box.innerHTML = "";
  activeSuggestion = -1;
  if (!items.length) {
    if ($("#search").value.trim()) {
      const li = document.createElement("li");
      li.className = "none";
      li.textContent = "No matching role in the current snapshot";
      box.appendChild(li);
      box.hidden = false;
    } else {
      box.hidden = true;
    }
    return;
  }
  for (const e of items) {
    const li = document.createElement("li");
    li.dataset.slug = e.slug;
    li.innerHTML = `<span>${esc(e.title)}</span>` +
      `<span class="count">${e.job_count} postings</span>`;
    li.addEventListener("mousedown", (ev) => {
      ev.preventDefault();
      go(e.slug);
    });
    box.appendChild(li);
  }
  box.hidden = false;
}

function moveActive(delta) {
  const items = [...$("#suggestions").querySelectorAll("li[data-slug]")];
  if (!items.length) return;
  activeSuggestion = (activeSuggestion + delta + items.length) % items.length;
  items.forEach((li, i) => li.classList.toggle("active", i === activeSuggestion));
}

/* ---------- skill gap ---------- */

function parseMySkills(text) {
  const have = new Set();
  const unknown = [];
  for (const raw of text.split(/[,;\n]/)) {
    const token = raw.trim().toLowerCase().replace(/\s+/g, " ");
    if (!token) continue;
    const name = ALIASES[token];
    if (name) have.add(name);
    else unknown.push(raw.trim());
  }
  return { have, unknown };
}

function updateGap() {
  const text = $("#my-skills").value;
  localStorage.setItem("skillroi.myskills", text);
  const { have, unknown } = parseMySkills(text);
  mySkills = have;

  const summary = $("#gap-summary");
  if (!text.trim()) {
    summary.textContent = "";
  } else if (currentRole) {
    const roleSkills = currentRole.skills.map((s) => s.name);
    const hit = roleSkills.filter((n) => mySkills.has(n));
    const missing = roleSkills.filter((n) => !mySkills.has(n));
    let msg = `You cover ${hit.length} of ${roleSkills.length} skills for this role.`;
    if (missing.length) msg += ` Top missing: ${missing.slice(0, 5).join(", ")}.`;
    if (unknown.length) msg += ` (not recognized: ${unknown.join(", ")})`;
    summary.textContent = msg;
  } else {
    summary.textContent = `${mySkills.size} skills recognized.`;
  }
  if (currentRole) renderSkills(currentRole);
}

/* ---------- role view ---------- */

function go(slug) {
  $("#suggestions").hidden = true;
  location.hash = slug; // hashchange triggers showRole; shareable URL
  if (location.hash === "#" + slug) showRole(slug);
}

function courseListHTML(name) {
  const courses = COURSES[name];
  if (!courses || !courses.length) return "";
  const items = courses.map((c) =>
    `<li><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.name)}</a>` +
    `<span class="platform">${esc(c.platform)}</span>` +
    (c.free ? `<span class="free">free</span>` : "") + `</li>`).join("");
  return `<details class="courses"><summary>${courses.length} course${courses.length > 1 ? "s" : ""}</summary>` +
         `<ul>${items}</ul></details>`;
}

function renderSkills(role) {
  const list = $("#skill-list");
  list.innerHTML = "";
  role.skills.forEach((s, i) => {
    const li = document.createElement("li");
    if (mySkills.has(s.name)) li.classList.add("have");
    li.innerHTML =
      `<span class="rank">${i + 1}</span>` +
      `<span class="name">${mySkills.has(s.name) ? "✓ " : ""}${esc(s.name)}` +
      `<span class="cat">${esc(s.category.replace(/_/g, " "))}</span></span>` +
      `<span class="share">${s.freq} of ${role.job_count} · ${s.pct.toFixed(0)}%</span>` +
      `<span class="bar"><span style="width:${Math.min(s.pct, 100)}%"></span></span>` +
      courseListHTML(s.name);
    list.appendChild(li);
  });
}

async function showRole(slug) {
  showStatus("Loading…");
  $("#result").hidden = true;
  try {
    const role = await loadJSON(`data/roles/${slug}.json`);
    currentRole = role;
    $("#role-title").textContent = role.title;
    $("#role-stats").textContent =
      `${role.job_count} postings · snapshot ${role.snapshot_date}`;
    renderSkills(role);
    if ($("#my-skills").value.trim()) updateGap();
    $("#search").value = role.title;
    $("#result").hidden = false;
    showStatus("");
  } catch (err) {
    showStatus("Couldn't load that role — try another search.");
  }
}

/* ---------- init ---------- */

async function init() {
  try {
    const [index, meta] = await Promise.all([
      loadJSON("data/index.json"),
      loadJSON("data/meta.json"),
    ]);
    INDEX = index;
    $("#meta").textContent =
      `Snapshot ${meta.snapshot_date} · ${meta.total_jobs.toLocaleString()} postings · ` +
      `${meta.role_count.toLocaleString()} roles · sources: ${meta.sources.join(", ")}`;

    const popular = $("#popular");
    for (const e of INDEX.slice(0, 8)) {
      const a = document.createElement("a");
      a.href = "#" + e.slug;
      a.textContent = e.title;
      popular.appendChild(a);
    }
  } catch (err) {
    showStatus("No published data yet — run the pipeline, then " +
               "`python -m pipeline.publish`.");
    return;
  }

  // Reference data is optional: the ranking works without it.
  try {
    [ALIASES, COURSES] = await Promise.all([
      loadJSON("data/skills.json"),
      loadJSON("data/courses.json"),
    ]);
  } catch (err) { /* gap checker and course links just stay empty */ }

  const search = $("#search");
  search.addEventListener("input", () => renderSuggestions(matches(search.value)));
  search.addEventListener("focus", () => renderSuggestions(matches(search.value)));
  search.addEventListener("blur", () => setTimeout(() => { $("#suggestions").hidden = true; }, 150));
  search.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowDown") { moveActive(1); ev.preventDefault(); }
    else if (ev.key === "ArrowUp") { moveActive(-1); ev.preventDefault(); }
    else if (ev.key === "Enter") {
      const items = [...$("#suggestions").querySelectorAll("li[data-slug]")];
      const pick = items[activeSuggestion] || items[0];
      if (pick) go(pick.dataset.slug);
    } else if (ev.key === "Escape") {
      $("#suggestions").hidden = true;
    }
  });

  $("#gap-toggle").addEventListener("click", () => {
    const panel = $("#gap-panel");
    panel.hidden = !panel.hidden;
    if (!panel.hidden) $("#my-skills").focus();
  });
  $("#my-skills").addEventListener("input", updateGap);
  const saved = localStorage.getItem("skillroi.myskills");
  if (saved) {
    $("#my-skills").value = saved;
    $("#gap-panel").hidden = false;
  }

  window.addEventListener("hashchange", () => {
    if (location.hash.length > 1) showRole(location.hash.slice(1));
  });
  if (location.hash.length > 1) showRole(location.hash.slice(1));
}

init();
