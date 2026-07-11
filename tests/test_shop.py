from bs4 import BeautifulSoup
from yamit_scrape.shop import parse_shop_page

def test_parse_shop_page_extracts_two_products(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    prods = parse_shop_page(soup)
    assert len(prods) == 2

def test_variable_tile_fields(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    p = parse_shop_page(soup)[0]
    assert p.name == "סט כנפיים לפויל CARVE 3.0 D/LAB"
    assert p.url == "https://yamitysb.co.il/product/carve-30-dlab/"
    assert p.is_variable is True
    assert p.regular_price == "4700"
    assert p.sale_price == "4200"
    # ALL category + brand slugs kept, product_cat- prefix stripped
    assert set(p.tags) == {"duotone", "wing", "wingfoil"}

def test_simple_tile_fields(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    p = parse_shop_page(soup)[1]
    assert p.is_variable is False
    assert p.sale_price == ""
    assert p.regular_price == "1009"
    assert set(p.tags) == {"fanatic", "wingfoil", "foils"}
