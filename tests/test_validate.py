import datetime as dt
from decimal import Decimal as D

from app.validate import validate

T = dt.date(2026, 12, 7)
OK = dict(vendor="Acme", inv_date=dt.date(2026, 11, 1), total=D("100"), tax=D("18"), today=T)


def codes(**over):
    return [r.code for r in validate(**{**OK, **over})]


def test_clean_invoice_has_no_reasons():
    assert codes() == []


def test_rule1_total_null():
    assert codes(total=None) == ["TOTAL_MISSING"]


def test_rule2_future_date():
    assert codes(inv_date=dt.date(2026, 12, 8)) == ["DATE_IN_FUTURE"]


def test_today_is_not_future():
    assert codes(inv_date=T) == []


def test_both_rules_report_both_reasons():
    assert codes(total=None, inv_date=dt.date(2031, 1, 1)) == ["TOTAL_MISSING", "DATE_IN_FUTURE"]


def test_guardrails():
    assert codes(inv_date=None) == ["DATE_MISSING"]
    assert codes(vendor=None) == ["VENDOR_MISSING"]
    assert codes(total=D("0")) == ["TOTAL_NOT_POSITIVE"]
    assert codes(tax=D("500")) == ["TAX_EXCEEDS_TOTAL"]
    assert "EXTRACTION_EMPTY" in codes(vendor=None, total=None, inv_date=None, text_len=0)


def test_missing_tax_alone_does_not_flag():
    assert codes(tax=None) == []


def test_cross_check_catches_misread_digit():
    # Regression: low-res OCR read $2,592.00 as $2,692.00 and nothing else looked wrong.
    assert codes(subtotal=D("2400"), tax=D("192"), total=D("2692")) == ["TOTALS_DONT_ADD_UP"]


def test_cross_check_passes_when_numbers_add_up_and_tolerates_round_off():
    assert codes(subtotal=D("2400"), tax=D("192"), total=D("2592")) == []
    assert codes(subtotal=D("100.40"), tax=D("18.00"), total=D("118.00")) == []     # ₹0.40 round-off


def test_cross_check_with_unread_tax_flags_when_total_exceeds_subtotal():
    assert codes(subtotal=D("2400"), tax=None, total=D("2592")) == ["TOTALS_DONT_ADD_UP"]


def test_cross_check_skipped_without_subtotal():
    assert codes(subtotal=None, tax=D("192"), total=D("2692")) == []
