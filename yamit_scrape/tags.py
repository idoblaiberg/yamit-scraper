from __future__ import annotations
from urllib.parse import urlsplit
from bs4 import BeautifulSoup


def _category_slug(href: str) -> str | None:
    """Last path segment of a /product-category/ URL, or None if not one.
    Ignores query string and fragment; handles single- and multi-segment paths."""
    path = urlsplit(href).path
    if "/product-category/" not in path:
        return None
    segments = [s for s in path.split("/") if s]
    return segments[-1] if segments else None


def build_slug_name_map(soup: BeautifulSoup) -> dict[str, str]:
    """Map product-category slug -> human link text, from any category <a> on the page."""
    out: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        slug = _category_slug(a["href"])
        name = a.get_text(strip=True)
        if slug and name:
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
