from __future__ import annotations
import re
from bs4 import BeautifulSoup

_CAT_RE = re.compile(r"/product-category/[^?]*?/([^/?#]+)/?$")

def build_slug_name_map(soup: BeautifulSoup) -> dict[str, str]:
    """Map product-category slug -> human link text, from any category <a> on the page."""
    out: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        if "/product-category/" not in a["href"]:
            continue
        m = _CAT_RE.search(a["href"])
        name = a.get_text(strip=True)
        if m and name:
            slug = m.group(1)
            out.setdefault(slug, name)
    return out

def render_tags(slugs: list[str], name_map: dict[str, str]) -> str:
    seen: set[str] = set()
    rendered: list[str] = []
    for slug in slugs:
        label = name_map.get(slug, slug)
        if label not in seen:
            seen.add(label)
            rendered.append(label)
    return "|".join(rendered)
