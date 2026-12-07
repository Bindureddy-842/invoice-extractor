"""Start the real API, upload the 5 samples, resolve one flagged invoice, print the SQL proof.

    python -m scripts.demo
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx

from scripts.run_sql import render, run_file

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "demo.db"
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"


def main():
    DB.unlink(missing_ok=True)
    env = {**os.environ, "INVOICE_DB": str(DB)}
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"],
                           cwd=ROOT, env=env)
    try:
        for _ in range(50):
            try:
                if httpx.get(f"{BASE}/health").status_code == 200:
                    break
            except httpx.TransportError:
                time.sleep(0.2)
        print("== 1. Upload five invoices to POST /invoices ==")
        for p in sorted((ROOT / "samples").glob("inv_*")):
            r = httpx.post(f"{BASE}/invoices", files={"file": (p.name, p.read_bytes())}, timeout=120).json()
            e = r["extracted"]
            why = ",".join(x["code"] for x in r["review_reasons"]) or "-"
            print(f"{p.name:36} {r['status']:19} {e['vendor_name']!s:38} {e['invoice_date']} "
                  f"total={e['total_amount']} tax={e['tax_amount']} reason={why}")

        print("\n== 2. What staff see: GET /review-queue ==")
        for q in httpx.get(f"{BASE}/review-queue").json():
            print(f"#{q['invoice_id']} {q['file_name']}: {q['reason_code']} -> {q['what_to_do']}")

        print("\n== 3. Staff fix the missing total: POST /invoices/{id}/resolve ==")
        iid = next(q["invoice_id"] for q in httpx.get(f"{BASE}/review-queue").json() if q["reason_code"] == "TOTAL_MISSING")
        r = httpx.post(f"{BASE}/invoices/{iid}/resolve",
                       json={"reviewer": "Priya", "total_amount": "13888.00", "note": "total confirmed from vendor email"})
        print(r.status_code, r.json()["status"])
        r = httpx.post(f"{BASE}/invoices/{iid + 1}/resolve", json={"reviewer": "Priya", "invoice_date": "2031-03-16"})
        print("future date typed again ->", r.status_code, r.json()["detail"]["reasons"][0]["code"], "(stays in the queue)")
    finally:
        srv.terminate()
        srv.wait()

    import sqlite3
    print("\n== 4. SQL proof ==")
    conn = sqlite3.connect(DB)
    for cols, rows in run_file(conn, ROOT / "sql" / "reports.sql"):
        print(render(cols, rows), "\n")


if __name__ == "__main__":
    main()
