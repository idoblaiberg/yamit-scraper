from __future__ import annotations
import itertools
import json
import time
from urllib.parse import unquote
import requests
from bs4 import BeautifulSoup
from .http import BASE_URL, HEADERS, DELAY, get_soup as _default_get_soup
from .models import Row, ShopProduct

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
        name = unquote(key).replace("attribute_pa_", "").replace("attribute_", "")
        pairs.append((name, val))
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

def fetch_product_rows(sp: ShopProduct, tags_str: str, get_soup=_default_get_soup) -> list[Row]:
    soup = get_soup(sp.url)
    if soup is None:
        return []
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
                tags=tags_str,
                url=sp.url,
            ))
    if not rows:  # simple product, or variable with no parseable variations
        sku, stock = _simple_sku_stock(soup)
        rows.append(Row(
            name=sp.name, attributes="", sku=sku,
            regular_price=sp.regular_price, sale_price=sp.sale_price,
            stock=stock, tags=tags_str, url=sp.url,
        ))
    return rows
