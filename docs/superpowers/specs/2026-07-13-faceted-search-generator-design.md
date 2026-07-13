# Faceted Search Generator — Design Spec

**Date:** 2026-07-13
**Status:** Approved
**Amends:** `yamit_search_gen.py` (was built for the old sport/category CSV schema)

## Why

The scraper now emits a new CSV schema (name, attributes, sku, price, sale, stock,
**department**, **brand**, **tags**, url) where department/brand/tags are pipe-joined
multi-value fields. `yamit_search_gen.py` still maps the old single-value schema
(`ענף ספורט`, `קטגוריה`, `תכונה 1/2`) and builds a rigid sport→category drill-down, so
against the new CSV it silently produces a degraded page (empty facets, blank columns).
The new multi-value shape is exactly the "combine any tags" vision — so we replace the
drill-down with faceted filtering.

## Data Layer (`yamit_search_gen.py`)

New `CSV_FIELD_MAP` (Hebrew header → JS key):
`שם מוצר→name, מאפיינים→attributes, מק"ט→sku, מחיר רגיל (₪)→price, מחיר מבצע (₪)→sale,`
`מלאי→stock, מחלקה→department, מותג→brand, תגיות→tags, URL מוצר→url`.

Per row, `load_csv` produces a dict with:
- `department: list[str]`, `brand: list[str]`, `tags: list[str]` — each pipe-split, empty
  segments dropped, whitespace-trimmed.
- `attrs: list[[name, value]]` — parsed from `attributes` (`"size=1300|color=blue"` →
  `[["size","1300"],["color","blue"]]`; a segment with no `=` becomes `[seg, ""]`).
- `attr_text: str` — flattened attrs for search (`"size 1300 color blue"`).
- scalars `name, sku, price, sale, stock, url` (strings, trimmed).

`build_html` embeds: the rows JSON, the full department list (sorted, for always-visible
chips), and the synonym dictionary (unchanged).

## Filter UI (replaces the sport→category drill-down)

- **Department**: inline multi-select chips from the full department list.
- **Brand** and **Tags**: dropdown facet panels ("מותג ▾" / "תגית ▾"). Each panel is a
  multi-select checklist of values **present in the current results** (after all *other*
  filters), each with a count, sorted by count desc then name; a "type to filter options"
  input appears when the list exceeds ~12 items.
- **Active-filters bar**: a chip per active selection (department/brand/tag), each clearable,
  plus a "נקה הכל" (clear all).
- **Combine logic**: `AND` across the three facets + text + stock toggle; `OR` within a
  single facet. Facet option lists/counts recompute from the set filtered by all *other*
  facets (standard faceted search), so counts stay meaningful.

## Text Search

Fuse.js over keys: `name`(3), `tags`(2), `brand`(1.5), `attr_text`(1.5), `sku`(1).
Query is expanded through the existing EN↔HE synonym dictionary before searching. Empty
query = all rows (then facet/stock filters apply).

## Results Table

Columns: `שם מוצר, מאפיינים, מק"ט, מחיר רגיל, מחיר מבצע, מלאי, מחלקה, מותג, תגיות, URL`.
- `מאפיינים` renders `attrs` as `name: value` lines; `מחלקה/מותג/תגיות` render their arrays
  joined by `, `.
- Out-of-stock (`stock == "אזל"`) rows dimmed; sale price strikethrough on regular +
  red sale price (as today). URL is a "פתח" link (new tab, `rel=noopener`).

## Non-Goals (this iteration)

- A dedicated size/color *filter* (attributes are searchable via `attr_text`; a size facet
  is a later add).
- Server-side precomputed facet counts (facets are computed live in JS).
- Visual redesign — keep the existing functional style; only the filter controls change.

## Testing

- **TDD (pytest)** on the data layer: `CSV_FIELD_MAP` coverage, pipe-splitting (incl. empty
  segments), `attributes` parsing (incl. no-`=` segment and empty), `attr_text` flattening,
  and `build_html` producing valid HTML that embeds the rows JSON + department list + the
  new table headers + Fuse keys.
- **Browser end-to-end**: generate against the real `yamit_products_*.csv`, load the page,
  and drive it — text search ("carve"), a department chip, a tag facet ("פויל"), and the
  stock toggle — asserting the result set and facet counts update correctly.
