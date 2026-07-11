from bs4 import BeautifulSoup
from yamit_scrape.tags import build_slug_name_map, render_tags

def test_build_slug_name_map(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_nav.html"), "html.parser")
    m = build_slug_name_map(soup)
    assert m["foils"] == "פויל"
    assert m["wingfoil"] == "ווינג פויל"
    assert m["boards"] == "גלשנים"
    assert "about" not in m  # non-product-category links ignored

def test_render_tags_maps_and_falls_back():
    m = {"foils": "פויל", "wingfoil": "ווינג פויל"}
    assert render_tags(["wingfoil", "foils", "duotone"], m) == "ווינג פויל|פויל|duotone"

def test_render_tags_dedupes_preserving_order():
    assert render_tags(["foils", "foils", "wing"], {}) == "foils|wing"

def test_single_segment_and_query_and_fragment_hrefs():
    html = '''
      <a href="https://yamitysb.co.il/product-category/foils/">פויל בודד</a>
      <a href="https://yamitysb.co.il/product-category/surf/wingfoil/boards/?orderby=price">גלשנים</a>
      <a href="https://yamitysb.co.il/product-category/surf/wingfoil/wing/#top">ווינג</a>
    '''
    m = build_slug_name_map(BeautifulSoup(html, "html.parser"))
    assert m["foils"] == "פויל בודד"
    assert m["boards"] == "גלשנים"
    assert m["wing"] == "ווינג"

def test_first_occurrence_of_slug_wins():
    html = '''
      <a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a>
      <a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">שם אחר</a>
    '''
    m = build_slug_name_map(BeautifulSoup(html, "html.parser"))
    assert m["foils"] == "פויל"

def test_empty_link_text_is_skipped():
    html = '<a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/"></a>'
    m = build_slug_name_map(BeautifulSoup(html, "html.parser"))
    assert "foils" not in m

def test_render_tags_dedupes_by_label_not_slug():
    # two distinct slugs mapping to the same label collapse to one
    assert render_tags(["a", "b", "c"], {"a": "X", "b": "X"}) == "X|c"
