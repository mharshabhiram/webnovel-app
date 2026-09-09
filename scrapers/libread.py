"""
Scraper for libread.com
Same engine as NovelFull/NovelBin family; chapters paginated.
"""
from urllib.parse import urljoin
from .base import BaseScraper


class LibReadScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h3.title, h1.title, .info h3, h1")
        author = soup.select_one(".info li.author a, li.author a, .author a")
        cover  = soup.select_one(".book img, .cover img")
        desc   = soup.select_one(".desc-text, #tab-description, .summary")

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

            links = soup.select("#list-chapter a, .list-chapter a, ul.list-chapter li a")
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

            if not added or not soup.select_one("li.next a, a[rel='next']"):
                break
            page += 1

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"
        content = soup.select_one("#chr-content, .chr-c, .chapter-content, #chapter-content")
        return self.extract_paragraphs(content) if content else "<p>Content not found.</p>"
