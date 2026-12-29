#!/usr/bin/env python3
"""
Batch extraction script for fixed-income documents (PDFs + PPTXs).

Processes all fixed-income relevant documents from C:\mas and outputs
OKF JSONL records that can be merged into the knowledge base.

Usage:
    python batch_extract.py --out-dir C:\mas\global-fixed-income-kb\kb
"""

from __future__ import annotations

import glob
import json
import sys
from pathlib import Path
from typing import List, Tuple

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.pdf_extract import pdf_to_jsonl, pptx_to_jsonl


# ── Fixed-income relevant file patterns ─────────────────────────────────────
# These are the documents that contain fixed-income / derivatives content.
# Programming books (coding-books/*, most ebooks/*) are excluded.

INCLUDE_PATTERNS = [
    # Top-level fixed-income PDFs
    "C:\\mas\\*.pdf",
    # Hull Options, Futures, and Other Derivatives (11th ed) resources
    "C:\\mas\\john-hull-textbook-resources\\Options, Futures, and Other Derivatives, 11th Edition\\*.pdf",
    # Hull Fundamentals of Futures and Options (9th ed) resources
    "C:\\mas\\john-hull-textbook-resources\\Fundamentals of Futures and Options Markets, 9th Edition\\*.pdf",
    # Hull Risk Management and Financial Institutions (6th ed) resources
    "C:\\mas\\john-hull-textbook-resources\\Risk Management and Financial Institutions, 6th Edition\\*.pdf",
    # PPTX slides from Hull textbooks
    "C:\\mas\\john-hull-textbook-resources\\**\\*.pptx",
    # Select ebooks that are fixed-income relevant
    "C:\\mas\\ebooks\\*Fixed*Income*.pdf",
    "C:\\mas\\ebooks\\*Options*Futures*Derivatives*.pdf",
    "C:\\mas\\ebooks\\*Quantitative*Finance*.pdf",
    "C:\\mas\\ebooks\\*Modelling*Financial*Derivatives*.pdf",
    # coding-books fixed-income relevant
    "C:\\mas\\coding-books\\*Fixed*Income*.pdf",
    "C:\\mas\\coding-books\\*Risk*Management*Financial*Institutions*.pdf",
    "C:\\mas\\coding-books\\*Investment*Science*.pdf",
    "C:\\mas\\coding-books\\*Market*Risk*Analysis*.pdf",
]


def find_files(patterns: List[str]) -> List[Path]:
    """Find all files matching the given glob patterns."""
    import glob as glob_module
    found = []
    seen = set()
    for pattern in patterns:
        for match in glob.glob(pattern, recursive=True):
            path = Path(match)
            if path.is_file() and str(path) not in seen:
                seen.add(str(path))
                found.append(path)
    return sorted(found)


def extract_all(
    patterns: List[str],
    output_path: Path,
) -> Tuple[int, int]:
    """Extract all matching documents to a combined JSONL file.

    Returns (pdf_count, pptx_count).
    """
    files = find_files(patterns)
    print(f"Found {len(files)} files matching patterns")

    pdf_count = 0
    pptx_count = 0
    total_records = 0

    with open(output_path, "w", encoding="utf-8") as out:
        for i, file_path in enumerate(files, 1):
            print(f"\n[{i}/{len(files)}] Processing: {file_path.name}")
            try:
                if file_path.suffix.lower() == ".pdf":
                    # Extract to temp file, then append records
                    temp_path = output_path.parent / f"_temp_{file_path.stem}.jsonl"
                    n = pdf_to_jsonl(file_path, temp_path, extract_tables=False)
                    with open(temp_path, "r", encoding="utf-8") as temp:
                        for line in temp:
                            out.write(line)
                    temp_path.unlink()
                    pdf_count += 1
                    total_records += n
                elif file_path.suffix.lower() == ".pptx":
                    temp_path = output_path.parent / f"_temp_{file_path.stem}.jsonl"
                    n = pptx_to_jsonl(file_path, temp_path)
                    with open(temp_path, "r", encoding="utf-8") as temp:
                        for line in temp:
                            out.write(line)
                    temp_path.unlink()
                    pptx_count += 1
                    total_records += n
            except Exception as e:
                print(f"  ERROR: {e}")

    print(f"\n=== Extraction Complete ===")
    print(f"PDFs: {pdf_count}, PPTXs: {pptx_count}")
    print(f"Total records: {total_records}")
    print(f"Output: {output_path}")
    return pdf_count, pptx_count


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Batch extract fixed-income documents")
    ap.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Output directory for extracted JSONL",
    )
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    output_path = args.out_dir / "extracted_documents.jsonl"

    extract_all(INCLUDE_PATTERNS, output_path)
