from app.services.extractor import clean_cargo


def test_removes_tons():
    assert clean_cargo({"cargo": "паллеты с плиткой, 2 т"})["cargo"] == "паллеты с плиткой"


def test_removes_kg():
    assert clean_cargo({"cargo": "800 кг мебели"})["cargo"] == "мебели"


def test_plain_cargo_unchanged():
    assert clean_cargo({"cargo": "оборудование"})["cargo"] == "оборудование"


def test_none_and_only_weight():
    assert clean_cargo({"cargo": None})["cargo"] is None
    assert clean_cargo({"cargo": "5 т"})["cargo"] == "5 т"
