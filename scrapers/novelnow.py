"""Scraper for novelnow.com"""
from urllib.parse import urljoin
from .base import BaseScraper


class NovelNowScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title_tag = soup.select_one("h1.title, .novel-name h1, h1")
        author_tag = soup.select_one(".author a, .info .author")
        cover_tag = soup.select_one(".novel-cover img, .cover img")
        desc_tag = soup.select_one(".novel-desc, .summary, .desc")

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
        for a in soup.select(".chapter-list a, ul.chapters a, .list-chapter a"):
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if href and title:
                chapters.append({"title": title, "url": urljoin(url, href)})

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        content = soup.select_one("#chapter-content, .chapter-content, .text-chapter")
        if not content:
            return "<p>Content not found.</p>"

        for tag in content.select("script, .ad, ins"):
            tag.decompose()

        return self.extract_paragraphs(content)
