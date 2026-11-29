"""Find vacancies via job-portal sites, then confirm them on official domains.

Job portals (configured in portals.json) are used ONLY to discover notices.
From each portal post we keep the links that point to an official government
domain. Nothing is published without an official link, and the official file is
read whenever it can be opened:

  verification = "official_file"  official notice opened and read (directly, or
                                  the Internet Archive's stored copy of that
                                  exact official URL when the site blocks
                                  overseas servers)
                 "official_link"  link to an official notice on an official
                                  domain, but the file could not be opened
                 "reported"       only an official *website* is linked; shown
                                  only when 2+ portals report it, and hidden by
                                  default in the website
"""
from __future__ import annotations

import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup

from . import scrape as S
from .extract import analyse, classify, latest_date

log = logging.getLogger("leads")

ROOT = Path(__file__).resolve().parent.parent
PORTALS = ROOT / "portals.json"
SEEN = ROOT / "site" / "data" / "leads_seen.json"

MAX_NEW_POSTS = 160       # portal posts read per run
TIME_BUDGET = 9 * 60      # seconds for all portal work per run; the rest continues next run
MAX_VERIFY = 90           # official files opened per run
POST_KEEP_DAYS = 90

POST_HINT = re.compile(
    r"recruit|vacanc|online\s*form|notification|bharti|apply|posts?\b|exam\s*20\d\d|20\d\d", re.I)
NAV_HINT = re.compile(
    r"^(home|about|contact|privacy|disclaimer|terms|login|register|search|next|previous|older|newer|page\s*\d+|\d+"
    r"|admit\s*card|result|answer\s*key|syllabus|latest\s*jobs?|more|view\s*all|read\s*more|click\s*here)$", re.I)
NOTICE_HINT = re.compile(r"notification|advertisement|advt|notice|pdf|detailed|official\s+notification|corrigendum", re.I)
APPLY_HINT = re.compile(r"apply|registration|online\s+form|login", re.I)
SITE_HINT = re.compile(r"official\s+(web)?site|homepage|official\s+link", re.I)
# Hosts that are never official even if linked from a post.
NEVER = ("google.", "facebook.", "twitter.", "x.com", "t.me", "telegram.", "whatsapp.", "youtube.", "instagram.",
         "linkedin.", "play.google", "apple.com", "bit.ly", "blogspot.", "wordpress.com")

STATE_HINTS = {
    "up": "Uttar Pradesh", "bihar": "Bihar", "bih": "Bihar", "mp": "Madhya Pradesh", "rajasthan": "Rajasthan",
    "gujarat": "Gujarat", "maharashtra": "Maharashtra", "mah": "Maharashtra", "tn": "Tamil Nadu",
    "kerala": "Kerala", "karnataka": "Karnataka", "kar": "Karnataka", "ap": "Andhra Pradesh",
    "telangana": "Telangana", "ts": "Telangana", "wb": "West Bengal", "odisha": "Odisha", "punjab": "Punjab",
    "haryana": "Haryana", "hp": "Himachal Pradesh", "uk": "Uttarakhand", "jharkhand": "Jharkhand",
    "cg": "Chhattisgarh", "cgstate": "Chhattisgarh", "assam": "Assam", "jk": "Jammu & Kashmir",
    "delhi": "Delhi", "goa": "Goa", "tripura": "Tripura", "manipur": "Manipur", "meghalaya": "Meghalaya",
    "mizoram": "Mizoram", "nagaland": "Nagaland", "sikkim": "Sikkim", "arunachal": "Arunachal Pradesh",
    "puducherry": "Puducherry", "py": "Puducherry", "chandigarh": "Chandigarh", "ladakh": "Ladakh",
}
SECTOR_HINTS = [
    ("Railway", r"\brrb\b|\brrc\b|railway|metro\s+rail|\bdfccil\b|ircon|rites|irctc"),
    ("Bank", r"\bbank\b|ibps|\bsbi\b|\brbi\b|nabard|sidbi"),
    ("Insurance", r"insurance|\blic\b|niacl|uiic"),
    ("Defence", r"\barmy\b|\bnavy\b|air\s*force|agniveer|coast\s+guard|\bdrdo\b|ordnance|\bmes\b"),
    ("Police/CAPF", r"police|constable|\bbsf\b|\bcrpf\b|\bcisf\b|\bitbp\b|\bssb\b|assam\s+rifles|home\s+guard"),
    ("Teaching", r"teacher|\btgt\b|\bpgt\b|\bprt\b|lecturer|professor|\bkvs\b|\bnvs\b|school"),
    ("Medical", r"\baiims\b|nurs|medical|\besic\b|hospital|\bnhm\b|pharmac"),
    ("Judiciary", r"high\s+court|district\s+court|judicial|supreme\s+court"),
    ("PSU", r"\blimited\b|\bltd\b|corporation|ongc|ntpc|bhel|sail|gail|iocl|hpcl|bpcl|coal|power\s*grid|\bbel\b|\bhal\b"),
    ("Postal", r"india\s+post|\bgds\b|postal"),
    ("State PSC", r"public\s+service\s+commission|\b\w*psc\b"),
    ("State SSB", r"subordinate\s+service|staff\s+selection\s+board|\bsssb\b|\bssb\b|vyapam"),
    ("Central", r"\bupsc\b|\bssc\b|\bnta\b|ministry|government\s+of\s+india"),
]
_SECTOR = [(k, re.compile(v, re.I)) for k, v in SECTOR_HINTS]


