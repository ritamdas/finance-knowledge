"""Local Tesseract OCR fallback engine for Step 2 of the ingestion pipeline.

Calls the local Tesseract v5 binary directly via subprocess (no pytesseract
dependency required). Designed for:
- Per-page fail-forward execution with timeout protection.
- Multi-worker parallelism via ThreadPoolExecutor with OMP_THREAD_LIMIT=1.
- Clean PyMuPDF grayscale rasterization tailored for scanned books and PDFs.
- Pluggable compatibility with `okf_kb.pdf_extract.OcrFallbackFn`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Tuple

DEFAULT_TESSERACT_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def find_tesseract_binary(explicit_path: Optional[str] = None) -> str:
    """Locate the local Tesseract executable or raise FileNotFoundError."""
    if explicit_path:
        p = Path(explicit_path)
        if p.is_file():
            return str(p)
        raise FileNotFoundError(f"Tesseract executable not found at: {explicit_path}")

    found = shutil.which("tesseract")
    if found:
        return found

    for candidate in DEFAULT_TESSERACT_PATHS:
        if Path(candidate).is_file():
            return candidate

    raise FileNotFoundError(
        "Local Tesseract binary not found on PATH or standard Windows locations."
    )


def ocr_image_bytes_tesseract(
    image_bytes: bytes,
    *,
    tesseract_bin: Optional[str] = None,
    lang: str = "eng",
    oem: int = 3,
    psm: int = 3,
    timeout: int = 60,
    suffix: str = ".png",
) -> Tuple[str, str]:
    """Run Tesseract OCR on image bytes and return (text, method_label)."""
    exe = find_tesseract_binary(tesseract_bin)

    # Set OMP_THREAD_LIMIT=1 so parallel workers don't contend on CPU cores
    env = os.environ.copy()
    env["OMP_THREAD_LIMIT"] = "1"

    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(image_bytes)
        tmp_path = Path(tmp.name)

    try:
        cmd = [
            exe,
            str(tmp_path),
            "stdout",
            "-l",
            lang,
            "--oem",
            str(oem),
            "--psm",
            str(psm),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        if proc.returncode != 0:
            err = (proc.stderr or "").strip()[:300]
            raise RuntimeError(f"tesseract exited {proc.returncode}: {err}")
        return proc.stdout or "", f"tesseract:{lang}:psm{psm}"
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


def ocr_pdf_page_tesseract(
    page,
    pdf_path: Path,
    page_num: int,
    *,
    tesseract_bin: Optional[str] = None,
    dpi: int = 250,
    lang: str = "eng",
    psm: int = 3,
    timeout: int = 60,
) -> Tuple[str, str]:
    """Render a PyMuPDF page to grayscale PNG and OCR it with local Tesseract.

    Matches the `okf_kb.pdf_extract.OcrFallbackFn` signature when wrapped with
    functools.partial.
    """
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf

    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    png_bytes = pix.tobytes("png")
    text, method = ocr_image_bytes_tesseract(
        png_bytes,
        tesseract_bin=tesseract_bin,
        lang=lang,
        psm=psm,
        timeout=timeout,
        suffix=".png",
    )
    return text, f"{method}:{dpi}dpi"


def ocr_pdf_page_from_path(
    pdf_path: Path,
    page_num: int,
    *,
    tesseract_bin: Optional[str] = None,
    dpi: int = 250,
    lang: str = "eng",
    psm: int = 3,
    timeout: int = 60,
) -> Tuple[str, str]:
    """Thread-safe helper: open PDF independently, render 1 page, OCR it, close."""
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf

    doc = pymupdf.open(str(pdf_path))
    try:
        if page_num < 1 or page_num > len(doc):
            raise IndexError(f"Page {page_num} out of range (1..{len(doc)})")
        page = doc[page_num - 1]
        return ocr_pdf_page_tesseract(
            page,
            pdf_path,
            page_num,
            tesseract_bin=tesseract_bin,
            dpi=dpi,
            lang=lang,
            psm=psm,
            timeout=timeout,
        )
    finally:
        doc.close()
