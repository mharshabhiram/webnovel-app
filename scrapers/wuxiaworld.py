"""Scraper for wuxiaworld.site"""
from urllib.parse import urljoin
from .base import BaseScraper


class WuxiaworldScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title_tag = soup.select_one(".novel-title, h1.title, h3.title")
        author_tag = soup.select_one(".author a, .novel-author a, span.author")
        cover_tag = soup.select_one(".novel-cover img, .book-cover img, .cover img")
        desc_tag = soup.select_one(".novel-body .desc, .summary__content, #editdescription")

        return {
            "title": title_tag.get_text(strip=True) if title_tag else "Unknown Title",
            "author": author_tag.get_text(strip=True) if author_tag else "Unknown Author",
            "cover_url": cover_tag.get("src", "") if cover_tag else "",
            "description": desc_tag.get_text(strip=True) if desc_tag else "",
            "language": "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        soup = self.fetch(url)
        if not soup:
            return []

        chapters = []
        for a in soup.select(".chapter-list a, .list-chapter a, ul.list-chapter li a"):
            href = a.get("href", "")
            if not href:
                continue
            title = a.get_text(strip=True)
            full_url = urljoin(url, href)
            if title and full_url not in [c["url"] for c in chapters]:
                chapters.append({"title": title, "url": full_url})

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        content_tag = soup.select_one(
            "#chapter-content, .chapter-content, .content-area, div.chapter-c"
        )
        if not content_tag:
            return "<p>Could not find chapter content.</p>"

        # Remove ads / unwanted elements
        for tag in content_tag.select("script, .ad, .adsbygoogle, ins, [class*='ad-']"):
            tag.decompose()

        return self.extract_paragraphs(content_tag)
