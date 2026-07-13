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

def test_parse_variation_decodes_urlencoded_bidi_value():
    from yamit_scrape.product import parse_variation
    v = {
        "variation_is_visible": True, "sku": "X",
        "display_regular_price": 100, "display_price": 100,
        "attributes": {"attribute_pa_size": "%e2%81%a634%e2%81%a9"},
        "availability_html": "",
    }
    row = parse_variation(v)
    assert row["attributes"] == [("size", "34")]   # decoded + bidi stripped


def test_parse_variation_skips_invisible():
    assert parse_variation({"variation_is_visible": False}) is None


from bs4 import BeautifulSoup
from yamit_scrape.product import fetch_product_rows
from yamit_scrape.models import ShopProduct

def test_fetch_product_rows_variable_one_row_per_variation(read_fixture):
    vjson = read_fixture("product_variations.json")
    posted = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/%d7%9e%d7%95%d7%aa%d7%92%d7%99%d7%9d/duotone/">Duotone</a><a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a></span>'
    html = posted + '<form class="variations_form" data-product_variations=' + "'" + vjson + "'" + ' data-product_id="1"></form>'
    sp = ShopProduct("Carve 3.0", "https://x/product/carve/", "4700", "", True, [])
    rows = fetch_product_rows(sp, get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 2
    assert rows[0].department == "גלישה"
    assert rows[0].brand == "Duotone"
    assert rows[0].tags == "פויל"
    assert rows[0].attributes == "size=1300"
    assert rows[1].stock == "אזל"

def test_fetch_product_rows_simple_single_row():
    posted = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a></span>'
    html = posted + '<span class="sku">AERO-AL</span><p class="stock in-stock">קיים במלאי</p>'
    sp = ShopProduct("Aero AL", "https://x/product/aero/", "1009", "", False, [])
    rows = fetch_product_rows(sp, get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 1
    assert rows[0].sku == "AERO-AL"
    assert rows[0].department == "גלישה"
    assert rows[0].tags == "פויל"
    assert rows[0].regular_price == "1009"

def test_parse_categories_department_fallback_for_unmapped_segment():
    from bs4 import BeautifulSoup
    from yamit_scrape.product import parse_categories
    html = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/kite/twintips/">טווינטיפ</a></span>'
    cats = parse_categories(BeautifulSoup(html, "html.parser"))
    assert cats["tags"] == ["טווינטיפ"]
    assert cats["department"] == ["kite"]   # unmapped segment passes through verbatim

def test_parse_categories_splits_tags_brand_department(read_fixture):
    from yamit_scrape.product import parse_categories
    soup = BeautifulSoup(read_fixture("product_posted_in.html"), "html.parser")
    cats = parse_categories(soup)
    assert cats["brand"] == ["Duotone"]                 # מותגים segment -> brand
    assert cats["tags"] == ["פויל", "ווינג פויל"]        # onsale entry excluded
    assert cats["department"] == ["גלישה"]               # surf -> גלישה, deduped to one

def test_parse_categories_empty_when_no_posted_in():
    from yamit_scrape.product import parse_categories
    soup = BeautifulSoup("<div>no categories here</div>", "html.parser")
    assert parse_categories(soup) == {"tags": [], "brand": [], "department": []}

def test_parse_categories_unknown_segment_passes_through():
    from yamit_scrape.product import parse_categories
    html = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/שייט/סירות/">סירות</a></span>'
    cats = parse_categories(BeautifulSoup(html, "html.parser"))
    assert cats["tags"] == ["סירות"]
    assert cats["department"] == ["שייט"]
