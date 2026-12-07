"""Rule-based field parsing from invoice text (pdf text layer or OCR output).

Design rule: when unsure, return None. A None total or date sends the invoice to a
human; a confidently wrong value would silently reach the books.
"""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

# ---------------------------------------------------------------- amounts
_CURRENCIES = [
    ("INR", re.compile(r"₹|\brs\b\.?|\binr\b", re.I)),
    ("USD", re.compile(r"\$|\busd\b", re.I)),
    ("EUR", re.compile(r"€|\beur\b", re.I)),
    ("GBP", re.compile(r"£|\bgbp\b", re.I)),
]
# 1,06,200.00 (Indian) | 1,234.50 (western) | 9000.00 | 18 ; never "18%" or part of INV-2026-0042
_AMOUNT = re.compile(
    r"(?<![\w.,/-])(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![\w,/-]|\.\d|\s*%)"
)


def _prep_amount_text(s: str) -> str:
    s = s.replace("₹", " Rs ")
    return re.sub(r"(?i)\brs\.?\s*", "Rs ", s)


def amounts_in(s: str) -> list[Decimal]:
    return [Decimal(m.group(1).replace(",", "")) for m in _AMOUNT.finditer(_prep_amount_text(s))]


def detect_currency(text: str) -> str | None:
    for code, rx in _CURRENCIES:
        if rx.search(text):
            return code
    return None


def to_minor(d: Decimal | None) -> int | None:
    return None if d is None else int((d * 100).to_integral_value())


def _amount_after(lines: list[str], i: int, start: int) -> Decimal | None:
    """Last non-percent amount after the label on line i; else a following line that is
    *only* an amount (label and value in separate columns)."""
    vals = amounts_in(lines[i][start:])
    if vals:
        return vals[-1]
    if "%" not in lines[i][start:] and i + 1 < len(lines):
        nxt = lines[i + 1].strip()
        if nxt and re.fullmatch(r"(?:Rs\.?|₹|\$|€|£|INR|USD)?\s*[\d,]+(?:\.\d{1,2})?", nxt, re.I):
            v = amounts_in(nxt)
            if v:
                return v[0]
    return None


# ---------------------------------------------------------------- total
_TOTAL_EXCLUDE = re.compile(
    r"sub\s*-?\s*total|total\s*(?:tax|gst|vat|qty|quantity|items?|discount|units|weight|before|excl)"
    r"|taxable|tax\s*total|in\s*words", re.I)
_TOTAL_LEVELS = [
    re.compile(r"grand\s*total", re.I),
    re.compile(r"total\s*(?:amount\s*)?(?:due|payable)|amount\s*(?:due|payable)|balance\s*due|"
               r"net\s*(?:amount\s*)?payable|invoice\s*total|total\s*invoice\s*(?:value|amount)", re.I),
    re.compile(r"total\s*(?:amount|value)|\btotal\b", re.I),
]


def find_total(lines: list[str]) -> Decimal | None:
    for rx in _TOTAL_LEVELS:
        cands = [(i, m) for i, l in enumerate(lines)
                 if not _TOTAL_EXCLUDE.search(l) and (m := rx.search(l))]
        if not cands:
            continue
        for i, m in reversed(cands):          # totals sit at the bottom
            v = _amount_after(lines, i, m.end())
            if v is not None:
                return v
        return None   # label present but no readable amount: do NOT fall to a weaker label
    return None


# ---------------------------------------------------------------- tax
_TAX_LABEL = re.compile(
    r"\b(total\s+(?:tax|gst|vat)|tax\s+amount|gst\s+amount|igst|cgst|sgst|utgst|gst|vat|sales\s+tax|tax)\b", re.I)
_TAX_SKIP = re.compile(
    r"tax\s*invoice|tax\s*(?:id|no|number|rate)|gstin|gst\s*(?:no|number|reg)|vat\s*(?:no|number|id|reg)|"
    r"grand\s*total|\bincl|inclusive|\bexcl|exclusive|total\s*(?:due|payable)|amount\s*(?:due|payable)|"
    r"invoice\s*total|total\s*invoice|sub\s*-?\s*total|taxable|before\s*tax|in\s*words", re.I)


def find_tax(lines: list[str]) -> Decimal | None:
    found: dict[str, Decimal] = {}
    for i, line in enumerate(lines):
        if _TAX_SKIP.search(line):
            continue
        m = _TAX_LABEL.search(line)
        if not m:
            continue
        v = _amount_after(lines, i, m.end())
        if v is None:
            continue
        lab = re.sub(r"\s+", " ", m.group(1).lower())
        if lab.startswith("total ") or lab.endswith(" amount"):
            kind = "total"
        elif lab in ("cgst", "sgst", "igst", "utgst"):
            kind = "sgst" if lab == "utgst" else lab
        else:
            kind = "gst"
        found[kind] = v
    if "total" in found:
        return found["total"]
    if "cgst" in found and "sgst" in found:
        return found["cgst"] + found["sgst"]
    if "igst" in found:
        return found["igst"]
    return found.get("gst")


# ---------------------------------------------------------------- subtotal (used only for the cross-check)
_SUBTOTAL = re.compile(r"sub\s*-?\s*total|taxable\s*(?:value|amount)|net\s*amount", re.I)


def find_subtotal(lines: list[str]) -> Decimal | None:
    for i in range(len(lines) - 1, -1, -1):
        if m := _SUBTOTAL.search(lines[i]):
            if (v := _amount_after(lines, i, m.end())) is not None:
                return v
    return None


