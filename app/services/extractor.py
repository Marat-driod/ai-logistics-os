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
Даты в ответе пиши ВСЕГДА в формате YYYY-MM-DD (например 2027-01-10). Если в тексте дата записана как 10.01, это 10 января (день.месяц).
Даты вида YYYY-MM-DD из текста переноси без изменений, даже если они в прошлом.
Маршрут может быть записан как «А -> Б», «А - Б» или «из А в Б»: тогда origin = А, destination = Б. Адрес указывай полностью, с улицей, если она есть.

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

MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4, "мая": 5, "июня": 6,
    "июля": 7, "августа": 8, "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}
DATE_RE = re.compile(
    r"(?<![\d.])(\d{1,2})\.(\d{1,2})(?:\.(\d{4}|\d{2}))?(?!\d)(?!\s*(?:т\b|тонн|кг|л\b|м3|м³))"
)
WORD_DATE_RE = re.compile(r"(?<!\d)(\d{1,2})\s+(" + "|".join(MONTHS) + r")(?:\s+(\d{4}))?", re.I)
PICKUP_RE = re.compile(r"забор|забра|погрузк|вывоз", re.I)
DELIVERY_RE = re.compile(r"доставк|достав|привез|выгрузк", re.I)


def _resolve(dd: int, mm: int, yy) -> date:
    today = date.today()
    if yy:
        y = int(yy) + (2000 if len(yy) == 2 else 0)
        return date(y, mm, dd)
    y = today.year
    d = date(y, mm, dd)
    while d < today:
        y += 1
        d = date(y, mm, dd)
    return d


def _text_dates(text: str) -> list:
    """Даты из текста заявки (ДД.ММ[.ГГГГ] и «5 февраля»): список (дата, позиция)."""
    out = []
    for m in DATE_RE.finditer(text):
        try:
            out.append((_resolve(int(m.group(1)), int(m.group(2)), m.group(3)), m.start()))
        except ValueError:
            continue
    for m in WORD_DATE_RE.finditer(text):
        try:
            out.append((_resolve(int(m.group(1)), MONTHS[m.group(2).lower()], m.group(3)), m.start()))
        except ValueError:
            continue
    out.sort(key=lambda x: x[1])
    return out


def _label(text: str, pos: int):
    """Какая это дата по ближайшему слову перед ней: pickup или delivery."""
    window = text[max(0, pos - 25):pos]
    best, kind = -1, None
    for name, rx in (("pickup", PICKUP_RE), ("delivery", DELIVERY_RE)):
        for m in rx.finditer(window):
            if m.start() > best:
                best, kind = m.start(), name
    return kind


SHORT_DATE_RE = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})(?:\.(\d{4}|\d{2}))?\s*$")


def normalize_dates(result: dict) -> dict:
    """Приводит даты вида ДД.ММ[.ГГГГ] из ответа модели к YYYY-MM-DD."""
    today = date.today()
    fixed = dict(result)
    for k in ("pickup_date", "delivery_date"):
        v = fixed.get(k)
        if not isinstance(v, str):
            continue
        m = SHORT_DATE_RE.match(v)
        if not m:
            continue
        dd, mm, yy = int(m.group(1)), int(m.group(2)), m.group(3)
        try:
            if yy:
                y = int(yy) + (2000 if len(yy) == 2 else 0)
                d = date(y, mm, dd)
            else:
                y = today.year
                d = date(y, mm, dd)
                while d < today:
                    y += 1
                    d = date(y, mm, dd)
        except ValueError:
            continue
        fixed[k] = d.isoformat()
    return fixed


def fix_dates(text: str, result: dict) -> dict:
    """Сверяет даты модели с датами из текста и исправляет расхождения."""
    found = _text_dates(text)
    if len(found) != 2:
        return result
    dates = [d for d, _ in found]
    labels = [_label(text, pos) for _, pos in found]
    new = {}
    if set(labels) == {"pickup", "delivery"}:
        by = dict(zip(labels, dates))
        for k, lab in (("pickup_date", "pickup"), ("delivery_date", "delivery")):
            if result.get(k) != by[lab].isoformat():
                new[k] = by[lab]
    else:
        wanted = {(d.month, d.day) for d in dates}
        keys = ("pickup_date", "delivery_date")
        ok = {}
        for k in keys:
            v = result.get(k)
            try:
                d = date.fromisoformat(v) if v else None
            except ValueError:
                d = None
            ok[k] = d is not None and (d.month, d.day) in wanted
        if all(ok.values()):
            return result
        if not any(ok.values()):
            new = {keys[0]: dates[0], keys[1]: dates[1]}
        else:
            good = next(k for k in keys if ok[k])
            bad = next(k for k in keys if not ok[k])
            gd = date.fromisoformat(result[good])
            rest = [d for d in dates if (d.month, d.day) != (gd.month, gd.day)]
            if not rest:
                return result
            new = {bad: rest[0]}
    if not new:
        return result
    fixed = dict(result)
    for k, d in new.items():
        log.warning("fix_dates %s: %s -> %s", k, result.get(k), d.isoformat())
        fixed[k] = d.isoformat()
    return fixed


WEIGHT_IN_CARGO = re.compile(
    r"[,;]?\s*\d+(?:[.,]\d+)?\s*(?:кг|килограмм\w*|тонн\w*|т)(?![а-яa-z])\.?",
    re.I,
)


def clean_cargo(result: dict) -> dict:
    """Убирает вес из названия груза: «паллеты, 2 т» -> «паллеты»."""
    c = result.get("cargo")
    if isinstance(c, str):
        new = WEIGHT_IN_CARGO.sub("", c).strip(" ,;-")
        if new:
            result["cargo"] = new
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
            result = clean_cargo(fix_years(text, fix_dates(text, normalize_dates({k: data.get(k) for k in FIELDS}))))
            filled = sum(1 for v in result.values() if v not in (None, ""))
            confidence = round(filled / len(FIELDS), 2)
            log.info("extract ok attempt=%s confidence=%s", attempt, confidence)
            return {"data": result, "confidence": confidence}
        except Exception as e:
            last_err = e
            log.warning("extract failed attempt=%s error=%s", attempt, e)
            time.sleep(2 * attempt)
    raise RuntimeError(f"extraction failed after {retries} attempts: {last_err}")
