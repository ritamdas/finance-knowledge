"""Command-line interface for the OKF knowledge base ingestion pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from okf_kb.ingest import ingest
from okf_kb.neo4j_export import export_cypher


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="okf-ingest",
        description="Ingest fixed-income source files into an OKF knowledge base",
    )
    ap.add_argument(
        "--chapters-dir",
        type=Path,
        required=True,
        help="Directory containing markdown chapters",
    )
    ap.add_argument(
        "--text-dir",
        type=Path,
        default=None,
        help="Directory containing extracted text files (.txt)",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        required=True,
        help="Output directory for KB artifacts",
    )
    ap.add_argument(
        "--neo4j",
        action="store_true",
        help="Also generate Neo4j Cypher import script",
    )
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)

    if not args.chapters_dir.exists():
        print(f"Error: chapters directory not found: {args.chapters_dir}", file=sys.stderr)
        return 1

    summary = ingest(args.chapters_dir, args.text_dir, args.out_dir)

    if args.neo4j:
        entities_path = Path(args.out_dir) / "entities.jsonl"
        relations_path = Path(args.out_dir) / "relations.jsonl"
        cypher_path = Path(args.out_dir) / "neo4j.cypher"
        export_cypher(entities_path, relations_path, cypher_path)

    return 0


if __name__ == "__main__":
    sys.exit(main())
