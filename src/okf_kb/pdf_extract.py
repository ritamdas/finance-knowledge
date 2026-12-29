"""Fail-forward per-page document extraction utilities (.pdf, .pptx, .ppt, .txt).

Guarantees page-level accounting: every page/slide/chunk in a source document
produces both an extraction record and a manifest entry with status tracking
(`ok`, `blank`, `low_text`, `ocr_needed`, `formula_suspect`, `error`), so a
failure on one page never skips the rest of the document.

Supports:
- PDF via PyMuPDF (`pymupdf`) with text -> blocks -> rawdict fallback chain,
  visual blank-page detection, ClearScan/OCR corruption flagging, and an
  optional pluggable OCR fallback hook (e.g. local Tesseract in Step 2).
- PPTX via python-pptx with recursive group-shape, table, and speaker-notes
  extraction and per-slide fail-forward handling.
- Legacy PPT via LibreOffice conversion when available, else manifest error.
- TXT with multi-encoding fallback and form-feed / bounded chunk paging.
- Optional table extraction via Camelot (when installed and requested).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple


# ============================================================================
# Constants & quality heuristics
# ============================================================================

STATUS_OK = "ok"
STATUS_BLANK = "blank"
STATUS_LOW_TEXT = "low_text"
STATUS_OCR_NEEDED = "ocr_needed"
STATUS_FORMULA_SUSPECT = "formula_suspect"
STATUS_ERROR = "error"

# Patterns strongly indicative of Adobe ClearScan / legacy OCR corruption
# in quantitative finance PDFs (e.g. John Hull 8th ed.).
OCR_CORRUPTION_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"\bf\.L\b"),              # μ -> f.L
    re.compile(r"\bKe~[a-zA-Z0-9]+"),     # Ke^{-rT} -> Ke~rr
    re.compile(r"\be~[a-zA-Z]{1,4}\b"),   # e^{-rT} -> e~rr
    re.compile(r"\buv\s?T\b"),            # σ√T -> uvT
    re.compile(r"u\.\./T"),               # σ√T -> u../T
    re.compile(r"\bdJ\)"),                # d₁) -> dJ)
    re.compile(r"\bN\(di\)"),             # N(d₁) -> N(di)
    re.compile(r"\bderivlltives\b", re.IGNORECASE),
    re.compile(r"~\(\s*\)"),              # broken math hat/E()
    re.compile(r"[_~]{2,}\s*\("),         # broken equation delimiters
)

LOW_TEXT_THRESHOLD = 100
BLANK_WHITE_THRESHOLD = 245          # grayscale 0..255 considered "white"
BLANK_WHITE_RATIO_MIN = 0.997        # >=99.7% white pixels -> genuinely blank
DEFAULT_TXT_CHUNK_CHARS = 4000
TXT_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

# Optional callback signature for Step 2 OCR fallback:
#   ocr_fn(page, pdf_path, page_num) -> (text, method_name)
OcrFallbackFn = Callable[[object, Path, int], Tuple[str, str]]


@dataclass
class PageManifestEntry:
    """Audit record describing the extraction outcome for one page/slide/chunk."""

    doc_id: str
    record_id: str
    source: str
    source_path: str
    doc_type: str
    page: int
    total_pages: int
    status: str
    method: str
    chars: int
    words: int
    image_count: int = 0
    drawing_count: int = 0
    is_blank_visual: Optional[bool] = None
    replacement_chars: int = 0
    flags: List[str] = field(default_factory=list)
    error: Optional[str] = None
    extracted_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> Dict:
        return asdict(self)


def _import_pymupdf():
    """Import PyMuPDF without triggering deprecation warnings."""
    try:
        import pymupdf
        return pymupdf
    except ImportError:
        try:
            import fitz  # legacy alias
            return fitz
        except ImportError:
            raise ImportError("pymupdf not installed. pip install pymupdf")


def make_doc_id(file_path: Path, base_dir: Optional[Path] = None) -> str:
    """Build a deterministic doc_id that avoids collisions across folders."""
    stem = file_path.stem
    if base_dir is not None:
        try:
            rel = str(file_path.resolve().relative_to(base_dir.resolve()))
            if rel.lower() == file_path.name.lower():
                return f"DOC-{stem}"
            short_hash = hashlib.sha1(rel.lower().encode("utf-8")).hexdigest()[:6]
            return f"DOC-{stem}-{short_hash}"
        except ValueError:
            pass
    return f"DOC-{stem}"


def _detect_ocr_flags(text: str) -> Tuple[List[str], int]:
    """Return heuristic quality flags and Unicode replacement char count."""
    flags: List[str] = []
    repl_count = text.count("\ufffd")
    if repl_count > 5:
        flags.append(f"replacement_chars:{repl_count}")

    matched_patterns = 0
    for pat in OCR_CORRUPTION_PATTERNS:
        if pat.search(text):
            matched_patterns += 1
            if matched_patterns <= 5:
                flags.append(f"ocr_pattern:{pat.pattern}")

    # Suspicious control characters (excluding \n, \r, \t, \f)
    ctrl_count = sum(1 for ch in text if ord(ch) < 32 and ch not in "\n\r\t\f")
    if ctrl_count > 3:
        flags.append(f"control_chars:{ctrl_count}")

    return flags, repl_count


def _is_page_visually_blank(page, pymupdf_mod, dpi: int = 36) -> Optional[bool]:
    """Render a low-DPI grayscale thumbnail to distinguish blank vs scanned pages.

    Returns True if >=99.7% of pixels are near-white, False if content is visible,
    or None if rendering failed.
    """
    try:
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf_mod.csGRAY, alpha=False)
        samples = pix.samples
        total = len(samples)
        if total == 0:
            return True
        white_pixels = sum(1 for b in samples if b >= BLANK_WHITE_THRESHOLD)
        return (white_pixels / total) >= BLANK_WHITE_RATIO_MIN
    except Exception:
        return None


def _extract_pdf_page_text_with_fallback(page) -> Tuple[str, str, List[str]]:
    """Try multiple PyMuPDF extraction modes before giving up on a page.

    Returns (text, method_used, warnings).
    """
    warnings: List[str] = []

    # Primary: plain text layout extraction
    try:
        text = page.get_text("text") or ""
        if text.strip():
            return text, "pymupdf:text", warnings
    except Exception as exc:
        warnings.append(f"text_mode_failed:{type(exc).__name__}:{exc}")

    # Fallback 1: block-level extraction
    try:
        blocks = page.get_text("blocks") or []
        block_texts = [
            b[4].strip() for b in blocks if len(b) >= 5 and isinstance(b[4], str) and b[4].strip()
        ]
        if block_texts:
            return "\n".join(block_texts), "pymupdf:blocks", warnings
    except Exception as exc:
        warnings.append(f"blocks_mode_failed:{type(exc).__name__}:{exc}")

    # Fallback 2: rawdict span assembly (recovers some broken CMap/stream layouts)
    try:
        raw = page.get_text("rawdict") or {}
        lines_out: List[str] = []
        for blk in raw.get("blocks", []):
            if blk.get("type") != 0:
                continue
            for ln in blk.get("lines", []):
                chars = []
                for sp in ln.get("spans", []):
                    if sp.get("text"):
                        chars.append(sp["text"])
                    else:
                        chars.extend(c.get("c", "") for c in sp.get("chars", []))
                line_str = "".join(chars).strip()
                if line_str:
                    lines_out.append(line_str)
        if lines_out:
            return "\n".join(lines_out), "pymupdf:rawdict", warnings
    except Exception as exc:
        warnings.append(f"rawdict_mode_failed:{type(exc).__name__}:{exc}")

    # All modes succeeded without finding text (or failed with warnings)
    if warnings and len(warnings) == 3:
        raise RuntimeError("; ".join(warnings))
    return "", "pymupdf:empty", warnings


# ============================================================================
# PDF extraction (fail-forward per page)
# ============================================================================

def extract_pdf_fail_forward(
    pdf_path: Path,
    *,
    doc_id: Optional[str] = None,
    check_blank_visual: bool = True,
    ocr_fallback: Optional[OcrFallbackFn] = None,
    ocr_on_formula_suspect: bool = False,
) -> Tuple[List[Dict], List[PageManifestEntry], Dict]:
    """Extract every page of a PDF with per-page fail-forward tracking.

    Returns (records, manifest_entries, summary_dict).
    """
    pymupdf = _import_pymupdf()
    resolved_doc_id = doc_id or make_doc_id(pdf_path)
    records: List[Dict] = []
    manifest: List[PageManifestEntry] = []

    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as exc:
        err = f"open_failed:{type(exc).__name__}:{exc}"
        rec_id = f"{resolved_doc_id}-P0000"
        records.append({
            "id": rec_id,
            "text": "",
            "metadata": {
                "source": pdf_path.name,
                "source_path": str(pdf_path),
                "type": "pdf",
                "page": 0,
                "total_pages": 0,
                "doc_id": resolved_doc_id,
                "status": STATUS_ERROR,
                "method": "pymupdf:open",
                "chars": 0,
                "error": err,
                "flags": ["document_open_failed"],
            },
        })
        manifest.append(PageManifestEntry(
            doc_id=resolved_doc_id,
            record_id=rec_id,
            source=pdf_path.name,
            source_path=str(pdf_path),
            doc_type="pdf",
            page=0,
            total_pages=0,
            status=STATUS_ERROR,
            method="pymupdf:open",
            chars=0,
            words=0,
            flags=["document_open_failed"],
            error=err,
        ))
        return records, manifest, build_document_summary(pdf_path, resolved_doc_id, "pdf", 0, manifest, err)

    pdf_metadata = {}
    try:
        pdf_metadata = dict(doc.metadata or {})
        total_pages = len(doc)
        if doc.needs_pass:
            err = "encrypted_password_required"
            rec_id = f"{resolved_doc_id}-P0000"
            records.append({
                "id": rec_id,
                "text": "",
                "metadata": {
                    "source": pdf_path.name,
                    "source_path": str(pdf_path),
                    "type": "pdf",
                    "page": 0,
                    "total_pages": total_pages,
                    "doc_id": resolved_doc_id,
                    "status": STATUS_ERROR,
                    "method": "pymupdf:auth",
                    "chars": 0,
                    "error": err,
                    "flags": [err],
                },
            })
            manifest.append(PageManifestEntry(
                doc_id=resolved_doc_id,
                record_id=rec_id,
                source=pdf_path.name,
                source_path=str(pdf_path),
                doc_type="pdf",
                page=0,
                total_pages=total_pages,
                status=STATUS_ERROR,
                method="pymupdf:auth",
                chars=0,
                words=0,
                flags=[err],
                error=err,
            ))
            return records, manifest, build_document_summary(pdf_path, resolved_doc_id, "pdf", total_pages, manifest, err)

        for idx in range(total_pages):
            page_num = idx + 1
            rec_id = f"{resolved_doc_id}-P{page_num:04d}"
            text = ""
            method = "pymupdf:text"
            status = STATUS_OK
            flags: List[str] = []
            error_msg: Optional[str] = None
            img_count = 0
            drawing_count = 0
            is_blank_visual: Optional[bool] = None
            repl_chars = 0

            try:
                page = doc[idx]
                try:
                    img_count = len(page.get_images(full=True))
                except Exception:
                    flags.append("image_count_failed")
                try:
                    drawing_count = len(page.get_drawings())
                except Exception:
                    flags.append("drawing_count_failed")

                text, method, mode_warnings = _extract_pdf_page_text_with_fallback(page)
                flags.extend(mode_warnings)

                stripped = text.strip()
                char_count = len(stripped)
                ocr_flags, repl_chars = _detect_ocr_flags(text)
                flags.extend(ocr_flags)

                if char_count == 0:
                    if check_blank_visual:
                        is_blank_visual = _is_page_visually_blank(page, pymupdf)
                    if is_blank_visual is True:
                        status = STATUS_BLANK
                        flags.append("visual_blank")
                    elif is_blank_visual is False or img_count > 0 or drawing_count > 0:
                        status = STATUS_OCR_NEEDED
                        flags.append("no_text_nonblank")
                    else:
                        status = STATUS_BLANK
                        flags.append("empty_unverified")
                elif char_count < LOW_TEXT_THRESHOLD:
                    if check_blank_visual:
                        is_blank_visual = _is_page_visually_blank(page, pymupdf)
                    status = STATUS_LOW_TEXT
                    if img_count > 0 and is_blank_visual is False:
                        flags.append("low_text_with_image")
                elif ocr_flags:
                    status = STATUS_FORMULA_SUSPECT

                # Optional Step 2 pluggable OCR fallback hook
                should_ocr = ocr_fallback is not None and (
                    status == STATUS_OCR_NEEDED
                    or (ocr_on_formula_suspect and status == STATUS_FORMULA_SUSPECT)
                )
                if should_ocr:
                    try:
                        ocr_text, ocr_method = ocr_fallback(page, pdf_path, page_num)
                        if ocr_text and ocr_text.strip():
                            text = ocr_text
                            method = f"{method}+{ocr_method}"
                            flags.append("ocr_fallback_applied")
                            new_flags, repl_chars = _detect_ocr_flags(text)
                            status = STATUS_FORMULA_SUSPECT if new_flags else STATUS_OK
                            flags.extend(new_flags)
                    except Exception as ocr_exc:
                        flags.append(f"ocr_fallback_failed:{type(ocr_exc).__name__}:{ocr_exc}")

            except Exception as exc:
                status = STATUS_ERROR
                method = "pymupdf:error"
                error_msg = f"{type(exc).__name__}:{exc}"
                flags.append("page_extraction_error")

            stripped_final = text.strip()
            char_count_final = len(stripped_final)
            word_count_final = len(stripped_final.split()) if stripped_final else 0

            records.append({
                "id": rec_id,
                "text": text,
                "metadata": {
                    "source": pdf_path.name,
                    "source_path": str(pdf_path),
                    "type": "pdf",
                    "page": page_num,
                    "total_pages": total_pages,
                    "doc_id": resolved_doc_id,
                    "status": status,
                    "method": method,
                    "chars": char_count_final,
                    "words": word_count_final,
                    "image_count": img_count,
                    "drawing_count": drawing_count,
                    "is_blank_visual": is_blank_visual,
                    "flags": flags,
                    "error": error_msg,
                },
            })
            manifest.append(PageManifestEntry(
                doc_id=resolved_doc_id,
                record_id=rec_id,
                source=pdf_path.name,
                source_path=str(pdf_path),
                doc_type="pdf",
                page=page_num,
                total_pages=total_pages,
                status=status,
                method=method,
                chars=char_count_final,
                words=word_count_final,
                image_count=img_count,
                drawing_count=drawing_count,
                is_blank_visual=is_blank_visual,
                replacement_chars=repl_chars,
                flags=flags,
                error=error_msg,
            ))
    finally:
        doc.close()

    summary = build_document_summary(
        pdf_path, resolved_doc_id, "pdf", total_pages, manifest,
        doc_metadata={
            "creator": pdf_metadata.get("creator", ""),
            "producer": pdf_metadata.get("producer", ""),
        },
    )
    return records, manifest, summary


def extract_text_pymupdf(pdf_path: Path) -> List[Dict]:
    """Backward-compatible page-by-page PDF text extraction using PyMuPDF."""
    records, _, _ = extract_pdf_fail_forward(pdf_path, check_blank_visual=False)
    return [
        {
            "page": r["metadata"]["page"],
            "text": r["text"],
            "source": r["metadata"]["source"],
            "status": r["metadata"]["status"],
            "error": r["metadata"]["error"],
        }
        for r in records
    ]


def extract_tables_camelot(pdf_path: Path, pages: str = "1-end") -> List[Dict]:
    """Extract tables using Camelot (optional dependency)."""
    try:
        import camelot
    except ImportError:
        raise ImportError("camelot-py not installed. pip install camelot-py[cv]")

    tables = camelot.read_pdf(str(pdf_path), pages=pages, flavor="lattice")
    results = []
    for i, table in enumerate(tables):
        results.append({
            "page": table.page,
            "table_index": i,
            "data": table.data,
            "accuracy": table.accuracy,
            "source": pdf_path.name,
        })
    return results


def pdf_to_jsonl(
    pdf_path: Path,
    output_path: Path,
    extract_tables: bool = True,
    manifest_path: Optional[Path] = None,
) -> int:
    """Convert a PDF to OKF document JSONL records with fail-forward guarantees."""
    records, manifest, _ = extract_pdf_fail_forward(pdf_path)

    if extract_tables:
        try:
            tables = extract_tables_camelot(pdf_path)
            for t in tables:
                table_text = "\n".join(
                    " | ".join(str(cell) for cell in row) for row in t["data"]
                )
                records.append({
                    "id": f"TABLE-{pdf_path.stem}-P{t['page']:04d}-T{t['table_index']}",
                    "text": table_text,
                    "metadata": {
                        "source": t["source"],
                        "type": "pdf_table",
                        "page": t["page"],
                        "table_index": t["table_index"],
                        "accuracy": t["accuracy"],
                        "doc_id": make_doc_id(pdf_path),
                    },
                })
        except ImportError:
            print("  Warning: camelot not installed, skipping table extraction")
        except Exception as exc:
            print(f"  Warning: table extraction failed for {pdf_path.name}: {exc}")

    with open(output_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    if manifest_path is not None:
        with open(manifest_path, "w", encoding="utf-8") as f:
            for m in manifest:
                f.write(json.dumps(m.to_dict(), ensure_ascii=False) + "\n")

    print(f"Extracted {len(records)} records from {pdf_path.name}")
    return len(records)


# ============================================================================
# PPTX / PPT extraction (fail-forward per slide)
# ============================================================================

def _extract_pptx_shape_text(shape, text_parts: List[str], flags: List[str]) -> int:
    """Recursively extract text/tables from a PPTX shape. Returns image count."""
    images = 0
    try:
        from pptx.enum.shapes import MSO_SHAPE_TYPE
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            images += 1
        elif shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            for child in shape.shapes:
                images += _extract_pptx_shape_text(child, text_parts, flags)
            return images
    except Exception:
        pass

    try:
        if shape.has_text_frame:
            for paragraph in shape.text_frame.paragraphs:
                line = " ".join(run.text for run in paragraph.runs)
                if not line.strip():
                    line = paragraph.text or ""
                if line.strip():
                    text_parts.append(line.strip())
    except Exception as exc:
        flags.append(f"shape_text_error:{type(exc).__name__}")

    try:
        if shape.has_table:
            for row in shape.table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                text_parts.append(" | ".join(cells))
    except Exception as exc:
        flags.append(f"shape_table_error:{type(exc).__name__}")

    return images


def extract_pptx_fail_forward(
    pptx_path: Path,
    *,
    doc_id: Optional[str] = None,
) -> Tuple[List[Dict], List[PageManifestEntry], Dict]:
    """Extract every slide of a PPTX (including tables, groups, and speaker notes)."""
    try:
        from pptx import Presentation
    except ImportError:
        raise ImportError("python-pptx not installed. pip install python-pptx")

    resolved_doc_id = doc_id or make_doc_id(pptx_path)
    records: List[Dict] = []
    manifest: List[PageManifestEntry] = []

    try:
        prs = Presentation(str(pptx_path))
    except Exception as exc:
        err = f"open_failed:{type(exc).__name__}:{exc}"
        rec_id = f"PPTX-{resolved_doc_id}-S0000"
        records.append({
            "id": rec_id,
            "text": "",
            "metadata": {
                "source": pptx_path.name,
                "source_path": str(pptx_path),
                "type": "pptx",
                "slide": 0,
                "page": 0,
                "total_pages": 0,
                "doc_id": resolved_doc_id,
                "status": STATUS_ERROR,
                "method": "python-pptx:open",
                "chars": 0,
                "error": err,
                "flags": ["document_open_failed"],
            },
        })
        manifest.append(PageManifestEntry(
            doc_id=resolved_doc_id,
            record_id=rec_id,
            source=pptx_path.name,
            source_path=str(pptx_path),
            doc_type="pptx",
            page=0,
            total_pages=0,
            status=STATUS_ERROR,
            method="python-pptx:open",
            chars=0,
            words=0,
            flags=["document_open_failed"],
            error=err,
        ))
        return records, manifest, build_document_summary(pptx_path, resolved_doc_id, "pptx", 0, manifest, err)

    slides_list = list(prs.slides)
    total_slides = len(slides_list)

    for slide_idx, slide in enumerate(slides_list, start=1):
        rec_id = f"PPTX-{pptx_path.stem}-S{slide_idx:04d}"
        if doc_id and doc_id != f"DOC-{pptx_path.stem}":
            rec_id = f"PPTX-{resolved_doc_id}-S{slide_idx:04d}"

        text_parts: List[str] = []
        flags: List[str] = []
        error_msg: Optional[str] = None
        img_count = 0
        status = STATUS_OK
        method = "python-pptx:slide"

        try:
            for shape in slide.shapes:
                img_count += _extract_pptx_shape_text(shape, text_parts, flags)

            # Speaker notes often contain formulas, caveats, and commentary
            try:
                if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                    notes = slide.notes_slide.notes_text_frame.text.strip()
                    if notes:
                        text_parts.append(f"[NOTES] {notes}")
                        flags.append("has_notes")
            except Exception as exc:
                flags.append(f"notes_error:{type(exc).__name__}")

            slide_text = "\n".join(text_parts)
            char_count = len(slide_text.strip())
            if char_count == 0:
                status = STATUS_OCR_NEEDED if img_count > 0 else STATUS_BLANK
                flags.append("image_only_slide" if img_count > 0 else "empty_slide")
            elif char_count < LOW_TEXT_THRESHOLD:
                status = STATUS_LOW_TEXT
                if img_count > 0:
                    flags.append("low_text_with_image")
        except Exception as exc:
            slide_text = "\n".join(text_parts)
            status = STATUS_ERROR
            method = "python-pptx:error"
            error_msg = f"{type(exc).__name__}:{exc}"
            flags.append("slide_extraction_error")

        stripped = slide_text.strip()
        char_count_final = len(stripped)
        word_count_final = len(stripped.split()) if stripped else 0

        records.append({
            "id": rec_id,
            "text": slide_text,
            "metadata": {
                "source": pptx_path.name,
                "source_path": str(pptx_path),
                "type": "pptx",
                "slide": slide_idx,
                "page": slide_idx,
                "total_pages": total_slides,
                "doc_id": resolved_doc_id,
                "status": status,
                "method": method,
                "chars": char_count_final,
                "words": word_count_final,
                "image_count": img_count,
                "flags": flags,
                "error": error_msg,
            },
        })
        manifest.append(PageManifestEntry(
            doc_id=resolved_doc_id,
            record_id=rec_id,
            source=pptx_path.name,
            source_path=str(pptx_path),
            doc_type="pptx",
            page=slide_idx,
            total_pages=total_slides,
            status=status,
            method=method,
            chars=char_count_final,
            words=word_count_final,
            image_count=img_count,
            flags=flags,
            error=error_msg,
        ))

    summary = build_document_summary(pptx_path, resolved_doc_id, "pptx", total_slides, manifest)
    return records, manifest, summary


def extract_ppt_legacy_fail_forward(
    ppt_path: Path,
    *,
    doc_id: Optional[str] = None,
) -> Tuple[List[Dict], List[PageManifestEntry], Dict]:
    """Handle legacy binary .ppt files by converting via LibreOffice if available."""
    resolved_doc_id = doc_id or make_doc_id(ppt_path)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                proc = subprocess.run(
                    [soffice, "--headless", "--convert-to", "pptx", "--outdir", tmpdir, str(ppt_path)],
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                converted = Path(tmpdir) / f"{ppt_path.stem}.pptx"
                if proc.returncode == 0 and converted.exists():
                    records, manifest, summary = extract_pptx_fail_forward(
                        converted, doc_id=resolved_doc_id
                    )
                    # Restore original source metadata
                    for r in records:
                        r["metadata"]["source"] = ppt_path.name
                        r["metadata"]["source_path"] = str(ppt_path)
                        r["metadata"]["method"] = f"libreoffice+{r['metadata']['method']}"
                    for m in manifest:
                        m.source = ppt_path.name
                        m.source_path = str(ppt_path)
                        m.method = f"libreoffice+{m.method}"
                    summary["source"] = ppt_path.name
                    summary["source_path"] = str(ppt_path)
                    return records, manifest, summary
                err = f"libreoffice_convert_failed:rc={proc.returncode}:{proc.stderr.strip()[:200]}"
        except Exception as exc:
            err = f"libreoffice_convert_error:{type(exc).__name__}:{exc}"
    else:
        err = "legacy_ppt_requires_libreoffice"

    rec_id = f"PPT-{resolved_doc_id}-S0000"
    records = [{
        "id": rec_id,
        "text": "",
        "metadata": {
            "source": ppt_path.name,
            "source_path": str(ppt_path),
            "type": "ppt",
            "slide": 0,
            "page": 0,
            "total_pages": 0,
            "doc_id": resolved_doc_id,
            "status": STATUS_ERROR,
            "method": "ppt:unsupported",
            "chars": 0,
            "error": err,
            "flags": ["legacy_ppt_unconverted"],
        },
    }]
    manifest = [PageManifestEntry(
        doc_id=resolved_doc_id,
        record_id=rec_id,
        source=ppt_path.name,
        source_path=str(ppt_path),
        doc_type="ppt",
        page=0,
        total_pages=0,
        status=STATUS_ERROR,
        method="ppt:unsupported",
        chars=0,
        words=0,
        flags=["legacy_ppt_unconverted"],
        error=err,
    )]
    return records, manifest, build_document_summary(ppt_path, resolved_doc_id, "ppt", 0, manifest, err)


def extract_text_pptx(pptx_path: Path) -> List[Dict]:
    """Backward-compatible slide-by-slide PPTX text extraction."""
    records, _, _ = extract_pptx_fail_forward(pptx_path)
    return [
        {
            "slide": r["metadata"]["slide"],
            "text": r["text"],
            "source": r["metadata"]["source"],
            "status": r["metadata"]["status"],
            "error": r["metadata"]["error"],
        }
        for r in records
    ]


def pptx_to_jsonl(
    pptx_path: Path,
    output_path: Path,
    manifest_path: Optional[Path] = None,
) -> int:
    """Convert a PPTX to OKF document JSONL records with fail-forward guarantees."""
    records, manifest, _ = extract_pptx_fail_forward(pptx_path)

    with open(output_path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    if manifest_path is not None:
        with open(manifest_path, "w", encoding="utf-8") as f:
            for m in manifest:
                f.write(json.dumps(m.to_dict(), ensure_ascii=False) + "\n")

    print(f"Extracted {len(records)} slide records from {pptx_path.name}")
    return len(records)


# ============================================================================
# TXT extraction (encoding fallback + page/chunk splitting)
# ============================================================================

def _read_txt_with_fallback(txt_path: Path) -> Tuple[str, str, List[str]]:
    """Read a text file trying UTF-8 BOM, UTF-8, Windows-1252, Latin-1."""
    raw = txt_path.read_bytes()
    flags: List[str] = []
    for enc in TXT_ENCODINGS:
        try:
            return raw.decode(enc), f"txt:{enc}", flags
        except UnicodeDecodeError:
            continue
    flags.append("encoding_fallback_replace")
    return raw.decode("utf-8", errors="replace"), "txt:utf-8-replace", flags


def _split_txt_pages(text: str, chunk_chars: int = DEFAULT_TXT_CHUNK_CHARS) -> Tuple[List[str], str]:
    """Split text on form-feed if present, otherwise bounded paragraph chunks."""
    if "\f" in text:
        pages = text.split("\f")
        # Drop trailing empty split only when file literally ends with form-feed
        if len(pages) > 1 and not pages[-1].strip():
            pages = pages[:-1]
        return pages, "form_feed"

    if not text.strip():
        return [text], "empty"

    if len(text) <= chunk_chars:
        return [text], "single"

    chunks: List[str] = []
    buf: List[str] = []
    buf_len = 0
    for line in text.splitlines(keepends=True):
        if buf and buf_len + len(line) > chunk_chars:
            chunks.append("".join(buf))
            buf = [line]
            buf_len = len(line)
        else:
            buf.append(line)
            buf_len += len(line)
    if buf:
        chunks.append("".join(buf))
    return chunks, "chunked"


def extract_txt_fail_forward(
    txt_path: Path,
    *,
    doc_id: Optional[str] = None,
    chunk_chars: int = DEFAULT_TXT_CHUNK_CHARS,
) -> Tuple[List[Dict], List[PageManifestEntry], Dict]:
    """Extract a TXT file into page/chunk records with fail-forward manifest."""
    resolved_doc_id = doc_id or make_doc_id(txt_path)
    records: List[Dict] = []
    manifest: List[PageManifestEntry] = []

    try:
        full_text, encoding_method, enc_flags = _read_txt_with_fallback(txt_path)
    except Exception as exc:
        err = f"read_failed:{type(exc).__name__}:{exc}"
        rec_id = f"TXT-{resolved_doc_id}-P0000"
        records.append({
            "id": rec_id,
            "text": "",
            "metadata": {
                "source": txt_path.name,
                "source_path": str(txt_path),
                "type": "txt",
                "page": 0,
                "total_pages": 0,
                "doc_id": resolved_doc_id,
                "status": STATUS_ERROR,
                "method": "txt:error",
                "chars": 0,
                "error": err,
                "flags": ["document_open_failed"],
            },
        })
        manifest.append(PageManifestEntry(
            doc_id=resolved_doc_id,
            record_id=rec_id,
            source=txt_path.name,
            source_path=str(txt_path),
            doc_type="txt",
            page=0,
            total_pages=0,
            status=STATUS_ERROR,
            method="txt:error",
            chars=0,
            words=0,
            flags=["document_open_failed"],
            error=err,
        ))
        return records, manifest, build_document_summary(txt_path, resolved_doc_id, "txt", 0, manifest, err)

    pages, split_mode = _split_txt_pages(full_text, chunk_chars=chunk_chars)
    total_pages = len(pages)
    method = f"{encoding_method}:{split_mode}"

    for page_num, page_text in enumerate(pages, start=1):
        rec_id = f"TXT-{resolved_doc_id}-P{page_num:04d}"
        stripped = page_text.strip()
        chars = len(stripped)
        words = len(stripped.split()) if stripped else 0
        flags = list(enc_flags)
        repl_chars = page_text.count("\ufffd")
        if repl_chars > 0:
            flags.append(f"replacement_chars:{repl_chars}")

        if chars == 0:
            status = STATUS_BLANK
        elif chars < LOW_TEXT_THRESHOLD:
            status = STATUS_LOW_TEXT
        else:
            status = STATUS_OK

        records.append({
            "id": rec_id,
            "text": page_text,
            "metadata": {
                "source": txt_path.name,
                "source_path": str(txt_path),
                "type": "txt",
                "page": page_num,
                "total_pages": total_pages,
                "doc_id": resolved_doc_id,
                "status": status,
                "method": method,
                "chars": chars,
                "words": words,
                "flags": flags,
                "error": None,
            },
        })
        manifest.append(PageManifestEntry(
            doc_id=resolved_doc_id,
            record_id=rec_id,
            source=txt_path.name,
            source_path=str(txt_path),
            doc_type="txt",
            page=page_num,
            total_pages=total_pages,
            status=status,
            method=method,
            chars=chars,
            words=words,
            replacement_chars=repl_chars,
            flags=flags,
        ))

    summary = build_document_summary(txt_path, resolved_doc_id, "txt", total_pages, manifest)
    return records, manifest, summary


# ============================================================================
# Unified dispatcher & audit helpers
# ============================================================================

def extract_document_fail_forward(
    file_path: Path,
    *,
    base_dir: Optional[Path] = None,
    check_blank_visual: bool = True,
    ocr_fallback: Optional[OcrFallbackFn] = None,
    ocr_on_formula_suspect: bool = False,
) -> Tuple[List[Dict], List[PageManifestEntry], Dict]:
    """Dispatch extraction by file extension with page-level fail-forward guarantees."""
    suffix = file_path.suffix.lower()
    doc_id = make_doc_id(file_path, base_dir=base_dir)
    if suffix == ".pdf":
        return extract_pdf_fail_forward(
            file_path,
            doc_id=doc_id,
            check_blank_visual=check_blank_visual,
            ocr_fallback=ocr_fallback,
            ocr_on_formula_suspect=ocr_on_formula_suspect,
        )
    if suffix == ".pptx":
        return extract_pptx_fail_forward(file_path, doc_id=doc_id)
    if suffix == ".ppt":
        return extract_ppt_legacy_fail_forward(file_path, doc_id=doc_id)
    if suffix == ".txt":
        return extract_txt_fail_forward(file_path, doc_id=doc_id)
    raise ValueError(f"Unsupported file type: {file_path.suffix} ({file_path})")


def build_document_summary(
    file_path: Path,
    doc_id: str,
    doc_type: str,
    expected_pages: int,
    manifest: List[PageManifestEntry],
    doc_error: Optional[str] = None,
    doc_metadata: Optional[Dict] = None,
) -> Dict:
    """Summarize page coverage and quality status for a single document."""
    status_counts = Counter(m.status for m in manifest)
    seen_pages = {m.page for m in manifest if m.page > 0}
    expected_set = set(range(1, expected_pages + 1)) if expected_pages > 0 else set()
    missing_pages = sorted(expected_set - seen_pages)

    ocr_needed_pages = sorted(m.page for m in manifest if m.status == STATUS_OCR_NEEDED)
    formula_suspect_pages = sorted(m.page for m in manifest if m.status == STATUS_FORMULA_SUSPECT)
    error_pages = sorted(m.page for m in manifest if m.status == STATUS_ERROR)
    blank_pages = sorted(m.page for m in manifest if m.status == STATUS_BLANK)
    low_text_pages = sorted(m.page for m in manifest if m.status == STATUS_LOW_TEXT)

    total_chars = sum(m.chars for m in manifest)
    coverage_ok = (len(missing_pages) == 0) and (doc_error is None) and (len(error_pages) == 0)

    return {
        "doc_id": doc_id,
        "source": file_path.name,
        "source_path": str(file_path),
        "type": doc_type,
        "expected_pages": expected_pages,
        "emitted_records": len(manifest),
        "missing_pages": missing_pages,
        "total_chars": total_chars,
        "avg_chars_per_page": round(total_chars / expected_pages, 1) if expected_pages else 0.0,
        "status_counts": dict(sorted(status_counts.items())),
        "blank_pages": blank_pages,
        "low_text_pages": low_text_pages,
        "ocr_needed_pages": ocr_needed_pages,
        "formula_suspect_pages": formula_suspect_pages,
        "error_pages": error_pages,
        "coverage_complete": coverage_ok,
        "needs_step2_ocr": bool(ocr_needed_pages or formula_suspect_pages),
        "doc_error": doc_error,
        "doc_metadata": doc_metadata or {},
    }
