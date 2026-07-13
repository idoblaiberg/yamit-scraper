from bs4 import BeautifulSoup
from yamit_scrape.shop import parse_shop_page, sweep_shop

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

def test_sweep_paginates_until_empty(read_fixture):
    page_html = read_fixture("shop_page.html")
    empty_html = "<ul class='products'></ul>"
    calls = []
    def fake_get_soup(url):
        calls.append(url)
        from bs4 import BeautifulSoup
        # page 1 and 2 return products, page 3 is empty -> stop
        is_data_page = ("/page/" not in url) or ("/page/2/" in url)
        html = page_html if is_data_page else empty_html
        return BeautifulSoup(html, "html.parser")
    prods = sweep_shop(get_soup=fake_get_soup, delay=0)
    # 2 product pages x 3 tiles, deduped by URL -> 3 unique products
    assert {p.url for p in prods} == {
        "https://yamitysb.co.il/product/carve-30-dlab/",
        "https://yamitysb.co.il/product/aero-al-3bs/",
        "https://yamitysb.co.il/product/range-thing/",
    }
    assert len(prods) == 3  # dedupe: page1+page2 serve identical tiles -> 3 unique, not 6
    assert any("/shop/page/3/" in c for c in calls)  # it probed until empty

def test_sweep_retries_transient_none_and_continues(read_fixture):
    from bs4 import BeautifulSoup
    from yamit_scrape.shop import sweep_shop
    page_html = read_fixture("shop_page.html")
    empty = "<ul class='products'></ul>"
    state = {"p2": 0}
    calls = []
    def fake(url):
        calls.append(url)
        if "/page/2/" in url:
            state["p2"] += 1
            return None if state["p2"] == 1 else BeautifulSoup(page_html, "html.parser")  # fail once, then recover
        if "/page/3/" in url:
            return BeautifulSoup(empty, "html.parser")
        return BeautifulSoup(page_html, "html.parser")  # page 1
    prods = sweep_shop(get_soup=fake, delay=0, retry_sleep=0)
    # transient None on page 2 must NOT end the sweep: it recovers and page 3 is still probed
    assert any("/page/3/" in c for c in calls)
    assert len(prods) == 3  # page1+page2 identical fixture, deduped to 3 unique

def test_sweep_stops_on_persistent_fetch_failure(read_fixture):
    from bs4 import BeautifulSoup
    from yamit_scrape.shop import sweep_shop
    page_html = read_fixture("shop_page.html")
    def fake(url):
        if url.rstrip("/").endswith("/shop"):
            return BeautifulSoup(page_html, "html.parser")  # page 1 ok
        return None  # every later page persistently fails
    prods = sweep_shop(get_soup=fake, delay=0, retry_sleep=0, page_retries=2)
    assert {p.url for p in prods} == {
        "https://yamitysb.co.il/product/carve-30-dlab/",
        "https://yamitysb.co.il/product/aero-al-3bs/",
        "https://yamitysb.co.il/product/range-thing/",
    }  # only page 1's products; persistent failure ends the sweep after retries
