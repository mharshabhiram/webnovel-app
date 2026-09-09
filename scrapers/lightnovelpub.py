"""Scraper for lightnovelpub.me"""
import re
from urllib.parse import urljoin
from .base import BaseScraper


class LightnovelPubScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title_tag = soup.select_one("h1.novel-title, h1.title")
        author_tag = soup.select_one(".author span, .novel-author")
        cover_tag = soup.select_one(".novel-cover img, figure img")
        desc_tag = soup.select_one(".summary, .novel-body p, .description")

        return {
            "title": title_tag.get_text(strip=True) if title_tag else "Unknown Title",
            "author": author_tag.get_text(strip=True) if author_tag else "Unknown Author",
            "cover_url": cover_tag.get("src", "") if cover_tag else "",
            "description": desc_tag.get_text(strip=True) if desc_tag else "",
            "language": "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        chapters = []
        page = 1
        base = url.rstrip("/")

        while True:
            page_url = f"{base}/chapters?page={page}" if page > 1 else f"{base}/chapters"
            soup = self.fetch(page_url)
            if not soup:
                break

            items = soup.select(".chapter-list a, ul.chapter-list li a")
            if not items:
                break

            for a in items:
                href = a.get("href", "")
                title = a.get_text(strip=True)
                if href and title:
                    chapters.append({"title": title, "url": urljoin(url, href)})

            # check if there's a next page
            next_btn = soup.select_one("a[rel='next'], .next a, li.next a")
            if not next_btn:
                break
            page += 1

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        content = soup.select_one("#chapter-container, .chapter-content, .text-left")
        if not content:
            return "<p>Content not found.</p>"

        for tag in content.select("script, .ad, ins, .adsbygoogle"):
            tag.decompose()

        return self.extract_paragraphs(content)
