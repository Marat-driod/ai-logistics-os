import os
import logging
import httpx

log = logging.getLogger("logistics.notifier")

def notify(s) -> None:
    """Уведомление через n8n. Сбой уведомления не должен ломать основной процесс."""
    if s.status not in ("needs_review", "exception"):
        return
    url = os.environ.get("N8N_WEBHOOK_URL")
    if not url:
        return
    text = (f"Заявка #{s.id}: {s.status}\n"
            f"Уверенность: {s.confidence}\n"
            f"{s.error or ''}\n"
            f"{os.environ.get('APP_URL', '')}/ui/shipments/{s.id}")
    try:
        httpx.post(url, json={"text": text}, timeout=5).raise_for_status()
        log.info("notify sent shipment=%s", s.id)
    except Exception as e:
        log.warning("notify failed shipment=%s error=%s", s.id, e)
