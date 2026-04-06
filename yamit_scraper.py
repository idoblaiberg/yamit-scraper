"""
Yamit Product Scraper
=====================
מריץ מהמחשב שלך — אין בעיות CORS.
שולף את כל מוצרי ענף הגלישה מ-yamitysb.co.il
כולל: שם, מק"ט, מחיר רגיל, מחיר מבצע, קטגוריה, URL.

דרישות:
    pip install requests beautifulsoup4

הרצה:
    python yamit_scraper.py           # ללא מק"טים (מהיר)
    python yamit_scraper.py --sku     # כולל מק"טים (איטי יותר)

הפלט: yamit_products_YYYY-MM-DD.csv
"""

from __future__ import annotations

import csv
import itertools
import json
import re
import sys
import time
from datetime import date
from urllib.parse import unquote, urlparse

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError as e:
    print(f"❌ חסרה ספרייה: {e}. הרץ: pip install requests beautifulsoup4")
    sys.exit(1)

# ──────────────────────────────────────────────
# Config
# ──────────────────────────────────────────────
BASE_URL = "https://yamitysb.co.il"
HEADERS  = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml"}
DELAY    = 0.4   # seconds between requests — be polite

# Top-level surf categories — (sport label, URL prefix for filtering)
SURF_ROOTS = [
    ("גלישת סאפ",   f"{BASE_URL}/product-category/גלישה/גלישת-סאפ/"),
    ("קייט סרפינג", f"{BASE_URL}/product-category/גלישה/קייט-סרפינג/"),
    ("גלישת רוח",   f"{BASE_URL}/product-category/גלישה/גלישת-רוח/"),
    ("ווינג פויל",  f"{BASE_URL}/product-category/גלישה/ווינג-פויל/"),
    ("גלישת גלים",  f"{BASE_URL}/product-category/גלישה/גלישת-גלים/"),
    ("ביגוד גלישה", f"{BASE_URL}/product-category/גלישה/ביגוד-ימי/"),
    ("קיאקים",      f"{BASE_URL}/product-category/גלישה/קיאקים/"),
]

FETCH_SKU = "--sku" in sys.argv

# ──────────────────────────────────────────────
# HTTP helper
# ──────────────────────────────────────────────
def get_soup(url: str, retries: int = 3) -> BeautifulSoup | None:
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            return BeautifulSoup(r.text, "html.parser")
        except Exception as e:
            if attempt == retries - 1:
                print(f"    ⚠️  נכשל: {e}")
                return None
            time.sleep(1.5)

def norm(url: str) -> str:
    """Normalize URL for comparison: unquote + lowercase + strip trailing slash."""
    return unquote(url).lower().rstrip("/")

# ──────────────────────────────────────────────
# Category discovery
# The site's global nav contains all subcategory links on every page,
# so one fetch is enough to discover all categories for all sports.
# ──────────────────────────────────────────────
def discover_categories(soup: BeautifulSoup) -> list[tuple[str, str]]:
    """
    Extract all product-category URLs from the page and assign each to a sport
    based on which SURF_ROOT prefix it falls under.
    Returns list of (sport, url).
    """
    sport_prefixes = [(sport, norm(root)) for sport, root in SURF_ROOTS]
    result: list[tuple[str, str]] = []
    seen: set[str] = set()

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/product-category/" not in href:
            continue
        if "?" in href or "/page/" in href:
            continue
        hn = norm(href)
        if hn in seen:
            continue
        seen.add(hn)
        for sport, prefix in sport_prefixes:
            if hn.startswith(prefix) and hn != prefix:
                result.append((sport, href))
                break

    return result

# ──────────────────────────────────────────────
# Price parsing
# ──────────────────────────────────────────────
def clean_price(text: str) -> str:
    """Strip ₪, whitespace, RTL marks, commas."""
    return re.sub(r"[₪\s\u200e\u200f\xa0,]", "", text).strip()

