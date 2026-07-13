from __future__ import annotations
import re
from .http import BASE_URL, get_text as _default_get_text, norm

_SITEMAP_FILES = ["product-sitemap.xml", "product-sitemap2.xml", "product-sitemap3.xml"]


def parse_sitemap_urls(xml: str) -> set[str]:
    locs = re.findall(r"<loc>([^<]+)</loc>", xml or "")
    return {norm(u) for u in locs if "/product/" in u}


def product_sitemap_urls(get_text=_default_get_text) -> set[str]:
    urls: set[str] = set()
    for fname in _SITEMAP_FILES:
        xml = get_text(f"{BASE_URL}/{fname}")
        if xml:
            urls |= parse_sitemap_urls(xml)
    return urls


def find_missing(shop_urls: set[str], sitemap_urls: set[str]) -> list[str]:
    return sorted(sitemap_urls - shop_urls)
