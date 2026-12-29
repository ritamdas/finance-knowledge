#!/usr/bin/env python3
"""
OKF Knowledge Base Ingestion Pipeline — Global Fixed Income KB

Reads markdown chapters + extracted text files, normalizes into
Open Knowledge Format (OKF) JSONL entities and relations, with
deduplication. Outputs:
  - kb/entities.jsonl      OKF entity records
  - kb/relations.jsonl     OKF relation records
  - kb/documents.jsonl     ChromaDB-ready source documents
  - kb/neo4j.cypher        Neo4j Cypher import script
  - kb/index.md            Human-readable markdown index

Usage:
    python ingest_okf.py --chapters-dir C:\mas\fixed-income-practice-and-theory\chapters \
                         --text-dir C:\mas \
                         --out-dir C:\mas\global-fixed-income-kb\kb
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Canonical entity registry — deduplication across documents
# ---------------------------------------------------------------------------
class CanonicalRegistry:
    """Maps surface-form mentions to canonical OKF entity IDs."""

    def __init__(self):
        self.name_to_id = {}      # lowercased name -> canonical id
        self.id_to_entity = {}    # canonical id -> entity dict
        self.counters = {}        # entity_type -> running counter

    def _next_id(self, etype):
        self.counters[etype] = self.counters.get(etype, 0) + 1
        return f"{etype.upper()}-{self.counters[etype]:04d}"

    def get_or_create(self, etype, name, properties=None, source=None):
        key = name.strip().lower()
        if key in self.name_to_id:
            eid = self.name_to_id[key]
            ent = self.id_to_entity[eid]
            # Merge properties without overwriting existing
            if properties:
                for k, v in properties.items():
                    if k not in ent["properties"] or ent["properties"][k] is None:
                        ent["properties"][k] = v
            if source:
                ent["sources"].add(source)
            return eid, ent

        eid = self._next_id(etype)
        ent = {
            "id": eid,
            "type": etype,
            "name": name.strip(),
            "properties": properties or {},
            "sources": {source} if source else set(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.name_to_id[key] = eid
        self.id_to_entity[eid] = ent
        return eid, ent

    def entities(self):
        return list(self.id_to_entity.values())


# ---------------------------------------------------------------------------
# Markdown parser — extracts headings, formulas, tables, and entity mentions
# ---------------------------------------------------------------------------
class ChapterParser:
    def __init__(self, registry):
        self.reg = registry

    def parse_file(self, path):
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        return self.parse_text(text, source=path.name)

    def parse_text(self, text, source="unknown"):
        entities = []
        relations = []
        documents = []

        # Document-level entity
        doc_id, doc_ent = self.reg.get_or_create(
            "EvidenceDocument", source,
            properties={"title": source, "publisher": "fixed-income-practice-and-theory",
                        "format": "markdown", "jurisdiction": "GLOBAL"},
            source=source
        )
        documents.append({
            "id": doc_id,
            "text": text[:4000],  # ChromaDB chunk
            "metadata": {"source": source, "type": "chapter", "doc_id": doc_id}
        })

        # Extract chapter title
        title_match = re.match(r"# Chapter\s+(\d+):\s*(.+)", text, re.MULTILINE)
        chapter_num = title_match.group(1) if title_match else "?"
        chapter_title = title_match.group(2).strip() if title_match else source

        # Chapter concept entity
        chap_id, chap_ent = self.reg.get_or_create(
            "Concept", f"Chapter {chapter_num}: {chapter_title}",
            properties={"definition": f"Fixed income knowledge chapter {chapter_num}",
                        "category": "chapter", "chapter_number": chapter_num},
            source=source
        )
        entities.append(self._okf_entity(chap_ent))
        relations.append(self._okf_relation("SUPPORTED_BY", chap_id, doc_id, source))

        # Extract section headings as concepts
        for m in re.finditer(r"^##+\s+(.+)$", text, re.MULTILINE):
            heading = m.group(1).strip()
            if heading.lower() in ("introduction", "learning objectives", "prerequisites", "follow-on"):
                continue
            hid, hent = self.reg.get_or_create(
                "Concept", heading,
                properties={"category": "section", "chapter": chapter_num},
                source=source
            )
            entities.append(self._okf_entity(hent))
            relations.append(self._okf_relation("PART_OF", hid, chap_id, source))

        # Extract formulas (LaTeX display math)
        for i, m in enumerate(re.finditer(r"\$\$(.+?)\$\$", text, re.DOTALL)):
            formula = m.group(1).strip()[:500]
            fid, fent = self.reg.get_or_create(
                "CalculationMethod", f"Formula {chapter_num}.{i+1}",
                properties={"formula": formula, "source_chapter": chapter_num},
                source=source
            )
            entities.append(self._okf_entity(fent))
            relations.append(self._okf_relation("DERIVES_FROM", fid, chap_id, source))

        # Extract inline boxed formulas \boxed{...}
        for i, m in enumerate(re.finditer(r"\\boxed\{([^}]+)\}", text)):
            formula = m.group(1).strip()[:500]
            fid, fent = self.reg.get_or_create(
                "CalculationMethod", f"BoxedFormula {chapter_num}.{i+1}",
                properties={"formula": formula, "source_chapter": chapter_num},
                source=source
            )
            entities.append(self._okf_entity(fent))
            relations.append(self._okf_relation("DERIVES_FROM", fid, chap_id, source))

        # Extract instrument-type mentions from headings/body (heuristic)
        instrument_keywords = [
            "bond", "note", "bill", "swap", "future", "frn", "floating-rate",
            "mbs", "abs", "cmo", "cdo", "tba", "repo", "cds", "treasury",
            "inflation-linked", "zero-coupon", "callable", "puttable",
            "convertible", "perpetual"
        ]
        found_instruments = set()
        for kw in instrument_keywords:
            if re.search(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE):
                found_instruments.add(kw)

        for inst_name in found_instruments:
            iid, ient = self.reg.get_or_create(
                "Instrument", inst_name.title(),
                properties={"instrument_type": inst_name, "domain": "fixed_income"},
                source=source
            )
            entities.append(self._okf_entity(ient))
            relations.append(self._okf_relation("ISSUED_BY", iid, chap_id, source))  # approximate

        # Extract day-count conventions
        for m in re.finditer(r"\b(ACT/ACT|ACT/360|ACT/365|30/360|30E/360|NL/360)\b", text):
            dcc = m.group(1)
            did, dent = self.reg.get_or_create(
                "DayCountConvention", dcc,
                properties={"name": dcc, "category": "day_count"},
                source=source
            )
            entities.append(self._okf_entity(dent))
            relations.append(self._okf_relation("USES_DAY_COUNT", chap_id, did, source))

        # Extract concepts with definitions near "is defined" / "means" / "refers to"
        for m in re.finditer(r"([A-Z][a-zA-Z\s]+)\s+(?:is|are|refers to|means|defined as)\s+([^.]{10,200})", text):
            concept_name = m.group(1).strip()
            definition = m.group(2).strip()
            if len(concept_name) < 60 and any(w in concept_name.lower() for w in ["rate", "price", "yield", "spread", "duration", "convexity", "dv01", "pv01", "accrual", "discount", "forward", "spot", "par"]):
                cid, cent = self.reg.get_or_create(
                    "Concept", concept_name,
                    properties={"definition": definition, "category": "financial_concept"},
                    source=source
                )
                entities.append(self._okf_entity(cent))
                relations.append(self._okf_relation("PART_OF", cid, chap_id, source))

        return entities, relations, documents

    @staticmethod
    def _okf_entity(ent):
        return {
            "id": ent["id"],
            "type": ent["type"],
            "name": ent["name"],
            "properties": ent["properties"],
            "sources": sorted(list(ent["sources"])),
            "created_at": ent["created_at"],
        }

    @staticmethod
    def _okf_relation(rel_type, source_id, target_id, source, properties=None):
        return {
            "id": f"REL-{hashlib.sha1(f'{rel_type}:{source_id}:{target_id}:{source}'.encode()).hexdigest()[:12]}",
            "type": rel_type,
            "source_id": source_id,
            "target_id": target_id,
            "properties": properties or {},
            "sources": [source],
        }


# ---------------------------------------------------------------------------
# Text file parser (for fixed_income_securities.txt etc.)
# ---------------------------------------------------------------------------
def parse_text_file(path, registry):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    parser = ChapterParser(registry)
    return parser.parse_text(text, source=path.name)


# ---------------------------------------------------------------------------
# Output writers
# ---------------------------------------------------------------------------
def write_jsonl(path, records):
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_neo4j_cypher(path, entities, relations):
    lines = []
    lines.append("// Neo4j import — Global Fixed Income Knowledge Base (OKF)")
    lines.append("// Run with: neo4j-admin database import full --overwrite-destination --nodes=... --relationships=...")
    lines.append("// Or execute these statements in Neo4j Browser / cypher-shell")
    lines.append("")

    # Constraints
    lines.append("// Constraints")
    for etype in sorted(set(e["type"] for e in entities)):
        lines.append(f"CREATE CONSTRAINT {etype}_id IF NOT EXISTS FOR (n:{etype}) REQUIRE n.id IS UNIQUE;")
    lines.append("")

    # Entity nodes (CSV-friendly: we output MERGE statements)
    lines.append("// Node import")
    for ent in entities:
        props = ", ".join(
            f"{k}: ${k}" for k in ent["properties"]
        ) if ent["properties"] else ""
        prop_assign = ", ".join(
            f"n.{k} = ${k}" for k in ent["properties"]
        ) if ent["properties"] else ""
        lines.append(
            f"MERGE (n:{ent['type']} {{id: '{ent['id']}'}})"
            + (f" SET n.name = '{ent['name'].replace(chr(39), chr(39)+chr(39))}', {prop_assign}" if prop_assign else
               f" SET n.name = '{ent['name'].replace(chr(39), chr(39)+chr(39))}'")
            + ";"
        )
    lines.append("")

    # Relationships
    lines.append("// Relationship import")
    for rel in relations:
        lines.append(
            f"MATCH (a {{id: '{rel['source_id']}'}}), (b {{id: '{rel['target_id']}'}})"
            f" MERGE (a)-[r:{rel['type']} {{id: '{rel['id']}'}}]->(b)"
            f" SET r.source_id = '{rel['source_id']}', r.target_id = '{rel['target_id']}';"
        )
    lines.append("")

    Path(path).write_text("\n".join(lines), encoding="utf-8")


def write_markdown_index(path, entities, relations, documents):
    lines = []
    lines.append("# Global Fixed Income Knowledge Base — OKF Index")
    lines.append(f"Generated: {datetime.now(timezone.utc).isoformat()}")
    lines.append(f"Total entities: {len(entities)}")
    lines.append(f"Total relations: {len(relations)}")
    lines.append(f"Source documents: {len(documents)}")
    lines.append("")

    # Group entities by type
    by_type = {}
    for e in entities:
        by_type.setdefault(e["type"], []).append(e)

    lines.append("## Entities by Type")
    for etype in sorted(by_type):
        lines.append(f"### {etype} ({len(by_type[etype])})")
        for e in by_type[etype][:20]:  # cap display
            props = ", ".join(f"{k}={v}" for k, v in e["properties"].items() if v)
            lines.append(f"- **{e['name']}** (`{e['id']}`)" + (f" — {props}" if props else ""))
        if len(by_type[etype]) > 20:
            lines.append(f"- ... and {len(by_type[etype]) - 20} more")
        lines.append("")

    lines.append("## Relations by Type")
    by_rel = {}
    for r in relations:
        by_rel.setdefault(r["type"], []).append(r)
    for rtype in sorted(by_rel):
        lines.append(f"### {rtype} ({len(by_rel[rtype])})")
        for r in by_rel[rtype][:15]:
            lines.append(f"- `{r['source_id']}` → `{r['target_id']}`")
        if len(by_rel[rtype]) > 15:
            lines.append(f"- ... and {len(by_rel[rtype]) - 15} more")
        lines.append("")

    lines.append("## Source Documents")
    for d in documents:
        lines.append(f"- {d['metadata']['source']} (`{d['id']}`)")

    Path(path).write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapters-dir", required=True, help="Directory containing markdown chapters")
    ap.add_argument("--text-dir", default=None, help="Directory containing extracted text files (e.g. fixed_income_securities.txt)")
    ap.add_argument("--out-dir", required=True, help="Output directory for KB artifacts")
    args = ap.parse_args()

    chapters_dir = Path(args.chapters_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    kb_dir = out_dir / "kb"
    kb_dir.mkdir(parents=True, exist_ok=True)

    registry = CanonicalRegistry()
    all_entities = []
    all_relations = []
    all_documents = []

    # 1. Ingest markdown chapters
    md_files = sorted(chapters_dir.glob("*.md"))
    print(f"Found {len(md_files)} markdown chapters")
    for md in md_files:
        ents, rels, docs = ChapterParser(registry).parse_file(md)
        all_entities.extend(ents)
        all_relations.extend(rels)
        all_documents.extend(docs)
        print(f"  {md.name}: {len(ents)} entities, {len(rels)} relations")

    # 2. Ingest plain text files if directory given
    if args.text_dir:
        text_dir = Path(args.text_dir)
        txt_files = sorted(text_dir.glob("*.txt"))
        print(f"Found {len(txt_files)} text files")
        for txt in txt_files:
            ents, rels, docs = parse_text_file(txt, registry)
            all_entities.extend(ents)
            all_relations.extend(rels)
            all_documents.extend(docs)
            print(f"  {txt.name}: {len(ents)} entities, {len(rels)} relations")

    # Deduplicate entities by id (registry already ensures unique ids, but relations may repeat)
    seen_ent_ids = set()
    unique_entities = []
    for e in all_entities:
        if e["id"] not in seen_ent_ids:
            seen_ent_ids.add(e["id"])
            unique_entities.append(e)

    seen_rel_ids = set()
    unique_relations = []
    for r in all_relations:
        if r["id"] not in seen_rel_ids:
            seen_rel_ids.add(r["id"])
            unique_relations.append(r)

    # 3. Write outputs
    write_jsonl(kb_dir / "entities.jsonl", unique_entities)
    write_jsonl(kb_dir / "relations.jsonl", unique_relations)
    write_jsonl(kb_dir / "documents.jsonl", all_documents)
    write_neo4j_cypher(kb_dir / "neo4j.cypher", unique_entities, unique_relations)
    write_markdown_index(kb_dir / "index.md", unique_entities, unique_relations, all_documents)

    print(f"\nDone. Wrote:")
    print(f"  {kb_dir / 'entities.jsonl'}      ({len(unique_entities)} entities)")
    print(f"  {kb_dir / 'relations.jsonl'}     ({len(unique_relations)} relations)")
    print(f"  {kb_dir / 'documents.jsonl'}     ({len(all_documents)} documents)")
    print(f"  {kb_dir / 'neo4j.cypher'}        (Neo4j import script)")
    print(f"  {kb_dir / 'index.md'}            (human-readable index)")


if __name__ == "__main__":
    main()
