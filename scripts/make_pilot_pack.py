"""Build docs/Pilot_Pack.pdf (exactly two pages).   python -m scripts.make_pilot_pack"""
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parent.parent / "docs" / "Pilot_Pack.pdf"
W, H = A4
M = 38
INK, GREY = HexColor("#1f1d24"), HexColor("#6b6874")
PINK, GREEN, AMBER, RED, BLUE = (HexColor(x) for x in ("#b0176d", "#dff3e6", "#fff0c2", "#fde0e0", "#e6e9ff"))
GREEN_D, AMBER_D, RED_D = HexColor("#1d7a43"), HexColor("#9a6700"), HexColor("#b42318")


def wrap(text, font, size, width):
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            t = (cur + " " + word).strip()
            if stringWidth(t, font, size) <= width:
                cur = t
            else:
                lines.append(cur); cur = word
        lines.append(cur)
    return lines


def text(c, x, y, s, size=8.5, font="Helvetica", width=None, color=INK, lead=None):
    """Draw wrapped text with its first baseline at y; return y of the next free line."""
    c.setFillColor(color); c.setFont(font, size)
    lead = lead or size * 1.28
    for line in (wrap(s, font, size, width) if width else [s]):
        c.drawString(x, y, line); y -= lead
    return y


def box(c, x, ytop, w, h, fill, title=None, body="", tsize=9, bsize=8, stroke=INK, tcolor=INK):
    c.setFillColor(fill); c.setStrokeColor(stroke); c.setLineWidth(0.8)
    c.roundRect(x, ytop - h, w, h, 5, fill=1, stroke=1)
    y = ytop - 13
    if title:
        y = text(c, x + 7, y, title, tsize, "Helvetica-Bold", w - 14, tcolor)
    if body:
        text(c, x + 7, y - 1, body, bsize, "Helvetica", w - 14)


def arrow(c, x1, y1, x2, y2, color=INK):
    import math
    c.setStrokeColor(color); c.setFillColor(color); c.setLineWidth(1.2)
    c.line(x1, y1, x2, y2)
    a = math.atan2(y2 - y1, x2 - x1); s = 5
    p = c.beginPath(); p.moveTo(x2, y2)
    p.lineTo(x2 - s * math.cos(a - .45), y2 - s * math.sin(a - .45))
    p.lineTo(x2 - s * math.cos(a + .45), y2 - s * math.sin(a + .45)); p.close()
    c.drawPath(p, fill=1, stroke=0)


def header(c, title, sub, page):
    c.setFillColor(INK); c.rect(0, H - 54, W, 54, fill=1, stroke=0)
    text(c, M, H - 29, title, 17, "Helvetica-Bold", color=white)
    text(c, M, H - 44, sub, 8, color=HexColor("#cfcad8"))
    text(c, W - M - 30, H - 29, f"{page} / 2", 9, "Helvetica-Bold", color=white)


def label(c, y, s):
    text(c, M, y, s.upper(), 8.5, "Helvetica-Bold", color=PINK)
    return y - 6


