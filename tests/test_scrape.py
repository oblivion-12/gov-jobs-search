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

    data = scrape.run()
    jobs = {j["type"]: j for j in data["jobs"]}
    urls = [j["url"] for j in data["jobs"]]
    assert data["sources"][0]["ok"]
    assert not any("fake-upsc" in u for u in urls), "non-official domain must be rejected"
    assert not any("tender" in u for u in urls)
    assert set(jobs) == {"recruitment", "admit_card", "result", "corrigendum"}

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