def parse_prices(price_span) -> tuple[str, str]:
    """
    Returns (regular_price, sale_price).
    Three cases:
      - Sale:  <del>old</del><ins>new</ins>  → (old, new)
      - Range: two price amounts, no del/ins  → ("min-max", "")
      - Plain: single price                   → ("price", "")
    """
    if not price_span:
        return "", ""
    del_tag = price_span.find("del")
    ins_tag = price_span.find("ins")
    if del_tag and ins_tag:
        return clean_price(del_tag.get_text()), clean_price(ins_tag.get_text())
    amounts = price_span.select("span.woocommerce-Price-amount")
    if len(amounts) >= 2:
        prices = [clean_price(a.get_text()) for a in amounts]
        return f"{prices[0]}-{prices[-1]}", ""
    return clean_price(price_span.get_text()), ""

# ──────────────────────────────────────────────
# Product listing page scraper
# ──────────────────────────────────────────────
def scrape_page(url: str) -> tuple[list[dict], bool]:
    """
    Scrape one listing page.
    Returns (products, has_next_page).
    """
    soup = get_soup(url)
    if not soup:
        return [], False

    products = []
    for li in soup.select("li.product"):
        # Skip sub-category tiles (they have product-category class too)
        if "product-category" in li.get("class", []):
            continue

        name_el = li.select_one("ul.woo-product-info li.title a")
        link_el = li.select_one("a.woocommerce-LoopProduct-link, a[href*='/product/']")
        price_el = li.select_one("span.price")

        name     = name_el.get_text(strip=True) if name_el else ""
        prod_url = link_el["href"] if link_el else ""
        regular, sale = parse_prices(price_el)

        is_variable = "product-type-variable" in " ".join(li.get("class", []))
        if name and prod_url:
            products.append({
                "name":          name,
                "url":           prod_url,
                "regular_price": regular,
                "sale_price":    sale,
                "is_variable":   is_variable,
            })

    has_next = bool(soup.select_one("a.next.page-numbers"))
    return products, has_next

def scrape_all_pages(cat_url: str) -> list[dict]:
    """Handle WooCommerce page/N/ pagination."""
    all_prods = []
    page = 1
    while True:
        paged = cat_url if page == 1 else f"{cat_url.rstrip('/')}/page/{page}/"
        prods, has_next = scrape_page(paged)
        all_prods.extend(prods)
        if not has_next:
            break
        page += 1
        time.sleep(DELAY)
    return all_prods

# ──────────────────────────────────────────────
# Product detail page — SKU and variations
# ──────────────────────────────────────────────
def fetch_sku_and_stock(prod_url: str) -> tuple[str, str]:
    soup = get_soup(prod_url)
    if not soup:
        return "", ""
    sku_el   = soup.select_one("span.sku")
    stock_el = soup.select_one("p.stock")
    sku   = sku_el.get_text(strip=True)   if sku_el   else ""
    stock = stock_el.get_text(strip=True) if stock_el else ""
    return sku, stock

def _parse_stock(availability_html: str) -> str:
    """Extract a clean stock status from WooCommerce availability_html."""
    if not availability_html:
        return ""
    soup = BeautifulSoup(availability_html, "html.parser")
    p = soup.find("p", class_="stock")
    if not p:
        return ""
    classes = p.get("class", [])
    text = p.get_text(strip=True)
    if "out-of-stock" in classes:
        return "אזל"
    return text  # e.g. "קיים במלאי" or "נשארו במלאי רק 1"


def _parse_variation(v: dict, base_name: str) -> dict | None:
    """Convert a WooCommerce variation JSON object to a row dict."""
    if not v.get("variation_is_visible", True):
        return None
    attrs = v.get("attributes", {})
    parts = []
    attr_vals = []
    for key, val in attrs.items():
        if not val:
            continue
        attr_name = unquote(key).replace("attribute_pa_", "").replace("attribute_", "")
        parts.append(f"{attr_name}: {val}")
        attr_vals.append(val)
    suffix = " | " + ", ".join(parts) if parts else ""

    reg_raw  = v.get("display_regular_price", 0)
    sale_raw = v.get("display_price", 0)
    reg  = str(round(reg_raw))  if reg_raw  else ""
    sale = str(round(sale_raw)) if sale_raw and round(sale_raw) != round(reg_raw) else ""
    stock = _parse_stock(v.get("availability_html", ""))

    return {"name": base_name, "sku": v.get("sku", ""),
            "regular_price": reg, "sale_price": sale, "stock": stock,
            "attr_1": attr_vals[0] if len(attr_vals) > 0 else "",
            "attr_2": attr_vals[1] if len(attr_vals) > 1 else ""}


