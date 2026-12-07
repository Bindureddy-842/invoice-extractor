from __future__ import annotations

import datetime as dt
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from . import service
from .db import connect, init_db
from .extractors import build_extractor
from .textract import UnsupportedFile


def get_conn():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


def get_extractor():
    return build_extractor()


def get_today() -> dt.date:
    return dt.date.today()


@asynccontextmanager
async def lifespan(_: FastAPI):
    c = connect()
    init_db(c)
    c.close()
    yield


app = FastAPI(title="Invoice extractor agent", lifespan=lifespan)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/invoices", status_code=201)
def upload_invoice(file: UploadFile = File(...), conn=Depends(get_conn),
                   extractor=Depends(get_extractor), today=Depends(get_today)):
    data = file.file.read(service.MAX_BYTES + 1)
    try:
        out = service.process_upload(conn, file.filename or "upload", data, extractor, today)
    except UnsupportedFile as e:
        raise HTTPException(415, str(e))
    except ValueError as e:
        raise HTTPException(413, str(e))
    return out


@app.get("/invoices")
def list_invoices(status: Optional[str] = Query(None, pattern="^(PROCESSED|NEEDS_HUMAN_REVIEW|RESOLVED)$"),
                  conn=Depends(get_conn)):
    q, args = "SELECT invoice_id FROM invoices", ()
    if status:
        q, args = q + " WHERE status=?", (status,)
    return [service.get_invoice(conn, r["invoice_id"]) for r in conn.execute(q + " ORDER BY invoice_id", args)]


@app.get("/review-queue")
def review_queue(conn=Depends(get_conn)):
    return [dict(r) for r in conn.execute("SELECT * FROM v_review_queue ORDER BY invoice_id")]


@app.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: int, conn=Depends(get_conn)):
    inv = service.get_invoice(conn, invoice_id)
    if inv is None:
        raise HTTPException(404, "No such invoice")
    return inv


class Resolution(BaseModel):
    reviewer: str = Field(min_length=1, max_length=80)
    vendor_name: Optional[str] = Field(None, min_length=1, max_length=200)
    invoice_date: Optional[dt.date] = None
    total_amount: Optional[Decimal] = Field(None, ge=0)
    tax_amount: Optional[Decimal] = Field(None, ge=0)
    note: Optional[str] = Field(None, max_length=500)


@app.post("/invoices/{invoice_id}/resolve")
def resolve_invoice(invoice_id: int, body: Resolution, conn=Depends(get_conn), today=Depends(get_today)):
    try:
        return service.resolve(conn, invoice_id, body.reviewer, vendor_name=body.vendor_name,
                               invoice_date=body.invoice_date, total_amount=body.total_amount,
                               tax_amount=body.tax_amount, note=body.note, today=today)
    except KeyError:
        raise HTTPException(404, "No such invoice")
    except service.NotInReview as e:
        raise HTTPException(409, f"Invoice is {e}, not NEEDS_HUMAN_REVIEW")
    except service.StillInvalid as e:
        raise HTTPException(422, {"message": "Corrected values still fail the rules",
                                  "reasons": [{"code": r.code, "detail": r.detail} for r in e.reasons]})
