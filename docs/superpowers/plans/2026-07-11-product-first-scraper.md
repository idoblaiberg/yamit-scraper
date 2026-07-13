# Product-First Scraper Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the category-driven scrape with a product-first shop sweep that captures every catalog product once, with full category tags and exact per-variation size/color/SKU/price/stock.

**Architecture:** A small `yamit_scrape/` package with focused, individually-testable modules (http, shop, product, sitemap, tags, output). `yamit_scraper.py` becomes a thin orchestrator. Pure parsing functions are tested against fixture HTML/JSON; network functions are thin wrappers over the pure parsers plus one live smoke test.

**Tech Stack:** Python 3.13 (`/opt/homebrew/bin/python3`), `requests`, `beautifulsoup4`, `pytest`. Runs on the Mac via Desktop Commander (sandbox blocks outbound HTTPS — see `CONTEXT.md`).

## Global Constraints

- Interpreter with libs: **`/opt/homebrew/bin/python3`** (system `python3` lacks requests/bs4). All test/run commands use it.
- Politeness: keep `DELAY = 0.4` seconds between HTTP requests. Retries = 3 with 1.5s backoff.
- Base URL: `https://yamitysb.co.il`. `/wp-json/*` is 401 — do NOT rely on any REST/Store API.
- CSV encoding: `utf-8-sig`, Hebrew column headers (RTL). Output file: `yamit_products_YYYY-MM-DD.csv`.
- Keep ALL category/brand slugs as tags. Keep out-of-stock products (`stock=אזל`).
- One row per purchasable unit: simple product → 1 row; variable product → 1 row per visible variation.
- No `Date.now()`-style nondeterminism in tests; fixtures are committed and deterministic.
- Scope of THIS plan = the scraper producing the new CSV schema. Updating `yamit_search_gen.py` to build tag/attribute facets is a **follow-up plan**, not included here.

---

## File Structure

```
yamit_scrape/
  __init__.py        # exports package version / nothing heavy
  http.py            # BASE_URL, HEADERS, DELAY, get_soup(), get_text(), norm()
  models.py          # ShopProduct, Row dataclasses
  shop.py            # parse_shop_page(soup) -> list[ShopProduct]; sweep_shop() (network)
  product.py         # parse_stock(); parse_variation(); fetch_product_rows() (network)
  sitemap.py         # product_sitemap_urls() (network); find_missing() (pure)
  tags.py            # build_slug_name_map(soup) (pure); render_tags() (pure)
  output.py          # HEADERS_HE; write_csv()
yamit_scraper.py     # main(): orchestrate sweep -> enrich -> validate -> write + summary
tests/
  conftest.py        # fixtures dir helper
  fixtures/
    shop_page.html         # one WooCommerce shop listing page (2 tiles: 1 variable, 1 simple)
    shop_nav.html          # nav snippet with product-category links (slug -> Hebrew name)
    product_variations.json# embedded data-product_variations JSON (2 variations)
    product_sitemap.xml    # small sitemap with 3 product URLs
  test_shop.py
  test_product.py
  test_sitemap.py
  test_tags.py
  test_output.py
```

Data contracts (defined in `yamit_scrape/models.py`, Task 1):

```python
from dataclasses import dataclass, field

@dataclass
class ShopProduct:
    name: str
    url: str
    regular_price: str          # "" if unknown; may be a "min-max" range
    sale_price: str             # "" if not on sale
    is_variable: bool
    tags: list[str] = field(default_factory=list)   # product_cat-* slugs (categories + brand)

@dataclass
class Row:
    name: str
    attributes: str   # "מידה=L|צבע=כחול"  (name=value pairs, '|'-joined; "" if none)
    sku: str
    regular_price: str
    sale_price: str
    stock: str        # "קיים במלאי" / "אזל" / "נשארו במלאי רק 1" / ""
    tags: str         # "wingfoil|foils|duotone"  (rendered, '|'-joined)
    url: str
```

