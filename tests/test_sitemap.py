from yamit_scrape.sitemap import parse_sitemap_urls, find_missing


def test_parse_sitemap_urls(read_fixture):
    urls = parse_sitemap_urls(read_fixture("product_sitemap.xml"))
    assert "https://yamitysb.co.il/product/carve-30-dlab" in urls  # normalized (no trailing /)
    assert len(urls) == 3


def test_find_missing_reports_sitemap_only_urls():
    shop = {"https://yamitysb.co.il/product/carve-30-dlab",
            "https://yamitysb.co.il/product/aero-al-3bs"}
    site = {"https://yamitysb.co.il/product/carve-30-dlab",
            "https://yamitysb.co.il/product/aero-al-3bs",
            "https://yamitysb.co.il/product/hidden-old-thing"}
    assert find_missing(shop, site) == ["https://yamitysb.co.il/product/hidden-old-thing"]
