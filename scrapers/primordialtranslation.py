"""
Scraper for primodialtranslation.com

Primodial Translation structure:

Novel:
    https://primodialtranslation.com/series/<slug>/

Chapter:
    https://primodialtranslation.com/<novel-slug>-chapter-<number>/

The scraper extracts:
    - title
    - author
    - cover
    - description
    - language
    - genres
    - status
    - chapters
    - chapter content
"""

import re
from urllib.parse import urljoin, urlparse

from .base import BaseScraper


class PrimordialTranslationScraper(BaseScraper):

    BASE_URL = "https://primodialtranslation.com"

    # ---------------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------------

    @staticmethod
    def _text(tag) -> str:
        if not tag:
            return ""

        return tag.get_text(" ", strip=True)

    @staticmethod
    def _attr(tag, name: str) -> str:
        if not tag:
            return ""

        return (tag.get(name) or "").strip()

    @staticmethod
    def _is_series_url(url: str) -> bool:
        return "/series/" in urlparse(url).path

    # ---------------------------------------------------------------
    # Novel information
    # ---------------------------------------------------------------

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)

        if not soup:
            return {}

        # Primodial Translation currently exposes the series title
        # prominently as the page H1.
        title_tag = (
            soup.select_one(".post-title h1")
            or soup.select_one("h1.entry-title")
            or soup.select_one("h1")
        )

        # Cover
        cover_tag = (
            soup.select_one(".summary_image img")
            or soup.select_one(".tab-summary .summary_image img")
            or soup.select_one(".book-img img")
            or soup.select_one("meta[property='og:image']")
        )

        if cover_tag:
            if cover_tag.name == "meta":
                cover_url = cover_tag.get("content", "")
            else:
                cover_url = (
                    cover_tag.get("data-src")
                    or cover_tag.get("data-lazy-src")
                    or cover_tag.get("src")
                    or ""
                )
        else:
            cover_url = ""

        # Author
        author_tag = (
            soup.select_one(".author-content a")
            or soup.select_one(".author-content")
            or soup.select_one("[class*='author'] a")
        )

        # Description
        description_tag = (
            soup.select_one(".summary_content")
            or soup.select_one(".description-summary")
            or soup.select_one(".summary_content p")
        )

        # Status
        status = ""

        page_text = soup.get_text(" ", strip=True)

        for candidate in ("Completed", "Ongoing", "Hiatus"):
            if re.search(rf"\b{re.escape(candidate)}\b", page_text, re.I):
                status = candidate
                break

        # Genres
        genres = []

        for tag in soup.select(
            ".genres-content a, "
            ".summary_content .genres-content a, "
            "[class*='genre'] a"
        ):
            genre = self._text(tag)

            if genre and genre not in genres:
                genres.append(genre)

        title = self._text(title_tag)

        if not title:
            # Fallback to OpenGraph title.
            og_title = soup.select_one("meta[property='og:title']")

            if og_title:
                title = og_title.get("content", "").strip()

        if not title:
            title = "Unknown Title"

        return {
            "title": title,
            "author": self._text(author_tag) or "Unknown Author",
            "cover_url": urljoin(url, cover_url),
            "description": self._text(description_tag),
            "language": "en",
            "genres": genres,
            "status": status,
            "source": "Primodial Translation",
        }

    # ---------------------------------------------------------------
    # Chapter list
    # ---------------------------------------------------------------

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        soup = self.fetch(url)

        if not soup:
            return []

        chapters = []
        seen_urls = set()

        # Primodial Translation uses a WordPress-style chapter list.
        selectors = [
            ".listing-chapters_wrap li a",
            ".wp-manga-chapter a",
            ".chapter-list a",
            ".chapters-list a",
            ".listing-chapters a",
        ]

        links = []

        for selector in selectors:
            found = soup.select(selector)

            if found:
                links = found
                break

        # Generic fallback:
        #
        # This is useful if the theme changes its wrapper classes
        # while retaining the chapter URLs.
        if not links:
            links = soup.select("a[href]")

        for a in links:
            href = self._attr(a, "href")

            if not href:
                continue

            chapter_url = urljoin(url, href)

            # Only accept Primodial Translation URLs.
            parsed = urlparse(chapter_url)

            if parsed.netloc and not parsed.netloc.endswith(
                "primodialtranslation.com"
            ):
                continue

            # Avoid duplicate chapter links.
            normalized = chapter_url.rstrip("/")

            if normalized in seen_urls:
                continue

            text = self._text(a)

            if not text:
                continue

            # Identify chapter links.
            #
            # Examples:
            #   Ch. 553 (END)
            #   Chapter 553
            #   The Regressed Extra Becomes a Genius Chapter 553
            #
            # We deliberately don't require a specific exact title format.
            if not re.search(
                r"\b(?:ch\.?|chapter)\s*[\dIVXLCDM]+",
                text,
                re.I,
            ):
                # URL-based fallback.
                if not re.search(
                    r"(?:-chapter-\d+|/chapter[-/]\d+)",
                    parsed.path,
                    re.I,
                ):
                    continue

            seen_urls.add(normalized)

            chapters.append(
                {
                    "title": text,
                    "url": chapter_url,
                }
            )

        # -----------------------------------------------------------
        # Remove accidental navigation links.
        # -----------------------------------------------------------

        cleaned = []

        for chapter in chapters:
            title = chapter["title"].strip()

            # Don't include generic navigation.
            if title.lower() in {
                "next",
                "prev",
                "previous",
                "all chapter",
                "all chapters",
            }:
                continue

            cleaned.append(chapter)

        # -----------------------------------------------------------
        # Sort chapters numerically.
        #
        # The site generally presents newest chapters first.
        # The ebook should normally read from chapter 1 onward.
        # -----------------------------------------------------------

        def chapter_number(item):
            match = re.search(
                r"\b(?:chapter|ch\.?)\s*(\d+)",
                item["title"],
                re.I,
            )

            if not match:
                match = re.search(
                    r"-chapter-(\d+)",
                    item["url"],
                    re.I,
                )

            if match:
                return int(match.group(1))

            return 10**12

        cleaned.sort(key=chapter_number)

        return cleaned

    # ---------------------------------------------------------------
    # Chapter content
    # ---------------------------------------------------------------

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)

        if not soup:
            return "<p>Could not load chapter.</p>"

        # Primary content container.
        content = (
            soup.select_one(".reading-content")
            or soup.select_one(".reading-content-wrap")
            or soup.select_one(".chapter-content")
            or soup.select_one(".entry-content")
            or soup.select_one("article .entry-content")
        )

        if not content:
            return "<p>Chapter content not found.</p>"

        # Remove things that should never appear in the ebook.
        remove_selectors = [
            "script",
            "style",
            "noscript",
            "iframe",
            "form",

            # Ads
            ".ads",
            ".ad",
            ".advertisement",
            ".adsbygoogle",
            "ins",

            # Social widgets
            ".social-share",
            ".sharedaddy",

            # Comments
            "#comments",
            ".comments-area",
            ".comment-respond",

            # Navigation
            ".nav-links",
            ".c-breadcrumb-wrapper",
            ".chapter-nav",
            ".select-view",

            # WordPress widgets
            ".widget",
            ".related-post",
            ".related-reading",
        ]

        for selector in remove_selectors:
            for tag in content.select(selector):
                tag.decompose()

        # Remove empty paragraphs.
        for p in content.find_all("p"):
            if not self._text(p):
                p.decompose()

        # Remove common duplicate title/header elements.
        for tag in content.find_all(
            ["h1", "h2", "h3"],
        ):
            text = self._text(tag)

            if not text:
                tag.decompose()

        # Convert paragraphs into the format expected by the
        # existing EPUB/PDF generators.
        return self.extract_paragraphs(content)