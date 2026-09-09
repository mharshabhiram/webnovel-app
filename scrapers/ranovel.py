"""
Scraper for ranovel.com

Chapter list strategy:
  1. Parse the initial visible chapter list from the novel page
  2. Find the WordPress AJAX nonce embedded in the page JS/HTML
  3. POST to /wp-admin/admin-ajax.php with action=load_more_chapters to
     retrieve the collapsed/hidden chapters (the "Show More" batches)
  4. Keep requesting batches until the server returns empty
  5. Fallback: paginate ?page=N if AJAX approach yields nothing

Chapter content:
  Same robust multi-selector waterfall + 2-second retry as novelfire.
"""
import re
import time
import logging
from urllib.parse import urljoin
from .base import BaseScraper

logger = logging.getLogger(__name__)

# ---- Content selectors (broad, ordered by specificity) ----
_CONTENT_SELECTORS = [
    "#chapter-content",
    ".chapter-content",
    "#chr-content",
    ".chr-c",
    ".reading-content",
    ".reader-content",
    ".read-content",
    ".novel-content",
    ".text-content",
    ".chapter-body",
    ".chapter-text",
    ".chapter-inner",
    "#content",
    ".content",
    "article",
    ".entry-content",
    ".post-content",
    "div.text",
    "div.txt",
]

_NOISE_SEL = (
    "script", "style", "ins", "iframe", "noscript", "form", "button",
    "nav", ".ad", ".adsbygoogle", ".ads", "[class*='ad-']", "[id*='ad']",
    ".chapter-nav", ".chapter-warning", ".author-note-portlet",
    ".sharedaddy", ".wp-block-buttons",
)

# Patterns for the chapter list <a> tags
_CH_SEL = (
    ".chapter-list a, ul.list-chapter a, #chapterlist a, "
    ".wp-manga-chapter a, .chapters a, .chapter-item a, "
    ".listing-chapters_wrap a, li.wp-manga-chapter a"
)

# AJAX actions ranovel is known to use for loading more chapters
_AJAX_ACTIONS = [
    "load_more_chapters",
    "manga_get_chapters",
    "wp_manga_get_chapters",
    "madara_load_more",
]


