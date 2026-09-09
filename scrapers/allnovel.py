"""
Scraper for allnovel.ltd
Standard aggregator layout; chapters paginated with ?page=N.
"""
from urllib.parse import urljoin
from .base import BaseScraper


class AllNovelScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h1.novel-title, .novel-info h1, h1")
        author = soup.select_one(".author a, .info a[href*='author']")
        cover  = soup.select_one(".novel-cover img, .book img, .thumb img")
        desc   = soup.select_one(".summary .content, .novel-desc, .desc-text")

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
        page     = 1

        while True:
            page_url = f"{url.rstrip('/')}?page={page}" if page > 1 else url
            soup = self.fetch(page_url)
            if not soup:
                break

            links = soup.select(".chapter-list a, ul.list-chapter li a, .chapters a")
            if not links:
                break

            added = 0
            for a in links:
                href  = a.get("href", "").strip()
                title = a.get_text(strip=True)
                full  = urljoin(url, href)
                if full not in seen and href and title:
                    chapters.append({"title": title, "url": full})
                    seen.add(full)
                    added += 1

            if not added or not soup.select_one("a[rel='next'], .next a, li.next a"):
                break
            page += 1

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"
        content = soup.select_one("#chapter-content, .chapter-content, .reading-content")
        return self.extract_paragraphs(content) if content else "<p>Content not found.</p>"
