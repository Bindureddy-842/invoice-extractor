-- 1. Every invoice and its final outcome
SELECT invoice_id, file_name, status, vendor_name, invoice_date,
       total_minor/100.0 AS total, tax_minor/100.0 AS tax, extraction_method
FROM invoices ORDER BY invoice_id;

-- 2. Outcome counts (must add up to the number of files uploaded)
SELECT status, COUNT(*) AS invoices FROM invoices GROUP BY status
UNION ALL SELECT 'TOTAL', COUNT(*) FROM invoices;

-- 3. Why invoices were flagged
SELECT i.file_name, r.reason_code, r.detail, COALESCE(r.resolved_at,'OPEN') AS state
FROM review_reasons r JOIN invoices i USING (invoice_id) ORDER BY i.invoice_id;

-- 4. The queue a junior accountant works from
SELECT invoice_id, file_name, reason_code, what_to_do FROM v_review_queue;
