/* skill-roi front end: search data/index.json, render data/roles/<slug>.json.
   Static only — every fetch is relative so it works from any base path. */
"use strict";

const $ = (sel) => document.querySelector(sel);
let INDEX = [];
let activeSuggestion = -1;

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
    li.innerHTML = `<span>${e.title}</span>` +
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

/* ---------- role view ---------- */

function go(slug) {
  $("#suggestions").hidden = true;
  location.hash = slug; // hashchange triggers showRole; shareable URL
  if (location.hash === "#" + slug) showRole(slug);
}

async function showRole(slug) {
  showStatus("Loading…");
  $("#result").hidden = true;
  try {
    const role = await loadJSON(`data/roles/${slug}.json`);
    $("#role-title").textContent = role.title;
    $("#role-stats").textContent =
      `${role.job_count} postings · snapshot ${role.snapshot_date}`;
    const list = $("#skill-list");
    list.innerHTML = "";
    role.skills.forEach((s, i) => {
      const li = document.createElement("li");
      li.innerHTML =
        `<span class="rank">${i + 1}</span>` +
        `<span class="name">${s.name}<span class="cat">${s.category.replace(/_/g, " ")}</span></span>` +
        `<span class="share">${s.freq} of ${role.job_count} · ${s.pct.toFixed(0)}%</span>` +
        `<span class="bar"><span style="width:${Math.min(s.pct, 100)}%"></span></span>`;
      list.appendChild(li);
    });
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

  window.addEventListener("hashchange", () => {
    if (location.hash.length > 1) showRole(location.hash.slice(1));
  });
  if (location.hash.length > 1) showRole(location.hash.slice(1));
}

init();
