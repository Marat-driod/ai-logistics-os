from datetime import datetime
from sqlalchemy import String, Text, DateTime, Float, JSON, func
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base

class Shipment(Base):
    __tablename__ = "shipments"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), default="new")
    raw_text: Mapped[str] = mapped_column(Text)
    extracted: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
