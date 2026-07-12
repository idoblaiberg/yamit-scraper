from dataclasses import dataclass, field


@dataclass
class ShopProduct:
    name: str
    url: str
    regular_price: str          # "" if unknown; may be a "min-max" range
    sale_price: str             # "" if not on sale
    is_variable: bool
    tags: list[str] = field(default_factory=list)   # product_cat-* slugs (categories + brand)


@dataclass
class Row:
    name: str
    attributes: str   # "מידה=L|צבע=כחול"  (name=value pairs, '|'-joined; "" if none)
    sku: str
    regular_price: str
    sale_price: str
    stock: str        # "קיים במלאי" / "אזל" / "נשארו במלאי רק 1" / ""
    department: str
    brand: str
    tags: str         # "wingfoil|foils|duotone"  (rendered, '|'-joined)
    url: str