> **Attributes column note (reconciles the spec's illustrative size/color columns):** variation
> attributes are stored in ONE `attributes` column as `name=value` pairs, not fixed `מידה`/`צבע`
> columns. This honors the spec's "attribute set is not hardcoded to size/color" — the search app
> derives size and color facets by splitting this column, exactly as it does for `tags`.

---

### Task 1: Package skeleton, models, and http module

**Files:**
- Create: `yamit_scrape/__init__.py`
- Create: `yamit_scrape/models.py`
- Create: `yamit_scrape/http.py`
- Create: `tests/conftest.py`
- Modify: `.gitignore` (allow test fixtures)
- Test: `tests/test_http.py`

**Interfaces:**
- Produces:
  - `yamit_scrape.http.BASE_URL: str`, `HEADERS: dict`, `DELAY: float`
  - `get_soup(url: str, retries: int = 3) -> BeautifulSoup | None`
  - `get_text(url: str, retries: int = 3) -> str | None`
  - `norm(url: str) -> str`  (unquote + lowercase + strip trailing slash)
  - `models.ShopProduct`, `models.Row` (see contracts above)

- [ ] **Step 1: Install pytest**

Run: `/opt/homebrew/bin/python3 -m pip install pytest --break-system-packages`
Expected: `Successfully installed pytest-...` (or "already satisfied")

- [ ] **Step 2: Allow test fixtures past .gitignore**

Add these two lines to the end of `.gitignore`:

```
# Test fixtures (override the *.html / snapshot ignores above)
!tests/fixtures/
!tests/fixtures/**
```

- [ ] **Step 3: Write `yamit_scrape/__init__.py`**

```python
"""Yamit product-first scraper package."""
__version__ = "2.0.0"
```

- [ ] **Step 4: Write `yamit_scrape/models.py`**

Paste the `ShopProduct` and `Row` dataclasses from the Data contracts block above verbatim.

- [ ] **Step 5: Write the failing test for `norm`**

Create `tests/test_http.py`:

```python
from yamit_scrape.http import norm

def test_norm_unquotes_lowercases_and_strips_slash():
    url = "https://Yamitysb.co.il/product-category/%D7%92%D7%9C%D7%99%D7%A9%D7%94/"
    assert norm(url) == "https://yamitysb.co.il/product-category/גלישה"

def test_norm_is_idempotent():
    u = "https://yamitysb.co.il/product/foo"
    assert norm(u) == norm(u + "/")
```

- [ ] **Step 6: Run test to verify it fails**

Run: `cd "$(git rev-parse --show-toplevel)" && /opt/homebrew/bin/python3 -m pytest tests/test_http.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'yamit_scrape.http'`

- [ ] **Step 7: Write `yamit_scrape/http.py`**

```python
from __future__ import annotations
import time
from urllib.parse import unquote
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://yamitysb.co.il"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml",
}
DELAY = 0.4

def norm(url: str) -> str:
    """Normalize a URL for comparison: unquote + lowercase + strip trailing slash."""
    return unquote(url).lower().rstrip("/")

def get_text(url: str, retries: int = 3) -> str | None:
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            return r.text
        except Exception as e:
            if attempt == retries - 1:
                print(f"    ⚠️  נכשל: {e}")
                return None
            time.sleep(1.5)

def get_soup(url: str, retries: int = 3) -> BeautifulSoup | None:
    html = get_text(url, retries=retries)
    return BeautifulSoup(html, "html.parser") if html is not None else None
```

- [ ] **Step 8: Write `tests/conftest.py`**

```python
from pathlib import Path
import pytest

@pytest.fixture
def fixtures_dir():
    return Path(__file__).parent / "fixtures"

@pytest.fixture
def read_fixture(fixtures_dir):
    def _read(name):
        return (fixtures_dir / name).read_text(encoding="utf-8")
    return _read
```

- [ ] **Step 9: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_http.py -v`
Expected: 2 passed

- [ ] **Step 10: Commit**

```bash
git add yamit_scrape/__init__.py yamit_scrape/models.py yamit_scrape/http.py tests/conftest.py tests/test_http.py .gitignore
git commit -m "feat: scaffold yamit_scrape package with http + models"
```

---

### Task 2: Shop tile parser

**Files:**
- Create: `yamit_scrape/shop.py`
- Create: `tests/fixtures/shop_page.html`
- Test: `tests/test_shop.py`

**Interfaces:**
- Consumes: `models.ShopProduct`, `http.get_soup`, `http.BASE_URL`, `http.DELAY`
- Produces:
  - `parse_shop_page(soup) -> list[ShopProduct]`
  - `sweep_shop(get_soup=get_soup, delay=DELAY) -> list[ShopProduct]` (Task 3)

- [ ] **Step 1: Create `tests/fixtures/shop_page.html`**

A minimal but realistic WooCommerce listing with one **variable** tile (with tags + del/ins sale price) and one **simple** tile:

```html
<ul class="products">
  <li class="post-123 product type-product product_cat-duotone product_cat-wing product_cat-wingfoil product-type-variable">
    <a href="https://yamitysb.co.il/product/carve-30-dlab/" class="woocommerce-LoopProduct-link">
      <ul class="woo-product-info"><li class="title"><a href="https://yamitysb.co.il/product/carve-30-dlab/">סט כנפיים לפויל CARVE 3.0 D/LAB</a></li></ul>
      <span class="price"><del><span class="woocommerce-Price-amount">4,700&nbsp;₪</span></del><ins><span class="woocommerce-Price-amount">4,200&nbsp;₪</span></ins></span>
    </a>
  </li>
  <li class="post-456 product type-product product_cat-fanatic product_cat-wingfoil product_cat-foils product-type-simple">
    <a href="https://yamitysb.co.il/product/aero-al-3bs/" class="woocommerce-LoopProduct-link">
      <ul class="woo-product-info"><li class="title"><a href="https://yamitysb.co.il/product/aero-al-3bs/">גוף לפויל פיוסלאז׳ AERO AL 3BS</a></li></ul>
      <span class="price"><span class="woocommerce-Price-amount">1,009&nbsp;₪</span></span>
    </a>
  </li>
</ul>
```

- [ ] **Step 2: Write the failing test**

Create `tests/test_shop.py`:

```python
from bs4 import BeautifulSoup
from yamit_scrape.shop import parse_shop_page

def test_parse_shop_page_extracts_two_products(read_fixture):
    soup = BeautifulSoup(read_fixture("shop_page.html"), "html.parser")
    prods = parse_shop_page(soup)
    assert len(prods) == 2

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
```

- [ ] **Step 3: Run test to verify it fails**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_shop.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'yamit_scrape.shop'`

- [ ] **Step 4: Write `yamit_scrape/shop.py` (parser only)**

```python
from __future__ import annotations
import re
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
        url = link_el["href"] if link_el else ""
        if not (name and url):
            continue
        regular, sale = _parse_prices(price_el)
        tags = [c[len("product_cat-"):] for c in classes if c.startswith("product_cat-")]
        is_variable = "product-type-variable" in classes
        products.append(ShopProduct(name, url, regular, sale, is_variable, tags))
    return products
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_shop.py -v`
Expected: 4 passed

- [ ] **Step 6: Commit**

```bash
git add yamit_scrape/shop.py tests/fixtures/shop_page.html tests/test_shop.py
git commit -m "feat: parse shop tiles into ShopProduct with category tags"
```

---

### Task 3: Shop sweep (pagination)

**Files:**
- Modify: `yamit_scrape/shop.py` (add `sweep_shop`)
- Test: `tests/test_shop.py` (add sweep test with a fake fetcher)

**Interfaces:**
- Produces: `sweep_shop(get_soup=..., delay=DELAY) -> list[ShopProduct]` — walks `/shop/`, `/shop/page/2/`, … until a page yields zero products; returns all, de-duplicated by product URL (first occurrence wins).

- [ ] **Step 1: Write the failing test (injected fake fetcher, no network)**

Add to `tests/test_shop.py`:

```python
from yamit_scrape.shop import sweep_shop

def test_sweep_paginates_until_empty(read_fixture):
    page_html = read_fixture("shop_page.html")
    empty_html = "<ul class='products'></ul>"
    calls = []
    def fake_get_soup(url):
        calls.append(url)
        from bs4 import BeautifulSoup
        # page 1 and 2 return products, page 3 is empty -> stop
        html = page_html if "/page/3/" not in url and url.count("page") == 0 or "/page/2/" in url else empty_html
        return BeautifulSoup(html, "html.parser")
    prods = sweep_shop(get_soup=fake_get_soup, delay=0)
    # 2 product pages x 2 tiles, deduped by URL -> 2 unique products
    assert {p.url for p in prods} == {
        "https://yamitysb.co.il/product/carve-30-dlab/",
        "https://yamitysb.co.il/product/aero-al-3bs/",
    }
    assert any("/shop/page/3/" in c for c in calls)  # it probed until empty
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_shop.py::test_sweep_paginates_until_empty -v`
Expected: FAIL with `ImportError: cannot import name 'sweep_shop'`

- [ ] **Step 3: Add `sweep_shop` to `yamit_scrape/shop.py`**

```python
import time

def sweep_shop(get_soup=_default_get_soup, delay: float = DELAY) -> list[ShopProduct]:
    """Walk /shop/page/N/ until a page yields no products. Dedupe by URL."""
    seen: set[str] = set()
    out: list[ShopProduct] = []
    page = 1
    while True:
        url = f"{BASE_URL}/shop/" if page == 1 else f"{BASE_URL}/shop/page/{page}/"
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_shop.py -v`
Expected: 5 passed

- [ ] **Step 5: Live smoke check (manual, network)**

Run: `/opt/homebrew/bin/python3 -c "from yamit_scrape.shop import sweep_shop; ps=sweep_shop(); print('products:',len(ps)); print('foils present:', any('foils' in p.tags for p in ps))"`
Expected: `products:` a few hundred; `foils present: True`

- [ ] **Step 6: Commit**

```bash
git add yamit_scrape/shop.py tests/test_shop.py
git commit -m "feat: sweep all shop pages with URL dedupe"
```

---

### Task 4: Product enrichment with named-attribute variations

**Files:**
- Create: `yamit_scrape/product.py`
- Create: `tests/fixtures/product_variations.json`
- Test: `tests/test_product.py`

**Interfaces:**
- Consumes: `models.Row`, `models.ShopProduct`, `http.get_soup`, `http.BASE_URL`, `http.HEADERS`, `http.DELAY`
- Produces:
  - `parse_stock(availability_html: str) -> str`
  - `render_attributes(pairs: list[tuple[str, str]]) -> str`  → `"מידה=L|צבע=כחול"`
  - `parse_variation(v: dict) -> dict | None`  → `{"sku","regular_price","sale_price","stock","attributes"}` where `attributes` is `list[tuple[str,str]]`
  - `fetch_product_rows(sp: ShopProduct, tags_str: str, get_soup=...) -> list[Row]`

- [ ] **Step 1: Create `tests/fixtures/product_variations.json`**

Two visible variations of a foil, size attribute only, one on sale, one out of stock:

```json
[
  {"variation_is_visible": true, "sku": "CARVE30-1300",
   "display_regular_price": 4700, "display_price": 4200,
   "attributes": {"attribute_pa_size": "1300"},
   "availability_html": "<p class=\"stock in-stock\">קיים במלאי</p>"},
  {"variation_is_visible": true, "sku": "CARVE30-1500",
   "display_regular_price": 4700, "display_price": 4700,
   "attributes": {"attribute_pa_size": "1500"},
   "availability_html": "<p class=\"stock out-of-stock\">אזל מהמלאי</p>"}
]
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_product.py`:

```python
import json
from yamit_scrape.product import parse_stock, render_attributes, parse_variation

def test_parse_stock_out_of_stock():
    assert parse_stock('<p class="stock out-of-stock">אזל מהמלאי</p>') == "אזל"

def test_parse_stock_in_stock_returns_text():
    assert parse_stock('<p class="stock in-stock">קיים במלאי</p>') == "קיים במלאי"

def test_parse_stock_empty():
    assert parse_stock("") == ""

def test_render_attributes_joins_name_value_pairs():
    assert render_attributes([("מידה", "L"), ("צבע", "כחול")]) == "מידה=L|צבע=כחול"
    assert render_attributes([]) == ""

def test_parse_variation_on_sale_keeps_named_attribute(read_fixture):
    v = json.loads(read_fixture("product_variations.json"))[0]
    row = parse_variation(v)
    assert row["sku"] == "CARVE30-1300"
    assert row["regular_price"] == "4700"
    assert row["sale_price"] == "4200"
    assert row["stock"] == "קיים במלאי"
    assert row["attributes"] == [("size", "1300")]

def test_parse_variation_not_on_sale_and_out_of_stock(read_fixture):
    v = json.loads(read_fixture("product_variations.json"))[1]
    row = parse_variation(v)
    assert row["sale_price"] == ""       # equal reg/price -> no sale
    assert row["stock"] == "אזל"
    assert row["attributes"] == [("size", "1500")]

def test_parse_variation_skips_invisible():
    assert parse_variation({"variation_is_visible": False}) is None
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_product.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'yamit_scrape.product'`

- [ ] **Step 4: Write `yamit_scrape/product.py`**

```python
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_product.py -v`
Expected: 7 passed

- [ ] **Step 6: Add a `fetch_product_rows` test with a fake fetcher**

Add to `tests/test_product.py`:

```python
from bs4 import BeautifulSoup
from yamit_scrape.product import fetch_product_rows
from yamit_scrape.models import ShopProduct

def test_fetch_product_rows_variable_one_row_per_variation(read_fixture):
    vjson = read_fixture("product_variations.json")
    html = f'<form class="variations_form" data-product_variations=' + "'" + vjson + "'" + f' data-product_id="1"></form>'
    sp = ShopProduct("Carve 3.0", "https://x/product/carve/", "4700", "", True, ["foils", "wingfoil"])
    rows = fetch_product_rows(sp, "foils|wingfoil", get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 2
    assert rows[0].tags == "foils|wingfoil"
    assert rows[0].attributes == "size=1300"
    assert rows[1].stock == "אזל"

def test_fetch_product_rows_simple_single_row():
    html = '<span class="sku">AERO-AL</span><p class="stock in-stock">קיים במלאי</p>'
    sp = ShopProduct("Aero AL", "https://x/product/aero/", "1009", "", False, ["foils"])
    rows = fetch_product_rows(sp, "foils", get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 1
    assert rows[0].sku == "AERO-AL"
    assert rows[0].attributes == ""
    assert rows[0].regular_price == "1009"
```

- [ ] **Step 7: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_product.py -v`
Expected: 9 passed

- [ ] **Step 8: Commit**

```bash
git add yamit_scrape/product.py tests/fixtures/product_variations.json tests/test_product.py
git commit -m "feat: enrich products into per-variation rows with named attributes"
```

---

### Task 5: Sitemap completeness cross-check

**Files:**
- Create: `yamit_scrape/sitemap.py`
- Create: `tests/fixtures/product_sitemap.xml`
- Test: `tests/test_sitemap.py`

**Interfaces:**
- Consumes: `http.BASE_URL`, `http.get_text`, `http.norm`
- Produces:
  - `parse_sitemap_urls(xml: str) -> set[str]` (pure) — product URLs from one sitemap file
  - `product_sitemap_urls(get_text=...) -> set[str]` (network) — union across `product-sitemap.xml`, `product-sitemap2.xml`, `product-sitemap3.xml`, normalized
  - `find_missing(shop_urls, sitemap_urls) -> list[str]` (pure) — normalized sitemap URLs not in shop set

- [ ] **Step 1: Create `tests/fixtures/product_sitemap.xml`**

```xml
<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://yamitysb.co.il/product/carve-30-dlab/</loc></url>
  <url><loc>https://yamitysb.co.il/product/aero-al-3bs/</loc></url>
  <url><loc>https://yamitysb.co.il/product/hidden-old-thing/</loc></url>
</urlset>
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_sitemap.py`:

```python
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_sitemap.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'yamit_scrape.sitemap'`

- [ ] **Step 4: Write `yamit_scrape/sitemap.py`**

```python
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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_sitemap.py -v`
Expected: 2 passed

- [ ] **Step 6: Commit**

```bash
git add yamit_scrape/sitemap.py tests/fixtures/product_sitemap.xml tests/test_sitemap.py
git commit -m "feat: add product-sitemap completeness cross-check"
```

---

### Task 6: Tag slug→name map and rendering

**Files:**
- Create: `yamit_scrape/tags.py`
- Create: `tests/fixtures/shop_nav.html`
- Test: `tests/test_tags.py`

**Interfaces:**
- Consumes: `http.BASE_URL`
- Produces:
  - `build_slug_name_map(soup) -> dict[str, str]` (pure) — maps `product-category` slug → link text (Hebrew name)
  - `render_tags(slugs: list[str], name_map: dict[str, str]) -> str` (pure) — map each slug to its name (fallback = slug), `'|'`-join, de-duplicated preserving order

- [ ] **Step 1: Create `tests/fixtures/shop_nav.html`**

```html
<nav>
  <a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a>
  <a href="https://yamitysb.co.il/product-category/surf/wingfoil/">ווינג פויל</a>
  <a href="https://yamitysb.co.il/product-category/surf/wingfoil/boards/">גלשנים</a>
  <a href="https://yamitysb.co.il/about/">עלינו</a>
</nav>
```

- [ ] **Step 2: Write the failing tests**

Create `tests/test_tags.py`:

```python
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_tags.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'yamit_scrape.tags'`

- [ ] **Step 4: Write `yamit_scrape/tags.py`**

```python
from __future__ import annotations
import re
from bs4 import BeautifulSoup

_CAT_RE = re.compile(r"/product-category/[^?]*?/([^/?#]+)/?$")

def build_slug_name_map(soup: BeautifulSoup) -> dict[str, str]:
    """Map product-category slug -> human link text, from any category <a> on the page."""
    out: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        if "/product-category/" not in a["href"]:
            continue
        m = _CAT_RE.search(a["href"])
        name = a.get_text(strip=True)
        if m and name:
            slug = m.group(1)
            out.setdefault(slug, name)
    return out

def render_tags(slugs: list[str], name_map: dict[str, str]) -> str:
    seen: set[str] = set()
    rendered: list[str] = []
    for slug in slugs:
        label = name_map.get(slug, slug)
        if label not in seen:
            seen.add(label)
            rendered.append(label)
    return "|".join(rendered)
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_tags.py -v`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add yamit_scrape/tags.py tests/fixtures/shop_nav.html tests/test_tags.py
git commit -m "feat: render category slugs to Hebrew tag labels with fallback"
```

---

### Task 7: CSV output

**Files:**
- Create: `yamit_scrape/output.py`
- Test: `tests/test_output.py`

**Interfaces:**
- Consumes: `models.Row`
- Produces:
  - `HEADERS_HE: list[tuple[str, str]]` — ordered `(Row-field, Hebrew-header)` pairs
  - `write_csv(rows: list[Row], path: str) -> None` — utf-8-sig, Hebrew header row first

- [ ] **Step 1: Write the failing test**

Create `tests/test_output.py`:

```python
import csv
from yamit_scrape.models import Row
from yamit_scrape.output import write_csv

def test_write_csv_headers_and_row(tmp_path):
    rows = [Row(name="Carve", attributes="size=1300", sku="C-1300",
                regular_price="4700", sale_price="4200", stock="קיים במלאי",
                tags="ווינג פויל|פויל", url="https://x/product/carve/")]
    out = tmp_path / "out.csv"
    write_csv(rows, str(out))
    with open(out, encoding="utf-8-sig", newline="") as f:
        r = list(csv.reader(f))
    assert r[0] == ["שם מוצר", "מאפיינים", 'מק"ט', "מחיר רגיל (₪)",
                    "מחיר מבצע (₪)", "מלאי", "תגיות", "URL מוצר"]
    assert r[1] == ["Carve", "size=1300", "C-1300", "4700", "4200",
                    "קיים במלאי", "ווינג פויל|פויל", "https://x/product/carve/"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_output.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'yamit_scrape.output'`

- [ ] **Step 3: Write `yamit_scrape/output.py`**

```python
from __future__ import annotations
import csv
from dataclasses import asdict
from .models import Row

HEADERS_HE: list[tuple[str, str]] = [
    ("name", "שם מוצר"),
    ("attributes", "מאפיינים"),
    ("sku", 'מק"ט'),
    ("regular_price", "מחיר רגיל (₪)"),
    ("sale_price", "מחיר מבצע (₪)"),
    ("stock", "מלאי"),
    ("tags", "תגיות"),
    ("url", "URL מוצר"),
]

def write_csv(rows: list[Row], path: str) -> None:
    fields = [f for f, _ in HEADERS_HE]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([he for _, he in HEADERS_HE])
        for row in rows:
            d = asdict(row)
            w.writerow([d[f] for f in fields])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_output.py -v`
Expected: 1 passed

- [ ] **Step 5: Commit**

```bash
git add yamit_scrape/output.py tests/test_output.py
git commit -m "feat: write per-variation rows to Hebrew-headered CSV"
```

---

### Task 8: Orchestrator + live end-to-end verification

**Files:**
- Modify: `yamit_scraper.py` (replace body with the new pipeline)
- Modify: `CONTEXT.md` (update the scrape-flow description)
- Test: full-suite run + live smoke run

**Interfaces:**
- Consumes: `shop.sweep_shop`, `tags.build_slug_name_map`, `tags.render_tags`, `product.fetch_product_rows`, `sitemap.product_sitemap_urls`, `sitemap.find_missing`, `output.write_csv`, `http.get_soup`, `http.norm`, `http.BASE_URL`

- [ ] **Step 1: Replace `yamit_scraper.py` with the orchestrator**

```python
"""
Yamit Product Scraper (product-first)
=====================================
Sweeps every catalog product from /shop/, enriches each with exact
per-variation SKU/price/stock, tags each with all its categories+brand,
cross-checks completeness against the product sitemap.

Run on the Mac (sandbox blocks HTTPS — see CONTEXT.md):
    /opt/homebrew/bin/python3 yamit_scraper.py
Output: yamit_products_YYYY-MM-DD.csv
"""
from __future__ import annotations
import time
from datetime import date
from yamit_scrape.http import BASE_URL, DELAY, get_soup, norm
from yamit_scrape.shop import sweep_shop
from yamit_scrape.product import fetch_product_rows
from yamit_scrape.sitemap import product_sitemap_urls, find_missing
from yamit_scrape.tags import build_slug_name_map, render_tags
from yamit_scrape.output import write_csv

def main() -> None:
    print("=" * 55)
    print("🏄  Yamit Product Scraper (product-first)")
    print("=" * 55 + "\n")

    print("📂 סורק את כל המוצרים מ-/shop/ ...")
    shop_products = sweep_shop()
    print(f"   נמצאו {len(shop_products)} מוצרים בקטלוג\n")

    # slug -> Hebrew name map from the shop nav (best-effort)
    seed = get_soup(f"{BASE_URL}/shop/")
    name_map = build_slug_name_map(seed) if seed else {}

    print("🔍 שולף מק\"טים ווריאציות...")
    all_rows = []
    for i, sp in enumerate(shop_products, 1):
        if i % 25 == 0:
            print(f"   {i}/{len(shop_products)}...")
        tags_str = render_tags(sp.tags, name_map)
        all_rows.extend(fetch_product_rows(sp, tags_str))
        time.sleep(DELAY)

    # completeness cross-check
    shop_urls = {norm(sp.url) for sp in shop_products}
    missing = find_missing(shop_urls, product_sitemap_urls())

    out = f"yamit_products_{date.today()}.csv"
    write_csv(all_rows, out)

    on_sale = sum(1 for r in all_rows if r.sale_price)
    out_of_stock = sum(1 for r in all_rows if r.stock == "אזל")
    print("\n" + "=" * 55)
    print(f"✅ נשמר: {out}")
    print(f"📦 מוצרים: {len(shop_products)} · שורות (וריאציות): {len(all_rows)}")
    print(f"   במבצע: {on_sale} · אזל מהמלאי: {out_of_stock}")
    print(f"   מוצרים בסייטמאפ שלא בקטלוג (לבדיקה): {len(missing)}")
    if missing:
        for u in missing[:10]:
            print(f"      • {u}")
    print("=" * 55)

if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run the full test suite**

Run: `/opt/homebrew/bin/python3 -m pytest tests/ -v`
Expected: all tests pass (22+ passed)

- [ ] **Step 3: Live end-to-end run (network, ~20-30 min)**

Run: `/opt/homebrew/bin/python3 yamit_scraper.py`
Expected: prints product + variation counts; writes `yamit_products_<today>.csv`.

- [ ] **Step 4: Verify the foils regression is fixed**

Run:
```bash
/opt/homebrew/bin/python3 -c "
import csv, glob
f=sorted(glob.glob('yamit_products_*.csv'))[-1]
rows=list(csv.reader(open(f,encoding='utf-8-sig')))
hdr=rows[0]; ti=hdr.index('תגיות'); ni=hdr.index('שם מוצר')
foils=[r for r in rows[1:] if 'foils' in r[ti] or 'פויל' in r[ti]]
print('rows tagged foils:', len(foils))
print('has Carve foil set:', any('CARVE' in r[ni].upper() for r in foils))
print('has a mast (תורן):', any('תורן' in r[ni] for r in foils))
"
```
Expected: `rows tagged foils:` ≥ 21; `has Carve foil set: True`; `has a mast (תורן): True`

- [ ] **Step 5: Update `CONTEXT.md`**

Replace the "Scheduled Task Architecture" fenced block's `python3 yamit_scraper.py --sku` line with `python3 yamit_scraper.py` (the `--sku` flag no longer exists; SKUs/variations are always fetched). Update the "Known Limitations" note that references `--sku` mode to describe the always-on per-product enrichment. Update the "File Paths" table if needed. Keep the interpreter as `/opt/homebrew/bin/python3`.

- [ ] **Step 6: Commit**

```bash
git add yamit_scraper.py CONTEXT.md
git commit -m "feat: product-first orchestrator replaces category walk"
```

---

## Self-Review

**Spec coverage:**
- Product-first shop sweep (no category loss) → Tasks 2–3. ✓
- Per-variation SKU/price/stock/size/color → Task 4. ✓
- Multi-valued tags from `product_cat-*`, keep all slugs → Tasks 2 (extract) + 6 (render). ✓
- Keep out-of-stock (`אזל`) → Task 4 `parse_stock`; verified in summary Task 8. ✓
- Sitemap completeness cross-check, log anomalies → Task 5 + Task 8 summary. ✓
- slug→Hebrew-name map with slug fallback → Task 6. ✓
- CSV schema (name, attributes, sku, prices, stock, tags, url) → Task 7. ✓
- Runs on the Mac via Desktop Commander, daily batch → orchestrator + CONTEXT.md update Task 8. ✓
- Foils regression fixed → Task 8 Step 4 verification. ✓
- `/wp-json` avoided → no task touches it. ✓

**Placeholder scan:** No TBD/TODO; every code step shows full code; every test shows real assertions. ✓

**Type consistency:** `ShopProduct`/`Row` defined in Task 1 and used unchanged in Tasks 2/4/7. `fetch_product_rows(sp, tags_str, get_soup=...)` signature matches its call in Task 8. `render_tags(slugs, name_map)` and `build_slug_name_map(soup)` match Task 8 usage. `find_missing(shop_urls, sitemap_urls)` argument order matches Task 8. ✓

**Deviation logged:** spec's illustrative `מידה`/`צבע` columns are implemented as one `מאפיינים` (attributes) `name=value` column — documented in File Structure note, consistent with the spec's "not hardcoded to size/color" requirement.

---

## Addendum: Scope & Readable Tags (post-live-run)

Amends per `docs/superpowers/specs/2026-07-12-scope-and-tags-delta.md`. The first live run
fixed the foils regression but revealed (1) `/shop/` is the whole store (kept — user chose
"whole store, tagged by department") and (2) tile `product_cat-*` slugs are numeric IDs, not
names. Fix: read readable category names + department + brand from each product page's
`.posted_in` block. Tasks 9–11 below.

Global constraint for these tasks: department mapping is
`{"surf": "גלישה", "גלישה": "גלישה", "שייט": "שייט"}`; brand segment is `"מותגים"`;
ignored segment is `"onsale"`; unknown segments pass through as their decoded value.

### Task 9: Category/department/brand extraction from `.posted_in`

**Files:**
- Modify: `yamit_scrape/product.py` (add constants + `parse_categories`)
- Create: `tests/fixtures/product_posted_in.html`
- Test: `tests/test_product.py` (add `parse_categories` tests)

**Interfaces:**
- Produces: `parse_categories(soup) -> dict` with keys `tags: list[str]`, `brand: list[str]`, `department: list[str]` (each de-duplicated, order preserved).

- [ ] **Step 1: Create `tests/fixtures/product_posted_in.html`**

```html
<div class="product_meta">
  <span class="posted_in">Categories:
    <a href="https://yamitysb.co.il/product-category/%d7%9e%d7%95%d7%aa%d7%92%d7%99%d7%9d/duotone/">Duotone</a>,
    <a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a>,
    <a href="https://yamitysb.co.il/product-category/surf/wingfoil/">ווינג פויל</a>,
    <a href="https://yamitysb.co.il/product-category/onsale/sale-surf/">מבצעי גלישה</a>
  </span>
</div>
```

- [ ] **Step 2: Write the failing tests** (add to `tests/test_product.py`)

```python
def test_parse_categories_splits_tags_brand_department(read_fixture):
    from bs4 import BeautifulSoup
    from yamit_scrape.product import parse_categories
    soup = BeautifulSoup(read_fixture("product_posted_in.html"), "html.parser")
    cats = parse_categories(soup)
    assert cats["brand"] == ["Duotone"]                 # מותגים segment -> brand
    assert cats["tags"] == ["פויל", "ווינג פויל"]        # onsale entry excluded
    assert cats["department"] == ["גלישה"]               # surf -> גלישה, deduped to one

def test_parse_categories_empty_when_no_posted_in():
    from bs4 import BeautifulSoup
    from yamit_scrape.product import parse_categories
    soup = BeautifulSoup("<div>no categories here</div>", "html.parser")
    assert parse_categories(soup) == {"tags": [], "brand": [], "department": []}

def test_parse_categories_unknown_segment_passes_through():
    from bs4 import BeautifulSoup
    from yamit_scrape.product import parse_categories
    html = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/שייט/סירות/">סירות</a></span>'
    cats = parse_categories(BeautifulSoup(html, "html.parser"))
    assert cats["tags"] == ["סירות"]
    assert cats["department"] == ["שייט"]
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_product.py -k parse_categories -v`
Expected: FAIL with `ImportError: cannot import name 'parse_categories'`

- [ ] **Step 4: Add to `yamit_scrape/product.py`** (near the top imports add `from urllib.parse import unquote, urlsplit` — note `unquote` is already imported; add `urlsplit`)

```python
DEPARTMENT_LABELS = {"surf": "גלישה", "גלישה": "גלישה", "שייט": "שייט"}
BRAND_SEGMENT = "מותגים"
IGNORE_SEGMENTS = {"onsale"}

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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `/opt/homebrew/bin/python3 -m pytest tests/test_product.py -k parse_categories -v`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add yamit_scrape/product.py tests/fixtures/product_posted_in.html tests/test_product.py
git commit -m "feat: extract readable tags/brand/department from product .posted_in"
```

### Task 10: Wire tags/brand/department through Row, output, orchestrator; retire tags.py

**Files:**
- Modify: `yamit_scrape/models.py` (add `department`, `brand` to `Row`)
- Modify: `yamit_scrape/product.py` (`fetch_product_rows` drops `tags_str`, derives from `parse_categories`)
- Modify: `yamit_scrape/output.py` (add מחלקה/מותג columns)
- Modify: `yamit_scraper.py` (orchestrator: stop building name-map / render_tags)
- Delete: `yamit_scrape/tags.py`, `tests/test_tags.py`, `tests/fixtures/shop_nav.html`
- Modify: `tests/test_product.py`, `tests/test_output.py` (new signature/columns)

**Interfaces:**
- `Row` gains `department: str` and `brand: str` (between `stock` and `tags`).
- `fetch_product_rows(sp: ShopProduct, get_soup=_default_get_soup) -> list[Row]` — no `tags_str`.

- [ ] **Step 1: Update `Row` in `yamit_scrape/models.py`** — insert two fields so order is: name, attributes, sku, regular_price, sale_price, stock, **department**, **brand**, tags, url:

```python
@dataclass
class Row:
    name: str
    attributes: str
    sku: str
    regular_price: str
    sale_price: str
    stock: str
    department: str
    brand: str
    tags: str
    url: str
```

- [ ] **Step 2: Update `fetch_product_rows` in `yamit_scrape/product.py`**

Change the signature to `def fetch_product_rows(sp: ShopProduct, get_soup=_default_get_soup) -> list[Row]:`. After `soup = get_soup(sp.url)` / `if soup is None: return []`, add:

```python
    cats = parse_categories(soup)
    department = "|".join(cats["department"])
    brand = "|".join(cats["brand"])
    tags = "|".join(cats["tags"])
```

Then in EVERY `Row(...)` constructed in this function (the variation-loop row AND the simple/fallback row), replace `tags=tags_str` with `department=department, brand=brand, tags=tags`. (Both Row constructions must set all three.)

- [ ] **Step 3: Update `HEADERS_HE` in `yamit_scrape/output.py`** — insert the two columns before `("tags", "תגיות")`:

```python
HEADERS_HE: list[tuple[str, str]] = [
    ("name", "שם מוצר"),
    ("attributes", "מאפיינים"),
    ("sku", 'מק"ט'),
    ("regular_price", "מחיר רגיל (₪)"),
    ("sale_price", "מחיר מבצע (₪)"),
    ("stock", "מלאי"),
    ("department", "מחלקה"),
    ("brand", "מותג"),
    ("tags", "תגיות"),
    ("url", "URL מוצר"),
]
```

- [ ] **Step 4: Update the orchestrator `yamit_scraper.py`**

Remove the import of `build_slug_name_map, render_tags` and the `from yamit_scrape.tags import ...` line; remove the `seed`/`name_map` block; change the per-product loop to:

```python
    all_rows = []
    for i, sp in enumerate(shop_products, 1):
        if i % 25 == 0:
            print(f"   {i}/{len(shop_products)}...")
        all_rows.extend(fetch_product_rows(sp))
        time.sleep(DELAY)
```

(`get_soup` and `norm` imports are still needed for the sitemap cross-check; keep them. `build_slug_name_map`/`render_tags` are gone.)

- [ ] **Step 5: Delete the now-unused tag-map module and its tests**

```bash
git rm yamit_scrape/tags.py tests/test_tags.py tests/fixtures/shop_nav.html
```

- [ ] **Step 6: Fix `tests/test_product.py` for the new signature**

The two `fetch_product_rows` tests currently pass a `tags_str` positional arg and assert `.tags`. Update them: drop the `tags_str` arg, embed a `.posted_in` block in the injected HTML, and assert the derived fields. Replace both tests with:

```python
def test_fetch_product_rows_variable_one_row_per_variation(read_fixture):
    from bs4 import BeautifulSoup
    from yamit_scrape.product import fetch_product_rows
    from yamit_scrape.models import ShopProduct
    vjson = read_fixture("product_variations.json")
    posted = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/%d7%9e%d7%95%d7%aa%d7%92%d7%99%d7%9d/duotone/">Duotone</a><a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a></span>'
    html = posted + '<form class="variations_form" data-product_variations=' + "'" + vjson + "'" + ' data-product_id="1"></form>'
    sp = ShopProduct("Carve 3.0", "https://x/product/carve/", "4700", "", True, [])
    rows = fetch_product_rows(sp, get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 2
    assert rows[0].department == "גלישה"
    assert rows[0].brand == "Duotone"
    assert rows[0].tags == "פויל"
    assert rows[0].attributes == "size=1300"
    assert rows[1].stock == "אזל"

def test_fetch_product_rows_simple_single_row():
    from bs4 import BeautifulSoup
    from yamit_scrape.product import fetch_product_rows
    from yamit_scrape.models import ShopProduct
    posted = '<span class="posted_in"><a href="https://yamitysb.co.il/product-category/surf/wingfoil/foils/">פויל</a></span>'
    html = posted + '<span class="sku">AERO-AL</span><p class="stock in-stock">קיים במלאי</p>'
    sp = ShopProduct("Aero AL", "https://x/product/aero/", "1009", "", False, [])
    rows = fetch_product_rows(sp, get_soup=lambda u: BeautifulSoup(html, "html.parser"))
    assert len(rows) == 1
    assert rows[0].sku == "AERO-AL"
    assert rows[0].department == "גלישה"
    assert rows[0].tags == "פויל"
    assert rows[0].regular_price == "1009"
```

- [ ] **Step 7: Fix `tests/test_output.py` for the new columns**

Replace the test with one that includes the two new fields and headers:

```python
import csv
from yamit_scrape.models import Row
from yamit_scrape.output import write_csv

def test_write_csv_headers_and_row(tmp_path):
    rows = [Row(name="Carve", attributes="size=1300", sku="C-1300",
                regular_price="4700", sale_price="4200", stock="קיים במלאי",
                department="גלישה", brand="Duotone", tags="פויל",
                url="https://x/product/carve/")]
    out = tmp_path / "out.csv"
    write_csv(rows, str(out))
    with open(out, encoding="utf-8-sig", newline="") as f:
        r = list(csv.reader(f))
    assert r[0] == ["שם מוצר", "מאפיינים", 'מק"ט', "מחיר רגיל (₪)",
                    "מחיר מבצע (₪)", "מלאי", "מחלקה", "מותג", "תגיות", "URL מוצר"]
    assert r[1] == ["Carve", "size=1300", "C-1300", "4700", "4200",
                    "קיים במלאי", "גלישה", "Duotone", "פויל", "https://x/product/carve/"]
```

- [ ] **Step 8: Run the full suite**

Run: `/opt/homebrew/bin/python3 -m pytest tests/ -v`
Expected: all pass (test_tags.py gone; product/output updated). No import errors from the deleted `tags` module.

- [ ] **Step 9: Smoke-check the orchestrator imports**

Run: `/opt/homebrew/bin/python3 -c "import yamit_scraper; from yamit_scrape.product import fetch_product_rows, parse_categories; print('ok')"`
Expected: `ok` (no reference to the deleted `yamit_scrape.tags`).

- [ ] **Step 10: Commit**

```bash
git add -A
git commit -m "feat: department + brand columns, readable tags; retire nav tag-map"
```

### Task 11: Live re-run + verification (controller-owned)

Not a subagent task — the controller runs the ~20-30 min live scrape and verifies:
- foils still present (≥ 21 wing-foil foils; CARVE + mast),
- tags are readable (numeric-slug share ~0%),
- `מחלקה` (department) populated (watersports rows show גלישה; boating shows שייט),
- `מותג` (brand) populated (e.g. Duotone, JOBE),
- product/row counts in the same order as the first run (~2647 / ~4774).
