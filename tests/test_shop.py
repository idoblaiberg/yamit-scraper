from bs4 import BeautifulSoup
from yamit_scrape.shop import parse_shop_page

def test_parse_shop_page_extracts_three_products(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    prods = parse_shop_page(soup)
    assert len(prods) == 3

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

def test_skips_subcategory_tiles(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    urls = [p.url for p in parse_shop_page(soup)]
    # the product-category tile has valid product structure; only the
    # class-based skip keeps it out — deleting that branch would let it in.
    assert "https://yamitysb.co.il/product/should-be-skipped/" not in urls
    assert all("/product-category/" not in u for u in urls)

def test_price_range_tile(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    ranged = [p for p in parse_shop_page(soup) if p.url.endswith("/range-thing/")]
    assert len(ranged) == 1
    assert ranged[0].regular_price == "500-900"
    assert ranged[0].sale_price == ""
