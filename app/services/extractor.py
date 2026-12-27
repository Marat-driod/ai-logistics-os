import os
import json
import time
import logging
import httpx
import re
from datetime import date

log = logging.getLogger("logistics.extractor")

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://host.docker.internal:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen2.5:7b")

FIELDS = ["sender", "receiver", "origin", "destination", "cargo", "weight_kg", "pickup_date", "delivery_date"]

PROMPT = """Ты извлекаешь данные из логистической заявки. Сегодня {today}.
Верни ТОЛЬКО JSON с ключами:
sender (компания-отправитель, не контактное лицо), receiver (компания-получатель),
origin (адрес забора), destination (адрес доставки), cargo, weight_kg (число в килограммах или null),
pickup_date, delivery_date (формат YYYY-MM-DD или null).
Если в тексте нет года, используй ближайшую будущую дату относительно сегодняшней.
Если данных нет, ставь null. Ничего не выдумывай.

Заявка:
{text}
"""

def fix_years(text: str, result: dict) -> dict:
    """Если в тексте нет года, а дата в прошлом, переносим на ближайший будущий год."""
    if re.search(r"\b20\d\d\b", text):
        return result
    today = date.today()
    for k in ("pickup_date", "delivery_date"):
        v = result.get(k)
        if not v:
            continue
        try:
            d = date.fromisoformat(v)
            while d < today:
                d = d.replace(year=d.year + 1)
            result[k] = d.isoformat()
        except ValueError:
            pass
    return result

def extract(text: str, retries: int = 3) -> dict:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            r = httpx.post(
                f"{OLLAMA_URL}/api/generate",
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": PROMPT.format(text=text, today=date.today().isoformat()),
                    "format": "json",
                    "stream": False,
                    "options": {"temperature": 0},
                },
                timeout=120,
            )
            r.raise_for_status()
            data = json.loads(r.json()["response"])
            result = fix_years(text, {k: data.get(k) for k in FIELDS})
            filled = sum(1 for v in result.values() if v not in (None, ""))
            confidence = round(filled / len(FIELDS), 2)
            log.info("extract ok attempt=%s confidence=%s", attempt, confidence)
            return {"data": result, "confidence": confidence}
        except Exception as e:
            last_err = e
            log.warning("extract failed attempt=%s error=%s", attempt, e)
            time.sleep(2 * attempt)
    raise RuntimeError(f"extraction failed after {retries} attempts: {last_err}")
