#!/usr/bin/env python3
"""
Parse ALL extracted PDF/PPTX text into OKF entities.

Reads kb/extracted_documents.jsonl (9,790 records from 46 PDFs + 103 PPTXs)
and parses financial concepts, formulas, instruments, day-count conventions,
and calculation methods into OKF format with deduplication.

Usage:
    python parse_all_pdfs.py --kb-dir C:\mas\global-fixed-income-kb\kb
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import List, Dict, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.registry import CanonicalRegistry


# ── Financial keyword patterns for entity extraction ────────────────────────

INSTRUMENT_KEYWORDS = [
    "bond", "note", "bill", "swap", "future", "forward", "frn", "floating-rate",
    "mbs", "abs", "cmo", "cdo", "tba", "repo", "cds", "treasury", "gilt",
    "bund", "jgb", "inflation-linked", "zero-coupon", "callable", "puttable",
    "convertible", "perpetual", "senior secured", "senior unsecured",
    "subordinated", "tier 1", "tier 2", "at1", "convertible", "exchangeable",
    "commercial paper", "certificate of deposit", "bankers acceptance",
    "short-term note", "inverse floater", "leveraged floater", "capped floater",
    "floored floater", "range accrual", "cms-linked", "cpi-linked", "rpi-linked",
    "principal-indexed", "coupon-indexed", "rmbs", "cmbs", "pass-through",
    "sequential", "pac", "tac", "io", "po", "clo", "cbo", "covered bond",
    "structured note", "credit-linked", "equity-linked", "commodity-linked",
    "dual-currency", "principal-protected", "term loan", "revolving",
    "syndicated", "leveraged loan", "mortgage loan", "amortizing", "bullet",
    "delayed-draw", "reverse repo", "buy/sell back", "securities lending",
    "interest rate swap", "cross-currency swap", "cap", "floor", "swaption",
    "bond future", "credit default swap", "credit default",
]

DAY_COUNT_PATTERNS = [
    r"\b(ACT/ACT|ACT/360|ACT/365|30/360|30E/360|NL/360|30/365|ACT/365L)\b",
]

CALCULATION_KEYWORDS = [
    "duration", "convexity", "dv01", "pv01", "yield", "ytm", "yield to maturity",
    "yield to call", "yield to put", "yield to worst", "spread", "g-spread",
    "i-spread", "z-spread", "oas", "option-adjusted spread", "discount margin",
    "asset-swap spread", "accrued interest", "clean price", "dirty price",
    "full price", "present value", "discount factor", "zero rate", "par rate",
    "forward rate", "spot rate", "key-rate duration", "spread duration",
    "credit spread", "optionality", "modified duration", "effective duration",
    "macaulay duration", "dollar value", "bp", "basis point",
]

SECTION_HEADERS = [
    "introduction", "overview", "summary", "conclusion", "appendix",
    "references", "bibliography", "glossary", "index",
]


def extract_entities_from_text(
    text: str,
    source: str,
    registry: CanonicalRegistry,
) -> Tuple[List[Dict], List[Dict]]:
    """Parse a text document into OKF entities and relations."""
    entities: List[Dict] = []
    relations: List[Dict] = []

    # ── Document entity ─────────────────────────────────────────────────
    doc_id, doc_ent = registry.get_or_create(
        "EvidenceDocument",
        source,
        properties={
            "title": source,
            "publisher": "C:\\mas",
            "format": "pdf_extract",
            "jurisdiction": "GLOBAL",
            "text_length": len(text),
        },
        source=source,
    )
    entities.append(_okf_entity(doc_ent))
    doc_concept_id, _ = registry.get_or_create(
        "Concept",
        f"Document: {source}",
        properties={"category": "document", "source": source},
        source=source,
    )
    entities.append(_okf_entity(registry.id_to_entity[doc_concept_id]))
    relations.append(_okf_relation("SUPPORTED_BY", doc_concept_id, doc_id, source))

    # ── Day count conventions ───────────────────────────────────────────
    for pattern in DAY_COUNT_PATTERNS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            dcc = m.group(1).upper()
            did, dent = registry.get_or_create(
                "DayCountConvention",
                dcc,
                properties={"name": dcc, "category": "day_count"},
                source=source,
            )
            entities.append(_okf_entity(dent))
            relations.append(
                _okf_relation("USES_DAY_COUNT", doc_concept_id, did, source)
            )

    # ── Instruments ─────────────────────────────────────────────────────
    found_instruments: Set[str] = set()
    for kw in INSTRUMENT_KEYWORDS:
        if re.search(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE):
            found_instruments.add(kw.lower())

    for inst_name in found_instruments:
        iid, ient = registry.get_or_create(
            "Instrument",
            inst_name.title(),
            properties={
                "instrument_type": inst_name,
                "domain": "fixed_income",
                "source_document": source,
            },
            source=source,
        )
        entities.append(_okf_entity(ient))
        relations.append(
            _okf_relation("ISSUED_BY", iid, doc_concept_id, source)
        )

    # ── Calculation methods / concepts from keyword matches ─────────────
    for kw in CALCULATION_KEYWORDS:
        for m in re.finditer(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE):
            # Get surrounding context (up to 200 chars before/after)
            start = max(0, m.start() - 200)
            end = min(len(text), m.end() + 200)
            context = text[start:end].replace("\n", " ").strip()

            # Try to find a formula nearby
            formula = ""
            formula_match = re.search(
                r"([A-Z][a-zA-Z_]*\s*[=<>]\s*[^.\n]{5,200})", context
            )
            if formula_match:
                formula = formula_match.group(1).strip()[:200]

            cid, cent = registry.get_or_create(
                "Concept",
                kw.title(),
                properties={
                    "definition": context[:300],
                    "category": "financial_concept",
                    "formula": formula if formula else None,
                    "source_document": source,
                },
                source=source,
            )
            entities.append(_okf_entity(cent))
            relations.append(
                _okf_relation("PART_OF", cid, doc_concept_id, source)
            )

    # ── Display formulas ($$...$$) ──────────────────────────────────────
    for i, m in enumerate(re.finditer(r"\$\$(.+?)\$\$", text, re.DOTALL)):
        formula = m.group(1).strip()[:500]
        fid, fent = registry.get_or_create(
            "CalculationMethod",
            f"Formula {source[:30]}.{i+1}",
            properties={"formula": formula, "source_document": source},
            source=source,
        )
        entities.append(_okf_entity(fent))
        relations.append(
            _okf_relation("DERIVES_FROM", fid, doc_concept_id, source)
        )

    # ── Boxed formulas (\boxed{...}) ────────────────────────────────────
    for i, m in enumerate(re.finditer(r"\\boxed\{([^}]+)\}", text)):
        formula = m.group(1).strip()[:500]
        fid, fent = registry.get_or_create(
            "CalculationMethod",
            f"BoxedFormula {source[:30]}.{i+1}",
            properties={"formula": formula, "source_document": source},
            source=source,
        )
        entities.append(_okf_entity(fent))
        relations.append(
            _okf_relation("DERIVES_FROM", fid, doc_concept_id, source)
        )

    # ── Section headings as concepts ────────────────────────────────────
    for m in re.finditer(r"^#{1,3}\s+(.+)$", text, re.MULTILINE):
        heading = m.group(1).strip()
        if heading.lower() in SECTION_HEADERS:
            continue
        hid, hent = registry.get_or_create(
            "Concept",
            heading,
            properties={"category": "section", "source_document": source},
            source=source,
        )
        entities.append(_okf_entity(hent))
        relations.append(
            _okf_relation("PART_OF", hid, doc_concept_id, source)
        )

    return entities, relations


def _okf_entity(ent: Dict) -> Dict:
    return {
        "id": ent["id"],
        "type": ent["type"],
        "name": ent["name"],
        "properties": ent["properties"],
        "sources": sorted(list(ent["sources"])),
        "created_at": ent["created_at"],
    }


def _okf_relation(
    rel_type: str, source_id: str, target_id: str, source: str
) -> Dict:
    rel_id = "REL-" + hashlib.sha1(
        f"{rel_type}:{source_id}:{target_id}:{source}".encode()
    ).hexdigest()[:12]
    return {
        "id": rel_id,
        "type": rel_type,
        "source_id": source_id,
        "target_id": target_id,
        "properties": {},
        "sources": [source],
    }


def read_jsonl(path: Path) -> List[Dict]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return records


def write_jsonl(path: Path, records: List[Dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def parse_all_pdfs(kb_dir: Path) -> None:
    """Parse all extracted PDF/PPTX documents into OKF entities."""
    extracted_path = kb_dir / "extracted_documents.jsonl"
    entities_path = kb_dir / "entities.jsonl"
    relations_path = kb_dir / "relations.jsonl"

    if not extracted_path.exists():
        print(f"ERROR: {extracted_path} not found. Run batch_extract.py first.")
        return

    # Load existing entities for deduplication
    existing_entities = read_jsonl(entities_path)
    existing_relations = read_jsonl(relations_path)
    print(f"Loaded {len(existing_entities)} existing entities")
    print(f"Loaded {len(existing_relations)} existing relations")

    # Load extracted documents
    extracted = read_jsonl(extracted_path)
    print(f"Loaded {len(extracted)} extracted document records")

    # Group by document
    docs = defaultdict(list)
    for rec in extracted:
        doc_id = rec["metadata"]["doc_id"]
        docs[doc_id].append(rec)

    print(f"Unique documents: {len(docs)}")

    # Create registry seeded with existing entities
    registry = CanonicalRegistry()
    for e in existing_entities:
        registry.name_to_id[e["name"].strip().lower()] = e["id"]
        ent_copy = dict(e)
        ent_copy["sources"] = set(ent_copy.get("sources", []))
        registry.id_to_entity[e["id"]] = ent_copy

    # Track existing relation IDs to avoid duplicates
    existing_rel_ids = {r["id"] for r in existing_relations}

    new_entities: List[Dict] = []
    new_relations: List[Dict] = []

    for i, (doc_id, records) in enumerate(sorted(docs.items()), 1):
        first = records[0]
        source_name = first["metadata"]["source"]
        doc_type = first["metadata"]["type"]

        # Combine all text for this document
        all_text = "\n".join(r.get("text", "") for r in records if r.get("text"))

        if not all_text.strip():
            print(f"  [{i}/{len(docs)}] {source_name}: empty text, skipping")
            continue

        print(f"  [{i}/{len(docs)}] {source_name}: {len(all_text):,} chars")

        ents, rels = extract_entities_from_text(all_text, source_name, registry)
        new_entities.extend(ents)
        new_relations.extend(rels)

    # Deduplicate entities by id
    seen_ent_ids = {e["id"] for e in existing_entities}
    unique_new_entities = []
    for e in new_entities:
        if e["id"] not in seen_ent_ids:
            seen_ent_ids.add(e["id"])
            unique_new_entities.append(e)

    # Deduplicate relations by id
    unique_new_relations = []
    for r in new_relations:
        if r["id"] not in existing_rel_ids and r["id"] not in {
            x["id"] for x in unique_new_relations
        }:
            existing_rel_ids.add(r["id"])
            unique_new_relations.append(r)

    # Merge
    all_entities = existing_entities + unique_new_entities
    all_relations = existing_relations + unique_new_relations

    write_jsonl(entities_path, all_entities)
    write_jsonl(relations_path, all_relations)

    print(f"\n=== Parse Complete ===")
    print(f"Added {len(unique_new_entities)} new entities")
    print(f"Added {len(unique_new_relations)} new relations")
    print(f"Total entities: {len(all_entities)}")
    print(f"Total relations: {len(all_relations)}")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description="Parse all extracted PDFs into OKF")
    ap.add_argument(
        "--kb-dir",
        type=Path,
        required=True,
        help="KB directory",
    )
    args = ap.parse_args()
    parse_all_pdfs(args.kb_dir)
