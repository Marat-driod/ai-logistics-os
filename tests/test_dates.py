from datetime import date
from app.services.extractor import fix_dates


def test_swapped_day_month_is_fixed_with_year():
    text = "забор 10.01.2030, доставка 12.01.2030"
    wrong = {"pickup_date": "2030-10-01", "delivery_date": "2030-12-12"}
    res = fix_dates(text, dict(wrong))
    assert res["pickup_date"] == "2030-01-10"
    assert res["delivery_date"] == "2030-01-12"


def test_swapped_day_month_is_fixed_without_year():
    text = "забрать 10.01, привезти 12.01"
    wrong = {"pickup_date": "2027-10-01", "delivery_date": "2027-12-12"}
    res = fix_dates(text, dict(wrong))
    p = date.fromisoformat(res["pickup_date"])
    d = date.fromisoformat(res["delivery_date"])
    assert (p.month, p.day) == (1, 10)
    assert (d.month, d.day) == (1, 12)
    assert p >= date.today()


def test_correct_dates_untouched():
    text = "забор 10.01.2030, доставка 12.01.2030"
    good = {"pickup_date": "2030-01-10", "delivery_date": "2030-01-12"}
    assert fix_dates(text, dict(good)) == good


def test_decimal_weight_is_not_a_date():
    text = "Груз 2.5 т, забор 2030-03-15"
    data = {"pickup_date": "2030-03-15", "delivery_date": None}
    assert fix_dates(text, dict(data)) == data


def test_delivery_before_pickup_is_preserved():
    text = "доставка 05.02.2030, забор 09.02.2030"
    wrong = {"pickup_date": "2030-02-09", "delivery_date": "2030-05-02"}
    res = fix_dates(text, dict(wrong))
    assert res["pickup_date"] == "2030-02-09"
    assert res["delivery_date"] == "2030-02-05"
