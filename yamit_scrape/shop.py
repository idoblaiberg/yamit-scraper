from __future__ import annotations
import re
import time
from bs4 import BeautifulSoup
from .http import BASE_URL, DELAY, get_soup as _default_get_soup
from .models import ShopProduct

def _clean_price(text: str) -> str:
    return re.sub(r"[₪\s‎‏\xa0,]", "", text).strip()

def _parse_prices(price_span) -> tuple[str, str]:
    if not price_span:
        return "", ""
    del_tag, ins_tag = price_span.find("del"), price_span.find("ins")
    if del_tag and ins_tag:
        return _clean_price(del_tag.get_text()), _clean_price(ins_tag.get_text())
    amounts = price_span.select("span.woocommerce-Price-amount")
    if len(amounts) >= 2:
        prices = [_clean_price(a.get_text()) for a in amounts]
        return f"{prices[0]}-{prices[-1]}", ""
    return _clean_price(price_span.get_text()), ""

def parse_shop_page(soup: BeautifulSoup) -> list[ShopProduct]:
    products: list[ShopProduct] = []
    for li in soup.select("li.product"):
        classes = li.get("class", [])
        if "product-category" in classes:
            continue  # subcategory tile, not a product
        name_el = li.select_one("ul.woo-product-info li.title a")
        link_el = li.select_one("a.woocommerce-LoopProduct-link, a[href*='/product/']")
        price_el = li.select_one("span.price")
        name = name_el.get_text(strip=True) if name_el else ""
        url = link_el.get("href", "") if link_el else ""
        if not (name and url):
            continue
        regular, sale = _parse_prices(price_el)
        tags = [c[len("product_cat-"):] for c in classes if c.startswith("product_cat-")]
        is_variable = "product-type-variable" in classes
        products.append(ShopProduct(name, url, regular, sale, is_variable, tags))
    return products

def sweep_shop(get_soup=_default_get_soup, delay: float = DELAY,
               page_retries: int = 3, retry_sleep: float = 3.0) -> list[ShopProduct]:
    """Walk /shop/page/N/ until a page yields no products. Dedupe by URL.

    A fetch that returns None (network error) is retried up to `page_retries`
    times before the page is treated as the end of the catalog, so a transient
    failure mid-sweep cannot silently truncate the result."""
    seen: set[str] = set()
    out: list[ShopProduct] = []
    page = 1
    while True:
        url = f"{BASE_URL}/shop/" if page == 1 else f"{BASE_URL}/shop/page/{page}/"
        soup = get_soup(url)
        attempts = 0
        while soup is None and attempts < page_retries:
            attempts += 1
            if retry_sleep:
                time.sleep(retry_sleep)
            soup = get_soup(url)
        prods = parse_shop_page(soup) if soup else []
        if not prods:
            break
        for p in prods:
            if p.url not in seen:
                seen.add(p.url)
                out.append(p)
        page += 1
        if delay:
            time.sleep(delay)
    return out
