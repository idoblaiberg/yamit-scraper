"""
yamit_search_gen.py
===================
Reads the latest yamit_products_*.csv (new schema) and generates yamit_search.html
with Fuse.js fuzzy search, synonym expansion, and faceted filtering
(department + brand + tags), plus a sticky layout.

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
from urllib.parse import unquote

# Unicode bidi isolates / marks WooCommerce wraps some attribute values in.
_BIDI = dict.fromkeys(
    map(ord, "⁦⁧⁨⁩‎‏‪‫‬‭‮"), None
)


def clean_text(s: str) -> str:
    """Decode URL-encoding and strip bidi isolate marks from a scraped value."""
    return unquote(s).translate(_BIDI).strip()

HERE = Path(__file__).parent

CSV_FIELD_MAP = {
    # CSV Hebrew header -> JSON key used in JS
    "שם מוצר":          "name",
    "מאפיינים":         "attributes",
    'מק"ט':             "sku",
    "מחיר רגיל (₪)":   "price",
    "מחיר מבצע (₪)":   "sale",
    "מלאי":             "stock",
    "מחלקה":            "department",
    "מותג":             "brand",
    "תגיות":            "tags",
    "URL מוצר":         "url",
}

# fields that are pipe-joined multi-value lists in the CSV
MULTI_FIELDS = ("department", "brand", "tags")

# The site's real departments. Other top-level slugs the scraper passes through
# (legacy/misc categories like "hotrim-yamit") are dropped from the department
# facet — their readable category name is still carried in `tags`.
KNOWN_DEPARTMENTS = {"גלישה", "שייט"}


def find_latest_csv() -> Path:
    pattern = str(HERE / "yamit_products_*.csv")
    files = sorted(glob.glob(pattern))
    if not files:
        raise FileNotFoundError(f"No yamit_products_*.csv found in {HERE}")
    return Path(files[-1])


def split_multi(value: str) -> list[str]:
    """Split a pipe-joined field into a trimmed list, dropping empty segments."""
    return [part.strip() for part in value.split("|") if part.strip()]


def parse_attributes(value: str) -> list[list[str]]:
    """Parse 'size=1300|color=כחול' -> [['size','1300'], ['color','כחול']].
    A segment with no '=' becomes [segment, '']."""
    pairs: list[list[str]] = []
    for seg in split_multi(value):
        name, sep, val = seg.partition("=")
        pairs.append([clean_text(name), clean_text(val)])
    return pairs


def attr_text(pairs: list[list[str]]) -> str:
    """Flatten attribute pairs into a searchable string: 'size 1300 color כחול'."""
    words: list[str] = []
    for name, val in pairs:
        if name:
            words.append(name)
        if val:
            words.append(val)
    return " ".join(words)


def load_csv(path: Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            mapped = {}
            for he_key, en_key in CSV_FIELD_MAP.items():
                mapped[en_key] = row.get(he_key, "").strip()
            for field in MULTI_FIELDS:
                mapped[field] = split_multi(mapped[field])
            mapped["department"] = [d for d in mapped["department"] if d in KNOWN_DEPARTMENTS]
            pairs = parse_attributes(mapped.pop("attributes", ""))
            mapped["attrs"] = pairs
            mapped["attr_text"] = attr_text(pairs)
            rows.append(mapped)
    return rows


def build_html(rows: list[dict]) -> str:
    departments = sorted({d for r in rows for d in r["department"]})

    data_json  = json.dumps(rows,         ensure_ascii=False)
    depts_json = json.dumps(departments,  ensure_ascii=False)

    return rf"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Yamit -- חיפוש מוצרים</title>
<script src="https://cdn.jsdelivr.net/npm/fuse.js@7/dist/fuse.min.js"></script>
<style>
  :root {{ --header-h: 150px; }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: -apple-system, Arial, sans-serif; font-size: 14px; background: #f5f5f5; color: #222; }}

  #page-header {{ position: sticky; top: 0; z-index: 30; background: #f5f5f5; padding: 10px 12px 6px; border-bottom: 1px solid #ddd; }}
  h1 {{ font-size: 17px; margin-bottom: 8px; }}
  #controls {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 7px; }}
  #search {{ flex: 1 1 200px; padding: 7px 11px; font-size: 15px; border: 1px solid #ccc; border-radius: 6px; direction: rtl; }}
  #stock-toggle {{ display: flex; align-items: center; gap: 5px; cursor: pointer; white-space: nowrap; font-size: 13px; }}

  #dept-filters {{ display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 5px; }}
  .chip {{ padding: 4px 10px; border: 1px solid #999; border-radius: 14px; background: white; cursor: pointer; font-size: 12px; white-space: nowrap; }}
  .chip.active {{ background: #1a73e8; color: white; border-color: #1a73e8; }}
  .chip .cnt {{ opacity: .6; font-size: 11px; margin-inline-start: 4px; }}

  /* facet dropdowns */
  #facet-bar {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 5px; }}
  .facet {{ position: relative; }}
  .facet-btn {{ padding: 4px 10px; border: 1px solid #999; border-radius: 6px; background: white; cursor: pointer; font-size: 12px; white-space: nowrap; }}
  .facet-btn.has-active {{ background: #0f5bb5; border-color: #0f5bb5; color: white; }}
  .facet-panel {{ position: absolute; top: 100%; inset-inline-start: 0; margin-top: 3px; z-index: 40; background: white; border: 1px solid #bbb; border-radius: 6px; box-shadow: 0 4px 14px rgba(0,0,0,.15); width: 260px; max-width: 82vw; padding: 7px; display: none; }}
  .facet-panel.open {{ display: block; }}
  .facet-search {{ width: 100%; padding: 5px 8px; font-size: 12px; border: 1px solid #ccc; border-radius: 5px; margin-bottom: 6px; direction: rtl; }}
  .facet-list {{ max-height: 260px; overflow: auto; }}
  .facet-opt {{ display: flex; align-items: center; gap: 6px; padding: 3px 4px; font-size: 12px; cursor: pointer; border-radius: 4px; }}
  .facet-opt:hover {{ background: #f0f4ff; }}
  .facet-opt .cnt {{ margin-inline-start: auto; opacity: .6; font-size: 11px; }}
  .facet-empty {{ font-size: 12px; color: #999; padding: 4px; }}

  #active-bar {{ display: flex; flex-wrap: wrap; gap: 5px; align-items: center; min-height: 0; }}
  .active-chip {{ padding: 3px 8px; border-radius: 12px; background: #e8eef9; border: 1px solid #b9cdf0; font-size: 11px; cursor: pointer; white-space: nowrap; }}
  .active-chip .x {{ margin-inline-start: 5px; font-weight: bold; opacity: .7; }}
  #clear-all {{ font-size: 11px; color: #1a73e8; cursor: pointer; background: none; border: none; text-decoration: underline; }}

  #result-count {{ font-size: 12px; color: #666; padding: 4px 12px 3px; }}
  .table-wrap {{ overflow: auto; max-height: calc(100vh - var(--header-h) - 26px); }}
  table {{ width: 100%; border-collapse: collapse; background: white; font-size: 13px; }}
  thead th {{ position: sticky; top: 0; z-index: 10; background: #e8eaf6; padding: 7px 6px; text-align: right; border-bottom: 2px solid #bbb; white-space: nowrap; }}
  td {{ padding: 5px 6px; border-bottom: 1px solid #eee; vertical-align: top; }}
  tr.out-of-stock td {{ color: #aaa; }}
  tr:hover td {{ background: #f0f4ff; }}
  .sale-price {{ color: #c00; font-weight: bold; }}
  .price-strike {{ text-decoration: line-through; color: #999; }}
  .attr-line {{ white-space: nowrap; }}
  .cell-tags {{ max-width: 220px; white-space: normal; color: #555; }}
  .product-link {{ color: #1a73e8; text-decoration: none; }}
  .product-link:hover {{ text-decoration: underline; }}
  @media (max-width: 600px) {{ td, thead th {{ padding: 4px 3px; font-size: 11px; }} }}
</style>
</head>
<body>

<div id="page-header">
  <h1>Yamit -- חיפוש מוצרים</h1>
  <div id="controls">
    <input id="search" type="search" placeholder="חפש מוצר, מידה, צבע, מותג, מק״ט..." autofocus>
    <label id="stock-toggle"><input type="checkbox" id="in-stock-only"> במלאי בלבד</label>
  </div>
  <div id="dept-filters"></div>
  <div id="facet-bar">
    <div class="facet" id="facet-brand">
      <button class="facet-btn" data-facet="brand">מותג ▾</button>
      <div class="facet-panel"><input class="facet-search" type="search" placeholder="סנן מותגים..."><div class="facet-list"></div></div>
    </div>
    <div class="facet" id="facet-tags">
      <button class="facet-btn" data-facet="tags">תגית ▾</button>
      <div class="facet-panel"><input class="facet-search" type="search" placeholder="סנן תגיות..."><div class="facet-list"></div></div>
    </div>
  </div>
  <div id="active-bar"></div>
</div>

<div id="result-count"></div>

<div class="table-wrap">
<table>
  <thead>
    <tr>
      <th>שם מוצר</th><th>מאפיינים</th><th>מק"ט</th>
      <th>מחיר רגיל</th><th>מחיר מבצע</th><th>מלאי</th>
      <th>מחלקה</th><th>מותג</th><th>תגיות</th><th>URL</th>
    </tr>
  </thead>
  <tbody id="results"></tbody>
</table>
</div>

<script>
const ALL_ROWS    = {data_json};
const DEPARTMENTS = {depts_json};

// ── Synonym dictionary ──────────────────────────────────
const SYNONYMS = {{
  "harness":["טרפז","טרפזים"],"kite":["חופה","קייט","חופות"],"wetsuit":["חליפה","נאופרן","חליפות"],
  "suit":["חליפה","חליפות"],"wing":["ווינג","כנף","כנפות"],"sail":["מפרש","מפרשים"],"foil":["פויל"],
  "board":["גלשן","גלשנים"],"paddle":["משוט","משוטים","חתירה"],"leash":["ליש","לישים"],
  "helmet":["קסדה","קסדות"],"vest":["אפודה","אפודת"],"impact":["אימפקט"],"buoyancy":["ציפה","אפודת ציפה"],
  "gloves":["כפפות"],"boots":["נעלי ריף","מגפון","מגפוני"],"bar":["בר","שלט","ברים"],"mast":["תורן","תרן","תרנים"],
  "boom":["מנור","מנורים"],"fin":["סנפיר","חרבה"],"fins":["סנפירים","חרבות"],"bladder":["טיובה","בלאדר"],
  "bag":["תיק","תיקים"],"cover":["כיסוי","כיסויים"],"kayak":["קיאק","קיאקים"],"surfski":["סרפסקי"],
  "longboard":["לונגבורד"],"shortboard":["שורטבורד"],"twintip":["טוויןטיפ"],"rashguard":["לייקרה"],
  "straps":["רצועות"],"pump":["משאבה"],
  "טרפז":["harness"],"טרפזים":["harness"],"חופה":["kite"],"חופות":["kite"],"חליפה":["wetsuit","suit"],
  "חליפות":["wetsuit","suit"],"ווינג":["wing"],"כנף":["wing"],"כנפות":["wing"],"מפרש":["sail"],"מפרשים":["sail"],
  "פויל":["foil"],"גלשן":["board"],"גלשנים":["board"],"משוט":["paddle"],"חתירה":["paddling","paddle"],
  "ליש":["leash"],"לישים":["leash"],"קסדה":["helmet"],"קסדות":["helmet"],"אפודה":["vest"],"כפפות":["gloves"],
  "קיאק":["kayak"],"קיאקים":["kayak"],"סרפסקי":["surf ski","surfski"],"לונגבורד":["longboard"],
  "שורטבורד":["shortboard"],"תורן":["mast"],"מנור":["boom"],"סנפיר":["fin"],"חרבות":["fins"],
  "נאופרן":["neoprene","wetsuit"],"לייקרה":["rashguard","lycra"],"ברים":["bar","control bar"],
  "medium":["m"],"m":["medium"],"small":["s"],"s":["small"],"large":["l"],"l":["large"],
  "xl":["extra-large"],"xs":["extra-small"],"xxl":["2xl"],"2xl":["xxl"],"extra-large":["xl"],"extra-small":["xs"]
}};

// Each whitespace token becomes an OR-group of [token, ...synonyms, numeric variants].
function tokenGroups(q) {{
  return q.trim().toLowerCase().split(/\s+/).filter(Boolean).map(tok => {{
    const alts = new Set([tok]);
    (SYNONYMS[tok] || []).forEach(s => alts.add(s));
    if (/^\d+(\.\d+)?$/.test(tok)) alts.add(tok + "m");
    if (/^\d+(\.\d+)?m$/.test(tok)) alts.add(tok.slice(0, -1));
    return [...alts];
  }});
}}

// AND across tokens, OR within each token's synonym group.
// (Fuse fuzzy-matches a whole string as ONE pattern, so a multi-word query
//  must be run per-alternative and combined, not joined into one string.)
function runSearch(q) {{
  if (!fuse) return ALL_ROWS;
  const groups = tokenGroups(q);
  if (groups.length === 0) return ALL_ROWS;
  let acc = null;
  for (const alts of groups) {{
    const set = new Set();
    for (const alt of alts) fuse.search(alt).forEach(r => set.add(r.item));
    acc = (acc === null) ? set : new Set([...acc].filter(x => set.has(x)));
    if (acc.size === 0) break;
  }}
  return acc ? [...acc] : [];
}}

// ── Fuse ────────────────────────────────────────────────
if (typeof Fuse === "undefined") {{
  document.body.insertAdjacentText("afterbegin", "Fuse.js לא נטען — בדוק חיבור לאינטרנט ורענן את הדף.");
  document.getElementById("search").disabled = true;
}}
const fuse = typeof Fuse !== "undefined" ? new Fuse(ALL_ROWS, {{
  threshold: 0.35, includeScore: true, ignoreLocation: true,
  keys: [
    {{ name: "name", weight: 3 }},
    {{ name: "tags", weight: 2 }},
    {{ name: "brand", weight: 1.5 }},
    {{ name: "attr_text", weight: 1.5 }},
    {{ name: "sku", weight: 1 }},
  ],
}}) : null;

// ── Filter state ────────────────────────────────────────
const activeDept  = new Set();
const activeBrand = new Set();
const activeTags  = new Set();
let facetFilter   = {{ brand: "", tags: "" }};

const searchEl    = document.getElementById("search");
const stockToggle = document.getElementById("in-stock-only");
const deptDiv     = document.getElementById("dept-filters");
const activeBar   = document.getElementById("active-bar");
const tbody       = document.getElementById("results");
const counter     = document.getElementById("result-count");

function matchesFacet(rowVals, activeSet) {{
  if (activeSet.size === 0) return true;
  return rowVals.some(v => activeSet.has(v));  // OR within a facet
}}

function baseRows() {{
  const q = searchEl.value.trim();
  return q ? runSearch(q) : ALL_ROWS;
}}

// AND across facets; `skip` excludes one facet (for its own count computation)
function filterRows(rows, skip) {{
  const stockOnly = stockToggle.checked;
  return rows.filter(r =>
    (skip === "dept"  || matchesFacet(r.department, activeDept)) &&
    (skip === "brand" || matchesFacet(r.brand, activeBrand)) &&
    (skip === "tags"  || matchesFacet(r.tags, activeTags)) &&
    (!stockOnly || r.stock !== "אזל")
  );
}}

function tally(rows, field) {{
  const m = new Map();
  rows.forEach(r => r[field].forEach(v => m.set(v, (m.get(v) || 0) + 1)));
  return [...m.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "he"));
}}

// ── Department chips ────────────────────────────────────
function renderDeptChips(base) {{
  const counts = new Map(tally(filterRows(base, "dept"), "department"));
  const chips = [];
  DEPARTMENTS.forEach(d => {{
    const active = activeDept.has(d);
    const n = counts.get(d) || 0;
    if (n === 0 && !active) return;  // hide departments absent from current results
    const btn = document.createElement("button");
    btn.className = "chip" + (active ? " active" : "");
    btn.textContent = d;
    const c = document.createElement("span"); c.className = "cnt"; c.textContent = n;
    btn.appendChild(c);
    btn.addEventListener("click", () => {{ toggle(activeDept, d); render(); }});
    chips.push(btn);
  }});
  deptDiv.replaceChildren(...chips);
}}

// ── Brand / Tags facet panels ───────────────────────────
function renderFacetPanel(facet, field, activeSet, base) {{
  const wrap  = document.getElementById("facet-" + facet);
  const btn   = wrap.querySelector(".facet-btn");
  const list  = wrap.querySelector(".facet-list");
  const options = tally(filterRows(base, facet), field);
  btn.classList.toggle("has-active", activeSet.size > 0);
  btn.textContent = (facet === "brand" ? "מותג" : "תגית")
    + (activeSet.size ? " (" + activeSet.size + ")" : "") + " ▾";

  const needle = facetFilter[facet].trim().toLowerCase();
  const shown = options.filter(([v]) => !needle || v.toLowerCase().includes(needle));
  wrap.querySelector(".facet-search").style.display = options.length > 12 ? "" : "none";

  if (shown.length === 0) {{
    const e = document.createElement("div"); e.className = "facet-empty"; e.textContent = "אין אפשרויות";
    list.replaceChildren(e); return;
  }}
  list.replaceChildren(...shown.map(([v, n]) => {{
    const row = document.createElement("label"); row.className = "facet-opt";
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = activeSet.has(v);
    cb.addEventListener("change", () => {{ toggle(activeSet, v); render(); }});
    const name = document.createElement("span"); name.textContent = v;
    const cnt = document.createElement("span"); cnt.className = "cnt"; cnt.textContent = n;
    row.append(cb, name, cnt);
    return row;
  }}));
}}

// ── Active-filters bar ──────────────────────────────────
function renderActiveBar() {{
  const chips = [];
  const add = (set, val) => {{
    const c = document.createElement("span"); c.className = "active-chip";
    c.textContent = val;
    const x = document.createElement("span"); x.className = "x"; x.textContent = "✕"; c.appendChild(x);
    c.addEventListener("click", () => {{ set.delete(val); render(); }});
    chips.push(c);
  }};
  activeDept.forEach(v => add(activeDept, v));
  activeBrand.forEach(v => add(activeBrand, v));
  activeTags.forEach(v => add(activeTags, v));
  if (chips.length) {{
    const clr = document.createElement("button"); clr.id = "clear-all"; clr.textContent = "נקה הכל";
    clr.addEventListener("click", () => {{ activeDept.clear(); activeBrand.clear(); activeTags.clear(); render(); }});
    chips.push(clr);
  }}
  activeBar.replaceChildren(...chips);
}}

// ── Row builder (DOM only) ──────────────────────────────
function makeRow(r) {{
  const tr = document.createElement("tr");
  if (r.stock === "אזל") tr.className = "out-of-stock";

  const nameTd = document.createElement("td"); nameTd.textContent = r.name; tr.appendChild(nameTd);

  const attrTd = document.createElement("td");
  r.attrs.forEach(([k, v]) => {{
    const line = document.createElement("div"); line.className = "attr-line";
    line.textContent = v ? k + ": " + v : k;
    attrTd.appendChild(line);
  }});
  tr.appendChild(attrTd);

  const skuTd = document.createElement("td"); skuTd.textContent = r.sku || ""; tr.appendChild(skuTd);

  const priceTd = document.createElement("td");
  if (r.sale) {{ const s = document.createElement("span"); s.className = "price-strike"; s.textContent = r.price; priceTd.appendChild(s); }}
  else {{ priceTd.textContent = r.price || ""; }}
  tr.appendChild(priceTd);

  const saleTd = document.createElement("td");
  if (r.sale) {{ saleTd.className = "sale-price"; saleTd.textContent = r.sale; }}
  tr.appendChild(saleTd);

  const stockTd = document.createElement("td"); stockTd.textContent = r.stock || ""; tr.appendChild(stockTd);
  const depTd = document.createElement("td"); depTd.textContent = r.department.join(", "); tr.appendChild(depTd);
  const brTd = document.createElement("td"); brTd.textContent = r.brand.join(", "); tr.appendChild(brTd);
  const tagTd = document.createElement("td"); tagTd.className = "cell-tags"; tagTd.textContent = r.tags.join(", "); tr.appendChild(tagTd);

  const urlTd = document.createElement("td");
  if (r.url) {{
    const a = document.createElement("a"); a.className = "product-link"; a.href = r.url;
    a.target = "_blank"; a.rel = "noopener noreferrer"; a.textContent = "פתח"; urlTd.appendChild(a);
  }}
  tr.appendChild(urlTd);
  return tr;
}}

// ── Master render ───────────────────────────────────────
function toggle(set, v) {{ set.has(v) ? set.delete(v) : set.add(v); }}

function render() {{
  const base = baseRows();
  renderDeptChips(base);
  renderFacetPanel("brand", "brand", activeBrand, base);
  renderFacetPanel("tags", "tags", activeTags, base);
  renderActiveBar();

  const rows = filterRows(base);
  const n = rows.length;
  counter.textContent = n + (n === 1 ? " תוצאה" : " תוצאות");
  tbody.replaceChildren(...rows.slice(0, 2000).map(makeRow));
  if (n > 2000) {{
    const tr = document.createElement("tr"); const td = document.createElement("td");
    td.colSpan = 10; td.style.padding = "8px"; td.style.color = "#999";
    td.textContent = "מוצגות 2000 תוצאות ראשונות — צמצם את החיפוש לתוצאות מדויקות יותר.";
    tr.appendChild(td); tbody.appendChild(tr);
  }}
  updateLayout();
}}

function updateLayout() {{
  const h = document.getElementById("page-header").offsetHeight;
  document.documentElement.style.setProperty("--header-h", h + "px");
}}

// ── Facet dropdown open/close wiring ────────────────────
document.querySelectorAll(".facet-btn").forEach(btn => {{
  btn.addEventListener("click", (e) => {{
    e.stopPropagation();
    const panel = btn.parentElement.querySelector(".facet-panel");
    const wasOpen = panel.classList.contains("open");
    document.querySelectorAll(".facet-panel").forEach(p => p.classList.remove("open"));
    if (!wasOpen) {{ panel.classList.add("open"); updateLayout(); }}
  }});
}});
document.querySelectorAll(".facet").forEach(wrap => {{
  const facet = wrap.querySelector(".facet-btn").dataset.facet;
  const inp = wrap.querySelector(".facet-search");
  inp.addEventListener("input", () => {{ facetFilter[facet] = inp.value; render(); inp.focus(); }});
  inp.addEventListener("click", e => e.stopPropagation());
}});
document.addEventListener("click", () => document.querySelectorAll(".facet-panel").forEach(p => p.classList.remove("open")));

window.addEventListener("resize", updateLayout);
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
