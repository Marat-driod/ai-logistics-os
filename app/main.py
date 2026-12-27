import logging
from fastapi import FastAPI, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.db import Base, engine, get_db
from fastapi import HTTPException
from app.models.shipment import Shipment
from app.models.audit import AuditLog
from app.ui import router as ui_router
from fastapi.responses import RedirectResponse
from app.services.extractor import extract
from app.services.validator import validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("logistics")

Base.metadata.create_all(engine)
app = FastAPI(title="AI Logistics OS")
app.include_router(ui_router)

from app.services import telegram_intake
telegram_intake.start()

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/ui")

class ShipmentIn(BaseModel):
    source: str
    raw_text: str

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/shipments")
def create_shipment(data: ShipmentIn, db: Session = Depends(get_db)):
    s = Shipment(source=data.source, raw_text=data.raw_text)
    db.add(s)
    db.commit()
    db.refresh(s)
    log.info("shipment created id=%s source=%s", s.id, s.source)
    return {"id": s.id, "status": s.status}

@app.get("/shipments")
def list_shipments(db: Session = Depends(get_db)):
    rows = db.query(Shipment).order_by(Shipment.id.desc()).all()
    return [{"id": r.id, "source": r.source, "status": r.status} for r in rows]


@app.post("/shipments/{shipment_id}/extract")
def extract_shipment(shipment_id: int, db: Session = Depends(get_db)):
    s = db.get(Shipment, shipment_id)
    if not s:
        raise HTTPException(404, "shipment not found")
    try:
        res = extract(s.raw_text)
        s.extracted = res["data"]
        issues = validate(res["data"])
        s.confidence = round(max(0.0, 1 - len(issues) / 5), 2)
        s.status = "needs_review" if issues else "validated"
        s.error = "; ".join(issues) or None
    except Exception as e:
        s.status = "exception"
        s.error = str(e)
        log.error("shipment %s extraction error: %s", s.id, e)
    db.commit()
    return {"id": s.id, "status": s.status, "confidence": s.confidence, "extracted": s.extracted, "error": s.error}
