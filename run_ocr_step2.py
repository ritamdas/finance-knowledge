#!/usr/bin/env python3
"""Step 2: Targeted Local Tesseract OCR refinement for flagged pages.

Reads `page_manifest.jsonl` to target `ocr_needed` (and optionally
`formula_suspect`) PDF pages without re-processing clean `ok` pages.

Features:
- Fail-forward per-page execution with timeout protection.
- Parallel execution using ThreadPoolExecutor (with OMP_THREAD_LIMIT=1).
- Resumable checkpoint log (`ocr_results.jsonl`) — safe to stop/restart.
- Safe merge mode (`--merge`): updates `extracted_documents.jsonl` and
  `page_manifest.jsonl`, then regenerates `ingestion_summary.json` and
  `INGESTION_AUDIT_REPORT.md`.

Usage:
    # 1. Process all ocr_needed pages (recommended first pass)
    python run_ocr_step2.py --kb-dir C:\\mas\\global-fixed-income-kb\\kb --status ocr_needed --workers 4 --merge

    # 2. Target a single book for testing
    python run_ocr_step2.py --kb-dir C:\\mas\\global-fixed-income-kb\\kb --source-filter "Luenberger" --limit 5
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.ocr_tesseract import find_tesseract_binary, ocr_pdf_page_from_path
from okf_kb.pdf_extract import (
    STATUS_ERROR,
    STATUS_FORMULA_SUSPECT,
    STATUS_LOW_TEXT,
    STATUS_OCR_NEEDED,
    STATUS_OK,
    _detect_ocr_flags,
)


def load_ocr_targets(
    manifest_path: Path,
    *,
    statuses: Set[str],
    source_filter: Optional[str] = None,
    pages_filter: Optional[Set[int]] = None,
) -> List[Dict]:
    """Select PDF manifest entries matching status and optional filters."""
    targets: List[Dict] = []
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found: {manifest_path}")

    with open(manifest_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("doc_type") != "pdf":
                continue
            if rec.get("status") not in statuses:
                continue
            if source_filter and source_filter.lower() not in rec.get("source", "").lower():
                continue
            if pages_filter and rec.get("page") not in pages_filter:
                continue
            targets.append(rec)
    return targets


def load_completed_checkpoints(checkpoint_path: Path) -> Dict[str, Dict]:
    """Load completed OCR records keyed by record_id."""
    done: Dict[str, Dict] = {}
    if not checkpoint_path.exists():
        return done
    with open(checkpoint_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                rid = rec.get("record_id")
                if rid:
                    done[rid] = rec
            except Exception:
                continue
    return done


def _process_one_target(
    target: Dict,
    *,
    tesseract_bin: str,
    dpi: int,
    lang: str,
    psm: int,
    timeout: int,
) -> Dict:
    """OCR one PDF page and return a checkpoint result dict."""
    t0 = time.time()
    rec_id = target["record_id"]
    pdf_path = Path(target["source_path"])
    page_num = int(target["page"])

    try:
        ocr_text, method = ocr_pdf_page_from_path(
            pdf_path,
            page_num,
            tesseract_bin=tesseract_bin,
            dpi=dpi,
            lang=lang,
            psm=psm,
            timeout=timeout,
        )
        stripped = ocr_text.strip()
        flags, repl_chars = _detect_ocr_flags(ocr_text)
        return {
            "record_id": rec_id,
            "doc_id": target["doc_id"],
            "source": target["source"],
            "source_path": str(pdf_path),
            "page": page_num,
            "prev_status": target["status"],
            "prev_chars": target.get("chars", 0),
            "ocr_text": ocr_text,
            "ocr_chars": len(stripped),
            "ocr_words": len(stripped.split()) if stripped else 0,
            "ocr_method": method,
            "ocr_flags": flags,
            "ocr_replacement_chars": repl_chars,
            "elapsed_s": round(time.time() - t0, 2),
            "error": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as exc:
        return {
            "record_id": rec_id,
            "doc_id": target["doc_id"],
            "source": target["source"],
            "source_path": str(pdf_path),
            "page": page_num,
            "prev_status": target["status"],
            "prev_chars": target.get("chars", 0),
            "ocr_text": "",
            "ocr_chars": 0,
            "ocr_words": 0,
            "ocr_method": "tesseract:error",
            "ocr_flags": ["ocr_step2_failed"],
            "ocr_replacement_chars": 0,
            "elapsed_s": round(time.time() - t0, 2),
            "error": f"{type(exc).__name__}:{exc}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }


def merge_ocr_results_into_kb(
    kb_dir: Path,
    checkpoint_path: Path,
    root_dir: Path,
    *,
    force_replace_formula: bool = False,
) -> Dict:
    """Safely merge completed Tesseract OCR results into KB JSONL files."""
    docs_path = kb_dir / "extracted_documents.jsonl"
    manifest_path = kb_dir / "page_manifest.jsonl"

    ocr_map = load_completed_checkpoints(checkpoint_path)
    if not ocr_map:
        print("No OCR results found to merge.")
        return {"merged": 0, "skipped": 0}

    merged_count = 0
    kept_prev_count = 0

    # 1. Update extracted_documents.jsonl atomically
    docs_tmp = kb_dir / "_tmp_extracted_documents.jsonl"
    with open(docs_path, "r", encoding="utf-8") as fin, open(docs_tmp, "w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rid = rec.get("id")
            if rid in ocr_map:
                res = ocr_map[rid]
                if _should_accept_ocr(res, force_replace_formula=force_replace_formula):
                    meta = rec["metadata"]
                    prev_text = rec.get("text", "")
                    if prev_text.strip() and "text_before_ocr" not in meta:
                        meta["text_before_ocr"] = prev_text
                    rec["text"] = res["ocr_text"]
                    meta["chars"] = res["ocr_chars"]
                    meta["words"] = res["ocr_words"]
                    meta["method"] = f"{meta.get('method', 'pymupdf')}+{res['ocr_method']}"
                    meta["status"] = _status_after_ocr(res)
                    flags = list(meta.get("flags", []))
                    if "ocr_step2_applied" not in flags:
                        flags.append("ocr_step2_applied")
                    meta["flags"] = flags
                    meta["error"] = None
                    merged_count += 1
                else:
                    kept_prev_count += 1
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(docs_tmp, docs_path)

    # 2. Update page_manifest.jsonl atomically
    man_tmp = kb_dir / "_tmp_page_manifest.jsonl"
    with open(manifest_path, "r", encoding="utf-8") as fin, open(man_tmp, "w", encoding="utf-8") as fout:
        for line in fin:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            rid = rec.get("record_id")
            if rid in ocr_map:
                res = ocr_map[rid]
                if _should_accept_ocr(res, force_replace_formula=force_replace_formula):
                    rec["chars"] = res["ocr_chars"]
                    rec["words"] = res["ocr_words"]
                    rec["method"] = f"{rec.get('method', 'pymupdf')}+{res['ocr_method']}"
                    rec["status"] = _status_after_ocr(res)
                    rec["replacement_chars"] = res.get("ocr_replacement_chars", 0)
                    flags = list(rec.get("flags", []))
                    if "ocr_step2_applied" not in flags:
                        flags.append("ocr_step2_applied")
                    rec["flags"] = flags
                    rec["error"] = None
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
    os.replace(man_tmp, manifest_path)

    # 3. Regenerate summary & Markdown report using existing ingest_pipeline helpers
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import ingest_pipeline as ip

    discovered = len(ip.discover_documents(root_dir))
    audit = ip.build_full_audit(manifest_path, total_discovered=discovered)
    with open(kb_dir / "ingestion_summary.json", "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2, ensure_ascii=False)
    ip.generate_markdown_audit_report(audit, kb_dir / "INGESTION_AUDIT_REPORT.md")

    print(f"\nMerge complete: replaced/filled {merged_count} pages, kept existing on {kept_prev_count} pages.")
    print(f"Updated status breakdown: {audit['status_breakdown']}")
    return {"merged": merged_count, "kept_existing": kept_prev_count, "audit": audit}


def _should_accept_ocr(res: Dict, *, force_replace_formula: bool = False) -> bool:
    """Decide whether to accept Tesseract text over the previous extraction."""
    if res.get("error"):
        return False
    ocr_chars = res.get("ocr_chars", 0)
    if ocr_chars == 0:
        return False
    prev_status = res.get("prev_status")
    if prev_status == STATUS_OCR_NEEDED:
        return True
    if force_replace_formula and prev_status == STATUS_FORMULA_SUSPECT:
        return True
    # Conservative default for formula_suspect: only replace if OCR is clearly healthier
    prev_chars = res.get("prev_chars", 0)
    if prev_chars > 0 and ocr_chars >= int(prev_chars * 0.85) and not res.get("ocr_flags"):
        return True
    return False


def _status_after_ocr(res: Dict) -> str:
    """Compute manifest status after applying Tesseract OCR."""
    chars = res.get("ocr_chars", 0)
    if chars == 0:
        return STATUS_OCR_NEEDED
    if chars < 100:
        return STATUS_LOW_TEXT
    if res.get("ocr_flags"):
        return STATUS_FORMULA_SUSPECT
    return STATUS_OK


def main() -> None:
    parser = argparse.ArgumentParser(description="Step 2: Local Tesseract OCR refinement")
    parser.add_argument("--kb-dir", type=Path, default=Path("C:/mas/global-fixed-income-kb/kb"))
    parser.add_argument("--root-dir", type=Path, default=Path("C:/mas"))
    parser.add_argument(
        "--status",
        nargs="+",
        default=[STATUS_OCR_NEEDED],
        choices=[STATUS_OCR_NEEDED, STATUS_FORMULA_SUSPECT, STATUS_ERROR],
        help="Target page statuses to OCR (default: ocr_needed)",
    )
    parser.add_argument("--source-filter", type=str, default=None, help="Substring filter on filename")
    parser.add_argument("--pages", type=int, nargs="*", default=None, help="Specific page numbers")
    parser.add_argument("--dpi", type=int, default=250, help="Rasterization DPI (default: 250)")
    parser.add_argument("--lang", type=str, default="eng", help="Tesseract language pack (default: eng)")
    parser.add_argument("--psm", type=int, default=3, help="Tesseract page segmentation mode (default: 3)")
    parser.add_argument("--workers", type=int, default=4, help="Parallel worker threads (default: 4)")
    parser.add_argument("--timeout", type=int, default=90, help="Per-page Tesseract timeout seconds")
    parser.add_argument("--limit", type=int, default=None, help="Max pages to process this run")
    parser.add_argument("--no-resume", dest="resume", action="store_false")
    parser.add_argument("--merge", action="store_true", help="Merge checkpoint results into KB files")
    parser.add_argument("--force-replace-formula", action="store_true")
    parser.add_argument("--merge-only", action="store_true", help="Only merge existing ocr_results.jsonl")
    parser.add_argument("--tesseract-bin", type=str, default=None)

    args = parser.parse_args()
    checkpoint_path = args.kb_dir / "ocr_results.jsonl"

    if args.merge_only:
        merge_ocr_results_into_kb(
            args.kb_dir,
            checkpoint_path,
            args.root_dir,
            force_replace_formula=args.force_replace_formula,
        )
        return

    tesseract_bin = find_tesseract_binary(args.tesseract_bin)
    print(f"Using Tesseract: {tesseract_bin}")

    manifest_path = args.kb_dir / "page_manifest.jsonl"
    pages_filter = set(args.pages) if args.pages else None
    targets = load_ocr_targets(
        manifest_path,
        statuses=set(args.status),
        source_filter=args.source_filter,
        pages_filter=pages_filter,
    )

    completed = load_completed_checkpoints(checkpoint_path) if args.resume else {}
    pending = [t for t in targets if t["record_id"] not in completed]
    if args.limit is not None:
        pending = pending[: args.limit]

    print(
        f"Targets matching {args.status}: {len(targets)} | "
        f"Already checkpointed: {len(targets) - len(pending)} | "
        f"Queued now: {len(pending)}"
    )

    if pending:
        t_start = time.time()
        ok_count = 0
        err_count = 0
        total_chars = 0
        mode = "a" if (args.resume and checkpoint_path.exists()) else "w"
        with open(checkpoint_path, mode, encoding="utf-8") as ckpt:
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
                futs = {
                    pool.submit(
                        _process_one_target,
                        tgt,
                        tesseract_bin=tesseract_bin,
                        dpi=args.dpi,
                        lang=args.lang,
                        psm=args.psm,
                        timeout=args.timeout,
                    ): tgt
                    for tgt in pending
                }
                for done_i, fut in enumerate(concurrent.futures.as_completed(futs), start=1):
                    res = fut.result()
                    ckpt.write(json.dumps(res, ensure_ascii=False) + "\n")
                    ckpt.flush()
                    if res.get("error"):
                        err_count += 1
                    else:
                        ok_count += 1
                        total_chars += res.get("ocr_chars", 0)
                    if done_i % 25 == 0 or done_i == len(pending) or len(pending) <= 20:
                        elapsed = time.time() - t_start
                        rate = done_i / elapsed if elapsed > 0 else 0.0
                        eta = (len(pending) - done_i) / rate if rate > 0 else 0.0
                        print(
                            f"  [{done_i}/{len(pending)}] {res['source']} p.{res['page']} -> "
                            f"{res['ocr_chars']} chars ({res['elapsed_s']}s) "
                            f"| err={res['error']} | rate={rate:.2f} p/s | ETA={eta:.0f}s"
                        )

        elapsed_total = time.time() - t_start
        print(
            f"\nOCR batch complete in {elapsed_total:.1f}s: "
            f"ok={ok_count}, errors={err_count}, total_ocr_chars={total_chars:,}"
        )

    if args.merge:
        merge_ocr_results_into_kb(
            args.kb_dir,
            checkpoint_path,
            args.root_dir,
            force_replace_formula=args.force_replace_formula,
        )


if __name__ == "__main__":
    main()
