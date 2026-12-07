# Invoice Extractor Agent

Upload a vendor invoice (PDF, PNG or JPEG). The service extracts **vendor name, invoice date, total amount and tax amount**,
saves them in SQL, and sends any invoice that looks wrong to a human review queue with the reason written down.

*Assignment: Forward Deployed Engineering intern, Option 3. All data is mock.*

Pilot Pack (2 pages: workflow, metric, frontline guide): [`docs/Pilot_Pack.pdf`](docs/Pilot_Pack.pdf) &nbsp;|&nbsp; Video script: [`docs/VIDEO_SCRIPT.md`](docs/VIDEO_SCRIPT.md)

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
sudo apt install tesseract-ocr poppler-utils      # macOS: brew install tesseract poppler

pytest -q                                         # 59 tests
python -m scripts.demo                            # starts the real server, runs the whole story, prints the SQL proof
uvicorn app.main:app                              # or run the API yourself on :8000
```

The five sample invoices are already in `samples/`. `python -m scripts.make_samples` regenerates them and `samples/expected.json` (the ground truth the tests compare against).
Tesseract is only needed for images and scanned PDFs. `poppler-utils` is only needed to regenerate the samples or OCR a scanned PDF.

## What it does

```
POST /invoices ─► sniff file type ─► same file seen before? ─► yes: return the stored row
                                              │ no
                          PDF text layer, or Tesseract OCR for scans/images
                                              │
                         rule-based parser: vendor, date, total, tax (+ subtotal for a cross-check)
                                              │
                                   validate (review rules)
                          ┌───────────────────┴────────────────────┐
                    no reasons                               one or more reasons
                    status PROCESSED                         status NEEDS_HUMAN_REVIEW
                          └───────────────► SQLite ◄─────────────────┘  (reasons saved, one row each)
                                                       staff: POST /invoices/{id}/resolve ─► RESOLVED + audit row
