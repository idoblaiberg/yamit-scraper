import json
from yamit_scrape.product import parse_stock, render_attributes, parse_variation

def test_parse_stock_out_of_stock():
    assert parse_stock('<p class="stock out-of-stock">אזל מהמלאי</p>') == "אזל"

def test_parse_stock_in_stock_returns_text():
    assert parse_stock('<p class="stock in-stock">קיים במלאי</p>') == "קיים במלאי"

def test_parse_stock_empty():
    assert parse_stock("") == ""

def test_render_attributes_joins_name_value_pairs():
    assert render_attributes([("מידה", "L"), ("צבע", "כחול")]) == "מידה=L|צבע=כחול"
    assert render_attributes([]) == ""

def test_parse_variation_on_sale_keeps_named_attribute(read_fixture):
    v = json.loads(read_fixture("product_variations.json"))[0]
    row = parse_variation(v)
    assert row["sku"] == "CARVE30-1300"
    assert row["regular_price"] == "4700"
    assert row["sale_price"] == "4200"
    assert row["stock"] == "קיים במלאי"
    assert row["attributes"] == [("size", "1300")]

def test_parse_variation_not_on_sale_and_out_of_stock(read_fixture):
    v = json.loads(read_fixture("product_variations.json"))[1]
    row = parse_variation(v)
    assert row["sale_price"] == ""       # equal reg/price -> no sale
    assert row["stock"] == "אזל"
    assert row["attributes"] == [("size", "1500")]

def test_parse_variation_skips_invisible():
    assert parse_variation({"variation_is_visible": False}) is None


from bs4 import BeautifulSoup
from yamit_scrape.product import fetch_product_rows
from yamit_scrape.models import ShopProduct

def test_fetch_product_rows_variable_one_row_per_variation(read_fixture):
    vjson = read_fixture("product_variations.json")
    html = f'<form class="variations_form" data-product_variations=' + "'" + vjson + "'" + f' data-product_id="1"></form>'
    sp = ShopProduct("Carve 3.0", "https://x/product/carve/", "4700", "", True, ["foils", "wingfoil"])
    rows = fetch_product_rows(sp, "foils|wingfoil", get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 2
    assert rows[0].tags == "foils|wingfoil"
    assert rows[0].attributes == "size=1300"
    assert rows[1].stock == "אזל"

def test_fetch_product_rows_simple_single_row():
    html = '<span class="sku">AERO-AL</span><p class="stock in-stock">קיים במלאי</p>'
    sp = ShopProduct("Aero AL", "https://x/product/aero/", "1009", "", False, ["foils"])
    rows = fetch_product_rows(sp, "foils", get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 1
    assert rows[0].sku == "AERO-AL"
    assert rows[0].attributes == ""
    assert rows[0].regular_price == "1009"
