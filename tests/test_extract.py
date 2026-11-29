from scraper.extract import (analyse, categories_mentioned, classify, extract_age, extract_dates,
                             extract_education, extract_vacancies, parse_dates)


def test_classify():
    assert classify("Recruitment of Assistant Section Officer") == "recruitment"
    assert classify("Final Result of Steno exam") == "result"
    assert classify("Admit Card for CGL") == "admit_card"
    assert classify("Answer Key for Tier I") == "answer_key"
    assert classify("Corrigendum: extension of last date") == "corrigendum"
    assert classify("Annual Examination Calendar 2027") == "calendar"
    assert classify("Tender for supply of computers") is None
    assert classify("About us") is None
    assert classify("सहायक अध्यापक भर्ती 2026") == "recruitment"


def test_dates():
    d = [x[1].isoformat() for x in parse_dates("on 05/01/2027 and 3rd March 2026 and Dec 15, 2026")]
    assert d == ["2027-01-05", "2026-03-03", "2026-12-15"]
    r = extract_dates("Online application from 01-12-2026, Last Date 31-12-2026")
    assert r == {"opens": "2026-12-01", "closes": "2026-12-31"}
    assert extract_dates("closing date: 15.01.2027")["closes"] == "2027-01-15"
    assert extract_dates("अंतिम तिथि 20-12-2026")["closes"] == "2026-12-20"


def test_vacancies():
    v = extract_vacancies("Total No. of Posts: 450 UR - 184 SC - 68 ST - 34 OBC - 119 EWS - 45 PwBD - 18")
    assert v["total"] == 450
    assert v["categories"] == {"UR": 184, "SC": 68, "ST": 34, "OBC": 119, "EWS": 45, "PwBD": 18}
    # Relaxation lines must not be read as seat counts
    v = extract_vacancies("Relaxation for SC/ST 5 years, OBC 3 years")
    assert "categories" not in v


def test_misc():
    assert "Graduate" in extract_education("Bachelor's degree in any discipline")
    assert "B.Tech/BE" in extract_education("B.Tech in Computer Science")
    assert extract_education("10th pass + ITI in Fitter trade") == ["10th", "ITI"]
    assert extract_age("Age: 18 to 27 years") == {"min": 18, "max": 27}
    assert categories_mentioned("reserved for SC, OBC and Ex-Servicemen") == ["ExSM", "OBC", "SC"]
    a = analyse("Advertisement No. 12/2026 dated 25-11-2026")
    assert a["advt_no"] == "12/2026"


def test_result_like_notices_are_not_recruitment():
    for t in ["List of Shortlisted Candidates for Interview for the post of Officer",
              "Interview schedule for Clerical Recruitment",
              "List of Provisionally Selected Candidate under Wait List",
              "Notice regarding DV and PEME for the post of Field Supervisor"]:
        assert classify(t) == "result", t
    assert classify("Syllabus for recruitment of Junior Engineer") == "syllabus"


def test_latest_date():
    from datetime import date
    from scraper.extract import latest_date
    t = date(2026, 11, 29)
    assert latest_date("Interview schedule View 15 Mar 2008", t) == "2008-03-15"
    assert latest_date("Advt 2024 and corrigendum 05-10-2026", t) == "2026-10-05"
    assert latest_date("Recruitment 2025 notice", t) == "2025-01-01"
    assert latest_date("no dates here", t) is None


def test_ibps_registration_and_rejection():
    assert extract_dates("SBI Recruitment of Officers Registration From 21-Nov-2026 To 11-Dec-2026") == {"opens": "2026-11-21", "closes": "2026-12-11"}
    assert classify("REJECTION NOTICE No. 391 for the post of PGT") == "result"
    assert classify("Corrigendum 2: GEM/2026/B/8134254 - Appointment of an Actuary") is None


def test_category_table_layout():
    from scraper.extract import category_table
    t = "Post Name: Junior Engineer\nUR EWS OBC SC ST Total\n184 45 119 68 34 450\nAge 18-33"
    assert category_table(t) == {"UR": 184, "EWS": 45, "OBC": 119, "SC": 68, "ST": 34}
    assert extract_vacancies(t)["categories"]["OBC"] == 119
    assert extract_dates("Application Begin : 01/12/2026 Last Date for Apply Online : 31/12/2026") == \
        {"opens": "2026-12-01", "closes": "2026-12-31"}


def test_exam_updates_are_not_recruitment():
    for t in ["RRB NTPC Application Status 2026 Out", "RRB Paramedical Official Mock Test 2026 Link Out",
              "IBPS PO Personality Test Date 2026 Released", "UPESSC UP TGT Correction / Edit Form 2026"]:
        assert classify(t) == "admit_card", t
