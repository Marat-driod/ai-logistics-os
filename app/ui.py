import logging
import os
from fastapi import APIRouter, Depends, Request, Form, File, UploadFile, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.db import get_db
from app.models.shipment import Shipment
from app.models.audit import AuditLog
from app.services.extractor import extract
from app.services.validator import validate
from app.services.notifier import notify
from app.services.pdf_reader import extract_pdf_text

log = logging.getLogger("logistics.ui")
router = APIRouter(prefix="/ui")
templates = Jinja2Templates(directory="app/templates")

def audit(db: Session, sid: int, action: str, details: str = ""):
    db.add(AuditLog(shipment_id=sid, action=action, details=details))
    log.info("audit shipment=%s action=%s %s", sid, action, details)

def get_shipment(db: Session, sid: int) -> Shipment:
    s = db.get(Shipment, sid)
    if not s:
        raise HTTPException(404, "shipment not found")
    return s

def card(request: Request, db: Session, s: Shipment):
    logs = db.query(AuditLog).filter(AuditLog.shipment_id == s.id).order_by(AuditLog.id.desc()).all()
    return templates.TemplateResponse(request, "_card.html", {"s": s, "logs": logs, "blockers": blockers(s)})

@router.get("")
def index(request: Request, db: Session = Depends(get_db)):
    rows = db.query(Shipment).order_by(Shipment.id.desc()).all()
    return templates.TemplateResponse(request, "index.html", {"rows": rows})

@router.get("/rows")
def rows(request: Request, db: Session = Depends(get_db)):
    rows = db.query(Shipment).order_by(Shipment.id.desc()).all()
    return templates.TemplateResponse(request, "_rows.html", {"rows": rows})

@router.post("/shipments")
async def create(
    source: str = Form(...),
    raw_text: str = Form(""),
    file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    data = None
    name = ""
    if file is not None and file.filename:
        name = file.filename
        data = await file.read()
        try:
            pdf_text = extract_pdf_text(data)
        except ValueError as e:
            log.warning("pdf rejected file=%s: %s", name, e)
            raise HTTPException(400, f"PDF не принят: {e}")
        raw_text = (raw_text + "\n" + pdf_text).strip()
        source = "pdf"
    if not raw_text.strip():
        raise HTTPException(400, "Нужен текст заявки или PDF-файл")
    s = Shipment(source=source, raw_text=raw_text)
    db.add(s)
    db.flush()
    if data is not None:
        os.makedirs("data/uploads", exist_ok=True)
        with open(f"data/uploads/{s.id}.pdf", "wb") as f:
            f.write(data)
    audit(db, s.id, "created", f"{source} {name}".strip())
    db.commit()
    return RedirectResponse("/ui", status_code=303)

@router.get("/shipments/{sid}")
def detail(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_shipment(db, sid)
    logs = db.query(AuditLog).filter(AuditLog.shipment_id == sid).order_by(AuditLog.id.desc()).all()
    return templates.TemplateResponse(request, "detail.html", {"s": s, "logs": logs, "blockers": blockers(s)})

@router.post("/shipments/{sid}/extract")
def run_extract(sid: int, request: Request, db: Session = Depends(get_db)):
    s = get_shipment(db, sid)
    try:
        res = extract(s.raw_text)
        issues = validate(res["data"])
        s.extracted = res["data"]
        s.confidence = round(max(0.0, 1 - len(issues) / 5), 2)
        s.status = "needs_review" if issues else "validated"
        s.error = "; ".join(issues) or None
        audit(db, sid, "extracted", f"status={s.status} confidence={s.confidence}")
    except Exception as e:
        s.status = "exception"
        s.error = str(e)
        audit(db, sid, "extract_failed", str(e))
    db.commit()
    notify(s)
    return card(request, db, s)

CRITICAL = ("cargo", "origin", "destination", "weight_kg")

def blockers(s: Shipment) -> list[str]:
    d = s.extracted or {}
    return [k for k in CRITICAL if not d.get(k)]

def decide(sid: int, request: Request, db: Session, new_status: str, comment: str = ""):
    s = get_shipment(db, sid)
    if s.status not in ("needs_review", "validated"):
        raise HTTPException(400, "в этом статусе решение недоступно")
    if new_status == "confirmed":
        bl = blockers(s)
        if bl:
            raise HTTPException(400, "нельзя подтвердить, не хватает: " + ", ".join(bl))
        if s.status == "needs_review" and not comment.strip():
            raise HTTPException(400, "для заявки с замечаниями нужен комментарий")
    old = s.status
    s.status = new_status
    audit(db, sid, new_status, f"было: {old}. {comment.strip()}")
    db.commit()
    return card(request, db, s)

@router.post("/shipments/{sid}/approve")
def approve(sid: int, request: Request, comment: str = Form(""), db: Session = Depends(get_db)):
    return decide(sid, request, db, "confirmed", comment)

@router.post("/shipments/{sid}/reject")
def reject(sid: int, request: Request, comment: str = Form(""), db: Session = Depends(get_db)):
    return decide(sid, request, db, "rejected", comment)

@router.post("/shipments/{sid}/clarify")
def clarify(sid: int, request: Request, comment: str = Form(""), db: Session = Depends(get_db)):
    return decide(sid, request, db, "clarification", comment)
