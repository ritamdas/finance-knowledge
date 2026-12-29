"""Main ingestion pipeline — converts source files into OKF knowledge base."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List

from okf_kb.parser import ChapterParser, parse_text_file
from okf_kb.registry import CanonicalRegistry


def ingest(
    chapters_dir: Path,
    text_dir: Path | None,
    out_dir: Path,
) -> dict:
    """Run the full ingestion pipeline.

    Returns a summary dict with entity/relation/document counts.
    """
    out_dir = Path(out_dir)
    kb_dir = out_dir
    kb_dir.mkdir(parents=True, exist_ok=True)

    registry = CanonicalRegistry()
    all_entities: List[dict] = []
    all_relations: List[dict] = []
    all_documents: List[dict] = []

    # 1. Ingest markdown chapters
    md_files = sorted(chapters_dir.glob("*.md")) if chapters_dir.exists() else []
    print(f"Found {len(md_files)} markdown chapters")
    for md in md_files:
        ents, rels, docs = ChapterParser(registry).parse_file(md)
        all_entities.extend(ents)
        all_relations.extend(rels)
        all_documents.extend(docs)
        print(f"  {md.name}: {len(ents)} entities, {len(rels)} relations")

    # 2. Ingest plain text files
    if text_dir and text_dir.exists():
        txt_files = sorted(text_dir.glob("*.txt"))
        print(f"Found {len(txt_files)} text files")
        for txt in txt_files:
            ents, rels, docs = parse_text_file(txt, registry)
            all_entities.extend(ents)
            all_relations.extend(rels)
            all_documents.extend(docs)
            print(f"  {txt.name}: {len(ents)} entities, {len(rels)} relations")

    # Deduplicate by id
    seen_ent = set()
    unique_entities = []
    for e in all_entities:
        if e["id"] not in seen_ent:
            seen_ent.add(e["id"])
            unique_entities.append(e)

    seen_rel = set()
    unique_relations = []
    for r in all_relations:
        if r["id"] not in seen_rel:
            seen_rel.add(r["id"])
            unique_relations.append(r)

    # 3. Write JSONL outputs
    _write_jsonl(kb_dir / "entities.jsonl", unique_entities)
    _write_jsonl(kb_dir / "relations.jsonl", unique_relations)
    _write_jsonl(kb_dir / "documents.jsonl", all_documents)

    summary = {
        "entities": len(unique_entities),
        "relations": len(unique_relations),
        "documents": len(all_documents),
        "chapters_ingested": len(md_files),
        "text_files_ingested": len(txt_files) if (text_dir and text_dir.exists()) else 0,
        "output_dir": str(kb_dir),
    }
    print(f"\nDone. {summary['entities']} entities, {summary['relations']} relations, {summary['documents']} documents")
    return summary


def _write_jsonl(path: Path, records: List[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
