import datetime as dt
from decimal import Decimal as D

import pytest

from app.parse import amounts_in, find_dates, find_invoice_date, find_tax, find_total, find_vendor, parse_invoice_text


@pytest.mark.parametrize("text,expected", [
    ("Rs. 59,000.00", [D("59000.00")]),
    ("₹1,06,200.00", [D("106200.00")]),          # Indian grouping
    ("$2,592.00", [D("2592.00")]),
    ("GST (18%) 9,000.00", [D("9000.00")]),       # the 18 is a rate, not money
    ("CGST @ 9 % 4,500.00", [D("4500.00")]),
    ("Invoice No: INV-2026-0042", []),            # ids are not amounts
    ("GSTIN 29ABCDE1234F1Z5", []),
])
def test_amounts(text, expected):
    assert amounts_in(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("12/11/2026", dt.date(2026, 11, 12)),        # day-first
    ("05-Nov-2026", dt.date(2026, 11, 5)),
    ("Nov 18, 2026", dt.date(2026, 11, 18)),
    ("5th November 2026", dt.date(2026, 11, 5)),
    ("2026-11-05", dt.date(2026, 11, 5)),
    ("31/02/2026", None),                         # impossible date is not guessed
])
def test_dates(text, expected):
    got = find_dates(text)
    assert (got[0] if got else None) == expected


def test_invoice_date_ignores_due_date_even_when_it_comes_first():
    lines = ["Due Date: 01/01/2026", "Invoice Date: 05/11/2026"]
    assert find_invoice_date(lines) == dt.date(2026, 11, 5)


def test_invoice_date_on_next_line():
    assert find_invoice_date(["Invoice Date", "05/11/2026"]) == dt.date(2026, 11, 5)


def test_total_prefers_grand_total_and_ignores_subtotal_and_qty():
    lines = ["Subtotal 50,000.00", "Total Qty: 12", "Total 55,000.00", "Grand Total Rs. 59,000.00"]
    assert find_total(lines) == D("59000.00")


def test_total_label_without_amount_is_none_not_a_guess():
    # "Grand Total:" is smudged. A weaker label must NOT rescue it.
    assert find_total(["Subtotal 12,400.00", "Grand Total:", "Total Qty 3"]) is None


def test_no_total_line_is_none_and_total_is_never_computed():
    assert find_total(["Subtotal 12,400.00", "GST (12%) 1,488.00"]) is None


def test_total_in_next_line_column():
    assert find_total(["Total Due", "$ 2,592.00"]) == D("2592.00")


def test_tax_cgst_plus_sgst_summed():
    assert find_tax(["CGST @ 9% 4,500.00", "SGST @ 9% 4,500.00"]) == D("9000.00")


def test_tax_single_line_and_total_tax_preferred():
    assert find_tax(["IGST (18%) 3,600.00"]) == D("3600.00")
    assert find_tax(["CGST 9% 100.00", "SGST 9% 100.00", "Total Tax 200.00"]) == D("200.00")


def test_tax_ignores_gstin_title_and_grand_total_incl_gst():
    lines = ["TAX INVOICE", "GSTIN: 27AAKFS9876Q1ZP", "Taxable Value 90,000.00",
             "Grand Total (incl. 18% GST) Rs 106,200.00"]
    assert find_tax(lines) is None


def test_lone_cgst_without_sgst_is_not_reported_as_total_tax():
    assert find_tax(["CGST 9% 4,500.00"]) is None


def test_vendor_from_label_in_two_column_line():
    lines = ["Bill To: Northwind Accounting LLP From: Shree Ganesh Traders"]
    assert find_vendor(lines) == "Shree Ganesh Traders"


def test_vendor_is_seller_not_buyer():
    lines = ["Acme Industrial Supplies Pvt Ltd", "Bill To: Northwind Accounting LLP"]
    assert find_vendor(lines) == "Acme Industrial Supplies Pvt Ltd"


def test_vendor_keeps_abbreviation_period():      # regression: OCR sample lost the "." in "Inc."
    assert find_vendor(["BrightEdge Office Solutions Inc.", "INVOICE"]) == "BrightEdge Office Solutions Inc."


def test_empty_text_gives_all_none():
    f = parse_invoice_text("")
    assert f["vendor_name"] is None and f["total_amount"] is None and f["invoice_date"] is None


def test_subtotal_found_for_cross_check():
    from app.parse import find_subtotal
    assert find_subtotal(["Taxable Value 90,000.00", "CGST 9% 8,100.00"]) == D("90000.00")
    assert find_subtotal(["Subtotal $2,400.00", "Total Due $2,592.00"]) == D("2400.00")
    assert find_subtotal(["Grand Total 5,000.00"]) is None
