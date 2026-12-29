#!/usr/bin/env python3
"""Upgrade the OKF Knowledge Base with the MAS (Multi-Asset Class) ontology & evidence links.

Seeds the declarative MAS ontology backbone from `ontology/mas_ontology.yaml`
(9 AssetClasses, 4 Jurisdictions, 15 ReferenceRates, 11 DayCountConventions,
and 14 T-1 vs T ValuationDrivers) and extracts asset-class, driver, rate,
day-count, and jurisdiction evidence links from selected verified sources.

Usage:
    python upgrade_mas_kb.py --kb-dir C:\\mas\\global-fixed-income-kb\\kb
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.mas_extractor import MASExtractor
from okf_kb.registry import CanonicalRegistry


DEFAULT_EXTRACTED_SOURCES = [
    "principles-finance_-_WEB.pdf",
    "fixed_income_securities.txt",
    "Options, Futures and Other Derivatives 8th John Hull.pdf",
]


def read_jsonl(path: Path) -> List[Dict]:
    items = []
    if not path.exists():
        return items
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def write_jsonl(path: Path, items: List[Dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def run_mas_upgrade(
    kb_dir: Path,
    md_dir: Path,
    target_extracted_sources: List[str],
) -> Dict:
    entities_path = kb_dir / "entities.jsonl"
    relations_path = kb_dir / "relations.jsonl"
    extracted_path = kb_dir / "extracted_documents.jsonl"

    existing_entities = read_jsonl(entities_path)
    existing_relations = read_jsonl(relations_path)
    print(f"Loaded existing KB: {len(existing_entities):,} entities, {len(existing_relations):,} relations")

    # Seed CanonicalRegistry with existing entities AND advance counters to prevent ID collisions
    registry = CanonicalRegistry()
    for e in existing_entities:
        registry.name_to_id[e["name"].strip().lower()] = e["id"]
        ec = dict(e)
        ec["sources"] = set(ec.get("sources", []))
        registry.id_to_entity[e["id"]] = ec
        # Advance counter past existing numeric ID suffix for this entity type
        etype = e.get("type", "")
        eid = e.get("id", "")
        parts = eid.rsplit("-", 1)
        if etype and len(parts) == 2 and parts[1].isdigit():
            num = int(parts[1])
            if num > registry.counters.get(etype, 0):
                registry.counters[etype] = num

    existing_ent_ids = {e["id"] for e in existing_entities}
    existing_rel_ids = {r["id"] for r in existing_relations}

    extractor = MASExtractor(registry=registry)
    backbone_ents, backbone_rels = extractor.seed_backbone()
    print(f"Seeded MAS ontology backbone: {len(backbone_ents)} nodes, {len(backbone_rels)} edges")

    new_entities: List[Dict] = []
    new_relations: List[Dict] = []

    def _collect(ents: List[Dict], rels: List[Dict]) -> None:
        for e in ents:
            if e["id"] not in existing_ent_ids:
                existing_ent_ids.add(e["id"])
                new_entities.append(e)
        for r in rels:
            if r["id"] not in existing_rel_ids:
                existing_rel_ids.add(r["id"])
                new_relations.append(r)

    _collect(backbone_ents, backbone_rels)

    source_stats: List[Dict] = []

    # 1. Process selected sources from extracted_documents.jsonl
    target_set = set(target_extracted_sources)
    grouped_pages: Dict[str, List[Dict]] = defaultdict(list)
    if extracted_path.exists():
        with open(extracted_path, "r", encoding="utf-8") as f:
            for line in f:
                rec = json.loads(line)
                src = rec.get("metadata", {}).get("source", "")
                if src in target_set:
                    grouped_pages[src].append(rec)

    for src in target_extracted_sources:
        pages = grouped_pages.get(src, [])
        if not pages:
            print(f"  WARNING: {src} not found in extracted_documents.jsonl")
            continue
        pages.sort(key=lambda r: r.get("metadata", {}).get("page", 0))
        text = "\n".join(p.get("text", "") for p in pages if p.get("text"))
        fmt = pages[0].get("metadata", {}).get("type", "extracted")
        ents, rels, stats = extractor.extract_from_document(text, src, doc_format=fmt)
        _collect(ents, rels)
        source_stats.append(stats)
        print(
            f"  [{fmt.upper()}] {src}: {len(text):,} chars | "
            f"asset_classes={len(stats['asset_classes'])}, "
            f"drivers={len(stats['valuation_drivers'])}, "
            f"rates={len(stats['reference_rates'])}, "
            f"dccs={len(stats['day_count_conventions'])}"
        )

    # 2. Process markdown chapters under fixed-income-practice-and-theory/chapters
    if md_dir.exists():
        md_files = sorted(md_dir.glob("*.md"))
        print(f"\nProcessing {len(md_files)} markdown chapters from {md_dir}...")
        md_agg_ac: Counter = Counter()
        md_agg_drv: Counter = Counter()
        for md_path in md_files:
            text = md_path.read_text(encoding="utf-8", errors="replace")
            ents, rels, stats = extractor.extract_from_document(text, md_path.name, doc_format="markdown")
            _collect(ents, rels)
            source_stats.append(stats)
            for k, v in stats["asset_classes"].items():
                md_agg_ac[k] += v
            for k, v in stats["valuation_drivers"].items():
                md_agg_drv[k] += v
        print(f"  [MD] {len(md_files)} chapters done | asset_classes={dict(md_agg_ac)}")

    # Persist merged entities (syncing updated `sources` sets) and relations
    updated_entities: List[Dict] = []
    for e in existing_entities:
        in_reg = registry.id_to_entity.get(e["id"])
        if in_reg:
            e["sources"] = sorted(list(in_reg["sources"]))
        updated_entities.append(e)
    updated_entities.extend(new_entities)

    all_relations = existing_relations + new_relations

    write_jsonl(entities_path, updated_entities)
    write_jsonl(relations_path, all_relations)

    # Roll up global MAS coverage summary
    ent_type_counts = Counter(e["type"] for e in updated_entities)
    rel_type_counts = Counter(r["type"] for r in all_relations)
    total_ac_mentions: Counter = Counter()
    total_drv_mentions: Counter = Counter()
    total_jur_mentions: Counter = Counter()
    total_rate_mentions: Counter = Counter()

    for s in source_stats:
        for k, v in s["asset_classes"].items():
            total_ac_mentions[k] += v
        for k, v in s["valuation_drivers"].items():
            total_drv_mentions[k] += v
        for k, v in s["jurisdictions"].items():
            total_jur_mentions[k] += v
        for k, v in s["reference_rates"].items():
            total_rate_mentions[k] += v

    summary = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "sources_processed": len(source_stats),
        "new_entities_added": len(new_entities),
        "new_relations_added": len(new_relations),
        "total_entities": len(updated_entities),
        "total_relations": len(all_relations),
        "entity_types": dict(sorted(ent_type_counts.items())),
        "relation_types": dict(sorted(rel_type_counts.items())),
        "mas_asset_class_mentions": dict(total_ac_mentions.most_common()),
        "mas_valuation_driver_mentions": dict(total_drv_mentions.most_common()),
        "mas_jurisdiction_mentions": dict(total_jur_mentions.most_common()),
        "mas_reference_rate_mentions": dict(total_rate_mentions.most_common()),
    }

    (kb_dir / "mas_kb_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    _write_markdown_report(summary, kb_dir / "MAS_KB_ENHANCEMENT_REPORT.md")

    print("\n" + "=" * 70)
    print("MAS KNOWLEDGE BASE UPGRADE COMPLETE")
    print(f"Sources processed   : {summary['sources_processed']}")
    print(f"New entities added  : {summary['new_entities_added']:,}")
    print(f"New relations added : {summary['new_relations_added']:,}")
    print(f"Total entities      : {summary['total_entities']:,}")
    print(f"Total relations     : {summary['total_relations']:,}")
    print(f"Asset classes hit   : {summary['mas_asset_class_mentions']}")
    print(f"Valuation drivers   : {summary['mas_valuation_driver_mentions']}")
    print(f"Jurisdictions       : {summary['mas_jurisdiction_mentions']}")
    print(f"Reference rates     : {summary['mas_reference_rate_mentions']}")
    print("=" * 70)
    return summary


def _write_markdown_report(summary: Dict, path: Path) -> None:
    lines = [
        "# MAS Multi-Asset Class Knowledge Base Enhancement Report",
        "",
        f"**Updated:** {summary['timestamp']}  ",
        f"**Sources Processed:** {summary['sources_processed']}  ",
        f"**Total Entities:** {summary['total_entities']:,} (+{summary['new_entities_added']:,})  ",
        f"**Total Relations:** {summary['total_relations']:,} (+{summary['new_relations_added']:,})  ",
        "",
        "## Asset Class Evidence Coverage",
        "",
        "| Asset Class | Keyword Mentions |",
        "|---|---:|",
    ]
    for k, v in summary["mas_asset_class_mentions"].items():
        lines.append(f"| `{k}` | {v:,} |")

    lines.extend([
        "",
        "## T-1 vs T Valuation Driver Evidence Coverage",
        "",
        "| Valuation Driver | Evidence Mentions |",
        "|---|---:|",
    ])
    for k, v in summary["mas_valuation_driver_mentions"].items():
        lines.append(f"| `{k}` | {v:,} |")

    lines.extend([
        "",
        "## Global Jurisdiction Coverage",
        "",
        "| Jurisdiction | Mentions |",
        "|---|---:|",
    ])
    for k, v in summary["mas_jurisdiction_mentions"].items():
        lines.append(f"| `{k}` | {v:,} |")

    lines.extend([
        "",
        "## Reference Rate Coverage",
        "",
        "| Benchmark Rate | Mentions |",
        "|---|---:|",
    ])
    for k, v in summary["mas_reference_rate_mentions"].items():
        lines.append(f"| `{k}` | {v:,} |")

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Upgrade KB with MAS ontology and evidence links")
    ap.add_argument("--kb-dir", type=Path, default=Path("C:/mas/global-fixed-income-kb/kb"))
    ap.add_argument("--md-dir", type=Path, default=Path("C:/mas/fixed-income-practice-and-theory/chapters"))
    ap.add_argument("--sources", nargs="*", default=DEFAULT_EXTRACTED_SOURCES)
    args = ap.parse_args()
    run_mas_upgrade(args.kb_dir, args.md_dir, args.sources)
