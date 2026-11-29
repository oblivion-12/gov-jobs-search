"""End-to-end: serve a fake official page + PDF locally and run the scraper on it."""
import functools
import http.server
import json
import shutil
import threading
from pathlib import Path

import pytest

from scraper import scrape

from .make_pdf import make

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "www"
    (root / "pdf").mkdir(parents=True)
    shutil.copy(FIX / "recruitment.html", root / "index.html")
    make(root / "pdf" / "advt12.pdf")
    make(root / "pdf" / "rrb.pdf")
    (root / "portal").mkdir()
    (root / "portal" / "index.html").write_text(
        '<a href="/portal/rrb-ntpc-recruitment-2026/">RRB NTPC Recruitment 2026 Online Form</a>'
        '<a href="/portal/fake-job-2026/">Fake Board Recruitment 2026 Apply Now</a>'
        '<a href="/portal/category/jobs/">Latest Jobs</a>')
    (root / "portal" / "rrb-ntpc-recruitment-2026").mkdir()
    (root / "portal" / "rrb-ntpc-recruitment-2026" / "index.html").write_text(
        "<h1>RRB NTPC Recruitment 2026 - Apply Online</h1><article><table>"
        "<tr><td>Application Begin</td><td>01/12/2026</td></tr>"
        "<tr><td>Last Date for Apply Online</td><td>31/12/2026</td></tr></table>"
        "<table><tr><th>UR</th><th>EWS</th><th>OBC</th><th>SC</th><th>ST</th><th>Total</th></tr>"
        "<tr><td>10</td><td>2</td><td>5</td><td>3</td><td>1</td><td>21</td></tr></table>"
        '<a href="/pdf/rrb.pdf">Download Notification</a>'
        '<a href="https://t.me/somechannel">Join Telegram</a></article>')
    (root / "portal" / "fake-job-2026").mkdir()
    (root / "portal" / "fake-job-2026" / "index.html").write_text(
        '<h1>Fake Board Recruitment 2026</h1><a href="https://fake-board-jobs.com/apply">Apply Online</a>')
    for n in ("result.pdf", "corr.pdf"):
        make(root / "pdf" / n)
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    h.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_end_to_end(server, tmp_path, monkeypatch):
    src = [{"id": "test", "name": "Test Board", "sector": "Central", "state": "All India",
            "pages": [server + "/index.html"], "domains": ["127.0.0.1"]}]
    (tmp_path / "sources.json").write_text(json.dumps(src))
    out = tmp_path / "jobs.json"
    monkeypatch.setattr(scrape, "SOURCES", tmp_path / "sources.json")
    monkeypatch.setattr(scrape, "OUT", out)
    monkeypatch.setattr(scrape, "NEW_OUT", tmp_path / "new.json")
    monkeypatch.setattr(scrape.session, "trust_env", False)  # bypass any proxy for localhost
    from scraper import leads
    (tmp_path / "portals.json").write_text(json.dumps(
        [{"id": "p", "name": "Test Portal", "pages": [server + "/portal/index.html"]}]))
    monkeypatch.setattr(leads, "PORTALS", tmp_path / "portals.json")
    monkeypatch.setattr(leads, "SEEN", tmp_path / "seen.json")

    data = scrape.run()
    jobs = {j["type"]: j for j in data["jobs"] if j.get("source_id") == "test" and "reported_by" not in j}
    urls = [j["url"] for j in data["jobs"]]
    assert data["sources"][0]["ok"]
    assert not any("fake-upsc" in u for u in urls), "non-official domain must be rejected"
    assert not any("tender" in u for u in urls)
    assert set(jobs) == {"recruitment", "admit_card", "result", "corrigendum"}

    # Portal lead: only the official PDF link is used, and it is read and verified.
    lead = next(j for j in data["jobs"] if j["url"].endswith("/pdf/rrb.pdf"))
    assert lead["verification"] == "official_file" and lead["verified_via"] == "direct"
    assert lead["reported_by"] == ["Test Portal"] and lead["details_from"] == "official"
    assert lead["closes"] == "2026-12-31"           # from the official PDF, not the portal
    assert lead["sector"] == "Central"              # matched to the source owning the domain
    assert not any("fake-board" in j["url"] for j in data["jobs"]), "portal post without official link must be dropped"
    assert not any("t.me" in j["url"] for j in data["jobs"])

    r = jobs["recruitment"]
    assert r["pdf_parsed"] is True
    assert r["closes"] == "2026-12-31" and r["opens"] == "2026-12-01"
    assert r["total"] == 450
    assert r["categories"]["OBC"] == 119 and r["categories"]["UR"] == 184
    assert "Graduate" in r["education"]
    assert r["age"] == {"min": 18, "max": 30}
    assert r["advt_no"] == "12/2026"
    # First run sends no alerts; second run finds nothing new; first_seen is kept.
    assert json.loads((tmp_path / "new.json").read_text())["jobs"] == []
    first = r["first_seen"]
    data2 = scrape.run()
    r2 = next(j for j in data2["jobs"] if j["id"] == r["id"])
    assert r2["first_seen"] == first
