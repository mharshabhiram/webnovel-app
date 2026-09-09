"""Scraper for novelfull.net and novelfull.com"""
from urllib.parse import urljoin
import re
from .base import BaseScraper


class NovelFullScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title_tag = soup.select_one("h3.title, h1.title")
        author_tag = soup.select_one("li.author a, .info a[href*='author']")
        cover_tag = soup.select_one(".book img")
        desc_tag = soup.select_one(".desc-text, .description")

        return {
            "title": title_tag.get_text(strip=True) if title_tag else "Unknown Title",
            "author": author_tag.get_text(strip=True) if author_tag else "Unknown Author",
            "cover_url": cover_tag.get("src", "") if cover_tag else "",
            "description": desc_tag.get_text(strip=True) if desc_tag else "",
            "language": "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        # novelfull paginates chapter list
        chapters = []
        base_url = url.rstrip("/")
        page = 1

        while True:
            page_url = f"{base_url}?page={page}&per-page=50"
            soup = self.fetch(page_url)
            if not soup:
                break

            items = soup.select("#list-chapter a, ul.list-chapter li a")
            if not items:
                break

            for a in items:
                href = a.get("href", "")
                title = a.get_text(strip=True)
                if href and title:
                    chapters.append({"title": title, "url": urljoin(url, href)})

            next_btn = soup.select_one("li.next a, a[rel='next']")
            if not next_btn:
                break
            page += 1

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        content = soup.select_one("#chapter-content, .chapter-content")
        if not content:
            return "<p>Content not found.</p>"

        for tag in content.select("script, .ad, ins, .adsbygoogle"):
            tag.decompose()

        return self.extract_paragraphs(content)
