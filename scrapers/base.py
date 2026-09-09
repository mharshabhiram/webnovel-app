"""
Base scraper class with shared HTTP + BeautifulSoup utilities.
All site-specific scrapers inherit from this.
"""
import time
import logging
import re
from typing import Optional
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


class BaseScraper:
    DELAY = 0.5  # seconds between requests

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)

    # ------------------------------------------------------------------ #
    # HTTP helpers
    # ------------------------------------------------------------------ #

    def fetch(self, url: str, retries: int = 3) -> Optional[BeautifulSoup]:
        for attempt in range(retries):
            try:
                resp = self.session.get(url, timeout=20)
                resp.raise_for_status()
                time.sleep(self.DELAY)
                return BeautifulSoup(resp.text, "html.parser")
            except requests.RequestException as e:
                logger.warning("Attempt %d failed for %s: %s", attempt + 1, url, e)
                time.sleep(2 ** attempt)
        return None

    def fetch_bytes(self, url: str) -> Optional[bytes]:
        try:
            resp = self.session.get(url, timeout=20)
            resp.raise_for_status()
            return resp.content
        except Exception as e:
            logger.warning("Could not fetch bytes from %s: %s", url, e)
            return None

    # ------------------------------------------------------------------ #
    # Text utilities
    # ------------------------------------------------------------------ #

    @staticmethod
    def clean_text(text: str) -> str:
        """Remove excess whitespace and non-breaking spaces."""
        text = text.replace("\xa0", " ")
        text = re.sub(r"\s{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def extract_paragraphs(tag) -> str:
        """Convert a BS4 tag's <p> children into clean HTML paragraphs."""
        paragraphs = []
        for p in tag.find_all("p"):
            txt = p.get_text(" ", strip=True)
            if txt:
                paragraphs.append(f"<p>{txt}</p>")
        if not paragraphs:
            # fallback: use all text
            raw = tag.get_text("\n", strip=True)
            paragraphs = [f"<p>{line}</p>" for line in raw.split("\n") if line.strip()]
        return "\n".join(paragraphs)

    # ------------------------------------------------------------------ #
    # Interface (override in subclasses)
    # ------------------------------------------------------------------ #

    def get_novel_info(self, url: str) -> dict:
        """Return dict with keys: title, author, cover_url, description, language."""
        raise NotImplementedError

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        """Return list of dicts: [{title, url}, ...]"""
        raise NotImplementedError

    def get_chapter_content(self, url: str) -> str:
        """Return chapter body as HTML string."""
        raise NotImplementedError