# ---------------------------------------------------------------- helpers
def load_json(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def official_domains(sources: list[dict]) -> dict[str, dict]:
    """Map official domain -> source record."""
    out = {}
    for s in sources:
        for d in s["domains"]:
            out[d.lower()] = s
    return out


def match_source(url: str, dom_map: dict[str, dict]) -> dict | None:
    host = (urlparse(url).hostname or "").lower()
    for d, s in dom_map.items():
        if host == d or host.endswith("." + d):
            return s
    return None


def is_official(url: str, dom_map: dict[str, dict]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host or any(n in host for n in NEVER):
        return False
    return match_source(url, dom_map) is not None or host.endswith(S.OFFICIAL_SUFFIXES)


def guess_state(url: str, title: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    for part in host.split(".")[:-2]:
        if part in STATE_HINTS:
            return STATE_HINTS[part]
    tl = title.lower()
    for v in sorted(set(STATE_HINTS.values()), key=len, reverse=True):
        if v.lower() in tl:
            return v
    return "All India"


def guess_sector(text: str) -> str:
    for k, rx in _SECTOR:
        if rx.search(text):
            return k
    return "Other"


def page_lines(soup: BeautifulSoup) -> str:
    """Readable text of the main content with each table row on its own line."""
    for t in soup(["script", "style", "noscript", "header", "footer", "nav", "aside", "form"]):
        t.decompose()
    main = (soup.find("article") or soup.find("main")
            or soup.select_one(".entry-content, .post-content, .td-post-content, #content") or soup.body or soup)
    for tr in main.find_all("tr"):
        cells = [S.clean(c.get_text(" ")) for c in tr.find_all(["td", "th"])]
        tr.replace_with(soup.new_string("\n" + " | ".join(c for c in cells if c) + "\n"))
    text = main.get_text("\n")
    return "\n".join(S.clean(x) for x in text.splitlines() if x.strip())


def post_title(soup: BeautifulSoup) -> str:
    h = soup.find("h1")
    t = S.clean(h.get_text(" ")) if h else S.clean(soup.title.get_text(" ") if soup.title else "")
    return re.split(r"\s+[|–—-]\s+(?=[^|–—-]*$)", t)[0][:250] if t else ""


# ---------------------------------------------------------------- portal side
def list_posts(portal: dict) -> tuple[list[str], str | None]:
    posts: dict[str, None] = {}
    errors = []
    phost = urlparse(portal["pages"][0]).hostname
    for page in portal["pages"]:
        try:
            r = S.get(page)
        except Exception as e:
            errors.append(f"{page}: {type(e).__name__}")
            continue
        soup = BeautifulSoup(r.content, "html.parser")
        for t in soup(["header", "footer", "nav", "script", "style"]):
            t.decompose()
        for a in soup.find_all("a", href=True):
            url = urljoin(r.url, a["href"]).split("#")[0]
            u = urlparse(url)
            text = S.clean(a.get_text(" "))
            if u.hostname != phost or len(u.path.strip("/")) < 8 or NAV_HINT.match(text) or len(text) < 12:
                continue
            if re.search(r"/(category|tag|author|page)/|\?s=|/feed", url):
                continue
            if not POST_HINT.search(text) or not classify(text) in ("recruitment", "corrigendum", "calendar", None):
                continue
            if re.search(r"admit\s*card|result|answer\s*key|syllabus", text, re.I):
                continue
            posts.setdefault(url, None)
    err = "; ".join(errors) if errors and not posts else None
    return list(posts)[: portal.get("max_posts", 120)], err


def read_post(url: str, dom_map: dict) -> dict | None:
    r = S.get(url)
    soup = BeautifulSoup(r.content, "html.parser")
    title = post_title(soup)
    notice, apply_, site = [], [], []
    for a in soup.find_all("a", href=True):
        href = urljoin(r.url, a["href"]).split("#")[0]
        if not href.startswith("http") or not is_official(href, dom_map):
            continue
        label = S.clean(a.get_text(" ")) + " " + S.clean(" ".join(
            c.get_text(" ") for c in (a.find_parent("tr") or a.parent).find_all(["td", "th", "strong", "b"])[:2]))
        path = urlparse(href).path.lower()
        if path.endswith(".pdf") or NOTICE_HINT.search(label):
            if path in ("", "/") and not path.endswith(".pdf"):
                site.append(href)
            else:
                notice.append(href)
        elif APPLY_HINT.search(label) and path not in ("", "/"):
            apply_.append(href)
        else:
            site.append(href)
    text = page_lines(soup)
    if not (notice or apply_ or site):
        return None
    return {
        "post_url": url, "title": title, "notice": list(dict.fromkeys(notice)),
        "apply": list(dict.fromkeys(apply_)), "site": list(dict.fromkeys(site)),
        "reported": analyse(f"{title}\n{text[:15000]}"),
    }


# ---------------------------------------------------------------- verification
def fetch_official(url: str) -> tuple[str, str] | None:
    """Return (text, how) for an official URL: direct first, then the
    Internet Archive's raw copy of exactly that URL."""
    for how, u in (("direct", url), ("archive", None)):
        try:
            if how == "archive":
                api = S.session.get("https://archive.org/wayback/available?url=" + quote(url, safe=""), timeout=20).json()
                snap = api.get("archived_snapshots", {}).get("closest", {})
                if not snap.get("available") or not str(snap.get("status", "200")).startswith("2"):
                    return None
                ts = snap["timestamp"]
                u = f"https://web.archive.org/web/{ts}id_/{url}"
            if urlparse(url).path.lower().endswith(".pdf"):
                t = S.pdf_text(u)
            else:
                r = S.get(u)
                if "html" not in r.headers.get("content-type", "html"):
                    continue
                t = page_lines(BeautifulSoup(r.content, "html.parser"))
            if t and len(t) > 150:
                return t, how
        except Exception as e:
            log.debug("fetch %s via %s failed: %s", url, how, e)
    return None


# ---------------------------------------------------------------- main entry
def collect(jobs: dict, sources: list[dict], ts: str, first_run: bool) -> tuple[list[str], list[dict]]:
    """Add/upgrade job records from portals. Returns (new job ids, portal status)."""
    portals = load_json(PORTALS, [])
    if not portals:
        return [], []
    deadline = time.monotonic() + TIME_BUDGET
    dom_map = official_domains(sources)
    seen: dict = load_json(SEEN, {})
    first_run = first_run or not SEEN.exists()  # don't flag a portal backlog as "new"
    status, new_ids = [], []

    with ThreadPoolExecutor(max_workers=6) as ex:
        listed = list(ex.map(list_posts, portals))

    todo = []
    for portal, (posts, err) in zip(portals, listed):
        status.append({"id": "portal:" + portal["id"], "name": portal["name"] + " (portal, leads only)",
                       "ok": err is None, "found": len(posts), "error": err, "checked_at": ts})
        for u in posts:
            if u not in seen:
                todo.append((portal, u))
            else:
                seen[u]["last_seen"] = ts
    todo = todo[:MAX_NEW_POSTS]

    def _read(pu):
        portal, u = pu
        if time.monotonic() > deadline:
            return portal, u, "error"  # out of time: read next run
        try:
            return portal, u, read_post(u, dom_map)
        except Exception as e:
            log.debug("post %s failed: %s", u, e)
            return portal, u, "error"

    with ThreadPoolExecutor(max_workers=6) as ex:
        posts = list(ex.map(_read, todo))

    # Group portal reports by the official URL they point to.
    groups: dict[str, dict] = {}
    for portal, u, info in posts:
        if info == "error":
            continue  # retry next run
        seen[u] = {"portal": portal["id"], "first_seen": ts, "last_seen": ts,
                   "official": (info or {}).get("notice", [])[:3] + (info or {}).get("site", [])[:1]}
        if not info:
            continue
        key_url = (info["notice"] or info["apply"] or info["site"])[0]
        g = groups.setdefault(key_url, {"infos": [], "portals": set()})
        g["infos"].append(info)
        g["portals"].add(portal["name"])
    # Merge with groups from earlier runs (portal reports accumulate per official URL).
    verify_budget = MAX_VERIFY
    by_url = {j["url"]: j for j in jobs.values()}
    for portal, (posts_listed, _err) in zip(portals, listed):
        for u in posts_listed:
            for ou in seen.get(u, {}).get("official", []):
                if ou in by_url:
                    by_url[ou]["last_seen"] = ts

    for key_url, g in groups.items():
        info = max(g["infos"], key=lambda i: len(i["notice"]) + len(i["apply"]))
        level_link = bool(info["notice"] or info["apply"])
        existing = by_url.get(key_url)
        if existing:
            rb = set(existing.get("reported_by", [])) | g["portals"]
            existing["reported_by"] = sorted(rb)
            if existing.get("verification") == "reported" and len(rb) >= 2:
                existing["hidden"] = False
            continue
        jid = S.job_id(key_url)
        src = match_source(key_url, dom_map)
        title = info["title"] or key_url
        rec = {
            "id": jid, "title": title, "url": key_url,
            "page_url": (info["site"] or [f"{urlparse(key_url).scheme}://{urlparse(key_url).netloc}/"])[0],
            "apply_url": (info["apply"] or [None])[0],
            "org": src["name"] if src else (urlparse(key_url).hostname or "").removeprefix("www."),
            "source_id": src["id"] if src else "portal",
            "sector": src["sector"] if src else guess_sector(f"{title} {key_url}"),
            "state": src["state"] if src else guess_state(key_url, title),
            "type": classify(title) or "recruitment",
            "first_seen": ts, "last_seen": ts, "baseline": first_run, "tls_ok": True,
            "pdf_parsed": False, "pdf_tried": True,
            "posted": latest_date(f"{title} {key_url}") or ts[:10],
            "reported_by": sorted(g["portals"]),
            "reported": {k: v for k, v in info["reported"].items() if v},
            "verification": "official_link" if level_link else "reported",
            "hidden": not level_link and len(g["portals"]) < 2,
            "education": [], "categories_mentioned": [], "age": {}, "advt_no": None, "opens": None, "closes": None,
        }
        # Until the official file is read, use the portal's reading for filtering only.
        for k in ("education", "categories_mentioned", "age", "advt_no", "opens", "closes", "total", "categories"):
            if info["reported"].get(k):
                rec[k] = info["reported"][k]
        rec["details_from"] = "portal"
        if level_link and verify_budget > 0 and time.monotonic() < deadline:
            verify_budget -= 1
            upgrade(rec, key_url)
        jobs[jid] = rec
        by_url[key_url] = rec
        new_ids.append(jid)

    # Retry verification for earlier portal records that are still unconfirmed.
    for j in sorted(jobs.values(), key=lambda j: j.get("posted") or "", reverse=True):
        if verify_budget <= 0 or time.monotonic() > deadline:
            break
        if j.get("verification") == "official_link" and j.get("verify_attempts", 0) < 6 and j["id"] not in new_ids:
            verify_budget -= 1
            upgrade(j, j["url"])

    cutoff = S.now_ist().date().toordinal() - POST_KEEP_DAYS
    seen = {u: v for u, v in seen.items()
            if S.datetime.fromisoformat(v["last_seen"]).date().toordinal() >= cutoff}
    SEEN.write_text(json.dumps(seen, ensure_ascii=False, indent=0), encoding="utf-8")
    log.info("portals: %d new posts read, %d official notices added", len(todo), len(new_ids))
    return new_ids, status


def upgrade(rec: dict, url: str) -> None:
    """Try to read the official file; on success replace portal details with official ones."""
    rec["verify_attempts"] = rec.get("verify_attempts", 0) + 1
    got = fetch_official(url)
    if not got:
        return
    text, how = got
    info = analyse(f"{rec['title']}\n{text}")
    for k in ("education", "categories_mentioned", "age", "advt_no", "opens", "closes", "total", "categories"):
        rec.pop(k, None)
    rec.update({k: v for k, v in info.items()})
    rec["verification"] = "official_file"
    rec["verified_via"] = how
    rec["details_from"] = "official"
    rec["pdf_parsed"] = urlparse(url).path.lower().endswith(".pdf")
    rec["hidden"] = False
