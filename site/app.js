(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const EDU = ["8th", "10th", "12th", "ITI", "Diploma", "Graduate", "B.Tech/BE", "MBBS/Medical", "Nursing",
    "Pharmacy", "B.Ed/Teaching", "LLB/Law", "CA/CMA/CS", "Post Graduate", "PhD"];
  const RELAX = { SC: 5, ST: 5, OBC: 3, PwBD: 10, ExSM: 3, EWS: 0, UR: 0, "": 0 };
  const TYPE_LABEL = { recruitment: "Recruitment", corrigendum: "Corrigendum / date change", calendar: "Exam calendar",
    admit_card: "Admit card / exam update", answer_key: "Answer key", result: "Result / shortlist", syllabus: "Syllabus" };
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

  function fillSelect(sel, values) {
    const keep = sel.value;
    while (sel.options.length > 1) sel.remove(1);
    options(sel, values);
    if ([...sel.options].some((o) => o.value === keep)) sel.value = keep;
  }

  let dataUpdatedAt = null;
  function showUpdated() {
    if (!dataUpdatedAt) return;
    const upd = new Date(dataUpdatedAt);
    const mins = Math.max(0, Math.round((Date.now() - upd) / 60000));
    $("updated").textContent = `Last updated ${upd.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}` +
      ` (${mins < 1 ? "just now" : mins < 60 ? mins + " min ago" : Math.round(mins / 60) + " h ago"}).`;
  }

  // Returns true when newer data than what is shown was loaded.
  async function loadData() {
    // The query string bypasses browser and CDN caches so a click always gets the latest published file.
    const r = await fetch(`data/jobs.json?t=${Date.now()}`, { cache: "no-store" });
    const data = await r.json();
    if (!data.updated_at) throw new Error("no data yet");
    const newer = data.updated_at !== dataUpdatedAt;
    dataUpdatedAt = data.updated_at;
    jobs = data.jobs || [];
    fillSelect($("state"), [...new Set(jobs.map((j) => j.state))].filter((s) => s !== "All India").sort());
    fillSelect($("sector"), [...new Set(jobs.map((j) => j.sector))].sort());
    renderSources(data.sources || []);
    showUpdated();
    return newer;
  }

  async function load() {
    options($("edu"), EDU);
    try { await loadData(); } catch (e) {
      $("updated").textContent = "No data yet — press “Update now” to collect it.";
    }
    const f = store("filters", null);
    if (f) for (const k of FIELDS) if (f[k] != null && $(k)) $(k).value = f[k];
    render();
    setInterval(showUpdated, 60000);
    watchRun(false);
  }

  // ------------------------------------------------------------ manual update via GitHub Actions
  const REPO = (() => {
    const owner = location.hostname.endsWith(".github.io") ? location.hostname.split(".")[0] : "oblivion-12";
    const name = location.hostname.endsWith(".github.io") ? (location.pathname.split("/")[1] || "gov-jobs-search") : "gov-jobs-search";
    return `${owner}/${name}`;
  })();
  const API = `https://api.github.com/repos/${REPO}`;
  const status = (t) => { $("upd-status").textContent = t; };
  $("actions-link").href = `https://github.com/${REPO}/actions/workflows/update.yml`;
  document.querySelectorAll(".repo-name").forEach((e) => { e.textContent = REPO; });

  async function latestRun() {
    const r = await fetch(`${API}/actions/runs?per_page=1&t=${Date.now()}`, { cache: "no-store" });
    if (!r.ok) throw new Error("GitHub API " + r.status);
    const run = (await r.json()).workflow_runs[0];
    if (!run) return run;
    // A run has two jobs: "update" (scrape + publish) and "next" (waits, then starts the next run).
    // Only the "update" job matters for the website.
    const jr = await fetch(`${API}/actions/runs/${run.id}/jobs?t=${Date.now()}`, { cache: "no-store" });
    if (jr.ok) {
      const job = ((await jr.json()).jobs || []).find((x) => x.name === "update");
      if (job) return { ...run, status: job.status, conclusion: job.conclusion, run_started_at: job.started_at || run.run_started_at };
    }
    return run;
  }

  let watching = false;
  async function watchRun(fromClick, since) {
    if (watching) return;
    watching = true;
    $("update").disabled = true;
    let sawRunning = false;
    try {
      for (let i = 0; i < 90; i++) {           // up to ~45 minutes
        let run;
        try { run = await latestRun(); } catch (e) { if (!fromClick) break; status("Waiting for GitHub…"); }
        if (run && (!since || new Date(run.created_at) >= since)) {
          const mins = Math.round((Date.now() - new Date(run.run_started_at || run.created_at)) / 60000);
          if (run.status === "completed") {
            if (fromClick || sawRunning) {
              status(run.conclusion === "success" ? "Update finished — loading new data…" : `Update ended (${run.conclusion}).`);
              await new Promise((ok) => setTimeout(ok, 15000)); // let the website copy refresh
              const newer = await loadData().catch(() => false);
              render();
              status(newer ? "✓ New data loaded." : "Update finished. No newer data than shown.");
            } else status("");
            break;
          }
          sawRunning = true;
          status(`Update running… ${mins} min so far (usually 10–15 min). New data will load automatically.`);
        } else if (!fromClick) { break; } else { status("Starting update…"); }
        await new Promise((ok) => setTimeout(ok, 45000));
      }
    } finally {
      watching = false;
      $("update").disabled = false;
    }
  }

  function getToken() { try { return localStorage.getItem("sjt_token"); } catch { return null; } }

  async function startUpdate() {
    const token = getToken();
    if (!token) { $("token-box").hidden = false; return; }
    status("Starting update…");
    const since = new Date(Date.now() - 5000);
    const r = await fetch(`${API}/actions/workflows/update.yml/dispatches`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json" },
      body: JSON.stringify({ ref: "main" }),
    }).catch(() => null);
    if (!r || r.status !== 204) {
      status(r && (r.status === 401 || r.status === 403 || r.status === 404)
        ? "GitHub refused the token (expired or missing “Actions: Read and write”). Please save a new one."
        : "Could not reach GitHub. Try again in a minute.");
      if (r && [401, 403, 404].includes(r.status)) { try { localStorage.removeItem("sjt_token"); } catch {} $("token-box").hidden = false; }
      return;
    }
    watchRun(true, since);
  }

  $("update").onclick = startUpdate;
  $("token-save").onclick = () => {
    const t = $("token").value.trim();
    if (!t) return;
    try { localStorage.setItem("sjt_token", t); } catch {}
    $("token").value = ""; $("token-box").hidden = true;
    startUpdate();
  };
  $("token-cancel").onclick = () => { $("token-box").hidden = true; };
  $("check").onclick = async () => {
    $("check").disabled = true; status("Checking…");
    try {
      const newer = await loadData(); render();
      status(newer ? "✓ New data loaded." : "You already have the latest data. Press “Update now” to collect fresh notices.");
    } catch { status("Could not load data."); }
    $("check").disabled = false;
  };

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
