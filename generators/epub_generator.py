"""
EPUB generator using EbookLib.
Produces a standards-compliant EPUB 3 file.
"""
import logging
import re
import uuid
from io import BytesIO
from typing import Optional

import requests
from ebooklib import epub

logger = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

CHAPTER_CSS = """\
body {
    font-family: Georgia, 'Times New Roman', serif;
    font-size: 1em;
    line-height: 1.7;
    margin: 1.5em 2em;
    color: #1a1a1a;
}
h1 {
    font-size: 1.4em;
    margin-bottom: 0.6em;
    border-bottom: 1px solid #ccc;
    padding-bottom: 0.3em;
}
p {
    margin: 0.5em 0;
    text-indent: 1.5em;
}
p:first-of-type { text-indent: 0; }
.cover-page { text-align: center; margin-top: 3em; }
.cover-page img { max-width: 90%; border-radius: 4px; }
"""


def _fetch_image(url: str) -> Optional[bytes]:
    if not url:
        return None
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r.content
    except Exception as e:
        logger.warning("Could not fetch image %s: %s", url, e)
        return None


def _mime(url: str) -> str:
    u = url.lower().split("?")[0]
    if u.endswith(".png"):
        return "image/png"
    if u.endswith(".gif"):
        return "image/gif"
    if u.endswith(".webp"):
        return "image/webp"
    return "image/jpeg"


def _ext(mime: str) -> str:
    return {"image/png": "png", "image/gif": "gif",
            "image/webp": "webp"}.get(mime, "jpg")


def _safe_id(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", text)[:60]


def _html_escape(text: str) -> str:
    return (text.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;"))


def _make_xhtml(title: str, body_html: str) -> str:
    """Wrap body content in a minimal but valid XHTML 1.1 document."""
    safe_title = _html_escape(title)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
        '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
        '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="en">\n'
        '<head>\n'
        f'  <title>{safe_title}</title>\n'
        '  <link rel="stylesheet" type="text/css" href="../style/main.css"/>\n'
        '</head>\n'
        '<body>\n'
        f'{body_html}\n'
        '</body>\n'
        '</html>'
    )


def _sanitise_content(html: str) -> str:
    """
    Convert the scraped HTML paragraphs into clean XHTML-safe content.
    Strips unknown tags, self-closes <br>, escapes stray ampersands.
    """
    # Keep only <p> tags; strip everything else
    paragraphs = re.findall(r"<p[^>]*>(.*?)</p>", html, re.DOTALL | re.IGNORECASE)

    if not paragraphs:
        # Fall back: treat the whole blob as plain text split by newlines
        plain = re.sub(r"<[^>]+>", "", html)
        paragraphs = [line.strip() for line in plain.splitlines() if line.strip()]

    clean = []
    for p in paragraphs:
        # Strip inner tags but keep text
        text = re.sub(r"<[^>]+>", "", p).strip()
        # Fix common HTML entities that aren't valid XML
        text = (text.replace("&nbsp;", "\u00a0")
                    .replace("&mdash;", "\u2014")
                    .replace("&ndash;", "\u2013")
                    .replace("&ldquo;", "\u201c")
                    .replace("&rdquo;", "\u201d")
                    .replace("&lsquo;", "\u2018")
                    .replace("&rsquo;", "\u2019")
                    .replace("&amp;", "\u0026")   # will be re-escaped below
                    .replace("&lt;", "<")
                    .replace("&gt;", ">"))
        # Now escape for XHTML
        text = _html_escape(text)
        if text:
            clean.append(f"  <p>{text}</p>")

    if not clean:
        clean = ["  <p>(No content available for this chapter.)</p>"]

    return "\n".join(clean)


def generate_epub(novel_data: dict, output_path: str, include_images: bool = True) -> None:
    title    = novel_data.get("title", "Unknown Title")
    author   = novel_data.get("author", "Unknown Author")
    cover_url = novel_data.get("cover_url", "")
    language = novel_data.get("language", "en")
    chapters = novel_data.get("chapters", [])

    book = epub.EpubBook()
    book.set_identifier(str(uuid.uuid4()))
    book.set_title(title)
    book.set_language(language)
    book.add_author(author)

    # ------------------------------------------------------------------ #
    # CSS
    # ------------------------------------------------------------------ #
    css_item = epub.EpubItem(
        file_name="style/main.css",
        media_type="text/css",
        content=CHAPTER_CSS.encode("utf-8"),
    )
    css_item.id = "style_main"
    book.add_item(css_item)

    # ------------------------------------------------------------------ #
    # Cover image
    # ------------------------------------------------------------------ #
    cover_img_filename = None
    if include_images and cover_url:
        img_bytes = _fetch_image(cover_url)
        if img_bytes:
            mime = _mime(cover_url)
            ext  = _ext(mime)
            cover_img_filename = f"images/cover.{ext}"
            cover_img_item = epub.EpubItem(
                file_name=cover_img_filename,
                media_type=mime,
                content=img_bytes,
            )
            cover_img_item.id = "cover_image"
            book.add_item(cover_img_item)
            # Set the official cover (creates cover.xhtml + meta)
            try:
                book.set_cover(cover_img_filename, img_bytes)
            except Exception as e:
                logger.warning("set_cover failed: %s", e)

    # ------------------------------------------------------------------ #
    # Cover page
    # ------------------------------------------------------------------ #
    if cover_img_filename:
        cover_body = (
            '<div class="cover-page">\n'
            f'  <img src="../{cover_img_filename}" alt="Cover"/>\n'
            f'  <h1>{_html_escape(title)}</h1>\n'
            f'  <p><em>by {_html_escape(author)}</em></p>\n'
            '</div>'
        )
    else:
        cover_body = (
            '<div class="cover-page">\n'
            f'  <h1>{_html_escape(title)}</h1>\n'
            f'  <p><em>by {_html_escape(author)}</em></p>\n'
            '</div>'
        )

    cover_page = epub.EpubHtml(
        
        title="Cover",
        file_name="text/cover.xhtml",
        lang=language,
    )
    cover_page.content = _make_xhtml("Cover", cover_body).encode("utf-8")
    cover_page.add_item(css_item)
    book.add_item(cover_page)

    # ------------------------------------------------------------------ #
    # Chapter pages
    # ------------------------------------------------------------------ #
    epub_chapters = []
    for i, ch in enumerate(chapters):
        ch_title   = ch.get("title", f"Chapter {i + 1}")
        ch_content = ch.get("content", "")

        body_html = (
            f'  <h1>{_html_escape(ch_title)}</h1>\n'
            + _sanitise_content(ch_content)
        )

        file_id  = f"ch_{i:05d}"
        ch_item  = epub.EpubHtml(
            title=ch_title,
            file_name=f"text/{file_id}.xhtml",
            lang=language,
        )
        ch_item.id = file_id
        ch_item.content = _make_xhtml(ch_title, body_html).encode("utf-8")
        ch_item.add_item(css_item)
        book.add_item(ch_item)
        epub_chapters.append(ch_item)

    # ------------------------------------------------------------------ #
    # TOC, NCX, NAV
    # ------------------------------------------------------------------ #
    book.toc = tuple(
        epub.Link(ch.file_name, ch.title, ch.id)
        for ch in epub_chapters
    )

    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    # ------------------------------------------------------------------ #
    # Spine
    # ------------------------------------------------------------------ #
    book.spine = ["nav", cover_page] + epub_chapters

    # ------------------------------------------------------------------ #
    # Write
    # ------------------------------------------------------------------ #
    epub.write_epub(output_path, book)
    logger.info("EPUB written to %s (%d chapters)", output_path, len(chapters))