class RanovelScraper(BaseScraper):

    # ------------------------------------------------------------------ #
    # Novel info
    # ------------------------------------------------------------------ #

    def get_novel_info(self, url: str) -> dict:
        soup = self.fetch(url)
        if not soup:
            return {}

        # Title
        title_tag = soup.select_one(
            "h1.post-title, h1.novel-title, .post-title h1, "
            ".novel-info h1, h1.entry-title, h1"
        )
        # Author
        author_tag = soup.select_one(
            ".author-content a, .manga-authors a, "
            ".novel-author a, .info a[href*='author'], .author a"
        )
        # Cover
        cover_tag = soup.select_one(
            ".summary_image img, .novel-cover img, "
            ".book-cover img, .cover img, .thumb img, "
            ".manga-image img"
        )
        # Description
        desc_tag = soup.select_one(
            ".summary__content, .manga-summary, .description-summary, "
            ".novel-desc, .entry-content p"
        )

        return {
            "title":       title_tag.get_text(strip=True)  if title_tag  else "Unknown Title",
            "author":      author_tag.get_text(strip=True) if author_tag else "Unknown Author",
            "cover_url":   (cover_tag.get("src") or cover_tag.get("data-src", "")) if cover_tag else "",
            "description": desc_tag.get_text(strip=True)   if desc_tag   else "",
            "language":    "en",
        }

    # ------------------------------------------------------------------ #
    # Chapter list
    # ------------------------------------------------------------------ #

    def get_chapter_list(self, url: str, novel_info: dict) -> list:
        soup = self.fetch(url)
        if not soup:
            return []

        # Step 1: collect whatever is visible on the page
        chapters, seen = self._collect_visible(soup, url)
        logger.info("ranovel: %d visible chapters scraped from page", len(chapters))

        # Step 2: load collapsed chapters via WordPress AJAX
        ajax_chapters = self._load_ajax_chapters(soup, url, seen)
        if ajax_chapters:
            logger.info("ranovel: +%d chapters from AJAX", len(ajax_chapters))
            chapters.extend(ajax_chapters)

        # Step 3: if AJAX gave nothing, try pagination fallback
        if not ajax_chapters and chapters:
            extra = self._paginate_chapters(url, seen)
            if extra:
                logger.info("ranovel: +%d chapters from pagination", len(extra))
                chapters.extend(extra)

        # Step 4: if still empty, scan all links
        if not chapters:
            chapters = self._scan_links(soup, url)
            logger.info("ranovel: %d chapters from link scan", len(chapters))

        # Deduplicate while preserving order
        seen_final = set()
        deduped    = []
        for ch in chapters:
            if ch["url"] not in seen_final:
                seen_final.add(ch["url"])
                deduped.append(ch)

        logger.info("ranovel: %d total chapters for %s", len(deduped), url)
        return deduped

    # ---- helpers ----

    def _collect_visible(self, soup, base_url: str) -> tuple:
        """Extract all <a> tags matching the chapter selector from a soup."""
        chapters = []
        seen     = set()
        for a in soup.select(_CH_SEL):
            href  = a.get("href", "").strip()
            title = a.get_text(strip=True)
            full  = urljoin(base_url, href)
            if full not in seen and href and title:
                chapters.append({"title": title, "url": full})
                seen.add(full)
        # ranovel renders chapters newest-first; reverse to reading order
        chapters.reverse()
        return chapters, seen

    def _extract_nonce(self, soup, page_text: str) -> tuple:
        """
        Extract the WordPress AJAX nonce and post ID from the page.
        ranovel embeds them as JS variables or data attributes.
        Returns (nonce, post_id) — either may be None.
        """
        nonce   = None
        post_id = None

        # Pattern 1: manga_get_chapters_nonce / wp_manga or similar JS object
        nonce_patterns = [
            r'["\']nonce["\']\s*:\s*["\']([a-f0-9]{10})["\']',
            r'manga_get_chapters_nonce\s*=\s*["\']([a-f0-9]{10})["\']',
            r'["\']wp_manga_nonce["\']\s*:\s*["\']([a-f0-9]{10})["\']',
            r'["\']ajaxNonce["\']\s*:\s*["\']([a-f0-9]{10})["\']',
            r'nonce\s*[:=]\s*["\']([a-f0-9]{10})["\']',
        ]
        for pat in nonce_patterns:
            m = re.search(pat, page_text)
            if m:
                nonce = m.group(1)
                break

        # Pattern 2: post ID
        post_id_patterns = [
            r'["\']mangaId["\']\s*:\s*(\d+)',
            r'["\']manga_id["\']\s*:\s*(\d+)',
            r'["\']postId["\']\s*:\s*(\d+)',
            r'["\']post_id["\']\s*:\s*(\d+)',
            r'"ID"\s*:\s*(\d+)',
            r'var\s+manga_vars\s*=\s*\{[^}]*"manga"\s*:\s*"(\d+)"',
        ]
        for pat in post_id_patterns:
            m = re.search(pat, page_text)
            if m:
                post_id = m.group(1)
                break

        # Fallback: look for data attributes on the chapter container
        if not post_id:
            container = soup.select_one(
                "[data-id], [data-manga-id], [data-post-id], "
                "#manga-chapters-holder, .listing-chapters_wrap"
            )
            if container:
                post_id = (
                    container.get("data-id") or
                    container.get("data-manga-id") or
                    container.get("data-post-id")
                )

        return nonce, post_id

    def _load_ajax_chapters(self, soup, base_url: str, seen: set) -> list:
        """
        POST to WordPress admin-ajax.php to fetch collapsed chapter batches.
        Keeps batching until the server returns empty or repeats.
        """
        chapters  = []
        page_text = str(soup)

        nonce, post_id = self._extract_nonce(soup, page_text)
        if not post_id:
            logger.debug("ranovel AJAX: no post_id found, skipping AJAX load")
            return chapters

        ajax_url = urljoin(self.base_url(base_url), "/wp-admin/admin-ajax.php")
        logger.info("ranovel AJAX: post_id=%s  nonce=%s  url=%s", post_id, nonce, ajax_url)

        for action in _AJAX_ACTIONS:
            batch   = 1
            consecutive_empty = 0

            while True:
                payload = {
                    "action":   action,
                    "manga_id": post_id,
                    "post_id":  post_id,
                    "page":     str(batch),
                }
                if nonce:
                    payload["nonce"] = nonce
                    payload["_ajax_nonce"] = nonce

                try:
                    resp = self.session.post(
                        ajax_url,
                        data=payload,
                        timeout=20,
                        headers={
                            "X-Requested-With": "XMLHttpRequest",
                            "Referer":           base_url,
                            "Content-Type":      "application/x-www-form-urlencoded",
                        },
                    )
                except Exception as e:
                    logger.debug("ranovel AJAX POST failed: %s", e)
                    break

                if resp.status_code != 200:
                    break

                # Response may be JSON {"success": true, "data": "<html>"}
                # or plain HTML fragment
                html_fragment = ""
                try:
                    data = resp.json()
                    if isinstance(data, dict):
                        html_fragment = (
                            data.get("data", "") or
                            data.get("html",  "") or
                            data.get("content", "")
                        )
                        if isinstance(html_fragment, dict):
                            html_fragment = html_fragment.get("html", "")
                    elif isinstance(data, str):
                        html_fragment = data
                except Exception:
                    html_fragment = resp.text

                if not html_fragment or not html_fragment.strip():
                    consecutive_empty += 1
                    if consecutive_empty >= 2:
                        break
                    batch += 1
                    continue

                # Parse the fragment for chapter links
                from bs4 import BeautifulSoup
                frag_soup = BeautifulSoup(html_fragment, "html.parser")
                added = 0
                for a in frag_soup.select(_CH_SEL + ", a[href]"):
                    href  = a.get("href", "").strip()
                    title = a.get_text(strip=True)
                    full  = urljoin(base_url, href)
                    # Only accept links that look like chapter URLs
                    if (full not in seen and href and title and
                            self.base_url(base_url) in full and
                            re.search(r"chapter|ch-\d+|/c\d+", href, re.I)):
                        chapters.append({"title": title, "url": full})
                        seen.add(full)
                        added += 1

                if not added:
                    consecutive_empty += 1
                    if consecutive_empty >= 2:
                        break
                else:
                    consecutive_empty = 0

                batch += 1
                time.sleep(0.3)   # polite delay between AJAX calls

            if chapters:
                logger.info("ranovel AJAX: action='%s' fetched %d chapters in %d batches",
                            action, len(chapters), batch - 1)
                break   # found working action, stop trying others

        chapters.reverse()   # newest-first → reading order
        return chapters

    def _paginate_chapters(self, base_url: str, seen: set) -> list:
        """Fallback: try ?page=N pagination on the novel page."""
        chapters = []
        page     = 2
        url      = base_url.rstrip("/")

        while page <= 500:
            soup = self.fetch(f"{url}?page={page}")
            if not soup:
                break
            added = 0
            for a in soup.select(_CH_SEL):
                href  = a.get("href", "").strip()
                title = a.get_text(strip=True)
                full  = urljoin(base_url, href)
                if full not in seen and href and title:
                    chapters.append({"title": title, "url": full})
                    seen.add(full)
                    added += 1
            if not added or not soup.select_one("a[rel='next'], li.next a, .next a"):
                break
            page += 1

        chapters.reverse()
        return chapters

    def _scan_links(self, soup, base_url: str) -> list:
        """Last resort: scan all anchor tags for chapter-like hrefs."""
        base     = self.base_url(base_url)
        chapters = []
        seen     = set()
        for a in soup.find_all("a", href=True):
            href  = a["href"].strip()
            text  = a.get_text(strip=True)
            full  = urljoin(base_url, href)
            if full in seen or not text or not full.startswith(base):
                continue
            if re.search(r"chapter[/-]?\d+|ch[/-]?\d+|/c\d+", href, re.I):
                chapters.append({"title": text, "url": full})
                seen.add(full)
        chapters.reverse()
        return chapters

    # ------------------------------------------------------------------ #
    # Chapter content — robust multi-strategy + 2-second retry
    # ------------------------------------------------------------------ #

    def _has_content(self, soup) -> bool:
        """Return True if soup already contains meaningful chapter text."""
        for sel in _CONTENT_SELECTORS:
            tag = soup.select_one(sel)
            if tag and len(tag.get_text(strip=True)) > 150:
                return True
        p_tags = [p for p in soup.find_all("p") if len(p.get_text(strip=True)) > 20]
        return len(p_tags) >= 3

    def get_chapter_content(self, url: str) -> str:
        soup = self.fetch(url)
        if not soup:
            return "<p>Could not load chapter.</p>"

        # Wait 2 s and retry if content appears empty on first load
        if not self._has_content(soup):
            logger.info("ranovel: content empty on first load, retrying after 2s — %s", url)
            time.sleep(2)
            retried = self.fetch(url)
            if retried:
                soup = retried

        # Strategy 1: known CSS selectors
        for sel in _CONTENT_SELECTORS:
            tag = soup.select_one(sel)
            if tag and len(tag.get_text(strip=True)) > 150:
                logger.info("ranovel content via selector '%s'", sel)
                return self._clean(tag)

        # Strategy 2: div with the most direct <p> children
        best_p, best_tag = 0, None
        for div in soup.find_all(["div", "section", "article"]):
            p_count = len(div.find_all("p", recursive=False))
            if p_count > best_p:
                best_p   = p_count
                best_tag = div
        if best_tag and best_p >= 3:
            logger.info("ranovel content via most-p heuristic (%d <p>)", best_p)
            return self._clean(best_tag)

        # Strategy 3: largest text block (skip layout containers)
        best_len, best_tag = 0, None
        for div in soup.find_all(["div", "section", "article"]):
            cls = " ".join(div.get("class", []))
            if any(k in cls for k in ("nav", "header", "footer", "sidebar", "menu", "comment")):
                continue
            txt = div.get_text(strip=True)
            if len(txt) > best_len:
                best_len = len(txt)
                best_tag = div
        if best_tag and best_len > 300:
            logger.info("ranovel content via largest-div heuristic (%d chars)", best_len)
            return self._clean(best_tag)

        logger.warning("ranovel: content not found for %s", url)
        return "<p>Content not found. The page may require JavaScript or bot protection.</p>"

    def _clean(self, tag) -> str:
        """Strip noise elements then extract paragraphs."""
        for sel in _NOISE_SEL:
            for node in tag.select(sel):
                node.decompose()
        return self.extract_paragraphs(tag)