```

| Endpoint | Purpose |
|---|---|
| `POST /invoices` (multipart `file`) | Extract, validate, save. Returns the four fields, status and reasons. `415` for non-PDF/PNG/JPEG, `413` over 10 MB. |
| `GET /invoices?status=` , `GET /invoices/{id}` | Look invoices up. |
| `GET /review-queue` | What staff work from: one row per open reason, with a plain-language `what_to_do`. |
| `POST /invoices/{id}/resolve` | Staff type the corrected value(s). The **same rules re-run**; only a clean result closes the invoice (otherwise `422`). Writes `review_actions` (before/after, who, note). |

**Review rules.** Required by the brief: `TOTAL_MISSING` (total is null) and `DATE_IN_FUTURE`. Guardrails I added: `DATE_MISSING`, `VENDOR_MISSING`,
`TOTAL_NOT_POSITIVE`, `TAX_EXCEEDS_TOTAL`, `EXTRACTION_EMPTY`, and `TOTALS_DONT_ADD_UP` (subtotal + tax must equal total within 1.00).
A missing tax alone does not flag, because some invoices are zero-rated.

**Two extractors.** `EXTRACTOR=ocr` (default): pdfplumber/Tesseract plus rules. Deterministic, offline, needs no key.
`EXTRACTOR=claude`: sends the file to the Anthropic Messages API (`ANTHROPIC_API_KEY`, model from `ANTHROPIC_MODEL`), then runs the **same** validation on whatever comes back. If the API call fails it falls back to OCR.
**The Claude path is covered by tests that mock the HTTP call. I have not run it against the live API.**

## Results on the five test invoices

Reproduce: `python -m scripts.demo`. Raw output saved in [`docs/demo_output.txt`](docs/demo_output.txt).

| # | File | What makes it hard | Outcome | Extracted (vendor / date / total / tax) |
|---|---|---|---|---|
| 1 | `inv_01_clean_acme.pdf` | Clean layout, date `12/11/2026` | PROCESSED | Acme Industrial Supplies Pvt Ltd / 2026-11-12 / 59,000.00 / 9,000.00 |
| 2 | `inv_02_messy_two_column_shree.pdf` | Vendor only in a `From:` block beside `Bill To:`; invoice date next to a due date; Indian grouping `1,06,200.00`; CGST + SGST split; distractors `Total Qty`, `Taxable Value` | PROCESSED | Shree Ganesh Traders / 2026-11-05 / 106,200.00 / 16,200.00 |
| 3 | `inv_03_scanned_brightedge.png` | Rotated, blurred, speckled scan, USD, `Nov 18, 2026` | PROCESSED (OCR) | BrightEdge Office Solutions Inc. / 2026-11-18 / 2,592.00 / 192.00 |
| 4 | `inv_04_missing_total_kumar.pdf` | "Grand Total:" is smudged out | **NEEDS_HUMAN_REVIEW** `TOTAL_MISSING` | Kumar & Sons Stationers / 2026-10-21 / **null** / 1,488.00 |
| 5 | `inv_05_future_date_zenith.pdf` | Date typed as `15/03/2031` | **NEEDS_HUMAN_REVIEW** `DATE_IN_FUTURE` | Zenith Packaging Industries Pvt Ltd / 2031-03-15 / 23,600.00 / 3,600.00 |

Counts balance: **5 uploaded = 3 PROCESSED + 2 NEEDS_HUMAN_REVIEW** (`sql/reports.sql`, query 2; also asserted in `tests/test_api.py::test_five_outcomes_balance_in_sql`).
The two flagged invoices were built to trigger the rules, so the 40% flag rate is not an estimate for real invoices.

## Engineering & AI Log

**Tools used**
- **Claude (chat assistant)**: wrote the first draft of the code, tests, SQL and the Pilot Pack script; I (the candidate) chose the assignment and reviewed the output. It also ran everything in its sandbox and reported the real results above.
- **pytest** + FastAPI `TestClient` (API tests), **httpx `MockTransport`** (fake Anthropic API), **curl** (manual API calls, used in the video).
- **Tesseract 5.3** (OCR), **pdfplumber** (PDF text layer), **Pillow** (image prep, degrading the scan), **reportlab** (mock invoices and the Pilot Pack PDF), **uvicorn** (server), **SQLite** (database).

**AI contributions** (what the AI actually generated)
- `app/parse.py`: all regexes (amount, Indian digit grouping, four date formats, label detection) and the label-priority logic for total and tax.
- `sql/schema.sql`, `sql/pilot_metrics.sql`, the `v_review_queue` view and its `CASE` instructions.
- FastAPI endpoints, the upload/resolve service, the Claude request/response code, the sample-invoice generator, 59 tests, and this README's draft.
- What I need to be able to explain, line by line, and have not just trusted: the label-priority rule in `find_total`, why money is stored as integer minor units, and why `resolve` re-runs validation.

**Rejected code** (AI-generated, failed on a real case, replaced)
```python
s = re.sub(r"\s+", " ", s).strip(" \t:-|,.")     # first version of _clean_vendor
```
The OCR sample came back as `BrightEdge Office Solutions Inc` because `.strip(... ".")` removes the full stop that belongs to **`Inc.`**.
Found by comparing every sample with `samples/expected.json`. Fix: keep the dot when the last word is an abbreviation (`inc ltd co corp pvt llc bros`), drop it otherwise.
Regression test: `tests/test_parse.py::test_vendor_keeps_abbreviation_period`.

**Design decisions**
- **One row per reason** (`review_reasons`) instead of a single `review_reason` column. An invoice can break both required rules at once (`test_both_rules_report_both_reasons`), and staff need to see every open reason. A single column would hide one.
- **Money as integer paise/cents**, never floats, so `2,592.00` is exactly `259200`.
- **A blank beats a guess.** If a label such as "Grand Total" is found but has no readable amount, the parser returns null instead of falling back to a weaker label like "Total" (`test_total_label_without_amount_is_none_not_a_guess`). Likewise a total is never computed from the lines. A null goes to a human; a wrong number reaches the books.
- **OCR + rules as default, vision model optional.** Alternative considered: vision model only. It reads messy layouts better, but it needs a key and network, is non-deterministic, and cannot be unit-tested offline. The default is testable anywhere. The optional path shares the same validation, so it cannot bypass the rules.
- **SQLite** for zero setup. The SQL is plain; moving to Postgres means changing `AUTOINCREMENT` and the date handling.
- **Stack: Python/FastAPI** (the brief allows any stack) so the whole thing could be run and tested end to end. A Spring Boot version is not included.
- **Numeric dates are read day-first** (`05/11/2026` = 5 November), assuming Indian invoices. A US-format invoice would be misread; see limitations.

**Hardest bug: a wrong total that looks fine.**
Stress test: I degraded the scanned sample until OCR struggled. At 0.3x resolution it returned **total = 2692.00** for an invoice whose total is **2592.00**. Here the date also failed to read, which happened to flag the invoice, but with the date intact it would have been auto-processed with the wrong total. Missing values are safe; misread digits are not.
Fix: read the subtotal as well and flag `TOTALS_DONT_ADD_UP` when `subtotal + tax` differs from `total` by more than 1.00.
Tests that fail without the fix: `tests/test_validate.py::test_cross_check_catches_misread_digit` (2400 + 192 vs 2692) and `tests/test_api.py::test_misread_total_is_flagged_end_to_end` (full upload path, every other field correct, status must be NEEDS_HUMAN_REVIEW).
Trade-off: an invoice with a discount or freight line can also trip this and goes to a person. That errs on the safe side and shows up in the review-share metric.
(An easier bug for the same investigation: my first pilot-metrics test split the `.sql` file on `;` and a comment contained one. Replaced by `scripts/run_sql.py`, which splits on real statement ends.)

## Known limitations (read before trusting numbers)

- The parser was tuned on these five invoices. Real vendor layouts will break it. Expect to tune labels from the week-1 flagged list.
- Accuracy on real invoices is **unmeasured**; the pilot's baseline of 96% manual accuracy is an **assumption** (labelled so in the Pilot Pack).
- Duplicate detection is exact-file only (SHA-256). The same invoice re-scanned, or re-sent with a new file, creates a second row. A vendor + invoice-number check is the obvious next step.
- No line items, one currency per invoice, English OCR only, multi-page invoices use the last matching total, no authentication, no web UI. The review queue and fix form exist as API endpoints only, and the frontline guide describes them as screens.
- The Claude vision path is tested with a mocked API only.
- The scan stress test above is a one-off experiment, not part of the test suite (OCR output can differ between Tesseract versions).
