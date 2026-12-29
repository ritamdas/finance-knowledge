#!/usr/bin/env python3
"""CLI for the MAS T-1 vs T Market-Value Movement Verification Agent.

Usage:
    # Run built-in multi-asset demo across Fixed Income, Options, Futures, Commodities, Loans
    python mas_verify_cli.py --kb-dir C:\\mas\\global-fixed-income-kb\\kb --demo

    # Verify a JSON file of PositionSnapshot dicts
    python mas_verify_cli.py --kb-dir C:\\mas\\global-fixed-income-kb\\kb --input positions.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.mas_verifier import (
    MASKnowledgeGraph,
    MASVerificationAgent,
    PositionSnapshot,
)


def build_demo_positions() -> List[PositionSnapshot]:
    """Representative multi-asset US/EMEA/APAC portfolio T-1 vs T snapshots."""
    return [
        PositionSnapshot(
            position_id="POS-US-UST10Y",
            instrument_id="US10Y Treasury Note",
            asset_class="fixed_income",
            currency="USD",
            jurisdiction="US",
            reference_rate="SOFR",
            as_of_date="2026-12-22",
            mv_t_minus_1=9_920_000.00,
            mv_t=9_950_500.00,
            drivers={
                "ir_dv01": 28_400.00,
                "gamma_convexity": 950.00,
                "carry_accrual": 1_050.00,
                "roll_down": 120.00,
            },
        ),
        PositionSnapshot(
            position_id="POS-EMEA-EQOPT",
            instrument_id="SX5E 3M Call Option",
            asset_class="options",
            currency="EUR",
            jurisdiction="EMEA",
            reference_rate="ESTR",
            as_of_date="2026-12-22",
            mv_t_minus_1=1_250_000.00,
            mv_t=1_318_200.00,
            drivers={
                "price_spot_delta": 52_000.00,
                "gamma_convexity": 6_400.00,
                "vol_vega": 13_800.00,
                "theta_time_decay": -4_100.00,
            },
        ),
        PositionSnapshot(
            position_id="POS-US-WTIFUT",
            instrument_id="CL Feb27 WTI Crude Future",
            asset_class="futures_forwards",
            currency="USD",
            jurisdiction="US",
            as_of_date="2026-12-22",
            mv_t_minus_1=0.00,
            mv_t=-42_500.00,
            drivers={
                "price_spot_delta": -45_000.00,
                "commodity_curve": 2_800.00,
                "margin_collateral": -300.00,
            },
        ),
        PositionSnapshot(
            position_id="POS-APAC-XCCY",
            instrument_id="USD/JPY 5Y Cross-Currency Swap",
            asset_class="rates_derivatives",
            currency="JPY",
            jurisdiction="APAC",
            reference_rate="TONA",
            as_of_date="2026-12-22",
            mv_t_minus_1=45_000_000.00,
            mv_t=48_250_000.00,
            drivers={
                "ir_dv01": 1_200_000.00,
                "fx_translation": 1_900_000.00,
                "xva_adjustment": -120_000.00,
                "carry_accrual": 150_000.00,
            },
        ),
        PositionSnapshot(
            position_id="POS-US-TERMLOAN",
            instrument_id="Senior Secured Term Loan B",
            asset_class="loans",
            currency="USD",
            jurisdiction="US",
            reference_rate="SOFR",
            as_of_date="2026-12-22",
            mv_t_minus_1=19_800_000.00,
            mv_t=19_760_000.00,
            drivers={
                "credit_cs01": -55_000.00,
                "carry_accrual": 14_800.00,
                "ir_dv01": 200.00,
            },
        ),
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="MAS T-1 vs T Verification Agent CLI")
    parser.add_argument("--kb-dir", type=Path, default=Path("C:/mas/global-fixed-income-kb/kb"))
    parser.add_argument("--demo", action="store_true", help="Run built-in multi-asset verification demo")
    parser.add_argument("--input", type=Path, default=None, help="JSON file with list of PositionSnapshot objects")
    parser.add_argument("--out-md", type=Path, default=None, help="Optional path to save Markdown report")
    parser.add_argument("--out-json", type=Path, default=None, help="Optional path to save JSON report")
    args = parser.parse_args()

    kg = MASKnowledgeGraph(args.kb_dir)
    agent = MASVerificationAgent(kg)

    print(
        f"Loaded MAS KG: {len(kg.entities):,} entities, "
        f"{sum(len(v) for v in kg.outgoing.values()):,} relations | "
        f"{len(kg.asset_classes_by_key)} AssetClasses, "
        f"{len(kg.drivers_by_key)} ValuationDrivers, "
        f"{len(kg.rates_by_name)} ReferenceRates"
    )

    if args.input:
        raw = json.loads(args.input.read_text(encoding="utf-8"))
        positions = [PositionSnapshot(**item) for item in raw]
    elif args.demo:
        positions = build_demo_positions()
    else:
        parser.print_help()
        return

    reports = [agent.verify_position(p) for p in positions]
    md_sections = ["# MAS T-1 vs T Market-Value Verification Report", ""]
    for rep in reports:
        md_sections.append(rep.to_markdown())
        md_sections.append("")
    md_text = "\n".join(md_sections)

    print("\n" + md_text)

    if args.out_md:
        args.out_md.write_text(md_text, encoding="utf-8")
        print(f"\nSaved Markdown report to {args.out_md}")
    if args.out_json:
        args.out_json.write_text(
            json.dumps([r.to_dict() for r in reports], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        print(f"Saved JSON report to {args.out_json}")


if __name__ == "__main__":
    main()
