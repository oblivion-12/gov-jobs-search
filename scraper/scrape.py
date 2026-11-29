"""Fetch official recruitment pages, collect job notices, write site/data/jobs.json.

Run:  python -m scraper.scrape            (all sources)
      python -m scraper.scrape --only upsc,bpsc
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import logging
import re
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .extract import analyse, classify, latest_date

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources.json"
OUT = ROOT / "site" / "data" / "jobs.json"
NEW_OUT = ROOT / "site" / "data" / "new.json"

IST = timezone(timedelta(hours=5, minutes=30))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0.0.0 Safari/537.36")
TIMEOUT = (8, 25)  # (connect, read) seconds; sites that block overseas servers fail fast
MAX_PDF_BYTES = 12 * 1024 * 1024
MAX_PDFS_PER_RUN = 80
PDF_PAGES = 8
KEEP_DAYS = 120
GENERIC = re.compile(
    r"^(click\s*here|here|download|view|pdf|details?|more|read\s*more|new|link|apply|apply\s+online|open|english|hindi"
    r"|advertisement|detailed\s+advertisement|notification|notice|corrigendum|updated\s+on\b.*|[\d\s./-]+)\W*$", re.I)
OFFICIAL_SUFFIXES = (".gov.in", ".nic.in")

log = logging.getLogger("scrape")
session = requests.Session()
session.headers.update({
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9,hi;q=0.8",
    "Upgrade-Insecure-Requests": "1",
})


def now_ist() -> datetime:
    return datetime.now(IST)


def get(url: str, **kw) -> requests.Response:
    """GET with retries. Many government sites ship incomplete TLS chains; if
    verification fails we retry without it, but only for hosts on the source's
    official allow-list (checked by the caller), and flag the result."""
    last = None
    for attempt in range(2):
        try:
            r = session.get(url, timeout=TIMEOUT, **kw)
            r.raise_for_status()
            r.tls_ok = True  # type: ignore[attr-defined]
            return r
        except requests.exceptions.SSLError as e:
            last = e
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    r = session.get(url, timeout=TIMEOUT, verify=False, **kw)
                    r.raise_for_status()
                    r.tls_ok = False  # type: ignore[attr-defined]
                    return r
                except requests.RequestException as e2:
                    last = e2
        except (requests.exceptions.ConnectTimeout, requests.exceptions.ConnectionError) as e:
            raise e  # unreachable host (often geo-blocked): retrying only wastes time
        except requests.RequestException as e:
            last = e
        time.sleep(2)
    raise last  # type: ignore[misc]


def host_allowed(url: str, domains: list[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    if not host:
        return False
    for d in domains:
        d = d.lower()
        if host == d or host.endswith("." + d):
            return True
    return host.endswith(OFFICIAL_SUFFIXES)


def clean(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def row_text(a) -> str:
    """Text of the table row / list item holding the link (often has dates)."""
    for parent in a.parents:
        if parent.name in ("tr", "li", "p", "article") or (
            parent.name == "div" and len(clean(parent.get_text(" "))) > len(clean(a.get_text(" "))) + 10
        ):
            t = clean(parent.get_text(" "))
            return t[:600]
        if parent.name in ("table", "ul", "body"):
            break
    return clean(a.get_text(" "))


def links_from_page(src: dict, page_url: str) -> list[dict]:
    r = get(page_url)
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype and "text" not in ctype:
        return []
    soup = BeautifulSoup(r.content, "html.parser")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    found = {}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("javascript:", "mailto:", "tel:", "#")):
            continue
        url = urljoin(r.url, href).split("#")[0]
        if not host_allowed(url, src["domains"]):
            continue
        anchor = clean(a.get_text(" ")) or clean(a.get("title", ""))
        context = row_text(a)
        anchor = re.sub(r'^[\s">\'\-:|]+', "", anchor)
        if not anchor or GENERIC.match(anchor) or len(anchor) < 12:
            title = context
        elif len(anchor) < 40 and context.startswith(anchor) is False and len(context) > len(anchor) + 15:
            title = f"{anchor} — {context}" if anchor.lower() not in context.lower() else context
        else:
            title = anchor
        if len(title) < 10:
            continue
        kind = classify(f"{title} {context}") or (classify(href) if "recruit" in href.lower() else None)
        if not kind:
            continue
        if url in found:
            continue
        found[url] = {
            "url": url,
            "title": title[:300],
            "context": context,
            "type": kind,
            "page_url": r.url,
            "tls_ok": getattr(r, "tls_ok", True),
        }
    return list(found.values())


def pdf_text(url: str) -> str:
    from pypdf import PdfReader

    r = get(url, stream=True)
    buf = io.BytesIO()
    for chunk in r.iter_content(65536):
        buf.write(chunk)
        if buf.tell() > MAX_PDF_BYTES:
            return ""
    try:
        reader = PdfReader(buf)
        pages = reader.pages[:PDF_PAGES]
        return "\n".join((p.extract_text() or "") for p in pages)
    except Exception as e:  # malformed / scanned PDFs are common
        log.debug("pdf parse failed %s: %s", url, e)
        return ""


def scrape_source(src: dict) -> tuple[dict, list[dict], str | None]:
    items, errors = {}, []
    for page in src["pages"]:
        try:
            for it in links_from_page(src, page):
                items.setdefault(it["url"], it)
        except Exception as e:
            errors.append(f"{page}: {type(e).__name__}: {str(e)[:120]}")
            # Page moved (404) or blocked deep link: fall back to the site's home page.
            resp = getattr(e, "response", None)
            root = f"{urlparse(page).scheme}://{urlparse(page).netloc}/"
            if resp is not None and resp.status_code in (403, 404) and page.rstrip("/") != root.rstrip("/"):
                try:
                    for it in links_from_page(src, root):
                        items.setdefault(it["url"], it)
                except Exception as e2:
                    errors.append(f"{root}: {type(e2).__name__}: {str(e2)[:120]}")
    err = "; ".join(errors) if errors and not items else None
    return src, list(items.values()), err


def needs_pdf(it: dict) -> bool:
    return urlparse(it["url"]).path.lower().endswith(".pdf") and it["type"] in ("recruitment", "corrigendum")


def enrich(j: dict, src: dict, it: dict, ts: str, pdf_ok: bool) -> None:
    """Fill a job record from its listing (and the PDF when allowed)."""
    text = f"{it['title']}\n{it['context']}"
    pdf_parsed = False
    tried = False
    if needs_pdf(it) and pdf_ok:
        tried = True
        try:
            t = pdf_text(it["url"])
            if len(t) > 200:
                text += "\n" + t
                pdf_parsed = True
        except Exception as e:
            log.debug("pdf fetch failed %s: %s", it["url"], e)
    j.update({
        "id": job_id(it["url"]),
        "title": it["title"],
        "url": it["url"],
        "page_url": it["page_url"],
        "org": src["name"],
        "source_id": src["id"],
        "sector": src["sector"],
        "state": src["state"],
        "type": it["type"],
        "last_seen": ts,
        "tls_ok": it["tls_ok"],
        "pdf_parsed": pdf_parsed,
        "pdf_tried": tried or not needs_pdf(it),
        "posted": latest_date(f"{it['title']} {it['context']} {it['url']}"),
        **analyse(text),
    })


def job_id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def run(only: set[str] | None = None, workers: int = 10) -> dict:
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    if only:
        sources = [s for s in sources if s["id"] in only]
    old = {}
    if OUT.exists():
        try:
            old = {j["id"]: j for j in json.loads(OUT.read_text(encoding="utf-8"))["jobs"]}
        except Exception:
            old = {}
    ts = now_ist().isoformat(timespec="seconds")
    jobs = dict(old)
    new_ids, status = [], []
    pdf_budget = MAX_PDFS_PER_RUN

    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(scrape_source, sources))

    first_run = not old
    src_by_id = {s["id"]: s for s in sources}
    backfill: list = []
    for src, items, err in results:
        status.append({"id": src["id"], "name": src["name"], "ok": err is None,
                       "found": len(items), "error": err, "checked_at": ts})
        for it in items:
            jid = job_id(it["url"])
            if jid in jobs:
                j = jobs[jid]
                j.setdefault("baseline", True)  # records from before this field existed
                j["last_seen"] = ts
                j["type"] = it["type"]  # classification rules may have improved
                j["title"] = it["title"]
                j["posted"] = latest_date(f"{it['title']} {it['context']} {it['url']}")
                if not j.get("pdf_tried"):
                    backfill.append((jid, it))
                continue
            jobs[jid] = {
                "first_seen": ts,
                "baseline": first_run,
            }
            enrich(jobs[jid], src, it, ts, pdf_ok=pdf_budget > 0)
            if needs_pdf(it):
                pdf_budget -= 1
            new_ids.append(jid)

    # Read PDFs of recent notices found earlier but not yet parsed.
    for jid, it in sorted(backfill, key=lambda x: jobs[x[0]].get("posted") or "", reverse=True):
        if pdf_budget <= 0:
            break
        j = jobs[jid]
        if j["type"] not in ("recruitment", "corrigendum"):
            j["pdf_tried"] = True
            continue
        src = src_by_id.get(j["source_id"])
        if src:
            enrich(j, src, it, ts, pdf_ok=True)
            if needs_pdf(it):
                pdf_budget -= 1

    if not only or "portals" in only:
        from . import leads
        all_sources = json.loads(SOURCES.read_text(encoding="utf-8"))
        try:
            portal_new, portal_status = leads.collect(jobs, all_sources, ts, first_run)
            new_ids += portal_new
            status += portal_status
        except Exception as e:  # portals are a bonus; never break the official scrape
            log.warning("portal leads failed: %s", e)

    cutoff = (now_ist() - timedelta(days=KEEP_DAYS)).isoformat()
    today = now_ist().date().isoformat()
    jobs = {k: v for k, v in jobs.items()
            if v["last_seen"] >= cutoff or (v.get("closes") and v["closes"] >= today)}

    data = {
        "updated_at": now_ist().isoformat(timespec="seconds"),
        "run_started": ts,
        "sources": sorted(status, key=lambda s: s["name"].lower()),
        "jobs": sorted(jobs.values(), key=lambda j: j["first_seen"], reverse=True),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    # On the very first run everything is "new"; don't spam alerts.
    new_jobs = [] if first_run else [jobs[i] for i in new_ids
                                     if i in jobs and not jobs[i].get("hidden") and not jobs[i].get("baseline")]
    NEW_OUT.write_text(json.dumps({"updated_at": ts, "jobs": new_jobs}, ensure_ascii=False, indent=1),
                       encoding="utf-8")
    ok = sum(s["ok"] for s in status)
    log.info("sources ok %d/%d, jobs total %d, new %d", ok, len(status), len(jobs), len(new_ids))
    return data


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--only", help="comma-separated source ids")
    p.add_argument("--workers", type=int, default=10)
    p.add_argument("-v", action="store_true")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.v else logging.INFO, format="%(message)s")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    run(set(a.only.split(",")) if a.only else None, a.workers)


if __name__ == "__main__":
    sys.exit(main())
