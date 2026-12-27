from datetime import date
from app.services.extractor import fix_dates


def test_word_dates_wrong_delivery_is_fixed():
    text = "доставка 5 февраля, забор 9 февраля"
    wrong = {"pickup_date": "2027-02-09", "delivery_date": "2027-02-10"}
    res = fix_dates(text, dict(wrong))
    p = date.fromisoformat(res["pickup_date"])
    d = date.fromisoformat(res["delivery_date"])
    assert (p.month, p.day) == (2, 9)
    assert (d.month, d.day) == (2, 5)


def test_word_dates_correct_untouched():
    text = "Забор 15 марта 2030, доставка 18 марта 2030"
    good = {"pickup_date": "2030-03-15", "delivery_date": "2030-03-18"}
    assert fix_dates(text, dict(good)) == good


def test_word_dates_with_explicit_year():
    text = "забор 9 февраля 2030, доставка 5 февраля 2030"
    wrong = {"pickup_date": "2030-02-09", "delivery_date": "2030-02-10"}
    res = fix_dates(text, dict(wrong))
    assert res["pickup_date"] == "2030-02-09"
    assert res["delivery_date"] == "2030-02-05"
