"""Review rules. The first two are the assignment's; the rest are guardrails I added."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

REASONS = {
    "TOTAL_MISSING": "Total amount could not be read.",
    "DATE_IN_FUTURE": "Invoice date is after today.",
    "DATE_MISSING": "Invoice date could not be read.",
    "VENDOR_MISSING": "Vendor name could not be read.",
    "TOTAL_NOT_POSITIVE": "Total is zero or negative (credit note?).",
    "TAX_EXCEEDS_TOTAL": "Tax amount is larger than the total.",
    "EXTRACTION_EMPTY": "No readable text found in the file.",
    "TOTALS_DONT_ADD_UP": "Subtotal + tax does not equal the total.",
}


@dataclass
class Reason:
    code: str
    detail: str


def validate(vendor: str | None, inv_date: dt.date | None, total: Decimal | None,
             tax: Decimal | None, today: dt.date, text_len: int = 999,
             subtotal: Decimal | None = None) -> list[Reason]:
    out: list[Reason] = []
    if text_len < 10:
        out.append(Reason("EXTRACTION_EMPTY", REASONS["EXTRACTION_EMPTY"]))
    if total is None:                                              # required rule 1
        out.append(Reason("TOTAL_MISSING", REASONS["TOTAL_MISSING"]))
    elif total <= 0:
        out.append(Reason("TOTAL_NOT_POSITIVE", f"Total is {total}."))
    if inv_date is None:
        out.append(Reason("DATE_MISSING", REASONS["DATE_MISSING"]))
    elif inv_date > today:                                         # required rule 2
        out.append(Reason("DATE_IN_FUTURE", f"Invoice date {inv_date.isoformat()} is after today ({today.isoformat()})."))
    if not vendor:
        out.append(Reason("VENDOR_MISSING", REASONS["VENDOR_MISSING"]))
    if total is not None and tax is not None and total > 0 and tax > total:
        out.append(Reason("TAX_EXCEEDS_TOTAL", f"Tax {tax} is larger than total {total}."))
    # Guardrail against a silently MISREAD digit: subtotal + tax must equal total (+-1.00 for round-off).
    if total is not None and total > 0 and subtotal is not None:
        expected = subtotal + (tax or Decimal(0))
        if abs(expected - total) > Decimal("1.00"):
            out.append(Reason("TOTALS_DONT_ADD_UP", f"Subtotal {subtotal} + tax {tax or 0} = {expected}, but total reads {total}."))
    return out
