"""
PDF generator using ReportLab.
Two-pass approach to avoid the "Index entries not resolved" bug:
  Pass 1 -> build without TOC to discover chapter page numbers
  Pass 2 -> rebuild with a real manually-constructed TOC
"""
import logging
import re
from io import BytesIO
from typing import Optional

import requests
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
)

logger = logging.getLogger(__name__)

HEADERS = {"User-Agent": "Mozilla/5.0 Chrome/124"}
PAGE_W, PAGE_H = A4
MARGIN = 2.5 * cm


def _fetch_image(url: str) -> Optional[BytesIO]:
    if not url:
        return None
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return BytesIO(r.content)
    except Exception as e:
        logger.warning("Could not fetch cover image: %s", e)
        return None


def _strip_html(html: str) -> list:
    lines = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", html, re.DOTALL):
        text = re.sub(r"<[^>]+>", "", p).strip()
        text = (text
                .replace("&amp;", "&").replace("&lt;", "<")
                .replace("&gt;", ">").replace("&nbsp;", " "))
        if text:
            lines.append(text)
    if not lines:
        raw = re.sub(r"<[^>]+>", " ", html)
        raw = re.sub(r"\s+", " ", raw).strip()
        if raw:
            lines = [raw]
    return lines


class _ChapterHeading(Paragraph):
    """Paragraph that records its page number during build."""
    def __init__(self, chapter_index, text, style):
        super().__init__(text, style)
        self.chapter_index = chapter_index


class _NovelDoc(BaseDocTemplate):
    def __init__(self, filename, **kw):
        super().__init__(filename, **kw)
        self.chapter_pages: dict = {}

    def afterFlowable(self, flowable):
        if isinstance(flowable, _ChapterHeading):
            self.chapter_pages[flowable.chapter_index] = self.page
            self.canv.bookmarkPage(f"ch{flowable.chapter_index}")


def _make_styles():
    return {
        "cover_title": ParagraphStyle(
            "CoverTitle", fontName="Times-Bold", fontSize=28, leading=36,
            alignment=TA_CENTER, spaceAfter=12, textColor=colors.HexColor("#1a1a2e"),
        ),
        "cover_author": ParagraphStyle(
            "CoverAuthor", fontName="Times-Italic", fontSize=16, leading=20,
            alignment=TA_CENTER, textColor=colors.HexColor("#555555"),
        ),
        "toc_heading": ParagraphStyle(
            "TOCHeading", fontName="Times-Bold", fontSize=18, leading=22,
            spaceAfter=16, alignment=TA_CENTER,
        ),
        "toc_entry": ParagraphStyle(
            "TOCEntry", fontName="Times-Roman", fontSize=11, leading=17,
            leftIndent=0, spaceAfter=3,
        ),
        "chapter_heading": ParagraphStyle(
            "ChapterHeading", fontName="Times-Bold", fontSize=16, leading=22,
            spaceAfter=18, textColor=colors.HexColor("#1a1a2e"),
        ),
        "body_text": ParagraphStyle(
            "BodyText", fontName="Times-Roman", fontSize=12, leading=20,
            firstLineIndent=24, spaceAfter=6, alignment=TA_JUSTIFY,
        ),
    }


def _header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Times-Italic", 9)
    canvas.setFillColor(colors.HexColor("#888888"))
    canvas.drawCentredString(PAGE_W / 2, 1.2 * cm, f"\u2014 {doc.page} \u2014")
    novel_title = getattr(doc, "_novel_title", "")
    if novel_title:
        canvas.drawString(MARGIN, 1.2 * cm, novel_title[:55])
    canvas.restoreState()


def _make_doc(output_path, title, author):
    doc = _NovelDoc(
        output_path, pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN, bottomMargin=MARGIN + 1 * cm,
        title=title, author=author,
    )
    doc._novel_title = title
    normal_frame = Frame(MARGIN, MARGIN + 0.8 * cm,
                         PAGE_W - 2 * MARGIN, PAGE_H - 2 * MARGIN - 0.8 * cm)
    cover_frame = Frame(MARGIN, MARGIN, PAGE_W - 2 * MARGIN, PAGE_H - 2 * MARGIN)
    doc.addPageTemplates([
        PageTemplate(id="Cover", frames=[cover_frame]),
        PageTemplate(id="Normal", frames=[normal_frame], onPage=_header_footer),
    ])
    return doc


def _build_story(title, author, cover_url, chapters, styles,
                 include_images, toc_entries):
    story = []

    # --- Cover page ---
    story.append(NextPageTemplate("Cover"))

    if include_images and cover_url:
        img_data = _fetch_image(cover_url)
        if img_data:
            try:
                img = Image(img_data, width=8 * cm, height=11 * cm, kind="proportional")
                img.hAlign = "CENTER"
                story.append(Spacer(1, 2 * cm))
                story.append(img)
                story.append(Spacer(1, 1 * cm))
            except Exception as e:
                logger.warning("Cover image render failed: %s", e)

    story.append(Spacer(1, 1.5 * cm))
    story.append(Paragraph(title, styles["cover_title"]))
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph(f"by {author}", styles["cover_author"]))
    story.append(PageBreak())

    # --- TOC page ---
    story.append(NextPageTemplate("Normal"))
    story.append(Paragraph("Table of Contents", styles["toc_heading"]))
    story.append(Spacer(1, 0.5 * cm))
    for entry in toc_entries:
        story.append(entry)
    story.append(PageBreak())

    # --- Chapters ---
    for i, ch in enumerate(chapters):
        ch_title = ch.get("title", f"Chapter {i + 1}")
        ch_content = ch.get("content", "")
        story.append(_ChapterHeading(i, ch_title, styles["chapter_heading"]))
        story.append(Spacer(1, 0.3 * cm))
        lines = _strip_html(ch_content)
        for line in (lines or ["(No content available.)"]):
            story.append(Paragraph(line, styles["body_text"]))
        story.append(PageBreak())

    return story


def generate_pdf(novel_data: dict, output_path: str, include_images: bool = True) -> None:
    title = novel_data.get("title", "Unknown Title")
    author = novel_data.get("author", "Unknown Author")
    cover_url = novel_data.get("cover_url", "")
    chapters = novel_data.get("chapters", [])
    styles = _make_styles()

    # ---- Pass 1: build with empty TOC to discover page numbers ----
    import tempfile, os
    tmp_path = output_path + ".pass1.pdf"
    try:
        doc1 = _make_doc(tmp_path, title, author)
        doc1.build(_build_story(title, author, cover_url, chapters,
                                styles, include_images, []))

        # ---- Construct real TOC from recorded page numbers ----
        toc_entries = []
        for i, ch in enumerate(chapters):
            ch_title = ch.get("title", f"Chapter {i + 1}")
            page_num = doc1.chapter_pages.get(i, "")
            dots = "." * max(4, 60 - len(ch_title) - len(str(page_num)))
            entry_text = (
                f'<a href="#ch{i}" color="#1a1a2e">{ch_title}</a>'
                f'<font color="#aaaaaa"> {dots} {page_num}</font>'
            )
            toc_entries.append(Paragraph(entry_text, styles["toc_entry"]))

        # ---- Pass 2: rebuild with real TOC ----
        doc2 = _make_doc(output_path, title, author)
        doc2.build(_build_story(title, author, cover_url, chapters,
                                styles, include_images, toc_entries))
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    logger.info("PDF written to %s (%d chapters)", output_path, len(chapters))
