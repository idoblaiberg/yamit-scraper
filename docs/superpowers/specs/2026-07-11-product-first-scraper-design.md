# Product-First Scraper Redesign — Design Spec

**Date:** 2026-07-11
**Status:** Approved (pending spec review)
**Supersedes scraping strategy in:** `yamit_scraper.py`

---

## Problem

The current scraper (`yamit_scraper.py`) is **category-driven**: it discovers category
URLs from a single seed page, then scrapes products under each discovered category,
deduplicating by product URL (first category wins). This has two consequences:

1. **Silent product loss.** If a category is not discovered, every product unique to
   that category is dropped. This actually happened: the entire **Wing-Foil → Foils**
   subcategory (21 products), plus **Boards** (15) and **Wing/כנפות** (9), were missing
   from the last scrape — ~42 products absent from `yamit_products.csv`.
   - Root cause: `discover_categories` matches links with an absolute-URL `startswith`
     against the **Hebrew** parent slug `…/product-category/גלישה/ווינג-פויל/`. Foils /
     Boards / Wing are linked only as (a) domain-relative URLs (no host → fail the
     absolute-prefix test) or (b) absolute **English** slugs `…/surf/wingfoil/…` (don't
     match the Hebrew prefix). "Gear" slipped in only because it happened to also have
     an absolute Hebrew-variant link.
2. **Single category per product.** Each product keeps only the first category it was
   crawled under, discarding the fact that products legitimately belong to several
   (a foil part under wing/kite/windsurf; a wetshirt/helmet across sports).

## Goal

Feed a **daily** (batch, not on-demand) product-search app. Per purchasable unit the app
needs: **name, exact price, exact SKU, per-variation size/color availability and stock,
a link to the product page, and a full set of filterable tags** (sport, category,
subcategory, brand). Search combines free text (Fuse.js) with tag filters, e.g. "narrow
to `foils`, then text `Carve`".

## Non-Goals

- Real-time / on-demand scraping. Daily batch is fine; ~20–30 min runtime is acceptable.
- WooCommerce REST / Store API — confirmed **blocked** (all `/wp-json/` returns 401).

---

## Architecture

Three stages: **Enumerate → Enrich → Validate + Write.**

```
[Enumerate]  Sweep /shop/page/N/ until an empty page.
             Per product tile, capture:
               - name, product URL
               - price range, sale flag
               - product-type-variable flag
               - ALL category tags from post_class: product_cat-<slug>
                    │
                    ▼
[Enrich]     For each product URL, fetch the product page:
               - simple product   → 1 row  (SKU, price, sale, stock)
               - variable product → 1 row per VISIBLE variation
                    (size, color, SKU, exact price, exact stock)
             Reuse existing fetch_variations() incl. the AJAX path for
             products with 30+ variations.
                    │
                    ▼
[Validate]   Build the product-sitemap URL set (product-sitemap.xml,
             product-sitemap2.xml, product-sitemap3.xml). Any sitemap
             product URL not seen in the shop sweep → log as an anomaly
             (do NOT silently drop). Write CSV.
```

### Why shop-sweep, not category-walk

- `/shop/` is the default WooCommerce archive of **all** products, independent of the
  category tree — so a missed/renamed category can no longer drop products.
- The **tags live on the shop tile**, not the product page. Confirmed: shop tiles carry
  `product_cat-duotone product_cat-wing product_cat-wingfoil …` (WooCommerce `post_class()`
  emits one `product_cat-<slug>` per category the product belongs to). Product-page
  `<body>` does **not** carry these classes, and breadcrumbs are disabled. So the tile is
  the source of truth for the tag set.

### Confirmed site facts (probed 2026-07-11)

- `/wp-json/*` → 401 (REST/Store API unavailable).
- `/shop/` and `/shop/page/2/` → 200, 12 products/page, `li.product` tiles.
- Shop tile classes include `product_cat-<slug>` for every category + brand.
- Product sitemaps: `product-sitemap.xml` (1000 URLs), `product-sitemap2.xml`,
  `product-sitemap3.xml` — used only for the completeness cross-check.

