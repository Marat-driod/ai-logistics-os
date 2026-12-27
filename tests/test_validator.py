from app.services.validator import validate

GOOD = {
    "sender": "ООО Альфа",
    "receiver": "ТОО Бета",
    "origin": "Астана, ул. Мира 3",
    "destination": "Алматы, пр. Достык 7",
    "cargo": "мебель",
    "weight_kg": 800,
    "pickup_date": "2030-03-15",
    "delivery_date": "2030-03-18",
}


def make(**kw):
    d = dict(GOOD)
    d.update(kw)
    return d


def test_good_request_has_no_issues():
    assert validate(GOOD) == []


def test_empty_request_has_many_issues():
    assert len(validate({})) >= 6


def test_negative_weight():
    assert validate(make(weight_kg=-5))


def test_zero_weight():
    assert validate(make(weight_kg=0))


def test_missing_cargo():
    assert validate(make(cargo=None))


def test_past_pickup_date():
    assert validate(make(pickup_date="2020-01-01", delivery_date="2020-01-03"))


def test_delivery_before_pickup():
    assert validate(make(pickup_date="2030-03-20", delivery_date="2030-03-15"))


def test_bad_date_format():
    assert validate(make(pickup_date="15 марта"))
