"""
Scraper for novelfire.net

Chapter list: paginated ?page=N → AJAX → bulk fallback
Chapter content: broad multi-selector waterfall + largest-div heuristic
                 so it works even if novelfire changes its CSS class names.
"""
import re
import logging
from urllib.parse import urljoin
from .base import BaseScraper

logger = logging.getLogger(__name__)

# Every selector novelfire has been observed to use, plus generic fallbacks
_CONTENT_SELECTORS = [
    # novelfire-specific (observed in the wild)
    "#chapter-content",
    ".chapter-content",
    "#chr-content",
    ".chr-c",
    "#content",
    ".content",
    # reading/viewer wrappers
    ".reading-content",
    ".reader-content",
    ".read-content",
    ".novel-content",
    ".text-content",
    ".chapter-body",
    ".chapter-text",
    ".chapter-inner",
    # generic fallbacks
    "article",
    ".entry-content",
    ".post-content",
    "div.text",
    "div.txt",
]

# Tags that are always noise inside content divs
_NOISE_TAGS = (
    "script", "style", "ins", "iframe", "noscript", "form", "button",
    "nav", ".ad", ".adsbygoogle", ".ads", "[class*='ad-']", "[id*='ad']",
    ".chapter-nav", ".chapter-warning", ".author-note-portlet",
    ".sharedaddy", ".wp-block-buttons",
)