def _fetch_via_ajax(soup: BeautifulSoup, prod_url: str, base_name: str) -> list[dict]:
    """
    For products with 30+ variations WooCommerce sets data-product_variations="false"
    and loads variation data via AJAX. We replicate that: extract all <select> attribute
    options from the form, enumerate every combination, and POST to /?wc-ajax=get_variation.
    """
    form = soup.select_one("form.variations_form")
    if not form:
        return []
    product_id = form.get("data-product_id", "")
    if not product_id:
        return []

    # Collect each attribute name → list of option values (skip empty placeholder)
    selects = form.select("select[name^='attribute_']")
    if not selects:
        return []

    attr_options: list[tuple[str, list[str]]] = []
    for sel in selects:
        name = sel.get("name", "")
        opts = [o["value"] for o in sel.find_all("option") if o.get("value")]
        if opts:
            attr_options.append((name, opts))

    if not attr_options:
        return []

    ajax_url = f"{BASE_URL}/?wc-ajax=get_variation"
    result = []
    names_only = [opts for _, opts in attr_options]
    for combo in itertools.product(*names_only):
        payload = {"product_id": product_id}
        for (attr_name, _), val in zip(attr_options, combo):
            payload[attr_name] = val
        try:
            r = requests.post(ajax_url, data=payload, headers=HEADERS, timeout=15)
            if r.status_code != 200:
                continue
            v = r.json()
            if not v or v is False:
                continue
            row = _parse_variation(v, base_name)
            if row:
                result.append(row)
        except Exception:
            pass
        time.sleep(DELAY)

    return result


def fetch_variations(prod_url: str, base_name: str) -> list[dict]:
    """
    For variable products: returns one dict per variation with exact
    SKU, price, and attribute labels (e.g. "מידה: Extra Small/46, צבע: כחול").

    Strategy:
    1. Try the embedded JSON (works when < 30 variations).
    2. If WooCommerce set it to "false" (30+ variations), enumerate combinations
       from the <select> dropdowns and query the AJAX endpoint for each.

    Attributes are stored in attr_1 / attr_2 columns; the base name is kept clean.
    """
    soup = get_soup(prod_url)
    if not soup:
        return []

    form = soup.select_one("form.variations_form[data-product_variations]")
    if not form:
        return []

    raw = form.get("data-product_variations", "")

    # ── Fast path: embedded JSON ──────────────────────────────────────
    if raw and raw != "false":
        try:
            variations = json.loads(raw)
            result = []
            for v in variations:
                row = _parse_variation(v, base_name)
                if row:
                    result.append(row)
            if result:
                return result
        except json.JSONDecodeError:
            pass

    # ── Slow path: AJAX enumeration for 30+ variation products ────────
    return _fetch_via_ajax(soup, prod_url, base_name)

# ──────────────────────────────────────────────
# Category name from URL
# ──────────────────────────────────────────────
def cat_name_from_url(url: str) -> str:
    parts = unquote(urlparse(url).path).strip("/").split("/")
    return parts[-1].replace("-", " ") if parts else url

