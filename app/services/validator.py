from datetime import date

def validate(d: dict) -> list[str]:
    issues = []
    for k in ("sender", "receiver", "origin", "destination", "cargo"):
        if not d.get(k):
            issues.append(f"нет поля: {k}")
    w = d.get("weight_kg")
    if not isinstance(w, (int, float)) or w <= 0:
        issues.append("вес не указан или некорректен")
    try:
        p = date.fromisoformat(d["pickup_date"]) if d.get("pickup_date") else None
        v = date.fromisoformat(d["delivery_date"]) if d.get("delivery_date") else None
    except ValueError:
        p = v = None
        issues.append("неверный формат даты")
    today = date.today()
    if p and p < today:
        issues.append("дата забора в прошлом")
    if v and v < today:
        issues.append("дата доставки в прошлом")
    if p and v and v < p:
        issues.append("доставка раньше забора")
    if not p or not v:
        issues.append("не хватает дат")
    return issues