# ---------------------------------------------------------------- dates
_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DMY = re.compile(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4}|\d{2})\b")
_D_MON_Y = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/,.]*([A-Za-z]{3,9})\.?[\s\-/,.]*(\d{4})\b")
_MON_D_Y = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b")


def _mk(y: int, m: int, d: int) -> dt.date | None:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def find_dates(s: str) -> list[dt.date]:
    """All valid dates in s, left to right. Numeric dates are read DAY-FIRST (India)."""
    hits: list[tuple[int, int, dt.date]] = []
    for m in _ISO.finditer(s):
        if d := _mk(int(m[1]), int(m[2]), int(m[3])):
            hits.append((m.start(), m.end(), d))
    for m in _DMY.finditer(s):
        y = int(m[3]); y = y + 2000 if y < 100 else y
        if d := _mk(y, int(m[2]), int(m[1])):
            hits.append((m.start(), m.end(), d))
    for m in _D_MON_Y.finditer(s):
        mon = MONTHS.get(m[2][:3].lower())
        if mon and (d := _mk(int(m[3]), mon, int(m[1]))):
            hits.append((m.start(), m.end(), d))
    for m in _MON_D_Y.finditer(s):
        mon = MONTHS.get(m[1][:3].lower())
        if mon and (d := _mk(int(m[3]), mon, int(m[2]))):
            hits.append((m.start(), m.end(), d))
    hits.sort()
    out, last_end = [], -1
    for st, en, d in hits:                   # drop overlapping matches
        if st >= last_end:
            out.append(d); last_end = en
    return out


_INV_DATE_LABEL = re.compile(r"invoice\s*(?:date|dt)|bill\s*date|date\s*of\s*(?:issue|invoice)|\bdated?\b|\bdt\b", re.I)
_NOT_INV_DATE = re.compile(r"\bdue\b|deliver|ship|dispatch|order\s*date|po\s*date|valid|expir", re.I)


def find_invoice_date(lines: list[str]) -> dt.date | None:
    for i, line in enumerate(lines):
        if _NOT_INV_DATE.search(line) and not re.search(r"invoice\s*date", line, re.I):
            continue
        m = _INV_DATE_LABEL.search(line)
        if not m:
            continue
        ds = find_dates(line[m.end():])
        if ds:
            return ds[0]
        if i + 1 < len(lines):
            ds = find_dates(lines[i + 1])
            if ds and not _NOT_INV_DATE.search(lines[i + 1]):
                return ds[0]
    for line in lines:                       # fallback: first date not marked due/delivery
        if _NOT_INV_DATE.search(line):
            continue
        ds = find_dates(line)
        if ds:
            return ds[0]
    return None


# ---------------------------------------------------------------- vendor
_VENDOR_LABEL = re.compile(
    r"(?:from|vendor|supplier|sold\s*by|billed\s*by|seller)\s*[:\-]\s*(.+?)"
    r"(?=\s+(?:bill(?:ed)?\s*to|ship(?:ped)?\s*to|buyer|customer)\s*[:\-]|\s{3,}|$)", re.I)
_COMPANY = re.compile(
    r"\b(pvt\.?\s*ltd\.?|private\s+limited|limited|ltd\.?|llp|inc\.?|corp\.?|co\.|company|enterprises?|"
    r"traders?|industries|supplies|solutions|services|associates|stores?|stationers?|agency|systems|"
    r"technologies|distributors?|packaging|&\s*sons)\b", re.I)
_BUYER_LINE = re.compile(r"bill(?:ed)?\s*to|ship(?:ped)?\s*to|buyer|customer|consignee", re.I)
_TITLE_LINE = re.compile(r"invoice|bill\b|receipt|original|duplicate|page\s*\d|gstin|tax\b|^\W*$", re.I)


_ABBREV = {"inc", "ltd", "co", "corp", "pvt", "llc", "bros"}


def _clean_vendor(s: str) -> str | None:
    s = re.sub(r"\s+", " ", s).strip(" \t:-|,")
    if s.endswith(".") and s.rstrip(".").split(" ")[-1].lower() not in _ABBREV:
        s = s.rstrip(".")                      # keep the dot in "Inc." / "Ltd." but drop sentence dots
    return s if len(re.findall(r"[A-Za-z]", s)) >= 3 else None


def find_vendor(lines: list[str]) -> str | None:
    for line in lines[:25]:
        if m := _VENDOR_LABEL.search(line):
            if v := _clean_vendor(m.group(1)):
                return v
    head = [l for l in lines[:12] if l.strip()]
    for line in head:
        if _BUYER_LINE.search(line):
            continue
        if _COMPANY.search(line) and not re.search(r"\d{4,}", line):
            return _clean_vendor(line)
    for line in head:
        if not _TITLE_LINE.search(line) and not _BUYER_LINE.search(line):
            return _clean_vendor(line)
    return None


# ---------------------------------------------------------------- entry point
def parse_invoice_text(text: str) -> dict:
    text = text.replace("\u00a0", " ")
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    return {
        "vendor_name": find_vendor(lines),
        "invoice_date": find_invoice_date(lines),
        "total_amount": find_total(lines),
        "tax_amount": find_tax(lines),
        "subtotal": find_subtotal(lines),
        "currency": detect_currency(text),
    }