class NovelFireScraper(BaseScraper):

    _CH_SEL = (
        ".chapter-list a, ul.list-chapter a, #chapterlist a, "
        ".chapters a, .chapter-item a, .list-chapter li a"
    )

    # ------------------------------------------------------------------ #
    # Novel info
    # ------------------------------------------------------------------ #

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        title  = soup.select_one("h1.novel-title, .novel-info h1, h1")
        author = soup.select_one(".author a, .novel-info a[href*='author'], span.author")
        cover  = soup.select_one(".novel-cover img, .cover img, .thumb img")
        desc   = soup.select_one(".summary .content, .novel-desc, .description .content")

        return {
            "title":       title.get_text(strip=True)  if title  else "Unknown Title",
            "author":      author.get_text(strip=True) if author else "Unknown Author",
            "cover_url":   cover.get("src", "")        if cover  else "",
            "description": desc.get_text(strip=True)   if desc   else "",
            "language":    "en",
        }

    # ------------------------------------------------------------------ #
    # Chapter list  (unchanged from previous version — already working)
    # ------------------------------------------------------------------ #

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        chapters = self._scrape_paginated(url)
        if not chapters:
            chapters = self._scrape_ajax(url)
        if not chapters:
            chapters = self._scrape_bulk(url)
        return chapters

    def _collect_page(self, soup, base_url: str, seen: set) -> list:
        added = []
        for a in soup.select(self._CH_SEL):
            href  = a.get("href", "").strip()
            title = a.get_text(strip=True)
            full  = urljoin(base_url, href)
            if full not in seen and href and title:
                added.append({"title": title, "url": full})
                seen.add(full)
        return added

    def _scrape_paginated(self, url: str) -> list:
        chapters, seen, page = [], set(), 1
        base = url.rstrip("/")
        while page <= 1000:
            soup = self.fetch(f"{base}?page={page}" if page > 1 else base)
            if not soup:
                break
            added = self._collect_page(soup, url, seen)
            chapters.extend(added)
            if not added:
                break
            nxt = (
                soup.select_one("a[rel='next']") or
                soup.select_one("li.next:not(.disabled) a") or
                soup.select_one(".pagination .next a") or
                soup.select_one("a.next-page") or
                soup.select_one(f"a[href*='page={page + 1}']")
            )
            if not nxt:
                break
            page += 1
        return chapters

    def _scrape_ajax(self, url: str) -> list:
        chapters = []
        novel_id = None
        m = re.search(r"/(?:book|novel)/([^/?#]+)", url)
        if m:
            novel_id = m.group(1)
        soup = self.fetch(url)
        if soup:
            for attr in ("data-novel-id", "data-id", "data-bookid"):
                tag = soup.find(attrs={attr: True})
                if tag:
                    novel_id = tag.get(attr)
                    break
        if not novel_id:
            return chapters
        base = self.base_url(url)
        seen = set()
        for endpoint in (
            f"{base}/ajax/chapter-list?novelId={novel_id}",
            f"{base}/ajax/chapter-list?novel={novel_id}",
            f"{base}/book/{novel_id}/chapter-list",
            f"{base}/api/novels/{novel_id}/chapters",
        ):
            data = self.fetch_json(endpoint)
            if not data:
                continue
            items = data if isinstance(data, list) else (data.get("data") or data.get("chapters") or [])
            for ch in items:
                t = ch.get("title") or ch.get("name") or ""
                h = ch.get("url")   or ch.get("link") or ""
                full = urljoin(url, h) if h else ""
                if t and full and full not in seen:
                    chapters.append({"title": t, "url": full})
                    seen.add(full)
            if chapters:
                break
        return chapters

    def _scrape_bulk(self, url: str) -> list:
        chapters, seen = [], set()
        for bulk_url in (
            f"{url.rstrip('/')}?page=1&per-page=9999",
            f"{url.rstrip('/')}?page=all",
        ):
            soup = self.fetch(bulk_url)
            if soup:
                added = self._collect_page(soup, url, seen)
                if added:
                    chapters.extend(added)
                    break
        return chapters

    # ------------------------------------------------------------------ #
    # Chapter content  — robust multi-strategy extractor
    # ------------------------------------------------------------------ #

    def _has_content(self, soup) -> bool:
        """Return True if the soup already contains meaningful chapter text."""
        for sel in _CONTENT_SELECTORS:
            tag = soup.select_one(sel)
            if tag and len(tag.get_text(strip=True)) > 150:
                return True
        # Also accept if there are at least 3 <p> tags with real text anywhere
        p_tags = [p for p in soup.find_all("p") if len(p.get_text(strip=True)) > 20]
        return len(p_tags) >= 3

    def get_chapter_content(self, url: str) -> str:
        import time

        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        # If the page loaded but content looks empty (JS-deferred rendering),
        # wait 2 seconds and re-fetch once before running the extraction pipeline.
        if not self._has_content(soup):
            logger.info("novelfire: content appears empty on first load — waiting 2s then retrying: %s", url)
            time.sleep(2)
            retried = self.fetch(url)
            if retried:
                soup = retried

        # Strategy 1: walk every known selector, pick first with real text
        for sel in _CONTENT_SELECTORS:
            tag = soup.select_one(sel)
            if not tag:
                continue
            text = tag.get_text(strip=True)
            if len(text) > 150:            # must have meaningful content
                logger.info("novelfire content via selector: %s  (%d chars)", sel, len(text))
                return self._clean_and_extract(tag)

        # Strategy 2: find the div with the most <p> children
        best_p, best_tag = 0, None
        for div in soup.find_all(["div", "section", "article"]):
            p_count = len(div.find_all("p", recursive=False))
            if p_count > best_p:
                best_p = p_count
                best_tag = div
        if best_tag and best_p >= 3:
            logger.info("novelfire content via most-p heuristic (%d <p> tags)", best_p)
            return self._clean_and_extract(best_tag)

        # Strategy 3: largest block of text anywhere on the page
        best_len, best_tag = 0, None
        for div in soup.find_all(["div", "section", "article"]):
            # Skip tiny wrappers and obvious layout containers
            classes = " ".join(div.get("class", []))
            if any(k in classes for k in ("nav", "header", "footer", "sidebar", "menu", "comment")):
                continue
            txt = div.get_text(strip=True)
            if len(txt) > best_len:
                best_len = len(txt)
                best_tag = div
        if best_tag and best_len > 300:
            logger.info("novelfire content via largest-div heuristic (%d chars)", best_len)
            return self._clean_and_extract(best_tag)

        # Give up
        logger.warning("novelfire: content not found for %s", url)
        return "<p>Content not found. The page may require JavaScript or bot protection.</p>"

    def _clean_and_extract(self, tag) -> str:
        """Remove noise nodes then call base extract_paragraphs."""
        for sel in _NOISE_TAGS:
            for node in tag.select(sel):
                node.decompose()
        return self.extract_paragraphs(tag)
