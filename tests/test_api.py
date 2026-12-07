import json
import sqlite3

import httpx
import pytest

from app.extractors import ClaudeVisionExtractor, FallbackExtractor, OcrExtractor, parse_claude_json
from .conftest import SAMPLES, TODAY

EXPECTED = json.loads((SAMPLES / "expected.json").read_text())


def upload(client, name, data=None, ctype="application/octet-stream"):
    data = data if data is not None else (SAMPLES / name).read_bytes()
    return client.post("/invoices", files={"file": (name, data, ctype)})


@pytest.mark.parametrize("name", list(EXPECTED))
def test_each_sample_matches_ground_truth(client, name):
    r = upload(client, name)
    assert r.status_code == 201, r.text
    body, exp = r.json(), EXPECTED[name]
    got = body["extracted"]
    assert got["vendor_name"] == exp["vendor_name"]
    assert got["invoice_date"] == exp["invoice_date"]
    assert got["total_amount"] == exp["total_amount"]
    assert got["tax_amount"] == exp["tax_amount"]
    assert body["status"] == exp["status"]
    assert [x["code"] for x in body["review_reasons"]] == exp["reasons"]


def test_five_outcomes_balance_in_sql(client, tmp_path):
    for name in EXPECTED:
        assert upload(client, name).status_code == 201
    db = sqlite3.connect(str(tmp_path / "api.db"))
    counts = dict(db.execute("SELECT status, COUNT(*) FROM invoices GROUP BY status"))
    assert counts == {"PROCESSED": 3, "NEEDS_HUMAN_REVIEW": 2}
    assert sum(counts.values()) == len(EXPECTED) == 5
    # every flagged invoice has exactly the recorded reason; no processed invoice has one
    assert db.execute("SELECT COUNT(*) FROM review_reasons r JOIN invoices i USING(invoice_id) "
                      "WHERE i.status='PROCESSED'").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM review_reasons").fetchone()[0] == 2


def test_review_queue_tells_staff_what_to_do(client):
    for name in EXPECTED:
        upload(client, name)
    q = client.get("/review-queue").json()
    assert {(x["file_name"], x["reason_code"]) for x in q} == {
        ("inv_04_missing_total_kumar.pdf", "TOTAL_MISSING"),
        ("inv_05_future_date_zenith.pdf", "DATE_IN_FUTURE")}
    assert all(x["what_to_do"] for x in q)


def test_same_file_twice_is_one_row(client, conn):
    a = upload(client, "inv_01_clean_acme.pdf").json()
    b = upload(client, "inv_01_clean_acme.pdf").json()
    assert b["duplicate"] is True and a["invoice_id"] == b["invoice_id"]
    assert len(client.get("/invoices").json()) == 1


def test_rejects_non_invoice_files(client):
    r = upload(client, "evil.pdf", b"MZ\x90\x00 this is an exe renamed to .pdf")
    assert r.status_code == 415
    assert client.get("/invoices").json() == []


def test_blank_pdf_is_flagged_not_crashed(client):
    from reportlab.pdfgen import canvas
    import io
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.showPage(); c.save()
    body = upload(client, "blank.pdf", buf.getvalue()).json()
    assert body["status"] == "NEEDS_HUMAN_REVIEW"
    assert "EXTRACTION_EMPTY" in [x["code"] for x in body["review_reasons"]]


def test_resolve_missing_total(client):
    iid = upload(client, "inv_04_missing_total_kumar.pdf").json()["invoice_id"]
    r = client.post(f"/invoices/{iid}/resolve", json={"reviewer": "Priya", "total_amount": "13888.00",
                                                       "note": "total from vendor email"})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["status"] == "RESOLVED" and b["extracted"]["total_amount"] == 13888.0
    assert all(x["resolved_at"] for x in b["review_reasons"])
    assert client.get("/review-queue").json() == []


def test_resolve_with_still_bad_value_stays_flagged(client):
    iid = upload(client, "inv_05_future_date_zenith.pdf").json()["invoice_id"]
    r = client.post(f"/invoices/{iid}/resolve", json={"reviewer": "Priya", "invoice_date": "2031-03-16"})
    assert r.status_code == 422
    assert client.get(f"/invoices/{iid}").json()["status"] == "NEEDS_HUMAN_REVIEW"
    ok = client.post(f"/invoices/{iid}/resolve", json={"reviewer": "Priya", "invoice_date": "2026-03-15"})
    assert ok.status_code == 200 and ok.json()["extracted"]["invoice_date"] == "2026-03-15"


def test_cannot_resolve_an_auto_processed_invoice(client):
    iid = upload(client, "inv_01_clean_acme.pdf").json()["invoice_id"]
    assert client.post(f"/invoices/{iid}/resolve", json={"reviewer": "x", "total_amount": "1"}).status_code == 409


