"""
WebNovel Extractor - Main FastAPI Application
"""
import os
import uuid
import asyncio
from pathlib import Path
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
import logging

from scrapers.dispatcher import get_scraper
from generators.epub_generator import generate_epub
from generators.pdf_generator import generate_pdf

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="WebNovel Extractor", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/outputs", StaticFiles(directory="outputs"), name="outputs")

# In-memory job tracker
jobs: dict = {}


# class ConvertRequest(BaseModel):
#     url: str
#     format: str  # "pdf" or "epub"
#     include_images: bool = True
#     max_chapters: Optional[int] = None  # None = all chapters

class ConvertRequest(BaseModel):
    url: str
    format: str
    include_images: bool = True

    # None = entire novel
    max_chapters: Optional[int] = None

    # New
    start_chapter: Optional[int] = None
    end_chapter: Optional[int] = None

    # Keep requests polite
    request_delay: float = 0.75

    


class JobStatus(BaseModel):
    job_id: str
    status: str  # pending, scraping, generating, done, error
    message: str = ""
    download_url: Optional[str] = None
    novel_title: Optional[str] = None
    chapters_found: Optional[int] = None
    progress: int = 0  # 0-100


@app.get("/", response_class=HTMLResponse)
async def root():
    with open("templates/index.html", encoding="utf-8") as f:
        return f.read()


@app.post("/convert", response_model=JobStatus)
async def start_conversion(req: ConvertRequest, background_tasks: BackgroundTasks):
    if req.format not in ("pdf", "epub"):
        raise HTTPException(400, "Format must be 'pdf' or 'epub'")

    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        "job_id": job_id,
        "status": "pending",
        "message": "Job queued...",
        "download_url": None,
        "novel_title": None,
        "chapters_found": None,
        "progress": 0,
    }
    background_tasks.add_task(run_conversion, job_id, req)
    return jobs[job_id]


@app.get("/status/{job_id}", response_model=JobStatus)
async def get_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Job not found")
    return jobs[job_id]


@app.get("/download/{filename}")
async def download_file(filename: str):
    path = OUTPUT_DIR / filename
    if not path.exists():
        raise HTTPException(404, "File not found")
    media_type = "application/epub+zip" if filename.endswith(".epub") else "application/pdf"
    return FileResponse(path, media_type=media_type, filename=filename)


async def run_conversion(job_id: str, req: ConvertRequest):
    def update(status, message, progress=None, **kwargs):
        jobs[job_id].update({"status": status, "message": message})
        if progress is not None:
            jobs[job_id]["progress"] = progress
        jobs[job_id].update(kwargs)

    try:
        update("scraping", "Detecting website and initializing scraper...", progress=5)

        scraper = get_scraper(req.url)
        if not scraper:
            update("error", "Unsupported website. Please check the supported sites list.", progress=0)
            return

        update("scraping", "Fetching novel metadata (title, author, cover)...", progress=10)
        novel_data = await asyncio.to_thread(scraper.get_novel_info, req.url)

        if not novel_data:
            update("error", "Could not extract novel information from the URL.", progress=0)
            return

        jobs[job_id]["novel_title"] = novel_data.get("title", "Unknown")
        update("scraping", f"Found: {novel_data.get('title')} — fetching chapter list...", progress=20)

        chapters = await asyncio.to_thread(scraper.get_chapter_list, req.url, novel_data)
        if not chapters:
            update("error", "No chapters found. The novel may be empty or the page structure changed.", progress=0)
            return

        if req.max_chapters:
            chapters = chapters[: req.max_chapters]

        jobs[job_id]["chapters_found"] = len(chapters)
        update("scraping", f"Found {len(chapters)} chapters. Downloading content...", progress=25)

        total = len(chapters)
        for i, chapter in enumerate(chapters):
            pct = 25 + int((i / total) * 50)
            update("scraping", f"Downloading chapter {i+1}/{total}: {chapter.get('title', '')}", progress=pct)
            content = await asyncio.to_thread(scraper.get_chapter_content, chapter["url"])
            chapter["content"] = content
            await asyncio.sleep(0.1)  # polite delay

        novel_data["chapters"] = chapters
        update("generating", f"All chapters downloaded. Generating {req.format.upper()}...", progress=75)

        output_filename = f"{job_id}.{req.format}"
        output_path = OUTPUT_DIR / output_filename

        if req.format == "epub":
            await asyncio.to_thread(generate_epub, novel_data, str(output_path), req.include_images)
        else:
            await asyncio.to_thread(generate_pdf, novel_data, str(output_path), req.include_images)

        update(
            "done",
            f"Successfully generated {req.format.upper()} with {len(chapters)} chapters!",
            progress=100,
            download_url=f"/download/{output_filename}",
        )

# ------------------Untested (Modifications to fit in Primodial Translation---------------------- #


        chapters = await asyncio.to_thread(
            scraper.get_chapter_list,
            req.url,
            novel_data,
        )

        if not chapters:
            update(
                "error",
                "No chapters found. The novel may be empty "
                "or the page structure may have changed.",
                progress=0,
            )
            return

        # Optional chapter range
        if req.start_chapter is not None or req.end_chapter is not None:

            start = req.start_chapter or 1
            end = req.end_chapter or len(chapters)

            chapters = chapters[start - 1:end]

        # Optional maximum
        if req.max_chapters:
            chapters = chapters[:req.max_chapters]


# --------------------------------------------------------------------------------------------- #



    except Exception as e:
        logger.exception("Conversion failed for job %s", job_id)
        update("error", f"An error occurred: {str(e)}", progress=0)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
