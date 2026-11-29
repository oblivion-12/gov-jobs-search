# Sarkari Job Tracker

A free, self-updating website that collects Indian government job notices **only from official websites**
(UPSC, SSC, Railways, IBPS/SBI/RBI and public sector banks, insurance, defence, CAPF, DRDO/ISRO/BARC, 30+ PSUs,
all State PSCs, state staff selection, police and teacher boards — 133 sources, listed in `sources.json`).

It runs on its own. No Claude, no paid server.

## What it does
- Every 30 minutes it opens each official recruitment page, picks out recruitment notices, corrigenda (date extensions),
  exam calendars, admit cards, answer keys and results, and saves them.
- **Authentic only:** a link is kept only if it is on that organisation's official domain or a `.gov.in` / `.nic.in`
  domain. Fake sites and aggregator blogs are never included. Tenders, RTI and similar notices are skipped.
- For new notification PDFs it reads the first pages and auto-detects: last date, opening date, total posts,
  **category-wise seats (UR/SC/ST/OBC/EWS/PwBD/ExSM)**, qualification, age limit, advertisement number.
- Website filters: status (open / new / closing in 7 days / saved), type, state, sector, education, category,
  your age (with SC/ST +5, OBC +3, PwBD +10 relaxation), search, sort. Works on phones; you can "Add to Home screen".
- Optional **Telegram alerts** for new notices matching your filters.

### Limits — read this
- Auto-read details come from PDFs written in many formats (some scanned or Hindi-only). They can be missing or
  wrong, so each card links to the official PDF. **Always confirm in the official notice before applying.**
  When nothing could be read, the notice is still shown (it is never hidden by the education/category filters).
- **Many Indian government sites only accept visitors from inside India.** GitHub's servers are in the US, so
  sites such as Railways (RRB), Army/Navy/Air Force, several state PSCs and Employment News time out there.
  To cover them, also run `python run_local.py` on a computer in India — it reaches those sites and shows
  everything on http://127.0.0.1:8000.
- Some official sites block automated visitors, go down, or build their pages with JavaScript. The
  "Sources checked" section at the bottom of the website shows which sources worked on the last run.
  Fix or add sources by editing `sources.json`.

## Job portals as leads (how RRB and other blocked sites are covered)
Many official sites (Railway boards, Army/Navy/Air Force, several state PSCs) refuse visitors from outside India,
so GitHub's servers can't read them directly. To still catch those vacancies, the tracker also reads the
"latest jobs" pages of popular job portals listed in `portals.json` — **only to discover notices**:

1. From each portal post it keeps only links that point to an **official government domain**
   (the domains in `sources.json`, or any `.gov.in` / `.nic.in`). Posts without one are dropped.
2. It opens that official notice directly — or, if the site blocks overseas servers, the **Internet Archive's
   stored copy of that exact official file** — and reads dates, seats, qualification and age from it.
3. Each card shows its verification level: ✓ *Official notice verified* · ✓ *Listed on official site* ·
   🔗 *Official link* (official domain, file couldn't be opened — click to confirm) · *Unconfirmed report*
   (only an official homepage was linked; hidden unless you choose "Include unconfirmed reports").
4. Until the official file is read, dates/seats copied from portals are shown in orange as
   "reported by <portal> — NOT yet confirmed".

## Set up (free, about 10 minutes, no coding)
1. Create a free account at github.com.
2. Create a new **public** repository (e.g. `sarkari-job-tracker`) and upload all the files in this folder
   (or push them with git).
3. In the repository: **Settings → Pages → Build and deployment → Source: GitHub Actions**.
4. **Actions** tab → enable workflows if asked → open "Update job notices" → **Run workflow**.
5. After it finishes (5–15 minutes the first time), your site is at
   `https://<your-username>.github.io/sarkari-job-tracker/`. It then updates by itself every 30 minutes.

### Telegram alerts (optional)
1. In Telegram, message **@BotFather** → `/newbot` → copy the bot token.
2. Send any message to your new bot, then open `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `"chat":{"id": ...}`.
3. Repository **Settings → Secrets and variables → Actions → New repository secret**:
   `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.
4. Edit `alerts.json` to choose what to be alerted about, for example:
   ```json
   {"states": ["Bihar", "All India"], "sectors": ["Bank", "PSU", "Railway"],
    "education": ["Graduate"], "categories": ["OBC"], "types": ["recruitment", "corrigendum"],
    "keywords": []}
   ```
   Empty lists mean "everything". The first run sends no alerts (everything is new); alerts start from the second run.

## Run on your own computer instead
Install Python 3.10+, then in this folder:
```
pip install -r requirements.txt
python run_local.py
```
This updates now and every 30 minutes (`--every 15` to change) and opens the website at http://127.0.0.1:8000.

## Add or fix a source
Each entry in `sources.json`:
```json
{"id": "upsc", "name": "UPSC", "sector": "Central", "state": "All India",
 "pages": ["https://upsc.gov.in/recruitment/recruitment-advertisement"],
 "domains": ["upsc.gov.in", "upsconline.nic.in"]}
```
`pages` are the pages to read; `domains` are the official domains whose links are trusted.
Test one source: `python -m scraper.scrape --only upsc -v`

## Tests
```
pip install pytest reportlab
python -m pytest tests
```
