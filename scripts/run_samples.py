import sys
from app.services.extractor import extract
from app.services.validator import validate

path = sys.argv[1] if len(sys.argv) > 1 else "data/samples/dirty_requests.txt"
texts = [t.strip() for t in open(path, encoding="utf-8").read().split("---") if t.strip()]

for i, text in enumerate(texts, 1):
    print("=" * 70)
    print(f"Заявка {i}: {text[:90]}...")
    try:
        res = extract(text)
    except Exception as e:
        print("  ОШИБКА извлечения:", e)
        continue
    data = res["data"]
    for k, v in data.items():
        print(f"  {k:14} {v}")
    issues = validate(data)
    print(f"  уверенность:   {max(0, 1 - len(issues) / 5):.2f}")
    print("  статус:        ", "validated" if not issues else "needs_review")
    for issue in issues:
        print("   !", issue)