def test_resolution_writes_audit_row(client, tmp_path):
    iid = upload(client, "inv_04_missing_total_kumar.pdf").json()["invoice_id"]
    client.post(f"/invoices/{iid}/resolve", json={"reviewer": "Priya", "total_amount": "13888.00"})
    db = sqlite3.connect(str(tmp_path / "api.db"))
    reviewer, before, after = db.execute("SELECT reviewer, before_json, after_json FROM review_actions").fetchone()
    assert reviewer == "Priya" and json.loads(before)["total_amount"] is None
    assert json.loads(after)["total_amount"] == 13888.0


def test_db_refuses_processed_row_without_total(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO invoices (file_name,file_sha256,uploaded_at,extraction_method,vendor_name,"
                     "invoice_date,total_minor,status) VALUES ('a','h','t','ocr','V','2026-01-01',NULL,'PROCESSED')")


# ---------------------------------------------------------------- Claude vision path (mocked HTTP)
def _mock_client(text, status=200):
    def handler(request: httpx.Request):
        body = json.loads(request.content)
        assert request.headers["x-api-key"] == "test-key"
        kinds = [b["type"] for b in body["messages"][0]["content"]]
        assert kinds[0] in ("document", "image") and kinds[1] == "text"
        return httpx.Response(status, json={"content": [{"type": "text", "text": text}]})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_claude_extractor_parses_fenced_json():
    reply = '```json\n{"vendor_name":"Acme","invoice_date":"2026-11-12","total_amount":"59,000.00","tax_amount":9000,"currency":"INR"}\n```'
    ex = ClaudeVisionExtractor(api_key="test-key", client=_mock_client(reply))
    f = ex.extract((SAMPLES / "inv_01_clean_acme.pdf").read_bytes(), "pdf")
    assert (f.vendor_name, str(f.invoice_date), float(f.total_amount), f.method) == ("Acme", "2026-11-12", 59000.0, "claude_vision")


def test_claude_garbage_fields_become_none_and_get_flagged():
    d = parse_claude_json('{"vendor_name":"","invoice_date":"last Tuesday","total_amount":"N/A","tax_amount":"NaN"}')
    assert d == {"vendor_name": None, "invoice_date": None, "total_amount": None, "tax_amount": None, "currency": None}


def test_api_failure_falls_back_to_ocr():
    bad = ClaudeVisionExtractor(api_key="test-key", client=_mock_client("boom", status=500))
    f = FallbackExtractor(bad, OcrExtractor()).extract((SAMPLES / "inv_01_clean_acme.pdf").read_bytes(), "pdf")
    assert f.method == "pdf_text" and float(f.total_amount) == 59000.0


# ---------------------------------------------------------------- pilot metrics SQL
def test_pilot_metric_sql(client, tmp_path):
    ids = {n: upload(client, n).json()["invoice_id"] for n in EXPECTED}
    db = sqlite3.connect(str(tmp_path / "api.db"))
    # staff audit two processed invoices; one has a deliberately wrong stored total
    db.execute("INSERT INTO pilot_audit VALUES (?,?,?,?,?,?)", (ids["inv_01_clean_acme.pdf"], "a", "Acme Industrial Supplies Pvt Ltd", "2026-11-12", 5900000, 900000))
    db.execute("INSERT INTO pilot_audit VALUES (?,?,?,?,?,?)", (ids["inv_03_scanned_brightedge.png"], "a", "BrightEdge Office Solutions Inc.", "2026-11-18", 259300, 19200))
    db.commit()
    from scripts.run_sql import run_file
    (c1, r1), (c2, r2) = run_file(db, SAMPLES.parent / "sql" / "pilot_metrics.sql")
    assert r1 == [(5, 2, 40.0)]
    assert r2 == [(2, 1, 50.0)]


def test_misread_total_is_flagged_end_to_end(conn):
    """A stub extractor plays the OCR misread from the stress test: every field present, one digit wrong."""
    import datetime as dt
    from decimal import Decimal as D
    from app import service
    from app.extractors import Extracted

    class Misread:
        def extract(self, data, kind):
            return Extracted("BrightEdge Office Solutions Inc.", dt.date(2026, 11, 18), D("2692.00"),
                             D("192.00"), "USD", "ocr", 500, D("2400.00"))
    out = service.process_upload(conn, "scan.png", (SAMPLES / "inv_03_scanned_brightedge.png").read_bytes(), Misread(), TODAY)
    assert out["status"] == "NEEDS_HUMAN_REVIEW"
    assert [r["code"] for r in out["review_reasons"]] == ["TOTALS_DONT_ADD_UP"]
