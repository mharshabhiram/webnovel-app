# NovelForge — Webnovel Extractor

A Python web application that scrapes webnovels from popular hosting sites and exports them as clean, well-formatted **PDF** or **EPUB** files.

---

## Features

- **12 supported sites** with dedicated scrapers plus a generic WordPress fallback
- **EPUB output** — EPUB 3, embedded cover art, clickable TOC (NCX + NAV)
- **PDF output** — A4, Times New Roman 12pt, page numbers, clickable TOC
- **Cover images & illustrations** optionally embedded
- **Async job processing** — non-blocking, with real-time progress polling
- Beautiful editorial dark-theme web UI

---

## Supported Websites

| Site | Scraper |
|------|---------|
| wuxiaworld.site | `WuxiaworldScraper` |
| lightnovelpub.me | `LightnovelPubScraper` |
| novelbin.me / novelbin.com | `NovelBinScraper` |
| novelfull.net / novelfull.com | `NovelFullScraper` |
| novelcool.com | `NovelCoolScraper` |
| fictionme.net | `FictionMeScraper` |
| empirenovel.com | `EmpireNovelScraper` |
| asianovel.net | `AsiaNovelScraper` |
| novelnow.com | `NovelNowScraper` |
| WordPress self-hosted blogs | `WordPressScraper` (fallback) |

---

## Setup

### 1. Clone / download the project

```bash
cd webnovel_app
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv venv
source venv/bin/activate        # Linux/macOS
venv\Scripts\activate           # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

---

## Run

```bash
uvicorn app:app --reload --host 0.0.0.0 --port 8000
```

Then open **http://localhost:8000** in your browser.

---

## Project Structure

```
webnovel_app/
├── app.py                    # FastAPI application & job runner
├── requirements.txt
├── outputs/                  # Generated EPUB/PDF files (auto-created)
├── scrapers/
│   ├── __init__.py
│   ├── base.py               # BaseScraper with HTTP + BS4 utilities
│   ├── dispatcher.py         # URL → scraper routing
│   ├── wuxiaworld.py
│   ├── lightnovelpub.py
│   ├── novelbin.py
│   ├── novelfull.py
│   ├── novelcool.py
│   ├── fictionme.py
│   ├── empirenovel.py
│   ├── asianovel.py
│   ├── novelnow.py
│   └── generic_wordpress.py
├── generators/
│   ├── __init__.py
│   ├── epub_generator.py     # EPUB 3 via EbookLib
│   └── pdf_generator.py      # PDF via ReportLab
├── static/
│   ├── css/style.css
│   └── js/app.js
└── templates/
    └── index.html
```

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/` | Web UI |
| `POST` | `/convert` | Start a conversion job |
| `GET` | `/status/{job_id}` | Poll job status & progress |
| `GET` | `/download/{filename}` | Download generated file |

### POST /convert payload

```json
{
  "url": "https://novelbin.me/novel/some-title",
  "format": "epub",
  "include_images": true,
  "max_chapters": null
}
```

---

## Adding a New Site Scraper

1. Create `scrapers/yoursite.py` extending `BaseScraper`
2. Implement `get_novel_info()`, `get_chapter_list()`, `get_chapter_content()`
3. Add the domain → class mapping in `scrapers/dispatcher.py`

---

## Known Limitations & Notes

- Some sites use JavaScript rendering (Cloudflare, React SPAs). For those, you may need to integrate `playwright` or `selenium`.
- CAPTCHA-protected pages will fail gracefully with an error message.
- Output files are stored in `outputs/` and are not automatically cleaned up. Add a periodic cleanup task for production use.
- This tool is for **personal use only**. Please respect authors, publishers, and each site's Terms of Service.
