from __future__ import annotations
import time
from urllib.parse import unquote
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://yamitysb.co.il"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    "Accept": "text/html,application/xhtml+xml",
}
DELAY = 0.4


def norm(url: str) -> str:
    """Normalize a URL for comparison: unquote + lowercase + strip trailing slash."""
    return unquote(url).lower().rstrip("/")


def get_text(url: str, retries: int = 3) -> str | None:
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            return r.text
        except Exception as e:
            if attempt == retries - 1:
                print(f"    ⚠️  נכשל: {e}")
                return None
            time.sleep(1.5)


def get_soup(url: str, retries: int = 3) -> BeautifulSoup | None:
    html = get_text(url, retries=retries)
    return BeautifulSoup(html, "html.parser") if html is not None else None
