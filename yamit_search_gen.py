"""
yamit_search_gen.py
===================
Reads the latest yamit_products_*.csv and generates yamit_search.html
with Fuse.js fuzzy search.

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
    data_json = json.dumps(rows, ensure_ascii=False)
    sports_json = json.dumps(sports, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Yamit -- חיפוש מוצרים</title>
<script src="https://cdn.jsdelivr.net/npm/fuse.js@7/dist/fuse.min.js"></script>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, Arial, sans-serif;
    font-size: 14px;
    background: #f5f5f5;
    color: #222;
    padding: 12px;
  }}
  h1 {{ font-size: 18px; margin-bottom: 12px; }}
  #controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    margin-bottom: 10px;
  }}
  #search {{
    flex: 1 1 200px;
    padding: 8px 12px;
    font-size: 15px;
    border: 1px solid #ccc;
    border-radius: 6px;
    direction: rtl;
  }}
  #stock-toggle {{
    display: flex;
    align-items: center;
    gap: 6px;
    cursor: pointer;
    white-space: nowrap;
  }}
  #sport-filters {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 10px;
  }}
  .sport-btn {{
    padding: 5px 10px;
    border: 1px solid #999;
    border-radius: 14px;
    background: white;
    cursor: pointer;
    font-size: 13px;
  }}
  .sport-btn.active {{
    background: #1a73e8;
    color: white;
    border-color: #1a73e8;
  }}
  #result-count {{
    font-size: 13px;
    color: #666;
    margin-bottom: 8px;
  }}
  .table-wrap {{ overflow-x: auto; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: white;
    font-size: 13px;
  }}
  th {{
    background: #e8eaf6;
    padding: 8px 6px;
    text-align: right;
    border-bottom: 2px solid #bbb;
    white-space: nowrap;
  }}
  td {{
    padding: 6px 6px;
    border-bottom: 1px solid #eee;
    vertical-align: top;
  }}
  tr.out-of-stock td {{ color: #aaa; }}
  tr:hover td {{ background: #f0f4ff; }}
  .sale-price {{ color: #c00; font-weight: bold; }}
  .price-strike {{ text-decoration: line-through; color: #999; }}
  .product-link {{ color: #1a73e8; text-decoration: none; }}
  .product-link:hover {{ text-decoration: underline; }}
  @media (max-width: 600px) {{
    td, th {{ padding: 5px 4px; font-size: 12px; }}
  }}
</style>
</head>
<body>
<h1>Yamit -- חיפוש מוצרים</h1>

<div id="controls">
  <input id="search" type="search" placeholder="חפש מוצר, מידה, צבע, מותג..." autofocus>
  <label id="stock-toggle">
    <input type="checkbox" id="in-stock-only"> במלאי בלבד
  </label>
</div>

<div id="sport-filters"></div>
<div id="result-count"></div>

<div class="table-wrap">
<table>
  <thead>
    <tr>
      <th>ענף ספורט</th><th>קטגוריה</th><th>שם מוצר</th>
      <th>תכונה 1</th><th>תכונה 2</th>
      <th>מחיר רגיל</th><th>מחיר מבצע</th><th>מלאי</th><th>URL</th>
    </tr>
  </thead>
  <tbody id="results"></tbody>
</table>
</div>

<script>
const ALL_ROWS = {data_json};
const SPORTS   = {sports_json};

// Fuse setup
if (typeof Fuse === "undefined") {{
  document.body.insertAdjacentText("afterbegin",
    "⚠️ Fuse.js לא נטען — בדוק חיבור לאינטרנט ורענן את הדף.");
  document.getElementById("search").disabled = true;
}}
const fuse = typeof Fuse !== "undefined" ? new Fuse(ALL_ROWS, {{
  threshold: 0.35,
  includeScore: true,
  keys: [
    {{ name: "name",     weight: 3 }},
    {{ name: "attr1",    weight: 2 }},
    {{ name: "attr2",    weight: 2 }},
    {{ name: "category", weight: 1 }},
    {{ name: "sport",    weight: 0.5 }},
  ],
}}) : null;

// Sport filter buttons
let activeSport = null;
const sportDiv = document.getElementById("sport-filters");

function makeBtn(label, sport) {{
  const btn = document.createElement("button");
  btn.className = "sport-btn" + (sport === activeSport ? " active" : "");
  btn.textContent = label;
  btn.addEventListener("click", () => {{
    activeSport = sport;
    document.querySelectorAll(".sport-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    render();
  }});
  return btn;
}}

sportDiv.appendChild(makeBtn("הכל", null));
SPORTS.forEach(s => sportDiv.appendChild(makeBtn(s, s)));

// Row builder -- uses DOM methods only (no innerHTML)
function makeRow(r) {{
  const tr = document.createElement("tr");
  if (r.stock === "אזל") tr.className = "out-of-stock";

  [r.sport, r.category, r.name, r.attr1, r.attr2].forEach(val => {{
    const td = document.createElement("td");
    td.textContent = val || "";
    tr.appendChild(td);
  }});

  // price cell (strikethrough when on sale)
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

  // sale price cell
  const saleTd = document.createElement("td");
  if (r.sale) {{
    saleTd.className = "sale-price";
    saleTd.textContent = r.sale;
  }}
  tr.appendChild(saleTd);

  // stock cell
  const stockTd = document.createElement("td");
  stockTd.textContent = r.stock || "";
  tr.appendChild(stockTd);

  // url cell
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

// Render
const tbody       = document.getElementById("results");
const counter     = document.getElementById("result-count");
const searchEl    = document.getElementById("search");
const stockToggle = document.getElementById("in-stock-only");

function render() {{
  const q         = searchEl.value.trim();
  const stockOnly = stockToggle.checked;

  let rows = (q && fuse) ? fuse.search(q).map(r => r.item) : [...ALL_ROWS];
  if (activeSport) rows = rows.filter(r => r.sport === activeSport);
  if (stockOnly)   rows = rows.filter(r => r.stock !== "אזל");

  counter.textContent = rows.length + " תוצאות";
  tbody.replaceChildren(...rows.map(makeRow));
}}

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
        print("Warning: no rows loaded — the CSV appears empty. HTML will be generated but will show no results.")

    html = build_html(rows)
    out = HERE / "yamit_search.html"
    out.write_text(html, encoding="utf-8")
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
