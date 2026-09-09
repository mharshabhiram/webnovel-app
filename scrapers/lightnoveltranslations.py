"""
Scraper for lightnovelstranslations.com
WordPress-based translation blog; chapter index is a ToC page with links.
"""
import re
from urllib.parse import urljoin
from .base import BaseScraper

_CHAPTER_RE = re.compile(
    r"chapter|ch[\.\s]?\d+|part\s?\d+|prologue|epilogue|volume|vol\.?\s?\d+",
    re.IGNORECASE,
)


class LightNovelTranslationsScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h1.entry-title, .post-title h1, h1")
        cover  = soup.select_one(".entry-content img:first-of-type, .post-content img:first-of-type")
        desc   = soup.select_one(".entry-content p, .post-content p")

        # Author often buried in text — look for "Author:" label
        author = "Unknown Author"
        for tag in soup.find_all(string=re.compile(r"author\s*:", re.I)):
            parent = getattr(tag, "parent", None)
            if parent:
                text = parent.get_text(" ", strip=True)
                m = re.search(r"author\s*:\s*(.+)", text, re.I)
                if m:
                    author = m.group(1).strip()[:80]
                    break

        return {
            "title":       title.get_text(strip=True)  if title else "Unknown Title",
            "author":      author,
            "cover_url":   cover.get("src", "")        if cover else "",
            "description": desc.get_text(strip=True)   if desc  else "",
            "language":    "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        soup = self.fetch(url)
        if not soup:
            return []

        content = soup.select_one(".entry-content, .post-content, article")
        if not content:
            return []

        base    = self.base_url(url)
        chapters = []
        seen    = set()

        for a in content.find_all("a", href=True):
            href  = a["href"].strip()
            text  = a.get_text(strip=True)
            full  = urljoin(url, href)

            if full in seen or not text or len(text) > 200:
                continue
            if not full.startswith(base):
                continue
            if _CHAPTER_RE.search(text) or _CHAPTER_RE.search(href):
                chapters.append({"title": text, "url": full})
                seen.add(full)

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"
        content = soup.select_one(".entry-content, .post-content, article .content")
        return self.extract_paragraphs(content) if content else "<p>Content not found.</p>"
