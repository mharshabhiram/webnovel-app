"""Scraper for novelbin.me and novelbin.com"""
from urllib.parse import urljoin
from .base import BaseScraper


class NovelBinScraper(BaseScraper):

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title_tag = soup.select_one("h3.title, h1.title, .info h3")
        author_tag = soup.select_one(".info a[href*='author'], li.author a, .author")
        cover_tag = soup.select_one(".book img, .cover img")
        desc_tag = soup.select_one("#tab-description, .desc-text, .summary")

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
        for a in soup.select("#list-chapter a, .list-chapter a"):
            href = a.get("href", "")
            title = a.get_text(strip=True)
            if href and title:
                chapters.append({"title": title, "url": urljoin(url, href)})

        # Some novelbin pages load chapters via AJAX – try /ajax/chapter-option
        if not chapters:
            import re
            novel_id_match = re.search(r"/novel/([^/]+)", url)
            if novel_id_match:
                novel_slug = novel_id_match.group(1)
                ajax_url = urljoin(url, f"/ajax/chapter-option?novelId={novel_slug}")
                ajax_soup = self.fetch(ajax_url)
                if ajax_soup:
                    for opt in ajax_soup.find_all("option"):
                        href = opt.get("value", "")
                        title = opt.get_text(strip=True)
                        if href:
                            chapters.append({"title": title, "url": urljoin(url, href)})

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        content = soup.select_one("#chr-content, .chr-c, .chapter-c")
        if not content:
            return "<p>Content not found.</p>"

        for tag in content.select("script, .ad, ins, .adsbygoogle, div[id*='google']"):
            tag.decompose()

        return self.extract_paragraphs(content)
