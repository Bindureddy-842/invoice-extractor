"""Two interchangeable extractors: local OCR/rules (default) and Claude vision (optional)."""
from __future__ import annotations

import base64
import datetime as dt
import json
import logging
import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import httpx

from .parse import parse_invoice_text
from .textract import extract_text

log = logging.getLogger("invoice")


@dataclass
class Extracted:
    vendor_name: str | None
    invoice_date: dt.date | None
    total_amount: Decimal | None
    tax_amount: Decimal | None
    currency: str | None
    method: str
    text_len: int = 999
    subtotal: Decimal | None = None      # only the OCR path reads it; used for the arithmetic cross-check


class OcrExtractor:
    """pdfplumber text layer, Tesseract OCR for images/scans, then rule-based parsing."""

    def extract(self, data: bytes, kind: str) -> Extracted:
        text, method = extract_text(data, kind)
        f = parse_invoice_text(text)
        return Extracted(f["vendor_name"], f["invoice_date"], f["total_amount"], f["tax_amount"],
                         f["currency"], method, len(text.strip()), f["subtotal"])


_PROMPT = (
    "Extract fields from this invoice. Reply with ONLY a JSON object with keys: "
    '"vendor_name" (the seller issuing the invoice, not the buyer), '
    '"invoice_date" (YYYY-MM-DD; numeric dates are day-first), '
    '"total_amount" (final amount payable, number), "tax_amount" (total tax, number), '
    '"currency" (ISO code). Use null for anything not clearly visible. '
    "Never calculate or guess a value that is not printed on the invoice."
)


def _num(v) -> Decimal | None:
    if v is None or isinstance(v, bool):
        return None
    try:
        d = Decimal(str(v).replace(",", "").strip())
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def parse_claude_json(text: str) -> dict:
    """Model output is untrusted: strip fences, parse, and coerce every field defensively."""
    m = re.search(r"\{.*\}", text, re.S)
    raw = json.loads(m.group(0)) if m else {}
    try:
        d = dt.date.fromisoformat(str(raw.get("invoice_date")))
    except (TypeError, ValueError):
        d = None
    vendor = raw.get("vendor_name")
    return {
        "vendor_name": vendor.strip() if isinstance(vendor, str) and vendor.strip() else None,
        "invoice_date": d,
        "total_amount": _num(raw.get("total_amount")),
        "tax_amount": _num(raw.get("tax_amount")),
        "currency": raw.get("currency") if isinstance(raw.get("currency"), str) else None,
    }


class ClaudeVisionExtractor:
    """Sends the file to the Anthropic Messages API. Needs ANTHROPIC_API_KEY."""

    def __init__(self, api_key: str | None = None, model: str | None = None,
                 client: httpx.Client | None = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.model = model or os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
        self.client = client or httpx.Client(timeout=60)

    def extract(self, data: bytes, kind: str) -> Extracted:
        media = {"pdf": "application/pdf", "png": "image/png", "jpeg": "image/jpeg"}[kind]
        block_type = "document" if kind == "pdf" else "image"
        body = {
            "model": self.model, "max_tokens": 500,
            "messages": [{"role": "user", "content": [
                {"type": block_type, "source": {"type": "base64", "media_type": media,
                                                "data": base64.b64encode(data).decode()}},
                {"type": "text", "text": _PROMPT}]}],
        }
        r = self.client.post("https://api.anthropic.com/v1/messages", json=body, headers={
            "x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        r.raise_for_status()
        text = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        f = parse_claude_json(text)
        return Extracted(f["vendor_name"], f["invoice_date"], f["total_amount"], f["tax_amount"],
                         f["currency"], "claude_vision", len(text))


class FallbackExtractor:
    """Try the vision model; if the API call fails, fall back to OCR and say so in the log."""

    def __init__(self, primary, fallback):
        self.primary, self.fallback = primary, fallback

    def extract(self, data: bytes, kind: str) -> Extracted:
        try:
            return self.primary.extract(data, kind)
        except Exception as exc:  # network, auth, bad JSON ...
            log.warning("vision extractor failed (%s); falling back to OCR", exc)
            return self.fallback.extract(data, kind)


def build_extractor():
    mode = os.environ.get("EXTRACTOR", "ocr").lower()
    if mode == "claude":
        return FallbackExtractor(ClaudeVisionExtractor(), OcrExtractor())
    return OcrExtractor()
