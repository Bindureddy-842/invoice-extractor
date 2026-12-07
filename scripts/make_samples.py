"""Generate the five mock invoices + samples/expected.json (the ground truth the tests check against).

All names, GSTINs and amounts are invented.  Run:  python -m scripts.make_samples
"""
import json
import random
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "samples"
W, H = A4


def put(c, x, y, text, size=10, bold=False, right=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    (c.drawRightString if right else c.drawString)(x, y, text)


def inv1_clean(path):
    c = canvas.Canvas(str(path), pagesize=A4)
    put(c, 40, H - 60, "Acme Industrial Supplies Pvt Ltd", 18, True)
    put(c, 40, H - 78, "Plot 14, Peenya Industrial Area, Bengaluru 560058")
    put(c, 40, H - 92, "GSTIN: 29ABCDE1234F1Z5")
    put(c, 40, H - 130, "TAX INVOICE", 14, True)
    put(c, 40, H - 150, "Invoice No: ACM/2026/0412")
    put(c, 40, H - 164, "Invoice Date: 12/11/2026")
    put(c, 40, H - 178, "Due Date: 27/11/2026")
    put(c, 40, H - 205, "Bill To: Northwind Accounting LLP")
    put(c, 40, H - 250, "Description", 10, True); put(c, 330, H - 250, "Qty", 10, True)
    put(c, 400, H - 250, "Rate", 10, True); put(c, 540, H - 250, "Amount", 10, True, True)
    rows = [("Hex bolts M8 (box of 100)", "10", "2,500.00", "25,000.00"),
            ("Steel hinges 4in", "50", "500.00", "25,000.00")]
    for i, (d, q, r, a) in enumerate(rows):
        y = H - 270 - 16 * i
        put(c, 40, y, d); put(c, 330, y, q); put(c, 400, y, r); put(c, 540, y, a, right=True)
    put(c, 400, H - 330, "Subtotal"); put(c, 540, H - 330, "50,000.00", right=True)
    put(c, 400, H - 346, "GST (18%)"); put(c, 540, H - 346, "9,000.00", right=True)
    put(c, 400, H - 366, "Grand Total", 11, True); put(c, 540, H - 366, "Rs. 59,000.00", 11, True, True)
    c.save()


def inv2_messy(path):
    """Two-column header, vendor only in a From: block, day-first date next to a due date,
    Indian digit grouping, CGST+SGST split, and distractor lines (Total Qty, Taxable Value)."""
    c = canvas.Canvas(str(path), pagesize=A4)
    put(c, 40, H - 60, "INVOICE", 16, True)
    put(c, 40, H - 100, "Bill To: Northwind Accounting LLP"); put(c, 320, H - 100, "From: Shree Ganesh Traders")
    put(c, 40, H - 114, "12 MG Road, Pune 411001");           put(c, 320, H - 114, "GSTIN 27AAKFS9876Q1ZP")
    put(c, 40, H - 128, "Inv # SGT-2209")
    put(c, 40, H - 160, "Invoice Date: 05-Nov-2026");        put(c, 320, H - 160, "Due Date: 20-Nov-2026")
    put(c, 40, H - 200, "Item", 10, True); put(c, 540, H - 200, "Amount", 10, True, True)
    for i, (d, a) in enumerate([("Copper wire 2.5mm x 90m coil", "60,000.00"), ("PVC conduit 25mm (lot)", "30,000.00")]):
        put(c, 40, H - 220 - 16 * i, d); put(c, 540, H - 220 - 16 * i, a, right=True)
    put(c, 40, H - 270, "Total Qty: 12")
    put(c, 300, H - 270, "Taxable Value");           put(c, 540, H - 270, "90,000.00", right=True)
    put(c, 300, H - 286, "CGST @ 9%");               put(c, 540, H - 286, "8,100.00", right=True)
    put(c, 300, H - 302, "SGST @ 9%");               put(c, 540, H - 302, "8,100.00", right=True)
    put(c, 300, H - 324, "Total Invoice Value (Rs.)", 11, True); put(c, 540, H - 324, "1,06,200.00", 11, True, True)
    put(c, 40, H - 350, "Amount in words: One Lakh Six Thousand Two Hundred Only")
    c.save()


def inv3_scanned(path):
    """A US-style invoice rendered to an image, rotated, noisy and blurred like a phone scan."""
    with tempfile.TemporaryDirectory() as d:
        pdf = Path(d) / "x.pdf"
        c = canvas.Canvas(str(pdf), pagesize=A4)
        put(c, 40, H - 60, "BrightEdge Office Solutions Inc.", 18, True)
        put(c, 40, H - 78, "88 Market Street, Austin TX 78701")
        put(c, 40, H - 120, "INVOICE", 14, True)
        put(c, 40, H - 140, "Invoice #: BE-77310")
        put(c, 40, H - 154, "Invoice Date: Nov 18, 2026")
        put(c, 40, H - 180, "Bill To: Northwind Accounting LLP")
        put(c, 40, H - 220, "Ergonomic chairs x4"); put(c, 540, H - 220, "$1,800.00", right=True)
        put(c, 40, H - 236, "Standing desk frames x2"); put(c, 540, H - 236, "$600.00", right=True)
        put(c, 380, H - 280, "Subtotal"); put(c, 540, H - 280, "$2,400.00", right=True)
        put(c, 380, H - 296, "Sales Tax (8%)"); put(c, 540, H - 296, "$192.00", right=True)
        put(c, 380, H - 316, "Total Due", 11, True); put(c, 540, H - 316, "$2,592.00", 11, True, True)
        c.save()
        subprocess.run(["pdftoppm", "-r", "170", "-png", "-singlefile", str(pdf), str(Path(d) / "pg")], check=True)
        img = Image.open(Path(d) / "pg.png").convert("L")
    img = img.rotate(1.2, expand=True, fillcolor=255).filter(ImageFilter.GaussianBlur(0.8))
    rnd = random.Random(7)
    px = img.load()
    for _ in range(img.width * img.height // 40):               # salt-and-pepper speckle
        x, y = rnd.randrange(img.width), rnd.randrange(img.height)
        px[x, y] = max(0, min(255, px[x, y] + rnd.randint(-70, 40)))
    img.save(path)


def inv4_missing_total(path):
    c = canvas.Canvas(str(path), pagesize=A4)
    put(c, 40, H - 60, "Kumar & Sons Stationers", 18, True)
    put(c, 40, H - 78, "Shop 3, Abids Road, Hyderabad 500001")
    put(c, 40, H - 120, "INVOICE", 14, True)
    put(c, 40, H - 140, "Invoice Date: 21/10/2026")
    put(c, 40, H - 166, "Bill To: Northwind Accounting LLP")
    put(c, 40, H - 210, "A4 paper reams x40"); put(c, 540, H - 210, "8,800.00", right=True)
    put(c, 40, H - 226, "File folders x200"); put(c, 540, H - 226, "3,600.00", right=True)
    put(c, 400, H - 270, "Subtotal"); put(c, 540, H - 270, "12,400.00", right=True)
    put(c, 400, H - 286, "GST (12%)"); put(c, 540, H - 286, "1,488.00", right=True)
    put(c, 400, H - 306, "Grand Total:", 11, True)
    c.setFillGray(0.55); c.rect(480, H - 312, 62, 14, fill=1, stroke=0)          # coffee-stain smudge
    c.setFillGray(0); put(c, 40, H - 360, "Authorised Signatory")
    c.save()


def inv5_future_date(path):
    c = canvas.Canvas(str(path), pagesize=A4)
    put(c, 40, H - 60, "Zenith Packaging Industries Pvt Ltd", 18, True)
    put(c, 40, H - 78, "GIDC Estate, Vapi, Gujarat 396195")
    put(c, 40, H - 120, "INVOICE", 14, True)
    put(c, 40, H - 140, "Invoice No: ZPI-5531")
    put(c, 40, H - 154, "Invoice Date: 15/03/2031")          # typo: 2031 instead of 2026
    put(c, 40, H - 180, "Bill To: Northwind Accounting LLP")
    put(c, 40, H - 220, "Corrugated cartons (lot of 500)"); put(c, 540, H - 220, "20,000.00", right=True)
    put(c, 380, H - 270, "Subtotal"); put(c, 540, H - 270, "20,000.00", right=True)
    put(c, 380, H - 286, "IGST (18%)"); put(c, 540, H - 286, "3,600.00", right=True)
    put(c, 380, H - 306, "Total Amount", 11, True); put(c, 540, H - 306, "Rs. 23,600.00", 11, True, True)
    c.save()


EXPECTED = {
    "inv_01_clean_acme.pdf": dict(vendor_name="Acme Industrial Supplies Pvt Ltd", invoice_date="2026-11-12",
                                  total_amount=59000.00, tax_amount=9000.00, status="PROCESSED", reasons=[]),
    "inv_02_messy_two_column_shree.pdf": dict(vendor_name="Shree Ganesh Traders", invoice_date="2026-11-05",
                                              total_amount=106200.00, tax_amount=16200.00, status="PROCESSED", reasons=[]),
    "inv_03_scanned_brightedge.png": dict(vendor_name="BrightEdge Office Solutions Inc.", invoice_date="2026-11-18",
                                          total_amount=2592.00, tax_amount=192.00, status="PROCESSED", reasons=[]),
    "inv_04_missing_total_kumar.pdf": dict(vendor_name="Kumar & Sons Stationers", invoice_date="2026-10-21",
                                           total_amount=None, tax_amount=1488.00, status="NEEDS_HUMAN_REVIEW",
                                           reasons=["TOTAL_MISSING"]),
    "inv_05_future_date_zenith.pdf": dict(vendor_name="Zenith Packaging Industries Pvt Ltd", invoice_date="2031-03-15",
                                          total_amount=23600.00, tax_amount=3600.00, status="NEEDS_HUMAN_REVIEW",
                                          reasons=["DATE_IN_FUTURE"]),
}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    inv1_clean(OUT / "inv_01_clean_acme.pdf")
    inv2_messy(OUT / "inv_02_messy_two_column_shree.pdf")
    inv3_scanned(OUT / "inv_03_scanned_brightedge.png")
    inv4_missing_total(OUT / "inv_04_missing_total_kumar.pdf")
    inv5_future_date(OUT / "inv_05_future_date_zenith.pdf")
    (OUT / "expected.json").write_text(json.dumps(EXPECTED, indent=2))
    print("wrote", len(EXPECTED), "samples to", OUT)