---

## Output Model

**One row per purchasable unit** (simple product = 1 row; variable product = 1 row per
visible variation). Every variation row carries the product-level fields (name, URL, tags).

| Column (He header) | Field | Source | Example |
|---|---|---|---|
| שם מוצר | name | shop tile | סט כנפיים לפויל CARVE 3.0 D/LAB |
| מידה | size | variation attribute | 1300 |
| צבע | color | variation attribute | כחול |
| מק"ט | sku | variation / product | DTX-CARVE30-1300 |
| מחיר רגיל (₪) | regular_price | variation | 4700 |
| מחיר מבצע (₪) | sale_price | variation | 4200 |
| מלאי | stock | variation | קיים / אזל / נשאר 1 |
| תגיות | tags | tile `product_cat-*` | `wingfoil \| foils \| duotone` |
| URL מוצר | url | shop tile | https://…/product/… |

Notes:
- **Tags** are pipe-delimited (`\|`). **Keep all** slugs — including brand (`duotone`) and
  both English and Hebrew category slugs. More filtering power; the search app groups them.
- **Variation attributes captured as name→value**, so *size* and *color* are separate,
  distinctly-filterable facets. This improves on the current `attr_1/attr_2`, which stores
  bare values and loses the attribute name. Attribute set is not hardcoded to size/color —
  whatever attributes a product defines are captured as named columns/facets.
- **Out-of-stock kept** (`stock=אזל`) so sold-out items remain searchable.
- A **slug→Hebrew-name map**, built once per run from the category sitemap
  (`product_cat-sitemap.xml`) / category pages, lets the app display readable tag labels.
  If a slug has no mapped name, fall back to the raw slug.

---

## Completeness & Validation

- Primary scope = **catalog-visible** products (the shop sweep). This is the correct
  scope for a purchasable-product search app.
- The product-sitemap set is a **cross-check only**: sitemap-product URLs not covered by
  the sweep are **logged** (count + sample), never silently dropped. This surfaces
  hidden/excluded products for manual review.
- Daily Slack summary reports: total products, total variation rows, on-sale count,
  out-of-stock count, and sitemap-only anomaly count.

## Performance

- Daily batch. ~0.4 s inter-request delay (unchanged, polite).
- Fetch budget ≈ shop pages (dozens) + one page per product + AJAX calls for
  30+-variation products. Target ≤ 30 min, same order as today's `--sku` mode.
- Runs on the Mac via Desktop Commander (sandbox blocks outbound HTTPS — see `CONTEXT.md`).

## Reused vs New Code

- **Reuse:** `get_soup`, `parse_prices`, `_parse_stock`, `_parse_variation`,
  `fetch_variations` (+ `_fetch_via_ajax`), CSV writing, the Desktop-Commander/Slack
  scheduled-task wrapper.
- **New / rewritten:** shop-sweep enumeration (replaces `discover_categories` +
  `SURF_ROOTS` category walk); tag extraction from `product_cat-*` tile classes;
  named-attribute variation columns; sitemap cross-check; slug→name map.
- **Removed:** `SURF_ROOTS`, `discover_categories`, `cat_name_from_url`, single-category
  assignment.

## Risks

- Shop pagination end-detection must be robust (stop on first empty `li.product` page;
  `a.next.page-numbers` was unreliable in probing). Cross-check total against sitemap.
- Variation AJAX enumeration for 30+-variation products can be slow (cartesian over
  attribute options) — already present in current code; keep the per-request delay.
- Slug→name map depends on category pages; missing names fall back to slug (non-fatal).

## Open Questions

None outstanding. Decisions locked: **B** (full per-variation enrichment); keep **all**
tags; keep **out-of-stock** items.
