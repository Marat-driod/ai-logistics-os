import os
import json
import time
import logging
import httpx

log = logging.getLogger("logistics.extractor")

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

FIELDS = ["sender", "receiver", "origin", "destination", "cargo", "weight_kg", "pickup_date", "delivery_date"]

PROMPT = """Ты извлекаешь данные из логистической заявки. Верни ТОЛЬКО JSON с ключами:
sender, receiver, origin, destination, cargo, weight_kg (число в килограммах или null),
pickup_date, delivery_date (формат YYYY-MM-DD или null).
Если данных нет, ставь null. Ничего не выдумывай.

Заявка:
{text}
"""

def extract(text: str, retries: int = 3) -> dict:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            r = httpx.post(
                f"{OLLAMA_URL}/api/generate",
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": PROMPT.format(text=text),
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0},
                },
                timeout=120,
            )
            r.raise_for_status()
            data = json.loads(r.json()["response"])
            result = {k: data.get(k) for k in FIELDS}
            filled = sum(1 for v in result.values() if v not in (None, ""))
            confidence = round(filled / len(FIELDS), 2)
            log.info("extract ok attempt=%s confidence=%s", attempt, confidence)
            return {"data": result, "confidence": confidence}
        except Exception as e:
            last_err = e
            log.warning("extract failed attempt=%s error=%s", attempt, e)
            time.sleep(2 * attempt)
    raise RuntimeError(f"extraction failed after {retries} attempts: {last_err}")
