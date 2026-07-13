from pathlib import Path
import yamit_search_gen as g

FIX = Path(__file__).parent / "fixtures" / "products_sample.csv"


def test_split_multi_pipe_trims_and_drops_empty():
    assert g.split_multi("פויל|ווינג פויל") == ["פויל", "ווינג פויל"]
    assert g.split_multi("גלישה||שייט") == ["גלישה", "שייט"]   # empty segment dropped
    assert g.split_multi("") == []
    assert g.split_multi("  a | b ") == ["a", "b"]


def test_parse_attributes():
    assert g.parse_attributes("size=1300") == [["size", "1300"]]
    assert g.parse_attributes("size=L|color=כחול") == [["size", "L"], ["color", "כחול"]]
    assert g.parse_attributes("OneSize") == [["OneSize", ""]]   # no '=' -> value empty
    assert g.parse_attributes("") == []


def test_parse_attributes_decodes_urlencoding_and_bidi():
    # WooCommerce sometimes stores values url-encoded, wrapped in bidi isolates
    assert g.parse_attributes("מידה=%e2%81%a634%e2%81%a9") == [["מידה", "34"]]
    assert g.parse_attributes(
        "attr=%e2%81%a6%d7%9b%d7%97%d7%95%d7%9c-%d7%a2%d7%9e%d7%95%d7%a7%e2%81%a9"
    ) == [["attr", "כחול-עמוק"]]


def test_attr_text_flattens_pairs():
    assert g.attr_text([["size", "1300"]]) == "size 1300"
    assert g.attr_text([["size", "L"], ["color", "כחול"]]) == "size L color כחול"
    assert g.attr_text([["OneSize", ""]]) == "OneSize"
    assert g.attr_text([]) == ""


def test_load_csv_shapes_multi_value_fields():
    rows = g.load_csv(FIX)
    assert len(rows) == 4
    carve = rows[0]
    assert carve["name"] == "סט כנפיים לפויל CARVE 3.0 D/LAB"
    assert carve["sku"] == "C-1300"
    assert carve["price"] == "4700"
    assert carve["sale"] == "4200"
    assert carve["stock"] == "קיים במלאי"
    assert carve["url"].endswith("/carve/")
    assert carve["department"] == ["גלישה"]
    assert carve["brand"] == ["Duotone"]
    assert carve["tags"] == ["פויל", "ווינג פויל"]
    assert carve["attrs"] == [["size", "1300"]]
    assert carve["attr_text"] == "size 1300"


def test_load_csv_handles_empty_and_double_pipe():
    rows = g.load_csv(FIX)
    abub = rows[1]
    assert abub["attrs"] == []            # empty attributes
    assert abub["attr_text"] == ""
    assert abub["brand"] == ["JOBE"]
    assert abub["tags"] == ["ספורט מים", "שייט"]
    paddle = rows[3]
    assert paddle["department"] == ["גלישה", "שייט"]   # 'גלישה||שייט' -> empty dropped
    assert paddle["attrs"] == [["OneSize", ""]]


def test_load_csv_drops_legacy_departments(tmp_path):
    csv_text = (
        'שם מוצר,מאפיינים,מק"ט,מחיר רגיל (₪),מחיר מבצע (₪),מלאי,מחלקה,מותג,תגיות,URL מוצר\n'
        'חולצת גלישה,,S1,100,,קיים במלאי,גלישה|חולצת-גלישה-לייקרה,O\'neill,לייקרה,https://x/p/1/\n'
        'פריט מוזר,,S2,50,,קיים במלאי,hotrim-yamit,,מועדון,https://x/p/2/\n'
    )
    p = tmp_path / "j.csv"
    p.write_text(csv_text, encoding="utf-8-sig")
    rows = g.load_csv(p)
    assert rows[0]["department"] == ["גלישה"]          # legacy slug dropped, real dept kept
    assert rows[0]["tags"] == ["לייקרה"]               # readable name preserved in tags
    assert rows[1]["department"] == []                  # only-legacy -> no department


def test_build_html_embeds_data_and_new_headers():
    rows = g.load_csv(FIX)
    html = g.build_html(rows)
    # embeds the row data and department list
    assert "CARVE 3.0" in html
    assert "ALL_ROWS" in html
    assert "DEPARTMENTS" in html
    # new table headers present, old ones gone
    for header in ["מחלקה", "מותג", "תגיות", "מאפיינים"]:
        assert header in html
    assert "ענף ספורט" not in html and "תכונה 1" not in html
    # Fuse searches the new keys
    for key in ["name", "tags", "brand", "attr_text", "sku"]:
        assert key in html
