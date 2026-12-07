# 3-minute video script (matches the suggested demo timing)

**Setup before you hit record.** Two terminals, big font. Terminal A in the project folder: `rm -f invoices.db && uvicorn app.main:app`.
Terminal B in the same folder. Have `docs/Pilot_Pack.pdf` open at page 1, and `samples/inv_04_missing_total_kumar.pdf` open in a viewer.

## 0:00 to 0:30  The workflow and the failure
Show Pilot Pack page 1, the "before" row. Say:
> "At an accounting firm, junior staff retype vendor, date, total and tax from every invoice. A mistyped total is only found when the vendor chases payment. I built an upload endpoint that reads those four fields and sends anything suspicious to a person, with the reason written down."

## 0:30 to 1:35  A normal invoice, through to SQL
```bash
curl -s -F file=@samples/inv_01_clean_acme.pdf localhost:8000/invoices | python3 -m json.tool
```
Point at: `status: PROCESSED`, the four fields, `review_reasons: []`. Then upload the harder ones and say what is hard about each:
```bash
curl -s -F file=@samples/inv_02_messy_two_column_shree.pdf localhost:8000/invoices | python3 -m json.tool   # two columns, 1,06,200.00
curl -s -F file=@samples/inv_03_scanned_brightedge.png     localhost:8000/invoices | python3 -m json.tool   # scanned image, OCR
```
Show it is in SQL:
```bash
python3 -m scripts.run_sql sql/reports.sql invoices.db     # first table: three PROCESSED rows
```

## 1:35 to 2:30  An exception: what staff see and do
Open `inv_04_missing_total_kumar.pdf` for two seconds: "the grand total is smudged".
```bash
curl -s -F file=@samples/inv_04_missing_total_kumar.pdf localhost:8000/invoices | python3 -m json.tool
curl -s localhost:8000/review-queue | python3 -m json.tool
```
Point at `status: NEEDS_HUMAN_REVIEW`, `total_amount: null`, and `what_to_do`. Say: "I never guess or add up the lines. A blank goes to a person."
Now the future-dated one, then the fix, then a refused fix:
```bash
curl -s -F file=@samples/inv_05_future_date_zenith.pdf localhost:8000/invoices | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['status'], d['review_reasons'])"
curl -s -X POST localhost:8000/invoices/4/resolve -H 'content-type: application/json' \
  -d '{"reviewer":"Priya","total_amount":"13888.00","note":"total from vendor email"}'
curl -s -X POST localhost:8000/invoices/5/resolve -H 'content-type: application/json' \
  -d '{"reviewer":"Priya","invoice_date":"2031-03-16"}'
```
Say: "The system re-runs the same rules on the staff member's fix. 2031 is still the future, so it refuses and the invoice stays in the queue."
(Invoice ids assume you uploaded in the order above: 1, 2, 3, 4, 5. If yours differ, use the ids from `/review-queue`.)

## 2:30 to 3:00  The counts, and the differences
```bash
python3 -m scripts.run_sql sql/reports.sql invoices.db
```
Point at the status table: `PROCESSED 3, RESOLVED 1, NEEDS_HUMAN_REVIEW 1, TOTAL 5`. Say:
> "Five in, five accounted for. One flagged invoice was fixed by a person, one is still waiting, and the audit table shows who changed what. The 40 percent flag rate is only because two of my five were built to fail. In the pilot the target is under 5 percent, and I'd measure accuracy by having staff verify all 100 invoices."

Optional if you have time: `pytest -q` (59 passed).