def page1(c):
    header(c, "Pilot Pack: Invoice Extractor Agent",
           "Mock firm: Northwind Accounting LLP   |   FDE assignment, Option 3   |   all data is mock", 1)
    y = label(c, H - 76, "Workflow before (today)")
    bw, gap, bh = 118, 14, 74
    before = [("1  Invoice arrives", "Vendor sends a PDF or a photo by email / WhatsApp."),
              ("2  Junior staff types it", "Opens the file and copies vendor, date, total and tax into Tally or Excel."),
              ("3  PDF is filed", "No check on what was typed. Every invoice is handled by hand."),
              ("4  Mistakes surface late", "A mistyped total is found only when the vendor follows up.")]
    for i, (t, b) in enumerate(before):
        x = M + i * (bw + gap)
        box(c, x, y, bw, bh, RED if i == 3 else HexColor("#f4f2f7"), t, b)
        if i < 3:
            arrow(c, x + bw + 1, y - bh / 2, x + bw + gap - 1, y - bh / 2)
    y -= bh + 16

    y = label(c, y, "Workflow after (this build)")
    after = [("1  Upload", "Staff or an email rule POSTs the file to /invoices (PDF, PNG, JPEG)."),
             ("2  Extract", "Text layer, or OCR for scans, then rules. Returns JSON: vendor, date, total, tax."),
             ("3  Check rules", "Total null? Date in future? Plus guardrails (below). Every outcome saved in SQL."),
             ("4  Route", "Pass: PROCESSED, nobody touches it.\nFail: NEEDS_HUMAN_REVIEW with the reason.")]
    for i, (t, b) in enumerate(after):
        x = M + i * (bw + gap)
        box(c, x, y, bw, bh, BLUE, t, b)
        if i < 3:
            arrow(c, x + bw + 1, y - bh / 2, x + bw + gap - 1, y - bh / 2)
    y -= bh + 28
    ow = (W - 2 * M - 14) / 2
    box(c, M, y, ow, 52, GREEN, "PROCESSED  (green)", "Saved with all four fields. Staff do nothing except the daily spot check.", stroke=GREEN_D, tcolor=GREEN_D)
    box(c, M + ow + 14, y, ow, 52, AMBER, "NEEDS_HUMAN_REVIEW  (amber)",
        "Reason shown in the review queue. Staff fix the field, the rules re-run, status becomes RESOLVED and an audit row is kept.",
        stroke=AMBER_D, tcolor=AMBER_D)
    bx = M + 3 * (bw + gap) + bw / 2                  # elbow connector from box 4 down to both outcomes
    c.setStrokeColor(INK); c.setLineWidth(1.2)
    c.line(bx, y + 28, bx, y + 14); c.line(M + ow / 2, y + 14, bx, y + 14)
    arrow(c, M + ow / 2, y + 14, M + ow / 2, y + 1, GREEN_D)
    arrow(c, M + ow + 14 + ow / 2, y + 14, M + ow + 14 + ow / 2, y + 1, AMBER_D)
    c.setFillColor(GREEN_D); c.setFont("Helvetica-Bold", 7.5); c.drawString(M + ow / 2 + 6, y + 17, "rules pass")
    c.setFillColor(AMBER_D); c.drawString(M + ow + 14 + ow / 2 + 6, y + 17, "a rule fails")
    y -= 52 + 16

    y = label(c, y, "Review rules")
    y = text(c, M, y - 6, "Required by the brief:  total amount is null   |   invoice date is in the future.", 8.5, "Helvetica-Bold", W - 2 * M)
    y = text(c, M, y - 2, "Guardrails I added (a wrong number that looks fine is worse than a blank, so these also send an invoice to a person): "
             "date or vendor unreadable, total zero or negative, tax larger than total, empty file, and subtotal + tax does not equal total "
             "(catches a single misread digit; a low-resolution scan read $2,592.00 as $2,692.00 in my stress test).", 8.2, width=W - 2 * M)
    y -= 10

    y = label(c, y, "Pilot metric  (100-invoice pilot, 30 days)")
    cols = [M, M + 108, M + 300, M + 410]          # x of each column
    widths = [100, 184, 104, 105]
    rows = [("Metric", "Definition", "Baseline", "30-day target"),
            ("Human-review share\n(primary metric)", "Invoices with status NEEDS_HUMAN_REVIEW divided by all invoices uploaded. SQL: sql/pilot_metrics.sql.",
             "100%. Every invoice is typed by hand today (from the brief).", "Under 5%"),
            ("Accuracy\n(quality gate)", "Staff verify every one of the 100. Accuracy = auto-processed invoices where all four fields match the verified values, divided by auto-processed invoices.",
             "ASSUMED 96% for hand typing. Measure it in week 0 by re-checking 100 past invoices.", "Over 95%, and no worse than the measured baseline")]
    top = y - 2
    for ri, r in enumerate(rows):
        hts = [len(wrap(cell, "Helvetica-Bold" if ri == 0 or ci == 0 else "Helvetica", 7.8, widths[ci])) for ci, cell in enumerate(r)]
        rh = max(hts) * 10 + 8
        c.setFillColor(INK if ri == 0 else (HexColor("#faf8fc") if ri % 2 else white))
        c.setStrokeColor(HexColor("#d9d5e0")); c.rect(M, top - rh, W - 2 * M, rh, fill=1, stroke=1)
        for ci, cell in enumerate(r):
            col = white if ri == 0 else (AMBER_D if (ri == 2 and ci == 2) else INK)
            font = "Helvetica-Bold" if ri == 0 or ci == 0 else "Helvetica"
            text(c, cols[ci] + 4, top - 11, cell, 7.8, font, widths[ci] - 4, col, 10)
        top -= rh
    y = top - 14
    y = text(c, M, y, "A baseline marked ASSUMED is my estimate, not a measurement. Targets are goals, not results.", 7.8, "Helvetica-Oblique", W - 2 * M, GREY)
    y -= 6

    y = label(c, y, "What the five mock invoices showed")
    text(c, M, y - 6,
         "3 processed automatically (a clean PDF, a messy two-column PDF with Indian digit grouping, a noisy scanned image) and 2 flagged: "
         "missing total, and a date typed as 2031. Extracted values match a ground-truth file; 59 automated tests pass. "
         "The 40% flag rate is by design (two of the five were built to trigger the rules). It is not a forecast for real invoices. "
         "Unverified: the optional Claude vision extractor was tested with a mocked API only, not live.",
         8.2, width=W - 2 * M)


