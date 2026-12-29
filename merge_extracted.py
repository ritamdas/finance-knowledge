#!/usr/bin/env python3
"""
Merge extracted PDF/PPTX documents into the OKF knowledge base.

Creates EvidenceDocument entities for each extracted document and
DUPLICATE_OF relations for cross-references.

Usage:
    python merge_extracted.py --kb-dir C:\mas\global-fixed-income-kb\kb
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import List, Dict


def read_jsonl(path: Path) -> List[Dict]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def write_jsonl(path: Path, records: List[Dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def merge_extracted(kb_dir: Path) -> None:
    """Merge extracted_documents.jsonl into entities.jsonl and relations.jsonl."""
    extracted_path = kb_dir / "extracted_documents.jsonl"
    entities_path = kb_dir / "entities.jsonl"
    relations_path = kb_dir / "relations.jsonl"

    if not extracted_path.exists():
        print(f"ERROR: {extracted_path} not found. Run batch_extract.py first.")
        return

    extracted = read_jsonl(extracted_path)
    print(f"Loaded {len(extracted)} extracted document records")

    # Read existing entities and relations
    entities = read_jsonl(entities_path)
    relations = read_jsonl(relations_path)
    print(f"Loaded {len(entities)} existing entities")
    print(f"Loaded {len(relations)} existing relations")

    # Group extracted records by document
    docs = {}
    for rec in extracted:
        doc_id = rec["metadata"]["doc_id"]
        if doc_id not in docs:
            docs[doc_id] = []
        docs[doc_id].append(rec)

    print(f"Unique documents: {len(docs)}")

    # Create EvidenceDocument entities for each unique document
    existing_ids = {e["id"] for e in entities}
    existing_rel_ids = {r["id"] for r in relations}
    new_entities = []
    new_relations = []

    # Find next available EvidenceDocument ID number
    max_ed_num = 0
    for e in entities:
        if e["type"] == "EvidenceDocument" and e["id"].startswith("EVIDENCEDOCUMENT-"):
            try:
                num = int(e["id"].split("-")[1])
                max_ed_num = max(max_ed_num, num)
            except (ValueError, IndexError):
                pass

    for doc_id, records in sorted(docs.items()):
        # Get document metadata from first record
        first = records[0]
        meta = first["metadata"]
        source_name = meta["source"]
        doc_type = meta["type"]

        # Create EvidenceDocument entity
        max_ed_num += 1
        ed_id = f"EVIDENCEDOCUMENT-{max_ed_num:04d}"

        if ed_id in existing_ids:
            print(f"  WARNING: {ed_id} already exists, skipping")
            continue

        # Combine all text for this document (first 2000 chars for preview)
        all_text = "\n".join(r["text"] for r in records if r.get("text"))
        text_preview = all_text[:2000] if all_text else ""

        entity = {
            "id": ed_id,
            "type": "EvidenceDocument",
            "name": source_name,
            "properties": {
                "title": source_name,
                "publisher": "C:\\mas",
                "format": doc_type,
                "jurisdiction": "GLOBAL",
                "text_preview": text_preview,
                "page_count": len(records),
            },
            "sources": [source_name],
            "created_at": "2026-12-20T00:00:00+00:00",
        }
        new_entities.append(entity)
        existing_ids.add(ed_id)

        # Create SUPPORTED_BY relations from extracted records to EvidenceDocument
        for rec in records:
            rec_id = rec["id"]
            rel_id = "REL-" + hashlib.sha1(
                f"SUPPORTED_BY:{rec_id}:{ed_id}:{source_name}".encode()
            ).hexdigest()[:12]
            if rel_id in existing_rel_ids:
                continue
            existing_rel_ids.add(rel_id)
            relation = {
                "id": rel_id,
                "type": "SUPPORTED_BY",
                "source_id": rec_id,
                "target_id": ed_id,
                "properties": {},
                "sources": [source_name],
            }
            new_relations.append(relation)

    # Append new entities and relations
    entities.extend(new_entities)
    relations.extend(new_relations)

    write_jsonl(entities_path, entities)
    write_jsonl(relations_path, relations)

    print(f"\n=== Merge Complete ===")
    print(f"Added {len(new_entities)} EvidenceDocument entities")
    print(f"Added {len(new_relations)} SUPPORTED_BY relations")
    print(f"Total entities: {len(entities)}")
    print(f"Total relations: {len(relations)}")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Merge extracted documents into KB")
    ap.add_argument(
        "--kb-dir",
        type=Path,
        required=True,
        help="KB directory containing entities.jsonl and relations.jsonl",
    )
    args = ap.parse_args()
    merge_extracted(args.kb_dir)
