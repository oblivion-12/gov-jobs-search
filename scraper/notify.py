"""Send newly found notices to Telegram (optional).

Needs environment variables TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.
Filters come from alerts.json (all keys optional):
  {"states": ["Bihar", "All India"], "sectors": ["Bank", "PSU"],
   "education": ["Graduate"], "categories": ["OBC"], "types": ["recruitment"],
   "keywords": ["clerk", "engineer"]}
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
NEW = ROOT / "site" / "data" / "new.json"
ALERTS = ROOT / "alerts.json"


def matches(job: dict, f: dict) -> bool:
    if f.get("states") and job["state"] not in f["states"]:
        return False
    if f.get("sectors") and job["sector"] not in f["sectors"]:
        return False
    if f.get("types") and job["type"] not in f["types"]:
        return False
    # Education/category: notices where nothing was detected still pass, so
    # nothing is missed just because the PDF couldn't be read.
    if f.get("education") and job.get("education") and not set(job["education"]) & set(f["education"]):
        return False
    if f.get("categories") and job.get("categories_mentioned") and not set(job["categories_mentioned"]) & set(f["categories"]):
        return False
    if f.get("keywords"):
        t = job["title"].lower()
        if not any(k.lower() in t for k in f["keywords"]):
            return False
    return True


def fmt(j: dict) -> str:
    lines = [f"🆕 <b>{esc(j['org'])}</b> — {esc(j['title'][:200])}"]
    meta = []
    if j.get("total"):
        meta.append(f"Posts: {j['total']}")
    if j.get("categories"):
        meta.append(" ".join(f"{k}:{v}" for k, v in j["categories"].items()))
    if j.get("opens"):
        meta.append(f"Opens {j['opens']}")
    if j.get("closes"):
        meta.append(f"Last date {j['closes']}")
    if meta:
        lines.append(" | ".join(meta))
    lines.append(f"{j['sector']} · {j['state']} · {j['type']}")
    lines.append(f"Official: {j['url']}")
    return "\n".join(lines)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def main() -> int:
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("Telegram not configured; skipping alerts.")
        return 0
    if not NEW.exists():
        return 0
    jobs = json.loads(NEW.read_text(encoding="utf-8"))["jobs"]
    f = json.loads(ALERTS.read_text(encoding="utf-8")) if ALERTS.exists() else {}
    sel = [j for j in jobs if matches(j, f)]
    print(f"{len(sel)} of {len(jobs)} new notices match alert filters")
    for j in sel[:40]:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat, "text": fmt(j), "parse_mode": "HTML",
                                "disable_web_page_preview": "true"}, timeout=20)
        if r.status_code != 200:
            print("telegram error", r.status_code, r.text[:200])
        time.sleep(1.2)
    if len(sel) > 40:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": f"…and {len(sel) - 40} more. Open the website for all."},
                      timeout=20)
    return 0


if __name__ == "__main__":
    sys.exit(main())
