"""
Universal scraper — fallback for any unrecognised site.

Strategy waterfall for chapter list:
  1. Try 12 known CSS selectors for inline chapter lists
  2. Auto-follow pagination
  3. Try common AJAX / API endpoints
  4. Scan every <a> tag for chapter-pattern URLs/text

Strategy waterfall for chapter content:
  1. Try 12 known content-div selectors
  2. Pick the largest <div> by text length
"""
import re
import json
import logging
from urllib.parse import urljoin
from .base import BaseScraper

logger = logging.getLogger(__name__)

# ---- CSS selectors tried in order ----
CONTENT_SELECTORS = [
    "#chapter-content",
    ".chapter-content",
    "#chapterText",
    ".reading-content",
    ".chapter-inner",
    ".text-left",
    ".chr-c",
    "#chr-content",
    ".txt-content",
    ".entry-content",
    ".post-content",
    "article .content",
    "div.content",
]

CHAPTER_LIST_SELECTORS = [
    "#list-chapter a",
    ".list-chapter a",
    ".chapter-list a",
    ".chapters-list a",
    "ul.list-chapter li a",
    ".chapter-item a",
    "table#chapters tbody tr a",
    ".chp-item a",
    ".chapter-row a",
    ".all-chapters a",
    "#chapterlist a",
    ".chapter-box a",
]

# Match chapter-like URLs
_URL_RE = re.compile(
    r"chapter[/-]?\d+|/ch[/-]?\d+|/c\d+|part[/-]?\d+|"
    r"prologue|epilogue|volume-\d",
    re.IGNORECASE,
)
# Match chapter-like link text
_TEXT_RE = re.compile(
    r"^(chapter|ch\.?\s*|part\s*|vol\.?\s*|volume\s*)[\d\.\-]+",
    re.IGNORECASE,
)

AJAX_ENDPOINTS = [
    "/ajax/chapter-list",
    "/ajax/chapter-option",
    "/api/chapters",
    "/api/chapter/list",
    "/chapter-list/",
    "/chapters/",
]


