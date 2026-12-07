from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
from decimal import Decimal

from .extractors import Extracted
from .parse import to_minor
from .textract import sniff
from .validate import Reason, validate

MAX_BYTES = 10 * 1024 * 1024


class NotInReview(Exception):
    pass


class StillInvalid(Exception):
    def __init__(self, reasons: list[Reason]):
        self.reasons = reasons


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _money(minor: int | None) -> float | None:
    return None if minor is None else minor / 100


def get_invoice(conn: sqlite3.Connection, invoice_id: int) -> dict | None:
    r = conn.execute("SELECT * FROM invoices WHERE invoice_id=?", (invoice_id,)).fetchone()
    if r is None:
        return None
    reasons = conn.execute(
        "SELECT reason_code AS code, detail, resolved_at FROM review_reasons WHERE invoice_id=? ORDER BY reason_id",
        (invoice_id,)).fetchall()
    return {
        "invoice_id": r["invoice_id"], "file_name": r["file_name"], "status": r["status"],
        "extraction_method": r["extraction_method"],
        "extracted": {"vendor_name": r["vendor_name"], "invoice_date": r["invoice_date"],
                      "total_amount": _money(r["total_minor"]), "tax_amount": _money(r["tax_minor"]),
                      "currency": r["currency"]},
        "review_reasons": [dict(x) for x in reasons],
    }


def process_upload(conn: sqlite3.Connection, file_name: str, data: bytes, extractor,
                   today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    if len(data) > MAX_BYTES:
        raise ValueError("File is larger than 10 MB")
    kind = sniff(data)                                   # raises UnsupportedFile
    sha = hashlib.sha256(data).hexdigest()
    row = conn.execute("SELECT invoice_id FROM invoices WHERE file_sha256=?", (sha,)).fetchone()
    if row:
        return {**get_invoice(conn, row["invoice_id"]), "duplicate": True}

    f: Extracted = extractor.extract(data, kind)
    reasons = validate(f.vendor_name, f.invoice_date, f.total_amount, f.tax_amount, today, f.text_len, f.subtotal)
    status = "NEEDS_HUMAN_REVIEW" if reasons else "PROCESSED"
    try:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute(
            """INSERT INTO invoices (file_name,file_sha256,uploaded_at,extraction_method,vendor_name,
               invoice_date,total_minor,tax_minor,currency,status) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (file_name, sha, _now(), f.method, f.vendor_name,
             f.invoice_date.isoformat() if f.invoice_date else None,
             to_minor(f.total_amount), to_minor(f.tax_amount), f.currency, status))
        iid = cur.lastrowid
        conn.executemany("INSERT INTO review_reasons (invoice_id,reason_code,detail) VALUES (?,?,?)",
                         [(iid, r.code, r.detail) for r in reasons])
        conn.execute("COMMIT")
    except sqlite3.IntegrityError:                       # same file uploaded concurrently
        conn.execute("ROLLBACK")
        row = conn.execute("SELECT invoice_id FROM invoices WHERE file_sha256=?", (sha,)).fetchone()
        return {**get_invoice(conn, row["invoice_id"]), "duplicate": True}
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return {**get_invoice(conn, iid), "duplicate": False}


def resolve(conn: sqlite3.Connection, invoice_id: int, reviewer: str, *, vendor_name: str | None = None,
            invoice_date: dt.date | None = None, total_amount: Decimal | None = None,
            tax_amount: Decimal | None = None, note: str | None = None,
            today: dt.date | None = None) -> dict:
    """Staff correct fields. Same rules re-run on the corrected values; only a clean result closes it."""
    today = today or dt.date.today()
    cur = get_invoice(conn, invoice_id)
    if cur is None:
        raise KeyError(invoice_id)
    if cur["status"] != "NEEDS_HUMAN_REVIEW":
        raise NotInReview(cur["status"])
    e = cur["extracted"]
    vendor = vendor_name if vendor_name is not None else e["vendor_name"]
    date = invoice_date if invoice_date is not None else (
        dt.date.fromisoformat(e["invoice_date"]) if e["invoice_date"] else None)
    total = total_amount if total_amount is not None else (
        Decimal(str(e["total_amount"])) if e["total_amount"] is not None else None)
    tax = tax_amount if tax_amount is not None else (
        Decimal(str(e["tax_amount"])) if e["tax_amount"] is not None else None)
    reasons = validate(vendor, date, total, tax, today)
    if reasons:
        raise StillInvalid(reasons)
    after = {"vendor_name": vendor, "invoice_date": date.isoformat(),
             "total_amount": float(total), "tax_amount": None if tax is None else float(tax)}
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("""UPDATE invoices SET vendor_name=?, invoice_date=?, total_minor=?, tax_minor=?,
                        status='RESOLVED' WHERE invoice_id=?""",
                     (vendor, date.isoformat(), to_minor(total), to_minor(tax), invoice_id))
        conn.execute("UPDATE review_reasons SET resolved_at=? WHERE invoice_id=? AND resolved_at IS NULL",
                     (_now(), invoice_id))
        conn.execute("""INSERT INTO review_actions (invoice_id,reviewer,note,before_json,after_json,acted_at)
                        VALUES (?,?,?,?,?,?)""",
                     (invoice_id, reviewer, note, json.dumps(e), json.dumps(after), _now()))
        conn.execute("COMMIT")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    return get_invoice(conn, invoice_id)
