(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const EDU = ["8th", "10th", "12th", "ITI", "Diploma", "Graduate", "B.Tech/BE", "MBBS/Medical", "Nursing",
    "Pharmacy", "B.Ed/Teaching", "LLB/Law", "CA/CMA/CS", "Post Graduate", "PhD"];
  const RELAX = { SC: 5, ST: 5, OBC: 3, PwBD: 10, ExSM: 3, EWS: 0, UR: 0, "": 0 };
  const TYPE_LABEL = { recruitment: "Recruitment", corrigendum: "Corrigendum / date change", calendar: "Exam calendar",
    admit_card: "Admit card", answer_key: "Answer key", result: "Result / shortlist", syllabus: "Syllabus" };
  const OPEN_DAYS = 45;
  const FIELDS = ["q", "status", "type", "state", "sector", "edu", "cat", "age", "verify", "sort"];
  const VERIFY = {
    official_site: ["✓ Listed on official site", "ok"],
    official_file: ["✓ Official notice verified", "ok"],
    official_link: ["🔗 Official link (site blocks overseas servers)", "link"],
    reported: ["Unconfirmed report", "unconf"],
  };
  const level = (j) => j.verification || "official_site";
  const DAY = 86400000;
  let jobs = [];
  let saved = new Set(store("saved", []));

  function store(k, def) {
    try { const v = localStorage.getItem("sjt_" + k); return v ? JSON.parse(v) : def; } catch { return def; }
  }
  function put(k, v) { try { localStorage.setItem("sjt_" + k, JSON.stringify(v)); } catch { /* private mode */ } }

  const today = new Date(); today.setHours(0, 0, 0, 0);
  const parseDay = (s) => (s ? new Date(s.slice(0, 10) + "T00:00:00") : null);
  const fmtDate = (s) => { const d = parseDay(s); return d ? d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : ""; };
  const daysLeft = (j) => { const d = parseDay(j.closes); return d ? Math.round((d - today) / DAY) : null; };
  const ageDays = (j) => (Date.now() - new Date(j.first_seen)) / DAY;
  // Reference date when no closing date was found: the newest date in the listing, else when we first saw it
  // (not for notices that were already on the page when tracking started — their age is unknown).
  const refDay = (j) => j.posted || (j.baseline ? null : j.first_seen.slice(0, 10));
  const isNew = (j) => !j.baseline && ageDays(j) <= 7;
  const isClosed = (j) => {
    const d = daysLeft(j);
    if (d !== null) return d < 0;
    const r = parseDay(refDay(j));
    return !r || (today - r) / DAY > OPEN_DAYS;
  };
  const sortKey = (j) => j.posted || (j.baseline ? "" : j.first_seen);

  function options(sel, values) {
    for (const v of values) { const o = document.createElement("option"); o.value = o.textContent = v; sel.appendChild(o); }
  }

  function readFilters() { const f = {}; for (const k of FIELDS) f[k] = $(k).value.trim(); return f; }

  function match(j, f) {
    const lv = level(j);
    if (f.verify === "verified" && !(lv === "official_site" || lv === "official_file")) return false;
    if (f.verify !== "all" && (lv === "reported" || j.hidden)) return false;
    if (f.status === "saved") { if (!saved.has(j.id)) return false; }
    else if (f.status === "open" && isClosed(j)) return false;
    else if (f.status === "new" && !isNew(j)) return false;
    else if (f.status === "closing") { const d = daysLeft(j); if (d === null || d < 0 || d > 7) return false; }

    if (f.type === "jobs") { if (j.type !== "recruitment" && j.type !== "corrigendum") return false; }
    else if (f.type !== "any" && j.type !== f.type) return false;

    // State filter keeps All-India posts too: anyone can apply to them.
    if (f.state && j.state !== f.state && j.state !== "All India") return false;
    if (f.sector && j.sector !== f.sector) return false;
    // Education / category: if nothing was auto-detected we keep the notice (don't hide what we couldn't read).
    if (f.edu && j.education && j.education.length && !j.education.includes(f.edu)) return false;
    if (f.cat && f.cat !== "UR" && j.categories_mentioned && j.categories_mentioned.length && !j.categories_mentioned.includes(f.cat)) return false;
    if (f.age && j.age) {
      const a = +f.age, max = j.age.max != null ? j.age.max + (RELAX[f.cat] || 0) : null;
      if ((j.age.min != null && a < j.age.min) || (max != null && a > max)) return false;
    }
    if (f.q) {
      const hay = `${j.title} ${j.org} ${j.advt_no || ""} ${j.state} ${j.sector}`.toLowerCase();
      if (!f.q.toLowerCase().split(/\s+/).every((w) => hay.includes(w))) return false;
    }
    return true;
  }

  function sorter(kind) {
    if (kind === "closing") return (a, b) => (daysLeft(a) ?? 1e9) - (daysLeft(b) ?? 1e9) || b.first_seen.localeCompare(a.first_seen);
    if (kind === "org") return (a, b) => a.org.localeCompare(b.org) || b.first_seen.localeCompare(a.first_seen);
    return (a, b) => sortKey(b).localeCompare(sortKey(a)) || b.first_seen.localeCompare(a.first_seen);
  }

  function badge(text, cls = "") { const s = document.createElement("span"); s.className = "b " + cls; s.textContent = text; return s; }
  function fact(dl, label, value) {
    if (!value) return;
    const d = document.createElement("div");
    d.innerHTML = "<dt></dt><dd></dd>";
    d.firstChild.textContent = label; d.lastChild.textContent = value; dl.appendChild(d);
  }

  function card(j) {
    const n = $("card").content.firstElementChild.cloneNode(true);
    const closed = isClosed(j), left = daysLeft(j);
    if (closed) n.classList.add("closed");
    n.querySelector(".org").textContent = j.org;
    const t = n.querySelector(".title"); t.textContent = j.title; t.href = j.url;
    const star = n.querySelector(".star");
    const paint = () => { star.textContent = saved.has(j.id) ? "★" : "☆"; star.setAttribute("aria-pressed", saved.has(j.id)); };
    paint();
    star.onclick = () => { saved.has(j.id) ? saved.delete(j.id) : saved.add(j.id); put("saved", [...saved]); paint(); };

    const b = n.querySelector(".badges");
    if (isNew(j)) b.appendChild(badge("NEW", "new"));
    if (closed) b.appendChild(badge("Closed", "closed"));
    else if (left !== null && left <= 7) b.appendChild(badge(left === 0 ? "Closes today" : `${left} day${left > 1 ? "s" : ""} left`, "soon"));
    b.appendChild(badge(TYPE_LABEL[j.type] || j.type, "type"));
    const v = VERIFY[level(j)]; if (v) b.appendChild(badge(v[0], "v-" + v[1]));
    b.appendChild(badge(j.sector));
    b.appendChild(badge(j.state));

    const dl = n.querySelector(".facts");
    fact(dl, "Advt no.", j.advt_no);
    fact(dl, "Notice date", j.posted && !j.closes ? fmtDate(j.posted) : "");
    fact(dl, "Opens", fmtDate(j.opens));
    fact(dl, "Last date", fmtDate(j.closes));
    fact(dl, "Total posts", j.total ? String(j.total) : "");
    fact(dl, "Age", j.age && (j.age.min || j.age.max) ? `${j.age.min ? j.age.min + "–" : "up to "}${j.age.max ?? "?"} yrs (before relaxation)` : "");
    fact(dl, "Qualification", (j.education || []).join(", "));
    fact(dl, "Reserved categories mentioned", (j.categories_mentioned || []).join(", "));
    if (j.reported_by && j.reported_by.length) fact(dl, "Also reported by", j.reported_by.join(", "));
    fact(dl, "First seen", new Date(j.first_seen).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }));

    const cats = n.querySelector(".cats");
    if (j.categories) {
      const keys = Object.keys(j.categories);
      cats.innerHTML = `<table><tr>${keys.map((k) => `<th>${k}</th>`).join("")}</tr><tr>${keys.map((k) => `<td>${+j.categories[k]}</td>`).join("")}</tr></table>`;
    }
    if (j.opens || j.closes || j.total || j.categories || (j.education || []).length) {
      const p = document.createElement("div"); p.className = "auto";
      if (j.details_from === "portal") {
        p.className = "auto portal";
        p.textContent = `Dates/seats above are as reported by ${(j.reported_by || ["a job portal"]).join(", ")} — NOT yet confirmed from the official notice. Open the official link to confirm.`;
      } else if (j.verified_via === "archive") {
        p.textContent = "Details auto-read from the Internet Archive's stored copy of the official notice — confirm before applying.";
      } else {
        p.textContent = j.pdf_parsed ? "Details auto-read from the official PDF — confirm before applying." : "Details auto-read from the official listing — open the notice for full details.";
      }
      cats.appendChild(p);
    }
    if (j.tls_ok === false) {
      const w = document.createElement("div"); w.className = "warn";
      w.textContent = "This official site has an incomplete security certificate — check the address bar shows the official domain.";
      cats.appendChild(w);
    }
    n.querySelector(".official").href = j.url;
    const ap = n.querySelector(".apply");
    if (j.apply_url) ap.href = j.apply_url; else ap.remove();
    const sp = n.querySelector(".srcpage"); sp.href = j.page_url;
    try { sp.textContent = `Source: ${new URL(j.page_url).hostname} ↗`; } catch { /* keep default */ }
    return n;
  }

  let renderLimit = 60;
  function render() {
    const f = readFilters();
    put("filters", f);
    const list = jobs.filter((j) => match(j, f)).sort(sorter(f.sort));
    const box = $("list"); box.replaceChildren();
    const frag = document.createDocumentFragment();
    list.slice(0, renderLimit).forEach((j) => frag.appendChild(card(j)));
    box.appendChild(frag);
    if (list.length > renderLimit) {
      const more = document.createElement("button");
      more.className = "link center"; more.type = "button";
      more.textContent = `Show more (${list.length - renderLimit} remaining)`;
      more.onclick = () => { renderLimit += 60; render(); };
      box.appendChild(more);
    }
    $("count").textContent = `${list.length} notice${list.length === 1 ? "" : "s"}`;
    $("empty").hidden = list.length > 0;
  }

  function renderSources(src) {
    const ok = src.filter((s) => s.ok).length;
    $("srcsum").textContent = `${ok} of ${src.length} reachable on last run`;
    $("srclist").replaceChildren(...src.map((s) => {
      const d = document.createElement("div");
      d.className = s.ok ? "ok" : "fail";
      d.textContent = `${s.ok ? "✓" : "✗"} ${s.name} (${s.found})`;
      if (s.error) d.title = s.error;
      return d;
    }));
  }

  async function load() {
    try {
      const r = await fetch("data/jobs.json", { cache: "no-store" });
      const data = await r.json();
      jobs = data.jobs || [];
      if (!data.updated_at) throw new Error("no data yet");
      const upd = new Date(data.updated_at);
      const mins = Math.round((Date.now() - upd) / 60000);
      $("updated").textContent = `Last updated ${upd.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}` +
        (mins >= 0 ? ` (${mins < 60 ? mins + " min" : Math.round(mins / 60) + " h"} ago).` : ".");
      options($("state"), [...new Set(jobs.map((j) => j.state))].filter((s) => s !== "All India").sort());
      options($("sector"), [...new Set(jobs.map((j) => j.sector))].sort());
      options($("edu"), EDU);
      renderSources(data.sources || []);
    } catch (e) {
      $("updated").textContent = "No data yet — the first update runs automatically within 30 minutes (or run the scraper, see README).";
    }
    const f = store("filters", null);
    if (f) for (const k of FIELDS) if (f[k] != null && $(k)) $(k).value = f[k];
    render();
  }

  let timer;
  for (const k of FIELDS) $(k).addEventListener(k === "q" || k === "age" ? "input" : "change", () => {
    clearTimeout(timer); renderLimit = 60; timer = setTimeout(render, 120);
  });
  $("reset").onclick = () => {
    for (const k of FIELDS) $(k).value = $(k).tagName === "SELECT" ? $(k).options[0].value : "";
    renderLimit = 60; render();
  };
  load();
})();
