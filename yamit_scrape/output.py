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
    ("department", "מחלקה"),
    ("brand", "מותג"),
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
