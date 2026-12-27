import logging
from fastapi import FastAPI, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.db import Base, engine, get_db
from app.models.shipment import Shipment

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("logistics")

Base.metadata.create_all(engine)
app = FastAPI(title="AI Logistics OS")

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
