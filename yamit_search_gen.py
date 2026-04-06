"""
yamit_search_gen.py
===================
Reads the latest yamit_products_*.csv and generates yamit_search.html
with Fuse.js fuzzy search, synonym expansion, and sticky layout.

Usage:
    python3 yamit_search_gen.py                      # auto-detect latest CSV
    python3 yamit_search_gen.py path/to/file.csv     # explicit path
"""

from __future__ import annotations

import csv
import glob
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent

CSV_FIELD_MAP = {
    # CSV Hebrew header -> JSON key used in JS
    "ענף ספורט":        "sport",
    "קטגוריה":          "category",
    "שם מוצר":          "name",
    "תכונה 1":          "attr1",
    "תכונה 2":          "attr2",
    'מק"ט':             "sku",
    "מחיר רגיל (₪)":   "price",
    "מחיר מבצע (₪)":   "sale",
    "מלאי":             "stock",
    "URL מוצר":         "url",
}


def find_latest_csv() -> Path:
    pattern = str(HERE / "yamit_products_*.csv")
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No yamit_products_*.csv found in {HERE}")
    return Path(files[-1])


def load_csv(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mapped = {}
            for he_key, en_key in CSV_FIELD_MAP.items():
                mapped[en_key] = row.get(he_key, "").strip()
            rows.append(mapped)
    return rows


def build_html(rows: list[dict]) -> str:
    sports = sorted({r["sport"] for r in rows if r["sport"]})

    # sport -> sorted list of unique categories
    sport_cats: dict[str, set[str]] = {}
    for r in rows:
        s, c = r.get("sport", ""), r.get("category", "")
        if s and c:
            sport_cats.setdefault(s, set()).add(c)
    sport_cats_map = {s: sorted(cats) for s, cats in sport_cats.items()}

    data_json       = json.dumps(rows,          ensure_ascii=False)
    sports_json     = json.dumps(sports,         ensure_ascii=False)
    sport_cats_json = json.dumps(sport_cats_map, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Yamit -- חיפוש מוצרים</title>
<script src="https://cdn.jsdelivr.net/npm/fuse.js@7/dist/fuse.min.js"></script>
<style>
  :root {{ --header-h: 140px; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, Arial, sans-serif;
    font-size: 14px;
    background: #f5f5f5;
    color: #222;
  }}

  /* ── Sticky page header ─────────────────────────────── */
  #page-header {{
    position: sticky;
    top: 0;
    z-index: 20;
    background: #f5f5f5;
    padding: 10px 12px 6px;
    border-bottom: 1px solid #ddd;
  }}
  h1 {{ font-size: 17px; margin-bottom: 8px; }}
  #controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 7px;
  }}
  #search {{
    flex: 1 1 200px;
    padding: 7px 11px;
    font-size: 15px;
    border: 1px solid #ccc;
    border-radius: 6px;
    direction: rtl;
  }}
  #stock-toggle {{
    display: flex;
    align-items: center;
    gap: 5px;
    cursor: pointer;
    white-space: nowrap;
    font-size: 13px;
  }}
  #sport-filters, #category-filters {{
    display: flex;
    flex-wrap: wrap;
    gap: 5px;
    margin-bottom: 5px;
  }}
  #category-filters {{ display: none; }}
  .chip {{
    padding: 4px 10px;
    border: 1px solid #999;
    border-radius: 14px;
    background: white;
    cursor: pointer;
    font-size: 12px;
    white-space: nowrap;
  }}
  .chip.active {{
    background: #1a73e8;
    color: white;
    border-color: #1a73e8;
  }}
  .chip.cat {{ border-color: #aaa; background: #f8f8f8; font-size: 11px; }}
  .chip.cat.active {{ background: #0f5bb5; border-color: #0f5bb5; color: white; }}

  /* ── Result count bar ───────────────────────────────── */
  #result-count {{
    font-size: 12px;
    color: #666;
    padding: 4px 12px 3px;
  }}

  /* ── Scrollable table area ──────────────────────────── */
  .table-wrap {{
    overflow: auto;
    max-height: calc(100vh - var(--header-h) - 26px);
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: white;
    font-size: 13px;
  }}
  thead th {{
    position: sticky;
    top: 0;
    z-index: 10;
    background: #e8eaf6;
    padding: 7px 6px;
    text-align: right;
    border-bottom: 2px solid #bbb;
    white-space: nowrap;
  }}
  td {{
    padding: 5px 6px;
    border-bottom: 1px solid #eee;
    vertical-align: top;
  }}
  tr.out-of-stock td {{ color: #aaa; }}
  tr:hover td {{ background: #f0f4ff; }}
  .sale-price  {{ color: #c00; font-weight: bold; }}
  .price-strike {{ text-decoration: line-through; color: #999; }}
  .product-link {{ color: #1a73e8; text-decoration: none; }}
  .product-link:hover {{ text-decoration: underline; }}
  @media (max-width: 600px) {{
    td, thead th {{ padding: 4px 3px; font-size: 11px; }}
  }}
</style>
</head>
<body>

<div id="page-header">
  <h1>Yamit -- חיפוש מוצרים</h1>
  <div id="controls">
    <input id="search" type="search" placeholder="חפש מוצר, מידה, צבע, מותג..." autofocus>
    <label id="stock-toggle">
      <input type="checkbox" id="in-stock-only"> במלאי בלבד
    </label>
  </div>
  <div id="sport-filters"></div>
  <div id="category-filters"></div>
</div>

<div id="result-count"></div>

<div class="table-wrap">
<table>
  <thead>
    <tr>
      <th>ענף ספורט</th><th>קטגוריה</th><th>שם מוצר</th>
      <th>תכונה 1</th><th>תכונה 2</th><th>מק"ט</th>
      <th>מחיר רגיל</th><th>מחיר מבצע</th><th>מלאי</th><th>URL</th>
    </tr>
  </thead>
  <tbody id="results"></tbody>
</table>
</div>

<script>
const ALL_ROWS     = {data_json};
const SPORTS       = {sports_json};
const SPORT_CATS   = {sport_cats_json};

// ── Fuse setup ──────────────────────────────────────────
if (typeof Fuse === "undefined") {{
  document.body.insertAdjacentText("afterbegin",
    "Fuse.js לא נטען — בדוק חיבור לאינטרנט ורענן את הדף.");
  document.getElementById("search").disabled = true;
}}
const fuse = typeof Fuse !== "undefined" ? new Fuse(ALL_ROWS, {{
  threshold: 0.35,
  includeScore: true,
  keys: [
    {{ name: "name",     weight: 3 }},
    {{ name: "attr1",    weight: 2 }},
    {{ name: "attr2",    weight: 2 }},
    {{ name: "sku",      weight: 1.5 }},
    {{ name: "category", weight: 1 }},
    {{ name: "sport",    weight: 0.5 }},
  ],
}}) : null;

// ── Synonym dictionary ──────────────────────────────────
const SYNONYMS = {{
  // English -> Hebrew
  "harness":    ["טרפז", "טרפזים"],
  "kite":       ["חופה", "קייט", "חופות"],
  "wetsuit":    ["חליפה", "נאופרן", "חליפות"],
  "suit":       ["חליפה", "חליפות"],
  "wing":       ["ווינג", "כנף", "כנפות"],
  "sail":       ["מפרש", "מפרשים"],
  "foil":       ["פויל"],
  "board":      ["גלשן", "גלשנים"],
  "paddle":     ["משוט", "משוטים", "חתירה"],
  "leash":      ["ליש", "לישים"],
  "helmet":     ["קסדה", "קסדות"],
  "vest":       ["אפודה", "אפודת"],
  "impact":     ["אימפקט"],
  "buoyancy":   ["ציפה", "אפודת ציפה"],
  "gloves":     ["כפפות"],
  "boots":      ["נעלי ריף", "מגפון", "מגפוני"],
  "bar":        ["בר", "שלט", "ברים"],
  "mast":       ["תורן", "תרן", "תרנים"],
  "boom":       ["מנור", "מנורים"],
  "fin":        ["סנפיר", "חרבה"],
  "fins":       ["סנפירים", "חרבות"],
  "bladder":    ["טיובה", "בלאדר"],
  "bag":        ["תיק", "תיקים"],
  "cover":      ["כיסוי", "כיסויים"],
  "kayak":      ["קיאק", "קיאקים"],
  "surfski":    ["סרפסקי"],
  "longboard":  ["לונגבורד"],
  "shortboard": ["שורטבורד"],
  "twintip":    ["טוויןטיפ"],
  "rashguard":  ["לייקרה"],
  "straps":     ["רצועות"],
  "pump":       ["משאבה"],
  // Hebrew -> English
  "טרפז":     ["harness"],
  "טרפזים":   ["harness"],
  "חופה":     ["kite"],
  "חופות":    ["kite"],
  "חליפה":    ["wetsuit", "suit"],
  "חליפות":   ["wetsuit", "suit"],
  "ווינג":    ["wing"],
  "כנף":      ["wing"],
  "כנפות":    ["wing"],
  "מפרש":     ["sail"],
  "מפרשים":   ["sail"],
  "פויל":     ["foil"],
  "גלשן":     ["board"],
  "גלשנים":   ["board"],
  "משוט":     ["paddle"],
  "חתירה":    ["paddling", "paddle"],
  "ליש":      ["leash"],
  "לישים":    ["leash"],
  "קסדה":     ["helmet"],
  "קסדות":    ["helmet"],
  "אפודה":    ["vest"],
  "כפפות":    ["gloves"],
  "קיאק":     ["kayak"],
  "קיאקים":   ["kayak"],
  "סרפסקי":   ["surf ski", "surfski"],
  "לונגבורד": ["longboard"],
  "שורטבורד": ["shortboard"],
  "תורן":     ["mast"],
  "מנור":     ["boom"],
  "סנפיר":    ["fin"],
  "חרבות":    ["fins"],
  "נאופרן":   ["neoprene", "wetsuit"],
  "לייקרה":   ["rashguard", "lycra"],
  "ברים":     ["bar", "control bar"],
  // Clothing size normalization
  "medium":      ["m"],
  "m":           ["medium"],
  "small":       ["s"],
  "s":           ["small"],
  "large":       ["l"],
  "l":           ["large"],
  "xl":          ["extra-large"],
  "xs":          ["extra-small"],
  "xxl":         ["2xl"],
  "2xl":         ["xxl"],
  "extra-large": ["xl"],
  "extra-small": ["xs"],
}};

function expandQuery(q) {{
  const tokens = q.trim().toLowerCase().split(/\s+/);
  const expanded = new Set(tokens);
  tokens.forEach(token => {{
    // Dict-based synonyms
    const syns = SYNONYMS[token];
    if (syns) syns.forEach(s => expanded.add(s));
    // Numeric size: "9" <-> "9m", "3.5" <-> "3.5m"
    if (/^\d+(\.\d+)?$/.test(token)) expanded.add(token + "m");
    if (/^\d+(\.\d+)?m$/.test(token)) expanded.add(token.slice(0, -1));
  }});
  return [...expanded].join(" ");
}}

// ── Sport chips ─────────────────────────────────────────
let activeSport    = null;
let activeCategory = null;
const sportDiv = document.getElementById("sport-filters");
const catDiv   = document.getElementById("category-filters");

function makeChip(label, cls, onClick) {{
  const btn = document.createElement("button");
  btn.className = "chip " + cls;
  btn.textContent = label;
  btn.addEventListener("click", onClick);
  return btn;
}}

function renderSportChips() {{
  sportDiv.replaceChildren(
    makeChip("הכל", "sport-chip" + (activeSport === null ? " active" : ""), () => {{
      activeSport = null; activeCategory = null;
      renderSportChips(); renderCategoryChips(); render();
    }}),
    ...SPORTS.map(s => makeChip(s, "chip" + (s === activeSport ? " active" : ""), () => {{
      activeSport = s; activeCategory = null;
      renderSportChips(); renderCategoryChips(); render();
    }}))
  );
}}

function renderCategoryChips() {{
  if (!activeSport || !(activeSport in SPORT_CATS)) {{
    catDiv.style.display = "none";
    catDiv.replaceChildren();
    return;
  }}
  const cats = SPORT_CATS[activeSport];
  if (cats.length <= 1) {{
    catDiv.style.display = "none";
    catDiv.replaceChildren();
    return;
  }}
  catDiv.style.display = "flex";
  catDiv.replaceChildren(
    ...cats.map(c => makeChip(c, "cat chip" + (c === activeCategory ? " active" : ""), () => {{
      activeCategory = (activeCategory === c) ? null : c; // toggle
      renderCategoryChips(); render();
    }}))
  );
}}

renderSportChips();

// ── Row builder (DOM only, no innerHTML) ────────────────
function makeRow(r) {{
  const tr = document.createElement("tr");
  if (r.stock === "אזל") tr.className = "out-of-stock";

  [r.sport, r.category, r.name, r.attr1, r.attr2, r.sku].forEach(val => {{
    const td = document.createElement("td");
    td.textContent = val || "";
    tr.appendChild(td);
  }});

  // price (strikethrough when on sale)
  const priceTd = document.createElement("td");
  if (r.sale) {{
    const s = document.createElement("span");
    s.className = "price-strike";
    s.textContent = r.price;
    priceTd.appendChild(s);
  }} else {{
    priceTd.textContent = r.price || "";
  }}
  tr.appendChild(priceTd);

  // sale price
  const saleTd = document.createElement("td");
  if (r.sale) {{
    saleTd.className = "sale-price";
    saleTd.textContent = r.sale;
  }}
  tr.appendChild(saleTd);

  // stock
  const stockTd = document.createElement("td");
  stockTd.textContent = r.stock || "";
  tr.appendChild(stockTd);

  // url
  const urlTd = document.createElement("td");
  if (r.url) {{
    const a = document.createElement("a");
    a.className = "product-link";
    a.href = r.url;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    a.textContent = "פתח";
    urlTd.appendChild(a);
  }}
  tr.appendChild(urlTd);

  return tr;
}}

// ── Render ──────────────────────────────────────────────
const tbody       = document.getElementById("results");
const counter     = document.getElementById("result-count");
const searchEl    = document.getElementById("search");
const stockToggle = document.getElementById("in-stock-only");

function render() {{
  const q         = searchEl.value.trim();
  const stockOnly = stockToggle.checked;
  const expandedQ = q ? expandQuery(q) : "";

  let rows = (expandedQ && fuse) ? fuse.search(expandedQ).map(r => r.item) : [...ALL_ROWS];
  if (activeSport)   rows = rows.filter(r => r.sport    === activeSport);
  if (activeCategory) rows = rows.filter(r => r.category === activeCategory);
  if (stockOnly)     rows = rows.filter(r => r.stock    !== "אזל");

  const n = rows.length;
  counter.textContent = n + (n === 1 ? " תוצאה" : " תוצאות");
  tbody.replaceChildren(...rows.map(makeRow));
  updateLayout();
}}

// ── Sticky layout: keep table-wrap max-height in sync ──
function updateLayout() {{
  const h = document.getElementById("page-header").offsetHeight;
  document.documentElement.style.setProperty("--header-h", h + "px");
}}

window.addEventListener("resize", () => {{ updateLayout(); }});
searchEl.addEventListener("input", render);
stockToggle.addEventListener("change", render);
render();
</script>
</body>
</html>"""


def main():
    if len(sys.argv) > 1:
        csv_path = Path(sys.argv[1])
        if not csv_path.exists():
            print(f"Error: file not found: {csv_path}")
            sys.exit(1)
    else:
        csv_path = find_latest_csv()

    print(f"Reading: {csv_path.name}")
    rows = load_csv(csv_path)
    print(f"  {len(rows)} rows loaded")
    if not rows:
        print("Warning: no rows loaded — the CSV appears empty.")

    html = build_html(rows)
    out = HERE / "yamit_search.html"
    out.write_text(html, encoding="utf-8")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
