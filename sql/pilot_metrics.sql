-- Pilot metrics for a 100-invoice run.
-- Human-review share = flagged / all uploaded
SELECT COUNT(*) AS total_invoices,
       SUM(status = 'NEEDS_HUMAN_REVIEW') AS flagged,
       ROUND(100.0 * SUM(status = 'NEEDS_HUMAN_REVIEW') / COUNT(*), 1) AS review_share_pct
FROM invoices;

-- Accuracy = share of AUDITED invoices where all four fields equal the staff-verified values
-- (audit a random sample of auto-PROCESSED invoices; compare to what was stored at extraction).
SELECT COUNT(*) AS audited,
       SUM(i.vendor_name = a.true_vendor AND i.invoice_date = a.true_date
           AND i.total_minor = a.true_total_minor
           AND COALESCE(i.tax_minor,-1) = COALESCE(a.true_tax_minor,-1)) AS all_four_correct,
       ROUND(100.0 * SUM(i.vendor_name = a.true_vendor AND i.invoice_date = a.true_date
           AND i.total_minor = a.true_total_minor
           AND COALESCE(i.tax_minor,-1) = COALESCE(a.true_tax_minor,-1)) / COUNT(*), 1) AS accuracy_pct
FROM pilot_audit a JOIN invoices i USING (invoice_id) WHERE i.status = 'PROCESSED';
