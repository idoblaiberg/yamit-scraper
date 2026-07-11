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
