#!/usr/bin/env python3
"""
Reconciliation CLI — T/T-1 Market-Value Movement Attribution.

Usage:
    python reconciliation_cli.py --kb-dir C:\mas\global-fixed-income-kb\kb --example
    python reconciliation_cli.py --kb-dir C:\mas\global-fixed-income-kb\kb --export-okf
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List

# Add src to path
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.reconciliation import (
    ReconciliationEngine,
    CalculationRegistry,
    Position,
    Transaction,
    MarketInput,
    ValuationMovement,
    ReconciliationResult,
)


def load_positions_from_kb(kb_dir: Path) -> List[Position]:
    """Load Position entities from OKF KB (if any exist)."""
    positions = []
    entities_path = kb_dir / "entities.jsonl"
    if not entities_path.exists():
        return positions

    with open(entities_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entity = json.loads(line)
            if entity["type"] == "Position":
                props = entity["properties"]
                positions.append(Position(
                    position_id=entity["id"],
                    instrument_id=props.get("instrument", ""),
                    quantity=props.get("quantity", 0),
                    nominal=props.get("nominal", 0),
                    book_value=props.get("book_value", 0),
                    market_value=props.get("market_value", 0),
                    as_of_date=props.get("as_of_date", ""),
                    factor=props.get("factor", 1.0),
                    status=props.get("status", "active"),
                ))
    return positions


def run_example(kb_dir: Path) -> None:
    """Run a demonstration reconciliation using the KB's calculation methods."""
    print("=" * 70)
    print("RECONCILIATION ENGINE — Example Demonstration")
    print("=" * 70)
    print()

    # Load calculation methods from KB
    calc = CalculationRegistry(kb_dir / "entities.jsonl")
    print(f"Loaded {calc.count()} calculation methods from OKF KB")

    # Show available methods relevant to reconciliation
    relevant = calc.find_by_name("Accrued") + calc.find_by_name("Price") + calc.find_by_name("Yield")
    print(f"\nRelevant calculation methods found: {len(relevant)}")
    for m in relevant[:5]:
        print(f"  - {m['name']} ({m['id']})")
        formula = m.get("properties", {}).get("formula", "")
        if formula:
            print(f"    Formula: {formula[:100]}")

    print("\n" + "=" * 70)
    print("Sample Reconciliation: Treasury Bond T/T-1 Movement")
    print("=" * 70)

    # Create sample positions (T and T-1)
    pos_t = Position(
        position_id="POS-001",
        instrument_id="INSTR-TREASURY-10Y",
        quantity=1000000,
        nominal=1000000,
        book_value=9950000,
        market_value=9950000,
        as_of_date="2026-12-20",
        factor=1.0,
        status="active",
    )

    pos_tm1 = Position(
        position_id="POS-001-T-1",
        instrument_id="INSTR-TREASURY-10Y",
        quantity=1000000,
        nominal=1000000,
        book_value=9920000,
        market_value=9920000,
        as_of_date="2026-12-19",
        factor=1.0,
        status="active",
    )

    engine = ReconciliationEngine(calc)

    # Step 1-4: Load and compare positions
    matched = engine.load_positions([pos_t], [pos_tm1])
    observed_delta = engine.compute_observed_delta(pos_t, pos_tm1)
    print(f"\nObserved MV Change: {observed_delta:,.2f} USD")

    # Step 5-6: Transactions (sample)
    transactions = [
        Transaction(
            txn_id="TXN-001",
            instrument_id="INSTR-TREASURY-10Y",
            trade_date="2026-12-20",
            settlement_date="2026-12-22",
            side="buy",
            quantity=100000,
            cash=995000,
            price=99.5,
            status="settled",
            venue="TRACE",
        )
    ]
    matched_txns = engine.match_transactions("INSTR-TREASURY-10Y", transactions)

    # Step 7-8: Market inputs
    price_t = 99.50
    price_tm1 = 99.20
    accrual_t = 1250.00
    accrual_tm1 = 1100.00

    # Find relevant calculation methods
    dirty_price_method = calc.find_by_name("Dirty Price")
    accrual_method = calc.find_by_name("Accrued")

    # Step 9-10: Attribute drivers
    m1 = engine.attribute_price_movement(
        "INSTR-TREASURY-10Y", pos_t,
        price_t, price_tm1, "USD",
        evidence="FINRA TRACE end-of-day price",
        calc_method=dirty_price_method[0] if dirty_price_method else None,
    )

    m2 = engine.attribute_accrual_movement(
        "INSTR-TREASURY-10Y", pos_t,
        accrual_t, accrual_tm1, "USD",
        evidence="Day count ACT/ACT calculation",
        calc_method=accrual_method[0] if accrual_method else None,
    )

    m3 = engine.attribute_transaction_movement(
        "INSTR-TREASURY-10Y", matched_txns, "USD",
        evidence="TRACE trade report"
    )

    # Step 11-12: Double-checking
    warnings = engine.check_double_counting([m1, m2, m3])
    print("\nDouble-Counting Checks:")
    if warnings:
        for w in warnings:
            print(f"  ⚠️  {w}")
    else:
        print("  ✓ No double-counting risks detected")

    # Step 13-14: Compute reconciliation
    result = engine.compute_reconciliation(
        pos_t, observed_delta, [m1, m2, m3],
        evidence_docs=["FINRA TRACE", "Chapter 5: Fixed-Rate Bond Pricing"]
    )
    print(f"\nAttributed Delta: {result.attributed_delta:,.2f}")
    print(f"Residual: {result.residual:,.2f}")
    print(f"Confidence: {result.confidence}")

    # Step 15: Generate explanation
    print("\n" + engine.generate_explanation(pos_t, result, [m1, m2, m3]))

    # Export to OKF
    print("\n" + "=" * 70)
    print("OKF Export")
    print("=" * 70)

    okf_entities = engine.to_okf_entities()
    okf_relations = engine.to_okf_relations()

    output_dir = kb_dir / "reconciliation_output"
    output_dir.mkdir(parents=True, exist_ok=True)

    with open(output_dir / "reconciliation_entities.jsonl", "w", encoding="utf-8") as f:
        for e in okf_entities:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    with open(output_dir / "reconciliation_relations.jsonl", "w", encoding="utf-8") as f:
        for r in okf_relations:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Exported {len(okf_entities)} entities and {len(okf_relations)} relations")
    print(f"  Output: {output_dir / 'reconciliation_entities.jsonl'}")
    print(f"  Output: {output_dir / 'reconciliation_relations.jsonl'}")

    print("\nTo merge into main KB:")
    print("  # Append reconciliation entities to entities.jsonl")
    print("  # Append reconciliation relations to relations.jsonl")
    print("  # Regenerate Neo4j Cypher")


def export_reconciliation_okf(kb_dir: Path) -> None:
    """Export any existing reconciliation results to OKF format."""
    # This would be used after running actual reconciliations
    print("No reconciliation results to export. Run --example first.")


def main():
    import argparse

    ap = argparse.ArgumentParser(description="Reconciliation CLI")
    ap.add_argument(
        "--kb-dir",
        type=Path,
        required=True,
        help="KB directory containing entities.jsonl",
    )
    ap.add_argument(
        "--example",
        action="store_true",
        help="Run demonstration reconciliation",
    )
    ap.add_argument(
        "--export-okf",
        action="store_true",
        help="Export reconciliation results to OKF format",
    )
    args = ap.parse_args()

    if not args.kb_dir.exists():
        print(f"Error: KB directory not found: {args.kb_dir}")
        sys.exit(1)

    if args.example:
        run_example(args.kb_dir)

    if args.export_okf:
        export_reconciliation_okf(args.kb_dir)

    if not args.example and not args.export_okf:
        ap.print_help()


if __name__ == "__main__":
    main()