class UniversalScraper(BaseScraper):

    # ------------------------------------------------------------------ #
    # Novel info
    # ------------------------------------------------------------------ #

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        result = {
            "title":       "Unknown Title",
            "author":      "Unknown Author",
            "cover_url":   "",
            "description": "",
            "language":    "en",
        }

        # 1. JSON-LD
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    data = data[0]
                t = data.get("@type", "")
                if t in ("Book", "WebPage", "Article", "CreativeWork"):
                    result["title"]       = data.get("name",        result["title"])
                    result["description"] = data.get("description", result["description"])
                    auth = data.get("author", {})
                    if isinstance(auth, dict):
                        result["author"] = auth.get("name", result["author"])
                    elif isinstance(auth, str):
                        result["author"] = auth
            except Exception:
                pass

        # 2. OpenGraph
        og = {
            "og:title":       "title",
            "og:image":       "cover_url",
            "og:description": "description",
        }
        for prop, key in og.items():
            tag = soup.find("meta", property=prop)
            if tag and tag.get("content"):
                result[key] = tag["content"]

        # 3. Common HTML selectors
        _try = [
            ("h1.novel-title,h1.title,h3.title,.novel-header h1,.book-info h1,h1.entry-title,h1",
             "title", "text"),
            (".author a,li.author a,.info-meta a[href*='author'],a[href*='/author/']",
             "author", "text"),
            (".novel-cover img,.book img,.cover img,.book-cover img,figure img,.thumb img",
             "cover_url", "src"),
            (".summary .content,.desc-text,.novel-desc,.description,.summary,#tab-description",
             "description", "text"),
        ]
        for sel, key, mode in _try:
            tag = soup.select_one(sel)
            if not tag:
                continue
            val = tag.get_text(strip=True) if mode == "text" else tag.get("src", "")
            if val and (result[key] in ("Unknown Title", "Unknown Author", "", None)):
                result[key] = val

        return result

    # ------------------------------------------------------------------ #
    # Chapter list
    # ------------------------------------------------------------------ #

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        soup = self.fetch(url)
        if not soup:
            return []

        chapters = []
        matched_selector = None

        # Strategy 1: known CSS selectors
        for sel in CHAPTER_LIST_SELECTORS:
            items = soup.select(sel)
            if items:
                for a in items:
                    href  = a.get("href", "").strip()
                    title = a.get_text(strip=True)
                    full  = urljoin(url, href)
                    if href and title:
                        chapters.append({"title": title, "url": full})
                if chapters:
                    matched_selector = sel
                    logger.info("Universal: %d chapters via selector '%s'", len(chapters), sel)
                    break

        # Strategy 2: follow pagination
        if chapters and matched_selector:
            chapters = self._follow_pagination(url, soup, chapters, matched_selector)

        # Strategy 3: AJAX endpoints
        if not chapters:
            chapters = self._try_ajax(url, soup)

        # Strategy 4: scan all links
        if not chapters:
            chapters = self._scan_all_links(url, soup)

        # Deduplicate
        seen    = set()
        deduped = []
        for ch in chapters:
            if ch["url"] not in seen:
                seen.add(ch["url"])
                deduped.append(ch)

        logger.info("Universal: %d total chapters for %s", len(deduped), url)
        return deduped

    def _follow_pagination(self, url, soup, existing, selector):
        """Follow next-page links collecting more chapters."""
        chapters = list(existing)
        seen_urls = {c["url"] for c in chapters}
        MAX_PAGES = 500

        for _ in range(MAX_PAGES):
            nxt = (
                soup.select_one("a[rel='next']") or
                soup.select_one("li.next a") or
                soup.select_one(".pagination .next a") or
                soup.select_one("a.next-page")
            )
            if not nxt:
                break
            next_url = urljoin(url, nxt.get("href", ""))
            if not next_url or next_url == url:
                break

            soup = self.fetch(next_url)
            if not soup:
                break

            items = soup.select(selector)
            if not items:
                break

            added = 0
            for a in items:
                href  = a.get("href", "").strip()
                title = a.get_text(strip=True)
                full  = urljoin(url, href)
                if full not in seen_urls and href and title:
                    chapters.append({"title": title, "url": full})
                    seen_urls.add(full)
                    added += 1
            if not added:
                break

        return chapters

    def _try_ajax(self, url, soup):
        """Hit common AJAX/API endpoints used by aggregator sites."""
        chapters = []
        base = self.base_url(url)

        # Try to find novel ID
        novel_id = None
        for attr in ("data-novel-id", "data-id", "data-book-id", "data-bookid"):
            tag = soup.find(attrs={attr: True})
            if tag:
                novel_id = tag.get(attr)
                break
        if not novel_id:
            m = re.search(r"/(?:novel|book|manga)/([^/?#]+)", url)
            if m:
                novel_id = m.group(1)

        for ep in AJAX_ENDPOINTS:
            ep_url = urljoin(base, ep)
            if novel_id:
                ep_url += f"?novelId={novel_id}"
            try:
                resp = self.session.get(
                    ep_url, timeout=10,
                    headers={"X-Requested-With": "XMLHttpRequest",
                             "Accept": "application/json, text/html, */*"},
                )
                if resp.status_code != 200:
                    continue

                # Try JSON response
                try:
                    data  = resp.json()
                    items = data if isinstance(data, list) else (
                        data.get("data") or data.get("chapters") or []
                    )
                    for ch in items:
                        t = ch.get("title") or ch.get("name") or ch.get("chapter_title", "")
                        h = ch.get("url")   or ch.get("link") or ch.get("slug", "")
                        if t and h:
                            chapters.append({"title": t, "url": urljoin(url, h)})
                    if chapters:
                        logger.info("Universal AJAX JSON: %d chapters from %s", len(chapters), ep_url)
                        return chapters
                except Exception:
                    pass

                # Try HTML response
                from bs4 import BeautifulSoup
                soup2 = BeautifulSoup(resp.text, "html.parser")
                for sel in CHAPTER_LIST_SELECTORS:
                    items = soup2.select(sel)
                    if items:
                        for a in items:
                            href  = a.get("href", "").strip()
                            title = a.get_text(strip=True)
                            if href and title:
                                chapters.append({"title": title, "url": urljoin(url, href)})
                        if chapters:
                            logger.info("Universal AJAX HTML: %d chapters from %s", len(chapters), ep_url)
                            return chapters
            except Exception as e:
                logger.debug("AJAX %s failed: %s", ep_url, e)

        return chapters

    def _scan_all_links(self, url, soup):
        """Last resort: scan every <a> for chapter-like href or text."""
        base     = self.base_url(url)
        chapters = []
        seen     = set()

        for a in soup.find_all("a", href=True):
            href  = a["href"].strip()
            text  = a.get_text(strip=True)
            full  = urljoin(url, href)

            if full in seen or not text or len(text) > 200:
                continue
            if not full.startswith(base):
                continue
            if _URL_RE.search(href) or _TEXT_RE.match(text):
                chapters.append({"title": text, "url": full})
                seen.add(full)

        logger.info("Universal link-scan: %d chapter links", len(chapters))
        return chapters

    # ------------------------------------------------------------------ #
    # Chapter content
    # ------------------------------------------------------------------ #

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        # Try known selectors first
        for sel in CONTENT_SELECTORS:
            tag = soup.select_one(sel)
            if tag and len(tag.get_text(strip=True)) > 100:
                return self.extract_paragraphs(tag)

        # Fallback: pick the largest <div> by text length
        best, best_len = None, 0
        for div in soup.find_all("div"):
            txt = div.get_text(strip=True)
            if len(txt) > best_len:
                best_len = len(txt)
                best = div

        if best and best_len > 200:
            return self.extract_paragraphs(best)

        return "<p>Content not found.</p>"
