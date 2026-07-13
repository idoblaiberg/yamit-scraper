from __future__ import annotations
import itertools
import json
import time
from urllib.parse import unquote, urlsplit
import requests
from bs4 import BeautifulSoup
from .http import BASE_URL, HEADERS, DELAY, get_soup as _default_get_soup
from .models import Row, ShopProduct

DEPARTMENT_LABELS = {"surf": "גלישה", "גלישה": "גלישה", "שייט": "שייט"}
BRAND_SEGMENT = "מותגים"
IGNORE_SEGMENTS = {"onsale"}

# Unicode bidi isolates/marks WooCommerce wraps some attribute slugs in.
_BIDI = dict.fromkeys(map(ord, "⁦⁧⁨⁩‎‏‪‫‬‭‮"), None)


def _clean_attr(s: str) -> str:
    """Decode a url-encoded WooCommerce attribute slug and strip bidi marks."""
    return unquote(s).translate(_BIDI).strip()

def _category_segment(href: str) -> str:
    """First path segment after /product-category/ (url-decoded), or ''."""
    parts = [p for p in unquote(urlsplit(href).path).split("/") if p]
    return parts[1] if len(parts) >= 2 and parts[0] == "product-category" else ""

def _dedup(seq: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in seq:
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out

def parse_categories(soup) -> dict:
    """Read readable category names from a product page's .posted_in block,
    routing each into tags / brand / department by its URL's first path segment."""
    tags: list[str] = []
    brand: list[str] = []
    dept: list[str] = []
    for a in soup.select(".posted_in a"):
        name = a.get_text(strip=True)
        if not name:
            continue
        seg = _category_segment(a.get("href", ""))
        if seg == BRAND_SEGMENT:
            brand.append(name)
        elif seg in IGNORE_SEGMENTS:
            continue
        else:
            tags.append(name)
            if seg:
                dept.append(DEPARTMENT_LABELS.get(seg, seg))
    return {"tags": _dedup(tags), "brand": _dedup(brand), "department": _dedup(dept)}

def parse_stock(availability_html: str) -> str:
    if not availability_html:
        return ""
    soup = BeautifulSoup(availability_html, "html.parser")
    p = soup.find("p", class_="stock")
    if not p:
        return ""
    if "out-of-stock" in p.get("class", []):
        return "אזל"
    return p.get_text(strip=True)

def render_attributes(pairs: list[tuple[str, str]]) -> str:
    return "|".join(f"{name}={val}" for name, val in pairs)

def parse_variation(v: dict) -> dict | None:
    if not v.get("variation_is_visible", True):
        return None
    pairs: list[tuple[str, str]] = []
    for key, val in v.get("attributes", {}).items():
        if not val:
            continue
        name = _clean_attr(key).replace("attribute_pa_", "").replace("attribute_", "")
        pairs.append((name, _clean_attr(val)))
    reg_raw = v.get("display_regular_price", 0)
    sale_raw = v.get("display_price", 0)
    reg = str(round(reg_raw)) if reg_raw else ""
    sale = str(round(sale_raw)) if sale_raw and round(sale_raw) != round(reg_raw) else ""
    return {
        "sku": v.get("sku", ""),
        "regular_price": reg,
        "sale_price": sale,
        "stock": parse_stock(v.get("availability_html", "")),
        "attributes": pairs,
    }

def _fetch_via_ajax(soup, product_id: str) -> list[dict]:
    """30+-variation products load variations via AJAX; enumerate select combos."""
    form = soup.select_one("form.variations_form")
    if not form:
        return []
    selects = form.select("select[name^='attribute_']")
    attr_options = []
    for sel in selects:
        name = sel.get("name", "")
        opts = [o["value"] for o in sel.find_all("option") if o.get("value")]
        if opts:
            attr_options.append((name, opts))
    if not attr_options:
        return []
    ajax_url = f"{BASE_URL}/?wc-ajax=get_variation"
    out = []
    for combo in itertools.product(*[o for _, o in attr_options]):
        payload = {"product_id": product_id}
        for (attr_name, _), val in zip(attr_options, combo):
            payload[attr_name] = val
        try:
            r = requests.post(ajax_url, data=payload, headers=HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            v = r.json()
            if v:
                out.append(v)
        except Exception:
            pass
        time.sleep(DELAY)
    return out

def _variation_dicts(soup) -> list[dict]:
    form = soup.select_one("form.variations_form[data-product_variations]")
    if not form:
        return []
    raw = form.get("data-product_variations", "")
    if raw and raw != "false":
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
    return _fetch_via_ajax(soup, form.get("data-product_id", ""))

def _simple_sku_stock(soup) -> tuple[str, str]:
    sku_el = soup.select_one("span.sku")
    stock_el = soup.select_one("p.stock")
    sku = sku_el.get_text(strip=True) if sku_el else ""
    stock = parse_stock(str(stock_el)) if stock_el else ""
    return sku, stock

def fetch_product_rows(sp: ShopProduct, get_soup=_default_get_soup) -> list[Row]:
    soup = get_soup(sp.url)
    if soup is None:
        return []
    cats = parse_categories(soup)
    department = "|".join(cats["department"])
    brand = "|".join(cats["brand"])
    tags = "|".join(cats["tags"])
    rows: list[Row] = []
    if sp.is_variable:
        for v in _variation_dicts(soup):
            parsed = parse_variation(v)
            if not parsed:
                continue
            rows.append(Row(
                name=sp.name,
                attributes=render_attributes(parsed["attributes"]),
                sku=parsed["sku"],
                regular_price=parsed["regular_price"] or sp.regular_price,
                sale_price=parsed["sale_price"] or sp.sale_price,
                stock=parsed["stock"],
                department=department, brand=brand, tags=tags,
                url=sp.url,
            ))
    if not rows:  # simple product, or variable with no parseable variations
        sku, stock = _simple_sku_stock(soup)
        rows.append(Row(
            name=sp.name, attributes="", sku=sku,
            regular_price=sp.regular_price, sale_price=sp.sale_price,
            stock=stock, department=department, brand=brand, tags=tags, url=sp.url,
        ))
    return rows
