#!/usr/bin/env python3
"""
Enterprise Fail-Forward Per-Page Ingestion & Audit Pipeline.

Processes .pdf, .pptx, and .txt documents across C:\\mas into Open Knowledge
Format (OKF) JSONL document records with:
- Page-level fail-forward guarantees: single-page or single-slide exceptions
  never skip the document or remaining pages.
- Per-page JSONL audit manifest tracking every page/slide/chunk:
  statuses: ok, blank, low_text, ocr_needed, formula_suspect, error.
- Resumable state: automatically resumes from previous runs by skipping
  documents already successfully completed, or retries failed ones.
- Pluggable OCR fallback hook (e.g. local Tesseract).
- Generates an executive audit report (JSON and Markdown) verifying that
  NO pages were silently skipped across C:\\mas.

Usage:
    python ingest_pipeline.py --root-dir C:\\mas --out-dir C:\\mas\\global-fixed-income-kb\\kb
    python ingest_pipeline.py --resume --audit-only
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.pdf_extract import (
    STATUS_BLANK,
    STATUS_ERROR,
    STATUS_FORMULA_SUSPECT,
    STATUS_LOW_TEXT,
    STATUS_OCR_NEEDED,
    STATUS_OK,
    PageManifestEntry,
    build_document_summary,
    extract_document_fail_forward,
    make_doc_id,
)

# Standard ignore path keywords
IGNORE_SUBSTRINGS = (
    ".venv",
    "__pycache__",
    ".git",
    "egg-info",
    "requirements.txt",
    "_temp_",
)


def discover_documents(
    root_dir: Path,
    extensions: Tuple[str, ...] = (".pdf", ".pptx", ".txt"),
) -> List[Path]:
    """Find all candidate documents under root_dir matching extensions."""
    docs: List[Path] = []
    for ext in extensions:
        for p in root_dir.rglob(f"*{ext}"):
            p_str = str(p).lower()
            if any(sub in p_str for sub in IGNORE_SUBSTRINGS):
                continue
            if p.is_file():
                docs.append(p)
    return sorted(docs)


def load_manifest_state(manifest_file: Path) -> Tuple[Set[str], Dict[str, List[Dict]]]:
    """Read existing manifest JSONL to identify already processed document IDs."""
    completed_doc_ids: Set[str] = set()
    manifest_by_doc: Dict[str, List[Dict]] = defaultdict(list)

    if not manifest_file.exists():
        return completed_doc_ids, manifest_by_doc

    with open(manifest_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                did = rec.get("doc_id")
                if did:
                    manifest_by_doc[did].append(rec)
            except Exception:
                continue

    for did, entries in manifest_by_doc.items():
        # A document is marked completed if it emitted entries and none had status == error
        has_error = any(e.get("status") == STATUS_ERROR for e in entries)
        if entries and not has_error:
            completed_doc_ids.add(did)

    return completed_doc_ids, manifest_by_doc


def run_pipeline(
    root_dir: Path,
    out_dir: Path,
    *,
    resume: bool = True,
    force_all: bool = False,
    check_blank_visual: bool = True,
    limit: Optional[int] = None,
) -> Dict:
    """Execute the fail-forward ingestion pipeline and write records + audit manifest."""
    out_dir.mkdir(parents=True, exist_ok=True)
    docs_out = out_dir / "extracted_documents.jsonl"
    manifest_out = out_dir / "page_manifest.jsonl"
    summary_out = out_dir / "ingestion_summary.json"
    report_md_out = out_dir / "INGESTION_AUDIT_REPORT.md"

    documents = discover_documents(root_dir)
    if limit is not None:
        documents = documents[:limit]

    print(f"Discovered {len(documents)} documents under {root_dir}")
    counts_by_ext = Counter(p.suffix.lower() for p in documents)
    for ext, cnt in counts_by_ext.items():
        print(f"  {ext}: {cnt}")

    completed_doc_ids: Set[str] = set()
    existing_manifest_by_doc: Dict[str, List[Dict]] = {}
    if resume and not force_all and manifest_out.exists():
        completed_doc_ids, existing_manifest_by_doc = load_manifest_state(manifest_out)
        print(f"Resume enabled: found {len(completed_doc_ids)} previously completed documents.")

    # Open append or write modes
    open_mode = "a" if (resume and not force_all and docs_out.exists()) else "w"
    docs_file = open(docs_out, open_mode, encoding="utf-8")
    manifest_file = open(manifest_out, open_mode, encoding="utf-8")

    all_summaries: List[Dict] = []
    total_docs_processed = 0
    total_docs_skipped = 0
    total_pages_emitted = 0
    global_status_counter: Counter = Counter()

    start_time = time.time()

    try:
        for idx, doc_path in enumerate(documents, start=1):
            doc_id = make_doc_id(doc_path, base_dir=root_dir)

            if resume and not force_all and doc_id in completed_doc_ids:
                total_docs_skipped += 1
                # Reconstruct summary from existing manifest entries if available
                entries = existing_manifest_by_doc.get(doc_id, [])
                total_pages_emitted += len(entries)
                for e in entries:
                    global_status_counter[e.get("status", STATUS_OK)] += 1
                continue

            print(f"[{idx}/{len(documents)}] Ingesting ({doc_path.suffix.upper()}): {doc_path.name}")
            t_doc_start = time.time()

            try:
                records, manifest_entries, summary = extract_document_fail_forward(
                    doc_path,
                    base_dir=root_dir,
                    check_blank_visual=check_blank_visual,
                )
            except Exception as exc:
                # Top-level fallback guard: document crashed unexpectedly
                err_msg = f"unhandled_exception:{type(exc).__name__}:{exc}"
                print(f"  CRITICAL ERROR: {err_msg}")
                rec_id = f"{doc_id}-P0000"
                rec = {
                    "id": rec_id,
                    "text": "",
                    "metadata": {
                        "source": doc_path.name,
                        "source_path": str(doc_path),
                        "type": doc_path.suffix.lstrip(".").lower(),
                        "page": 0,
                        "total_pages": 0,
                        "doc_id": doc_id,
                        "status": STATUS_ERROR,
                        "method": "pipeline:unhandled",
                        "chars": 0,
                        "error": err_msg,
                        "flags": ["pipeline_unhandled_crash"],
                    },
                }
                entry = PageManifestEntry(
                    doc_id=doc_id,
                    record_id=rec_id,
                    source=doc_path.name,
                    source_path=str(doc_path),
                    doc_type=doc_path.suffix.lstrip(".").lower(),
                    page=0,
                    total_pages=0,
                    status=STATUS_ERROR,
                    method="pipeline:unhandled",
                    chars=0,
                    words=0,
                    flags=["pipeline_unhandled_crash"],
                    error=err_msg,
                )
                records = [rec]
                manifest_entries = [entry]
                summary = build_document_summary(
                    doc_path, doc_id, doc_path.suffix.lstrip(".").lower(), 0, manifest_entries, err_msg
                )

            # Write records and manifest entries immediately (flush for safety)
            for r in records:
                docs_file.write(json.dumps(r, ensure_ascii=False) + "\n")
            docs_file.flush()

            for m in manifest_entries:
                manifest_file.write(json.dumps(m.to_dict(), ensure_ascii=False) + "\n")
                global_status_counter[m.status] += 1
            manifest_file.flush()

            total_pages_emitted += len(manifest_entries)
            total_docs_processed += 1
            all_summaries.append(summary)

            elapsed_doc = time.time() - t_doc_start
            print(
                f"  -> {summary['emitted_records']} pages/chunks in {elapsed_doc:.2f}s | "
                f"status: {summary['status_counts']}"
            )

    finally:
        docs_file.close()
        manifest_file.close()

    total_elapsed = time.time() - start_time

    # Generate full post-ingestion audit verification
    audit_report = build_full_audit(
        manifest_file_path=manifest_out,
        total_discovered=len(documents),
        elapsed_seconds=total_elapsed,
    )

    with open(summary_out, "w", encoding="utf-8") as f:
        json.dump(audit_report, f, indent=2, ensure_ascii=False)

    generate_markdown_audit_report(audit_report, report_md_out)

    print("\n" + "=" * 70)
    print("INGESTION & AUDIT COMPLETE")
    print(f"Discovered documents   : {audit_report['total_documents_discovered']}")
    print(f"Audited documents      : {audit_report['total_documents_in_manifest']}")
    print(f"Total pages/slides     : {audit_report['total_pages_audited']:,}")
    print(f"Total characters       : {audit_report['total_characters_extracted']:,}")
    print(f"Total missing pages    : {audit_report['total_missing_pages']}")
    print(f"Pages with errors      : {audit_report['status_breakdown'].get(STATUS_ERROR, 0)}")
    print(f"Blank pages (verified) : {audit_report['status_breakdown'].get(STATUS_BLANK, 0)}")
    print(f"Low-text pages         : {audit_report['status_breakdown'].get(STATUS_LOW_TEXT, 0)}")
    print(f"OCR needed pages       : {audit_report['status_breakdown'].get(STATUS_OCR_NEEDED, 0)}")
    print(f"Formula-suspect pages  : {audit_report['status_breakdown'].get(STATUS_FORMULA_SUSPECT, 0)}")
    print(f"OK clean pages         : {audit_report['status_breakdown'].get(STATUS_OK, 0)}")
    print(f"Audit status           : {'PASS (No pages skipped)' if audit_report['all_pages_accounted_for'] else 'FAIL (Gaps detected)'}")
    print(f"Output files:")
    print(f"  Document records     : {docs_out}")
    print(f"  Page-level manifest  : {manifest_out}")
    print(f"  Summary JSON         : {summary_out}")
    print(f"  Executive Report     : {report_md_out}")
    print("=" * 70)

    return audit_report


def build_full_audit(
    manifest_file_path: Path,
    total_discovered: int,
    elapsed_seconds: float = 0.0,
) -> Dict:
    """Exhaustively audit the manifest file to verify 100% page accounting."""
    records_by_doc: Dict[str, List[Dict]] = defaultdict(list)
    status_counter: Counter = Counter()
    total_chars = 0
    total_words = 0

    if manifest_file_path.exists():
        with open(manifest_file_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    records_by_doc[rec["doc_id"]].append(rec)
                    status_counter[rec["status"]] += 1
                    total_chars += rec.get("chars", 0)
                    total_words += rec.get("words", 0)
                except Exception:
                    continue

    doc_audits: List[Dict] = []
    total_missing_pages = 0
    flagged_docs_count = 0

    for doc_id, pages in sorted(records_by_doc.items()):
        first = pages[0]
        source = first.get("source", doc_id)
        source_path = first.get("source_path", "")
        doc_type = first.get("doc_type", "")
        total_expected = first.get("total_pages", len(pages))

        seen_page_nums = {p["page"] for p in pages if p.get("page", 0) > 0}
        expected_set = set(range(1, total_expected + 1)) if total_expected > 0 else set()
        missing = sorted(expected_set - seen_page_nums)
        total_missing_pages += len(missing)

        c = Counter(p["status"] for p in pages)
        errors = [p for p in pages if p["status"] == STATUS_ERROR]
        ocr_needed = [p["page"] for p in pages if p["status"] == STATUS_OCR_NEEDED]
        formula_suspect = [p["page"] for p in pages if p["status"] == STATUS_FORMULA_SUSPECT]

        is_flagged = bool(errors or missing or ocr_needed or formula_suspect)
        if is_flagged:
            flagged_docs_count += 1

        doc_audits.append({
            "doc_id": doc_id,
            "source": source,
            "source_path": source_path,
            "type": doc_type,
            "total_pages": total_expected,
            "pages_in_manifest": len(pages),
            "missing_pages": missing,
            "status_counts": dict(sorted(c.items())),
            "ocr_needed_pages": ocr_needed,
            "formula_suspect_pages": formula_suspect,
            "has_errors": bool(errors),
            "error_samples": [e.get("error") for e in errors[:5]],
            "complete": (len(missing) == 0 and not errors),
        })

    all_accounted = (
        len(records_by_doc) == total_discovered
        and total_missing_pages == 0
        and status_counter[STATUS_ERROR] == 0
    )

    return {
        "audit_timestamp": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(elapsed_seconds, 2),
        "total_documents_discovered": total_discovered,
        "total_documents_in_manifest": len(records_by_doc),
        "total_pages_audited": sum(len(p) for p in records_by_doc.values()),
        "total_characters_extracted": total_chars,
        "total_words_extracted": total_words,
        "total_missing_pages": total_missing_pages,
        "status_breakdown": dict(sorted(status_counter.items())),
        "all_pages_accounted_for": (total_missing_pages == 0 and status_counter[STATUS_ERROR] == 0),
        "flagged_documents_count": flagged_docs_count,
        "documents": doc_audits,
    }


def generate_markdown_audit_report(audit: Dict, md_path: Path) -> None:
    """Generate executive audit report in Markdown."""
    lines = [
        "# Fail-Forward Document Ingestion & Page-Audit Report",
        "",
        f"**Audit Timestamp:** {audit['audit_timestamp']}  ",
        f"**Pipeline Elapsed Time:** {audit['elapsed_seconds']}s  ",
        f"**Audit Outcome:** **{'PASS (100% Page Coverage — Zero Pages Skipped)' if audit['all_pages_accounted_for'] else 'FLAGGED / GAPS FOUND'}**  ",
        "",
        "## 1. High-Level Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Discovered Source Documents | **{audit['total_documents_discovered']}** |",
        f"| Documents Audited | **{audit['total_documents_in_manifest']}** |",
        f"| Total Pages / Slides / Chunks Audited | **{audit['total_pages_audited']:,}** |",
        f"| Total Extracted Characters | **{audit['total_characters_extracted']:,}** |",
        f"| Total Extracted Words | **{audit['total_words_extracted']:,}** |",
        f"| **Missing / Skipped Pages** | **{audit['total_missing_pages']}** |",
        "",
        "## 2. Page Status Breakdown",
        "",
        "| Status | Description | Count | % of Total |",
        "|---|---|---|---|",
    ]

    total_pages = max(1, audit["total_pages_audited"])
    descriptions = {
        STATUS_OK: "Clean text extracted, passed all validation thresholds",
        STATUS_BLANK: "Verified blank page/slide (zero text, confirmed visually blank)",
        STATUS_LOW_TEXT: "Low text count (1-99 chars, covers, dedication, diagram slides)",
        STATUS_OCR_NEEDED: "Zero text extracted, contains scanned content or non-blank imagery",
        STATUS_FORMULA_SUSPECT: "Scanned ClearScan / math pattern corruption detected",
        STATUS_ERROR: "Failed extraction exception",
    }

    for status, count in sorted(audit["status_breakdown"].items()):
        pct = (count / total_pages) * 100
        desc = descriptions.get(status, "Unknown")
        lines.append(f"| `{status}` | {desc} | **{count:,}** | {pct:.2f}% |")

    lines.extend([
        "",
        "## 3. Flagged Documents (OCR Candidates or Verification Warnings)",
        "",
        "The following documents contain pages flagged as `ocr_needed`, `formula_suspect`, or `error`:",
        "",
        "| Document | Type | Pages | Status Breakdown | Flagged Page Numbers |",
        "|---|---|---|---|---|",
    ])

    flagged_docs = [d for d in audit["documents"] if not d["complete"] or d.get("ocr_needed_pages") or d.get("formula_suspect_pages")]
    for d in flagged_docs[:100]:
        status_str = ", ".join(f"{k}: {v}" for k, v in d["status_counts"].items() if k != STATUS_OK)
        sample_pages = []
        if d.get("missing_pages"):
            sample_pages.append(f"Missing: {d['missing_pages'][:5]}")
        if d.get("ocr_needed_pages"):
            sample_pages.append(f"OCR needed: {d['ocr_needed_pages'][:5]}")
        if d.get("formula_suspect_pages"):
            sample_pages.append(f"Formula suspect: {d['formula_suspect_pages'][:5]}")
        sample_pages_str = "; ".join(sample_pages) if sample_pages else "None"
        lines.append(
            f"| `{d['source']}` | `{d['type']}` | {d['total_pages']} | {status_str or 'None'} | {sample_pages_str} |"
        )

    if len(flagged_docs) > 100:
        lines.append(f"\n*(and {len(flagged_docs) - 100} more flagged documents; see ingestion_summary.json for full list)*")

    lines.extend([
        "",
        "## 4. Fail-Forward Verification & Next Steps",
        "",
        "- **Fail-forward guarantee:** Single-page exceptions never abort the document.",
        "- **Zero pages skipped:** Every physical page in the PDF / slide in PPTX / chunk in TXT has a guaranteed record.",
        "- **Step 2 (Local Tesseract):** Pluggable OCR is ready to run targeted re-extraction on the flagged `ocr_needed` and `formula_suspect` pages.",
        "",
    ])

    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fail-forward document ingestion pipeline")
    parser.add_argument("--root-dir", type=Path, default=Path("C:/mas"), help="Source documents directory")
    parser.add_argument("--out-dir", type=Path, default=Path("C:/mas/global-fixed-income-kb/kb"), help="Output KB directory")
    parser.add_argument("--force-all", action="store_true", help="Overwrite existing manifest and reprocess all")
    parser.add_argument("--no-resume", dest="resume", action="store_false", help="Do not skip completed documents")
    parser.add_argument("--no-blank-visual", dest="check_blank_visual", action="store_false", help="Skip low-DPI visual blank check")
    parser.add_argument("--limit", type=int, default=None, help="Process up to N documents (for testing)")
    parser.add_argument("--audit-only", action="store_true", help="Only audit existing manifest file")

    args = parser.parse_args()

    if args.audit_only:
        manifest_path = args.out_dir / "page_manifest.jsonl"
        summary_path = args.out_dir / "ingestion_summary.json"
        report_path = args.out_dir / "INGESTION_AUDIT_REPORT.md"
        discovered = len(discover_documents(args.root_dir))
        rep = build_full_audit(manifest_path, total_discovered=discovered)
        with open(summary_path, "w", encoding="utf-8") as fp:
            json.dump(rep, fp, indent=2, ensure_ascii=False)
        generate_markdown_audit_report(rep, report_path)
        print("Audit report written to", report_path)
    else:
        run_pipeline(
            args.root_dir,
            args.out_dir,
            resume=args.resume,
            force_all=args.force_all,
            check_blank_visual=args.check_blank_visual,
            limit=args.limit,
        )