def page2(c):
    header(c, "Frontline guide: the invoice review queue",
           "For the person doing the job. Keep it next to your screen.", 2)
    y = label(c, H - 76, "Two kinds of invoice")
    ow = (W - 2 * M - 14) / 2
    box(c, M, y, ow, 66, GREEN, "PROCESSED (green): leave it",
        "The system read all four fields and nothing looked wrong. The numbers are already saved. You do not type anything.",
        tsize=10, bsize=9.2, stroke=GREEN_D, tcolor=GREEN_D)
    box(c, M + ow + 14, y, ow, 66, AMBER, "NEEDS_HUMAN_REVIEW (amber): your job",
        "Something was missing or looked wrong. It sits in your review queue with the reason written next to it.",
        tsize=10, bsize=9.2, stroke=AMBER_D, tcolor=AMBER_D)
    y -= 66 + 18

    y = label(c, y, "Working an amber invoice: 4 steps")
    steps = ["Open the review queue and take the oldest invoice. Read the reason and 'what to do'.",
             "Open the original PDF or photo. Find the field named in the reason. Read it off the page. Never guess, never work it out from other lines.",
             "Type the fix in the fix form, add your name and a short note (for example 'total from page 2').",
             "Press resolve. If the system refuses (for example the date is still in the future), the invoice stays in your queue. Re-read the page or hand it on."]
    y -= 12
    for i, s in enumerate(steps, 1):
        c.setFillColor(PINK); c.circle(M + 7, y + 3, 7.5, fill=1, stroke=0)
        text(c, M + 4.5, y, str(i), 9, "Helvetica-Bold", color=white)
        y = text(c, M + 22, y, s, 9.6, width=W - 2 * M - 24) - 6
    y -= 6

    y = label(c, y, "What each reason means")
    cw = [118, 150, W - 2 * M - 268]
    rows = [("Reason on screen", "What it means", "What you do"),
            ("TOTAL_MISSING", "The total could not be read (smudged, cut off, or no total line).", "Find 'Grand Total' or 'Amount Due' on the PDF and type it. If the PDF has no total at all, hand it on."),
            ("DATE_IN_FUTURE", "The date is later than today.", "Check the printed year. Often a typo. Remember 05/11/2026 is 5 November. Type the right date. If the PDF really says a future date, hand it on; do not change it."),
            ("DATE_MISSING", "No invoice date could be read.", "Type the invoice date. Not the due date, not the delivery date."),
            ("VENDOR_MISSING", "The seller name could not be read.", "Type the seller exactly as printed at the top. Not the 'Bill To' company."),
            ("TOTALS_DONT_ADD_UP", "Subtotal plus tax does not equal the total, so one number may be misread.", "Compare the three numbers on the PDF with the screen. Fix the one that differs. If the PDF itself has a discount or freight line, type the total as printed."),
            ("TOTAL_NOT_POSITIVE", "Total is zero or negative. Probably a credit note.", "Do not type anything. Hand it to a senior accountant."),
            ("TAX_EXCEEDS_TOTAL", "Tax is bigger than the total.", "Re-read both numbers on the PDF and fix the wrong one."),
            ("EXTRACTION_EMPTY", "The file is blank or unreadable.", "Ask the vendor to send it again.")]
    top = y - 2
    for ri, r in enumerate(rows):
        hts = [len(wrap(cell, "Helvetica-Bold" if ri == 0 or ci == 0 else "Helvetica", 8.6, cw[ci] - 8)) for ci, cell in enumerate(r)]
        rh = max(hts) * 10.6 + 9
        c.setFillColor(INK if ri == 0 else (HexColor("#faf8fc") if ri % 2 else white))
        c.setStrokeColor(HexColor("#d9d5e0")); c.rect(M, top - rh, W - 2 * M, rh, fill=1, stroke=1)
        x = M
        for ci, cell in enumerate(r):
            font = "Helvetica-Bold" if ri == 0 or ci == 0 else "Helvetica"
            text(c, x + 4, top - 12, cell, 8.6, font, cw[ci] - 8, white if ri == 0 else INK, 10.6)
            x += cw[ci]
        top -= rh
    y = top - 14

    y = label(c, y, "Hand it to a person when")
    rh = 98
    y -= 8
    box(c, M, y, W - 2 * M, rh, RED, None, "", stroke=RED_D)
    items = ["You cannot find the value on the PDF, or the PDF looks altered or contradicts itself.",
             "The reason is TOTAL_NOT_POSITIVE (credit note), or a date that really is in the future.",
             "The same vendor is flagged 3 times in one day. Tell the senior accountant: the reading rule probably needs changing.",
             "A green (PROCESSED) invoice looks wrong when you compare it with the PDF. Do not edit it. Report it straight away. This is the most important one."]
    yy = y - 14
    for it in items:
        text(c, M + 8, yy, "-", 9.2, "Helvetica-Bold", color=RED_D)
        yy = text(c, M + 18, yy, it, 9.2, width=W - 2 * M - 28) - 3
    y -= rh + 14

    y = label(c, y, "Every day, 5 minutes: spot check")
    text(c, M, y - 8, "Open 5 green invoices at random. For each, compare vendor, date, total and tax on the screen with the PDF. "
         "Record what you find. This is how we measure accuracy; it is not a test of you.", 9.6, width=W - 2 * M)


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    c = canvas.Canvas(str(OUT), pagesize=A4)
    c.setTitle("Pilot Pack: Invoice Extractor Agent"); c.setAuthor("Candidate")
    page1(c); c.showPage(); page2(c); c.showPage(); c.save()
    print("wrote", OUT)
