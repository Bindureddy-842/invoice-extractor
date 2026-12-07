-- Money is stored as integer minor units (paise/cents). Never floats.
CREATE TABLE IF NOT EXISTS invoices (
    invoice_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name         TEXT    NOT NULL,
    file_sha256       TEXT    NOT NULL UNIQUE,          -- same file twice => same row
    uploaded_at       TEXT    NOT NULL,
    extraction_method TEXT    NOT NULL CHECK (extraction_method IN ('pdf_text','ocr','claude_vision')),
    vendor_name       TEXT,
    invoice_date      TEXT,                             -- ISO yyyy-mm-dd
    total_minor       INTEGER,
    tax_minor         INTEGER,
    currency          TEXT,
    status            TEXT    NOT NULL CHECK (status IN ('PROCESSED','NEEDS_HUMAN_REVIEW','RESOLVED')),
    -- an invoice can only be auto-PROCESSED if the three mandatory fields exist
    CHECK (status <> 'PROCESSED' OR (total_minor IS NOT NULL AND invoice_date IS NOT NULL AND vendor_name IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS review_reasons (
    reason_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id  INTEGER NOT NULL REFERENCES invoices(invoice_id),
    reason_code TEXT    NOT NULL CHECK (reason_code IN
        ('TOTAL_MISSING','DATE_IN_FUTURE','DATE_MISSING','VENDOR_MISSING',
         'TOTAL_NOT_POSITIVE','TAX_EXCEEDS_TOTAL','EXTRACTION_EMPTY','TOTALS_DONT_ADD_UP')),
    detail      TEXT    NOT NULL,
    resolved_at TEXT                                    -- NULL while staff still need to act
);

CREATE TABLE IF NOT EXISTS review_actions (             -- audit trail of every human fix
    action_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER NOT NULL REFERENCES invoices(invoice_id),
    reviewer   TEXT    NOT NULL,
    note       TEXT,
    before_json TEXT   NOT NULL,
    after_json  TEXT   NOT NULL,
    acted_at   TEXT    NOT NULL
);

-- Pilot audit: staff re-key a random sample of invoices; accuracy compares to what we stored.
CREATE TABLE IF NOT EXISTS pilot_audit (
    invoice_id     INTEGER PRIMARY KEY REFERENCES invoices(invoice_id),
    audited_by     TEXT NOT NULL,
    true_vendor    TEXT NOT NULL,
    true_date      TEXT NOT NULL,
    true_total_minor INTEGER NOT NULL,
    true_tax_minor   INTEGER                            -- NULL = invoice has no tax line
);

-- What staff see: one row per open reason, with the instruction for that reason.
CREATE VIEW IF NOT EXISTS v_review_queue AS
SELECT i.invoice_id, i.file_name, i.vendor_name, i.invoice_date,
       i.total_minor / 100.0 AS total_amount, i.tax_minor / 100.0 AS tax_amount,
       r.reason_code, r.detail,
       CASE r.reason_code
         WHEN 'TOTAL_MISSING'   THEN 'Open the PDF, find the grand total, type it in.'
         WHEN 'DATE_IN_FUTURE'  THEN 'Check the printed date. Usually a typo in the year or day/month swapped.'
         WHEN 'DATE_MISSING'    THEN 'Find the invoice date (not the due date) and type it in.'
         WHEN 'VENDOR_MISSING'  THEN 'Type the seller name exactly as printed in the header.'
         WHEN 'TOTAL_NOT_POSITIVE' THEN 'Likely a credit note. Pass to a senior accountant.'
         WHEN 'TAX_EXCEEDS_TOTAL'  THEN 'Re-read both amounts; one was probably mis-read.'
         WHEN 'TOTALS_DONT_ADD_UP' THEN 'Compare subtotal, tax and total on the PDF with the values shown; fix the one that differs.'
         ELSE 'File is blank or unreadable. Ask the vendor to resend.'
       END AS what_to_do
FROM review_reasons r JOIN invoices i USING (invoice_id)
WHERE r.resolved_at IS NULL AND i.status = 'NEEDS_HUMAN_REVIEW';
