"""
Scraper for freewebnovel.com
Chapter list is paginated via ?page=N on the novel's main URL.
"""
import re
from urllib.parse import urljoin
from .base import BaseScraper


class FreeWebNovelScraper(BaseScraper):

    # ---------- info ----------

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h1.tit, .m-imgtxt h1, h1")
        author = soup.select_one(
            ".m-imgtxt a[href*='author'], a[href*='/author/'], "
            ".m-desc .glyphicon-user + span a, .author a"
        )
        cover  = soup.select_one(".m-book1 img, .book-img img, .cover img")
        desc   = soup.select_one(".m-desc .txt, .synopsis, .desc")

        return {
            "title":       title.get_text(strip=True)  if title  else "Unknown Title",
            "author":      author.get_text(strip=True) if author else "Unknown Author",
            "cover_url":   cover.get("src", "")        if cover  else "",
            "description": desc.get_text(strip=True)   if desc   else "",
            "language":    "en",
        }

    # ---------- chapter list ----------

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        chapters = []
        seen     = set()
        page     = 1
        base     = url.rstrip("/")

        while True:
            page_url = f"{base}/{page}" if page > 1 else base
            soup = self.fetch(page_url)
            if not soup:
                break

            links = soup.select(
                ".m-newest2 li a, ul.chapter-list li a, "
                ".chapter-list a, #chapterlist a"
            )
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

            # Stop if no new links or no next-page indicator
            nxt = soup.select_one("a.next, li.next a, a[rel='next'], .pagination .next a")
            if not nxt or not added:
                break
            page += 1

        return chapters

    # ---------- content ----------

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"
        content = soup.select_one(
            "#chapter-content, .chapter-content, .txt-content, .m-read .txt"
        )
        return self.extract_paragraphs(content) if content else "<p>Content not found.</p>"
