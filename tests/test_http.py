from yamit_scrape.http import norm


def test_norm_unquotes_lowercases_and_strips_slash():
    url = "https://Yamitysb.co.il/product-category/%D7%92%D7%9C%D7%99%D7%A9%D7%94/"
    assert norm(url) == "https://yamitysb.co.il/product-category/גלישה"


def test_norm_is_idempotent():
    u = "https://yamitysb.co.il/product/foo"
    assert norm(u) == norm(u + "/")
