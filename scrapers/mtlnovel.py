"""
Scraper for mtlnovel.me
Chapters live at <novel-url>/chapter-list/ as a single long page.
"""
import re
from urllib.parse import urljoin
from .base import BaseScraper


class MTLNovelScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h1.entry-title, .novel-title, h1")
        author = soup.select_one(".novel-author a, .author a, .info-meta .author")
        cover  = soup.select_one(".novel-cover img, .cover img, .entry-content img")
        desc   = soup.select_one(".novel-desc, .entry-content p, .description")

        return {
            "title":       title.get_text(strip=True)  if title  else "Unknown Title",
            "author":      author.get_text(strip=True) if author else "Unknown Author",
            "cover_url":   cover.get("src", "")        if cover  else "",
            "description": desc.get_text(strip=True)   if desc   else "",
            "language":    "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        chapters = []
        seen     = set()
        slug     = url.rstrip("/")

        # Primary: dedicated chapter-list page
        for list_url in (f"{slug}/chapter-list/", f"{slug}/chapters/", slug):
            soup = self.fetch(list_url)
            if not soup:
                continue

            links = soup.select(
                ".chapter-list a, .all-chapters a, .chapter-item a, "
                "li a[href*='chapter'], ul.list-chapter li a"
            )

            if not links:
                # Fallback: scan all <a> matching chapter pattern
                links = [
                    a for a in soup.find_all("a", href=re.compile(r"chapter", re.I))
                    if a.get_text(strip=True)
                ]

            for a in links:
                href  = a.get("href", "").strip()
                title = a.get_text(strip=True)
                full  = urljoin(url, href)
                if full not in seen and href and title:
                    chapters.append({"title": title, "url": full})
                    seen.add(full)

            if chapters:
                break

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"
        content = soup.select_one(
            "#chapterText, .chapter-content, .reading-content, .entry-content, .text"
        )
        return self.extract_paragraphs(content) if content else "<p>Content not found.</p>"
