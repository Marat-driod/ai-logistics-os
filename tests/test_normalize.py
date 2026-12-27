from datetime import date
from app.services.extractor import normalize_dates


def test_short_date_with_year():
    res = normalize_dates({"pickup_date": "15.03.2030", "delivery_date": "18.03.30"})
    assert res["pickup_date"] == "2030-03-15"
    assert res["delivery_date"] == "2030-03-18"


def test_short_date_without_year_is_future():
    res = normalize_dates({"pickup_date": "15.03", "delivery_date": None})
    d = date.fromisoformat(res["pickup_date"])
    assert (d.month, d.day) == (3, 15)
    assert d >= date.today()
    assert res["delivery_date"] is None


def test_iso_date_untouched():
    data = {"pickup_date": "2030-03-15", "delivery_date": "2030-03-18"}
    assert normalize_dates(dict(data)) == data


def test_garbage_untouched():
    data = {"pickup_date": "скоро", "delivery_date": "31.02"}
    assert normalize_dates(dict(data)) == data
