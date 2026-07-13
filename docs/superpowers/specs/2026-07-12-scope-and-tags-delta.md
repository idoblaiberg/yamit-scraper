# Design Delta — Scope & Readable Tags (post-live-run)

**Date:** 2026-07-12
**Status:** Approved (user decisions recorded below)
**Amends:** `2026-07-11-product-first-scraper-design.md`

## Why

The first live end-to-end run of the product-first scraper succeeded and **fixed the
original foils regression** (64 distinct foil products captured with SKUs). But it exposed
two assumptions in the original spec that did not survive contact with the live site:

1. **`/shop/` is the whole store, not the watersports catalog.** 2647 products; only ~20%
   carry a watersports tag. The rest are marine hardware (plastimo, vetus, harken), boating
   (שייט), inflatables (JOBE), general clothing (O'neill, Gill), rowing, etc.
2. **Shop-tile `product_cat-*` slugs are mostly numeric term IDs** (`4276`, `4294`), not
   readable names. The nav-based slug→name map covered only a minority, so **79% of tag
   occurrences rendered as meaningless numbers** — making the tag-filter feature (the point
   of the redesign) non-functional.

## User Decisions

- **Scope:** *Whole store, tagged by department.* Keep all products; add a clean
  top-level **department** tag so watersports / boating / etc. can be filtered.
- **Tag names:** *Read category names from each product page* (already fetched for
  variations — no extra requests).

## Spike Result (2026-07-12) — source of truth for tags

Product pages carry a WooCommerce **`.posted_in`** block: one `<a>` per directly-assigned
category, each with the **human-readable name** as link text and a `/product-category/…`
href. The **first path segment of that href is the department**. Verified on two products:

| Product | `.posted_in` (name → href first-segment) |
|---|---|
| Wing-foil foil | `Duotone`→מותגים, `Fanatic`→מותגים, `פויל`→surf, `פויל - Foil1`→surf |
| Marine inflatable | `JOBE`→מותגים, `יאכטות וסירות שייט`→שייט, `ספורט מים`→שייט, `שייט`→שייט |

Breadcrumbs are disabled and the product `<body>` has no `product_cat-*` classes, so
`.posted_in` is the reliable per-product source. (The site nav mega-menu also emits
`/product-category/` links, but those are global navigation, not the product's categories —
must select `.posted_in a` specifically, not all category links on the page.)

### Department taxonomy (first path segment → label)

Enumerated from the site nav:

| Segment | Meaning | Handling |
|---|---|---|
| `surf` | Watersports (English slug tree) | department = **גלישה** |
| `גלישה` | Watersports (Hebrew slug tree) | department = **גלישה** (same dept) |
| `שייט` | Boating / marine | department = **שייט** |
| `מותגים` | Brands (cross-cutting) | not a department → **brand** tag |
| `onsale` | Sale flag (cross-cutting) | ignored (sale is already `sale_price`) |
| anything else | legacy/misc top-level slug | department = decoded segment verbatim |

## Changes to the Design

### New tag source (replaces tile slugs + nav name-map)

Tags now come from `.posted_in a` on the product page, parsed in `product.py`:

```
parse_categories(soup) -> {"tags": [name,...], "brand": [name,...], "department": [label,...]}
```

For each `.posted_in a`: name = link text; seg = first `/product-category/` path segment
(url-decoded). Route by `seg`:
- `seg == "מותגים"` → append name to **brand**
- `seg in {"onsale"}` → skip
- else → append name to **tags**, and add `DEPARTMENT_LABELS.get(seg, seg)` to **department**

All three lists are de-duplicated preserving order and `|`-joined for output.

### Output schema (adds two columns)

| Column (He) | Field | Notes |
|---|---|---|
| שם מוצר | name | |
| מאפיינים | attributes | size/color name=value (unchanged) |
| מק"ט | sku | |
| מחיר רגיל (₪) | regular_price | |
| מחיר מבצע (₪) | sale_price | |
| מלאי | stock | |
| **מחלקה** | **department** | NEW — pipe-joined dept labels (usually one) |
| **מותג** | **brand** | NEW — pipe-joined brand names |
| תגיות | tags | now READABLE category names (from `.posted_in`) |
| URL מוצר | url | |

### Consequences

- `fetch_product_rows(sp, get_soup=...)` **drops the `tags_str` parameter** — tags are now
  derived from the product page it already fetches. Signature becomes
  `fetch_product_rows(sp, get_soup=_default_get_soup) -> list[Row]`; each `Row` gets
  `department`, `brand`, `tags` from `parse_categories`.
- The orchestrator no longer builds a slug→name map or calls `render_tags`; the
  `yamit_scrape/tags.py` module and its nav-map approach are **removed**.
- `ShopProduct.tags` (numeric tile slugs) is retained but no longer used for output
  (kept to avoid churning shop.py/tests; documented as unused).
- Scope stays **whole store** (all ~2647 products); the `department` column is how the
  search app narrows to watersports.

## Non-Goals

- Curating away the legacy/junk top-level slugs (e.g. `גלשנים-2`) — they pass through as
  their decoded segment; low volume, harmless.
