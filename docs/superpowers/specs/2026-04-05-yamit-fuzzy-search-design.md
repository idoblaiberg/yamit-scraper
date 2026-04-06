# Yamit Fuzzy Search — Design Spec

**Date:** 2026-04-05
**Status:** Approved for POC

---

## Problem

The current workflow (open CSV in spreadsheets → filter columns → Cmd+F) is slow, desktop-only, and requires knowing exact Hebrew/English strings. It doesn't work on phone.

## Solution

A self-contained `yamit_search.html` file generated from the latest CSV. Opens in any browser (desktop or phone via Drive). One search box with fuzzy matching — no exact strings required.

---

## Generator: `yamit_search_gen.py`

A standalone Python script (no extra dependencies beyond stdlib + the existing CSV).

**What it does:**
1. Reads the latest `yamit_products_*.csv` from the script's directory (or a path argument)
2. Converts all rows to a JSON array
3. Injects the JSON into an HTML template with Fuse.js (loaded from CDN)
4. Writes `yamit_search.html` to the same directory

---

## HTML UI

Single self-contained file. No server needed.

**Controls:**
- Search box — fuzzy matches across: שם מוצר (name), תכונה 1, תכונה 2, קטגוריה, ענף ספורט
- "במלאי בלבד" toggle — hides out-of-stock rows (אזל)
- Sport filter buttons (one per ענף ספורט value) — optional drill-down

**Results table columns:** ענף ספורט · קטגוריה · שם מוצר · תכונה 1 · תכונה 2 · מחיר רגיל · מחיר מבצע · מלאי · URL (clickable)

**Fuse.js config:**
- `threshold: 0.35` — balanced; catches typos and partial matches without too much noise
- `keys` weighted: name > attr_1/attr_2 > category > sport
- `includeScore: true` — results sorted by relevance

**Design:** RTL layout, mobile-friendly, Hebrew font (system).

---

## POC Scope (this iteration)

- Generate HTML locally from existing CSV
- No Google Drive upload yet
- No scheduled integration yet — run manually: `python3 yamit_search_gen.py`

---

## Future (post-POC)

- Add Drive upload step to the scraper pipeline
- Optionally embed in the scheduled task so it auto-publishes each morning
- Google Sheet upload (separate step, same pipeline)