# ──────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────
def main():
    print("=" * 55)
    print("🏄  Yamit Product Scraper  (HTML mode)")
    if FETCH_SKU:
        print("   מצב: כולל מק\"טים (איטי)")
    else:
        print("   מצב: מהיר — ללא מק\"טים  (הוסף --sku לשלוף מק\"טים)")
    print("=" * 55 + "\n")

    # ── 1. Discover all categories from a single fetch ──
    print("📂 מגלה קטגוריות...")
    seed_soup = get_soup(SURF_ROOTS[0][1])
    if not seed_soup:
        print("❌ לא הצלחתי להתחבר לאתר")
        sys.exit(1)

    # Include root categories themselves
    all_cats: list[tuple[str, str]] = list(SURF_ROOTS)
    all_cats += discover_categories(seed_soup)

    # Deduplicate by normalized URL
    seen_norms: set[str] = set()
    unique_cats: list[tuple[str, str]] = []
    for sport, url in all_cats:
        n = norm(url)
        if n not in seen_norms:
            seen_norms.add(n)
            unique_cats.append((sport, url))

    # Count by sport
    sport_counts: dict[str, int] = {}
    for sport, _ in unique_cats:
        sport_counts[sport] = sport_counts.get(sport, 0) + 1
    for sport, cnt in sport_counts.items():
        print(f"   {sport}: {cnt} קטגוריות")
    print(f"\n✅ סה\"כ {len(unique_cats)} קטגוריות ייחודיות\n")

    # ── 2. Scrape products ──
    all_products: list[dict] = []
    seen_urls:    set[str]   = set()
    total = len(unique_cats)

    for i, (sport, cat_url) in enumerate(unique_cats, 1):
        cat_name = cat_name_from_url(cat_url)
        print(f"[{i:02d}/{total}] {cat_name} → {sport}")
        prods = scrape_all_pages(cat_url)
        new = 0
        for p in prods:
            if p["url"] not in seen_urls:
                seen_urls.add(p["url"])
                all_products.append({
                    "sport":         sport,
                    "category":      cat_name,
                    "name":          p["name"],
                    "sku":           "",
                    "regular_price": p["regular_price"],
                    "sale_price":    p["sale_price"],
                    "url":           p["url"],
                    "is_variable":   p["is_variable"],
                })
                new += 1
        print(f"         {len(prods)} נשלפו · {new} חדשים · סה\"כ: {len(all_products)}")
        time.sleep(DELAY)

    # ── 3. Fetch SKUs / expand variations (optional) ──
    if FETCH_SKU and all_products:
        print(f"\n🔍 שולף מק\"טים עבור {len(all_products)} מוצרים...")
        expanded: list[dict] = []
        for i, p in enumerate(all_products, 1):
            if i % 20 == 0:
                print(f"   {i}/{len(all_products)}...")
            if p.pop("is_variable", False):
                variations = fetch_variations(p["url"], p["name"])
                if variations:
                    for v in variations:
                        expanded.append({**p, **v})
                else:
                    # Fallback: treat like a simple product
                    p["sku"], p["stock"] = fetch_sku_and_stock(p["url"])
                    p.setdefault("attr_1", "")
                    p.setdefault("attr_2", "")
                    expanded.append(p)
            else:
                p.pop("is_variable", None)
                p["sku"], p["stock"] = fetch_sku_and_stock(p["url"])
                p.setdefault("attr_1", "")
                p.setdefault("attr_2", "")
                expanded.append(p)
            time.sleep(DELAY)
        all_products = expanded
    else:
        # Strip internal flag from output
        for p in all_products:
            p.pop("is_variable", None)
            p.setdefault("attr_1", "")
            p.setdefault("attr_2", "")

    # ── 4. Write CSV ──
    out = f"yamit_products_{date.today()}.csv"
    fieldnames = ["sport", "category", "name", "attr_1", "attr_2", "sku", "regular_price", "sale_price", "stock", "url"]
    col_names_he = {
        "sport":         "ענף ספורט",
        "category":      "קטגוריה",
        "name":          "שם מוצר",
        "attr_1":        "תכונה 1",
        "attr_2":        "תכונה 2",
        "sku":           'מק"ט',
        "regular_price": "מחיר רגיל (₪)",
        "sale_price":    "מחיר מבצע (₪)",
        "stock":         "מלאי",
        "url":           "URL מוצר",
    }
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writerow(col_names_he)
        writer.writerows(all_products)

    # ── 5. Summary ──
    print("\n" + "=" * 55)
    print(f"✅ נשמר: {out}")
    print(f"📦 סה\"כ מוצרים: {len(all_products)}\n")

    by_sport: dict[str, int] = {}
    for p in all_products:
        by_sport[p["sport"]] = by_sport.get(p["sport"], 0) + 1
    for sport, n in sorted(by_sport.items(), key=lambda x: -x[1]):
        print(f"   {sport:<22} {n:>4} מוצרים")

    sale_count = sum(1 for p in all_products if p["sale_price"])
    no_sku     = sum(1 for p in all_products if not p["sku"])
    print(f"\n   במבצע:         {sale_count:>4}")
    if FETCH_SKU:
        print(f"   ללא מק\"ט:      {no_sku:>4}")
    print("=" * 55)


if __name__ == "__main__":
    main()
