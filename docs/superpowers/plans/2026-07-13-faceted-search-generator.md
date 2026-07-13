# Faceted Search Generator — Implementation Plan

**Goal:** Rework `yamit_search_gen.py` to consume the new CSV schema and produce a
faceted `yamit_search.html` (department + brand + tags facets + Fuse text search).

**Approach:** Inline implementation with TDD on the Python data layer and browser-driven
verification of the generated UI. Spec: `docs/superpowers/specs/2026-07-13-faceted-search-generator-design.md`.

## Global Constraints
- Interpreter `/opt/homebrew/bin/python3`; pytest for the data layer.
- Self-contained HTML (Fuse.js via CDN, as today); RTL Hebrew; keep existing visual style.
- CSV read as `utf-8-sig`.

## Task 1 — Data layer (TDD)
Files: `yamit_search_gen.py` (CSV_FIELD_MAP, `load_csv`, helpers), `tests/test_search_gen.py`, `tests/fixtures/products_sample.csv`.
- New `CSV_FIELD_MAP` for the 10-column schema.
- `split_multi(s) -> list[str]` (pipe-split, trim, drop empties).
- `parse_attributes(s) -> list[[name,value]]` and `attr_text(pairs) -> str`.
- `load_csv` yields dicts: name, sku, price, sale, stock, url, department[], brand[], tags[], attrs[], attr_text.
- Tests: field-map coverage, pipe-split incl. empty segments, attribute parse incl. no-`=`/empty, attr_text flattening.
- Commit.

## Task 2 — Faceted `build_html` + generate
Files: `yamit_search_gen.py` (`build_html`), `tests/test_search_gen.py` (HTML assertions).
- Embed rows JSON + department list + synonyms.
- JS: department chips (multi-select), brand/tags dropdown facet panels (result-driven counts, type-to-filter when long), active-filters bar, AND-across/OR-within combine, Fuse keys (name/tags/brand/attr_text/sku), updated table, stock toggle.
- Tests: `build_html(rows)` returns a string containing the embedded rows JSON, the department list, the new Hebrew table headers, and the Fuse key names.
- Commit.

## Task 3 — Browser end-to-end verification (controller)
- Generate against the real latest `yamit_products_*.csv`.
- Load `yamit_search.html` in the browser; drive: text "carve", a department chip, tag facet "פויל", stock toggle; assert result set + facet counts update. Fix issues, regenerate.
- Commit the regenerated `yamit_search.html`.
