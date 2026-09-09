"""
Scraper for royalroad.com
Well-structured site — chapters live in a clean <table id="chapters">.
"""
from urllib.parse import urljoin
from .base import BaseScraper


class RoyalRoadScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h1.font-white, .fiction-title h1, h1")
        author = soup.select_one(".author a, h4.font-white a, .fiction-info .author a")
        cover  = soup.select_one(".cover-art-container img, .thumbnail img, img.thumbnail")
        desc   = soup.select_one(
            ".description .hidden-content, .description .content-text, "
            ".fiction-description .description-content"
        )

        return {
            "title":       title.get_text(strip=True)  if title  else "Unknown Title",
            "author":      author.get_text(strip=True) if author else "Unknown Author",
            "cover_url":   cover.get("src", "")        if cover  else "",
            "description": desc.get_text(strip=True)   if desc   else "",
            "language":    "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        soup = self.fetch(url)
        if not soup:
            return []

        chapters = []
        seen     = set()

        # RoyalRoad renders all chapters in a table — no pagination needed
        for row in soup.select("table#chapters tbody tr, .chapter-row"):
            a = row.select_one("a[href*='/chapter/']")
            if not a:
                continue
            href  = a.get("href", "").strip()
            title = a.get_text(strip=True)
            full  = urljoin(url, href)
            if full not in seen and href and title:
                chapters.append({"title": title, "url": full})
                seen.add(full)

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"
        content = soup.select_one(".chapter-content, .chapter-inner, div.chapter-page")
        return self.extract_paragraphs(content) if content else "<p>Content not found.</p>"
