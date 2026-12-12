import pytest

from scraper.extract import FieldMap, find_products, parse_html
from scraper.matching import Matcher, parse_title, similarity


@pytest.mark.parametrize(
    "a,b",
    [
        ("Amul Taaza Toned Milk (500 ml)", "Amul Taaza Toned Fresh Milk 500ml Pouch"),
        ("Tata Salt Vacuum Evaporated Iodised Salt (1 kg)", "Tata Salt Iodized Salt 1 Kg"),
        ("Fortune Sunlite Refined Sunflower Oil (1 l)", "Fortune Sunlite Refined Sunflower Oil 1 Ltr Pouch"),
        ("Maggi 2-Minute Masala Instant Noodles (70 g)", "Maggi Masala 2 Minute Instant Noodles 70g"),
        ("Coca-Cola Soft Drink (750 ml)", "Coca Cola Soft Drink Bottle 750 ml"),
    ],
)
def test_same_product_matches(a, b):
    assert similarity(parse_title(a), parse_title(b)) >= 82


@pytest.mark.parametrize(
    "a,b",
    [
        ("Amul Taaza Toned Milk 500 ml", "Amul Gold Full Cream Milk 500 ml"),  # same brand+size, different variant
        ("Tata Salt 1 kg", "Tata Salt 500 g"),  # different pack size
        ("Maggi Masala Noodles 70 g", "Maggi Masala Noodles 4 x 70 g"),  # multipack
        ("Amul Butter 100 g", "Britannia Butter 100 g"),  # different brand
    ],
)
def test_different_products_do_not_match(a, b):
    assert similarity(parse_title(a), parse_title(b)) < 82


def test_quantity_parsing():
    p = parse_title("Aashirvaad Atta 5kg")
    assert (p.brand, p.qty_value, p.qty_unit, p.qty_label) == ("aashirvaad", 5000, "g", "5 kg")
    assert parse_title("Coke 2 x 750ml").qty_value == 1500
    assert parse_title("Fortune Oil 1 Ltr").qty_label == "1 L"


def test_matcher_index():
    m = Matcher(threshold=82)
    m.add(1, parse_title("Amul Taaza Toned Milk 500 ml"))
    assert m.match(parse_title("Amul Taaza Toned Fresh Milk 500ml Pouch"))[0] == 1
    assert m.match(parse_title("Amul Gold Milk 500ml"))[0] is None


def test_find_products_walks_nested_json_and_handles_paise():
    payload = {
        "response": {
            "widgets": [
                {"type": "banner"},
                {"items": [{"product": {"productId": 9, "name": "Tata Salt", "unit": "1 kg", "mrp": 3000, "sellingPrice": 2600, "outOfStock": False}}]},
            ]
        }
    }
    items = find_products(payload, "zepto", FieldMap(price_divisor=100))
    assert len(items) == 1
    it = items[0]
    assert (it.title, it.price, it.mrp, it.in_stock, it.external_id) == ("Tata Salt 1 kg", 26.0, 30.0, True, "9")
    assert it.discount_pct == pytest.approx(13.3, abs=0.1)


def test_parse_html_json_ld():
    html = """<html><script type="application/ld+json">
    {"@type":"Product","name":"Maggi Noodles 70 g","sku":"M70",
     "offers":{"price":"14","availability":"https://schema.org/InStock"}}</script></html>"""
    items = parse_html(html, "x")
    assert items and items[0].price == 14 and items[0].in_stock
