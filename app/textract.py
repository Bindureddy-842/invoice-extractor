"""Get text out of an uploaded file: PDF text layer first, OCR when there is none."""
from __future__ import annotations

import io
import subprocess
import tempfile
from pathlib import Path

import pdfplumber
from PIL import Image, ImageOps


class UnsupportedFile(ValueError):
    pass


def sniff(data: bytes) -> str:
    """Decide the file type from its first bytes, never from the file name."""
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    raise UnsupportedFile("Only PDF, PNG or JPEG files are accepted")


def _ocr_image(img: Image.Image) -> str:
    img = ImageOps.autocontrast(ImageOps.grayscale(img))
    if img.width < 1600:                       # tesseract likes ~300 dpi
        scale = 1600 / img.width
        img = img.resize((1600, int(img.height * scale)), Image.LANCZOS)
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.png"
        img.save(p)
        r = subprocess.run(["tesseract", str(p), "stdout", "--psm", "6", "-l", "eng"],
                           capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        raise RuntimeError(f"tesseract failed: {r.stderr.strip()[:200]}")
    return r.stdout


def extract_text(data: bytes, kind: str) -> tuple[str, str]:
    """Return (text, method) where method is 'pdf_text' or 'ocr'."""
    if kind == "pdf":
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
        if len(text.strip()) >= 30:
            return text, "pdf_text"
        with tempfile.TemporaryDirectory() as d:        # scanned PDF: rasterise then OCR
            src = Path(d) / "in.pdf"
            src.write_bytes(data)
            subprocess.run(["pdftoppm", "-r", "300", "-png", "-l", "3", str(src), str(Path(d) / "pg")],
                           check=True, capture_output=True, timeout=120)
            pages = sorted(Path(d).glob("pg*.png"))
            return "\n".join(_ocr_image(Image.open(p)) for p in pages), "ocr"
    return _ocr_image(Image.open(io.BytesIO(data))), "ocr"
