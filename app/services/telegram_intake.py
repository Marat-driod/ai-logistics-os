import os
import time
import logging
import threading
import httpx
from app.db import SessionLocal
from app.models.shipment import Shipment
from app.models.audit import AuditLog
from app.services.extractor import extract
from app.services.validator import validate

log = logging.getLogger("logistics.telegram")

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ALLOWED_CHAT = str(os.environ.get("TELEGRAM_CHAT_ID", ""))
APP_URL = os.environ.get("APP_URL", "")
API = f"https://api.telegram.org/bot{TOKEN}"


def send(chat_id, text):
    try:
        httpx.post(f"{API}/sendMessage", json={"chat_id": chat_id, "text": text}, timeout=10)
    except Exception as e:
        log.warning("telegram send failed: %s", e)


def handle(chat_id, text):
    db = SessionLocal()
    try:
        s = Shipment(source="telegram", raw_text=text)
        db.add(s)
        db.flush()
        db.add(AuditLog(shipment_id=s.id, action="created", details="telegram bot"))
        db.commit()
        send(chat_id, f"Заявка #{s.id} принята, обрабатываю…")
        try:
            res = extract(text)
            issues = validate(res["data"])
            s.extracted = res["data"]
            s.confidence = round(max(0.0, 1 - len(issues) / 5), 2)
            s.status = "needs_review" if issues else "validated"
            s.error = "; ".join(issues) or None
            db.add(AuditLog(shipment_id=s.id, action="extracted",
                            details=f"status={s.status} confidence={s.confidence} (telegram)"))
        except Exception as e:
            s.status = "exception"
            s.error = str(e)
            db.add(AuditLog(shipment_id=s.id, action="extract_failed", details=str(e)))
        db.commit()
        msg = f"Заявка #{s.id}: {s.status}, уверенность {s.confidence}"
        if s.error:
            msg += f"\n{s.error}"
        send(chat_id, f"{msg}\n{APP_URL}/ui/shipments/{s.id}")
        log.info("telegram shipment created id=%s status=%s", s.id, s.status)
    except Exception as e:
        log.error("telegram handle failed: %s", e)
        db.rollback()
    finally:
        db.close()


def loop():
    offset = None
    try:
        r = httpx.get(f"{API}/getUpdates", params={"offset": -1}, timeout=15).json()
        if r.get("result"):
            offset = r["result"][-1]["update_id"] + 1
    except Exception as e:
        log.warning("telegram init failed: %s", e)
    log.info("telegram intake started")
    while True:
        try:
            params = {"timeout": 25}
            if offset:
                params["offset"] = offset
            r = httpx.get(f"{API}/getUpdates", params=params, timeout=40).json()
            for u in r.get("result", []):
                offset = u["update_id"] + 1
                m = u.get("message") or {}
                text = (m.get("text") or "").strip()
                chat_id = str(m.get("chat", {}).get("id", ""))
                if not text or text.startswith("/") or chat_id != ALLOWED_CHAT:
                    continue
                handle(chat_id, text)
        except Exception as e:
            log.warning("telegram poll error: %s", e)
            time.sleep(5)


def start():
    if TOKEN and ALLOWED_CHAT:
        threading.Thread(target=loop, daemon=True).start()

# не пишем в лог URL запросов к Telegram: в них виден токен бота
import logging as _lg
for _name in ("httpx", "httpcore"):
    _lg.getLogger(_name).setLevel(_lg.WARNING)
