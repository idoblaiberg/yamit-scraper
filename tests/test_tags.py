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
