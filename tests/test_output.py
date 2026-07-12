import csv
from yamit_scrape.models import Row
from yamit_scrape.output import write_csv

def test_write_csv_headers_and_row(tmp_path):
    rows = [Row(name="Carve", attributes="size=1300", sku="C-1300",
                regular_price="4700", sale_price="4200", stock="קיים במלאי",
                department="גלישה", brand="Duotone", tags="פויל",
                url="https://x/product/carve/")]
    out = tmp_path / "out.csv"
    write_csv(rows, str(out))
    with open(out, encoding="utf-8-sig", newline="") as f:
        r = list(csv.reader(f))
    assert r[0] == ["שם מוצר", "מאפיינים", 'מק"ט', "מחיר רגיל (₪)",
                    "מחיר מבצע (₪)", "מלאי", "מחלקה", "מותג", "תגיות", "URL מוצר"]
    assert r[1] == ["Carve", "size=1300", "C-1300", "4700", "4200",
                    "קיים במלאי", "גלישה", "Duotone", "פויל", "https://x/product/carve/"]
