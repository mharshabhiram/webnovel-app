"""
Generic WordPress-based webnovel scraper.
Acts as fallback for self-hosted WordPress blogs with standard WP theme structures.
"""
import re
from urllib.parse import urljoin, urlparse
from .base import BaseScraper


class WordPressScraper(BaseScraper):
    """
    Attempts to scrape WordPress-based webnovel sites by trying common
    WP selectors and patterns.
    """

    # Common WordPress content selectors (ordered by specificity)
    CONTENT_SELECTORS = [
        ".entry-content",
        ".post-content",
        "article .content",
        ".wp-block-post-content",
        "div.post p",
        ".site-content .content-area",
    ]

    CHAPTER_LINK_PATTERNS = [
        re.compile(r"chapter[- _]?\d+", re.IGNORECASE),
        re.compile(r"ch[- _]?\d+", re.IGNORECASE),
        re.compile(r"part[- _]?\d+", re.IGNORECASE),
        re.compile(r"prologue|epilogue", re.IGNORECASE),
    ]

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        # Try OG tags first (reliable)
        og_title = soup.find("meta", property="og:title")
        og_image = soup.find("meta", property="og:image")
        og_desc = soup.find("meta", property="og:description")

        title = og_title["content"] if og_title else None
        if not title:
            title_tag = soup.select_one("h1.entry-title, h1.post-title, h1")
            title = title_tag.get_text(strip=True) if title_tag else "Unknown Title"

        author_tag = soup.select_one(
            'a[rel="author"], .author a, span.byline a, .wp-block-post-author'
        )
        author = author_tag.get_text(strip=True) if author_tag else "Unknown Author"

        cover = og_image["content"] if og_image else ""

        desc_tag = soup.select_one(".entry-content p, .post-content p")
        description = og_desc["content"] if og_desc else (
            desc_tag.get_text(strip=True) if desc_tag else ""
        )

        return {
            "title": title,
            "author": author,
            "cover_url": cover,
            "description": description,
            "language": "en",
        }

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        """
        For WordPress TOC pages, find all links that look like chapter links.
        """
        soup = self.fetch(url)
        if not soup:
            return []

        base_domain = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        chapters = []
        seen = set()

        for a in soup.find_all("a", href=True):
            href = a["href"]
            full_url = urljoin(url, href)
            text = a.get_text(strip=True)

            # Only include links on the same domain
            if not full_url.startswith(base_domain):
                continue

            if full_url in seen:
                continue

            # Check if URL or link text matches chapter patterns
            is_chapter = any(p.search(text) or p.search(full_url) for p in self.CHAPTER_LINK_PATTERNS)
            if is_chapter and text:
                chapters.append({"title": text, "url": full_url})
                seen.add(full_url)

        return chapters

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        for selector in self.CONTENT_SELECTORS:
            content = soup.select_one(selector)
            if content:
                for tag in content.select("script, .ad, ins, .adsbygoogle, .sharedaddy, nav, .navigation"):
                    tag.decompose()
                return self.extract_paragraphs(content)

        return "<p>Content not found.</p>"
