#!/usr/bin/env python3
"""Compile the MAS Knowledge Base into a production-ready OKF v2.0 Knowledge Graph.

Outputs under `global-fixed-income-kb/graph/okf_v2/`:
- `manifest.json`                   : Tiny L0 router for MCP skills (with build_hash)
- `nodes/nodes.jsonl`               : Validated, deduplicated OKF v2.0 nodes
- `edges/edges.jsonl`               : Validated, dangling-free OKF v2.0 edges
- `shards/asset_class/<key>.json`   : Compact L1 packs per asset class (9)
- `shards/txn_type/<key>.json`      : Compact L1 rule packs per transaction type (14)
- `shards/position_code/<key>.json` : Compact L1 routing packs per position code (18)
- `indexes/okf_graph.sqlite`        : Indexed SQLite + FTS5 query engine
- `neo4j_mas_v2.cypher`             : Neo4j Cypher import script with constraints
- `validation_report.json`          : Schema & referential integrity audit

Usage:
    python build_okf_kg.py --kb-dir C:\\mas\\global-fixed-income-kb\\kb --out-dir C:\\mas\\global-fixed-income-kb\\graph\\okf_v2
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from okf_kb.mas_extractor import load_mas_ontology
from okf_kb.okf_store import estimate_tokens
from okf_kb.schema import VALID_ENTITY_TYPES, VALID_RELATION_TYPES


# ============================================================================
# Canonical Transaction Types (Investment Banking T-1 vs T Attribution Rules)
# ============================================================================

TRANSACTION_TYPES: List[Dict[str, Any]] = [
    {
        "txn_code": "BUY",
        "name": "Buy / Open Long",
        "mv_effect": "MV increases by trade notional + intraday price move from trade price to EOD mark",
        "cash_effect": "Cash decreases by settlement consideration (incl. accrued interest for bonds)",
        "double_counting_guard": "Separate trade-price-to-EOD MTM from trade cash flow; do not add accrued twice on dirty-quoted bonds",
        "relevant_drivers": ["price_spot_delta", "carry_accrual", "fx_translation"],
    },
    {
        "txn_code": "SELL",
        "name": "Sell / Close Long",
        "mv_effect": "MV decreases by disposed position T-1 MV; realized P&L = trade proceeds - T-1 MV",
        "cash_effect": "Cash increases by settlement proceeds",
        "double_counting_guard": "Do not report both full MV drop and realized P&L separately without bridging cash",
        "relevant_drivers": ["price_spot_delta", "carry_accrual", "fx_translation"],
    },
    {
        "txn_code": "COUPON_PAYMENT",
        "name": "Coupon Payment",
        "mv_effect": "Dirty MV drops by coupon amount on ex-date/pay-date as accrued interest resets to zero",
        "cash_effect": "Cash increases by exact coupon amount received",
        "double_counting_guard": "Never count coupon receipt AND positive accrued-interest reset on the same day",
        "relevant_drivers": ["corporate_action_lifecycle", "carry_accrual"],
    },
    {
        "txn_code": "DIVIDEND",
        "name": "Equity Dividend",
        "mv_effect": "Stock/option MV reflects ex-dividend price drop",
        "cash_effect": "Cash/receivable increases by net dividend amount",
        "double_counting_guard": "Align ex-date vs pay-date receivable so dividend is counted once across total return",
        "relevant_drivers": ["corporate_action_lifecycle", "carry_accrual", "price_spot_delta"],
    },
    {
        "txn_code": "REDEMPTION_MATURITY",
        "name": "Maturity / Full Redemption / Call",
        "mv_effect": "Instrument MV drops to 0 after pull-to-par",
        "cash_effect": "Cash increases by principal redemption + final coupon",
        "double_counting_guard": "Do not attribute redemption loss separately if position factor already went to 0",
        "relevant_drivers": ["corporate_action_lifecycle", "theta_time_decay", "carry_accrual"],
    },
    {
        "txn_code": "AMORTIZATION_PREPAY",
        "name": "Amortization / MBS Prepayment",
        "mv_effect": "Remaining MV scales by new pool factor (factor_t / factor_t_minus_1)",
        "cash_effect": "Cash increases by principal paydown received",
        "double_counting_guard": "Never classify pool-factor principal paydown as clean-price loss",
        "relevant_drivers": ["corporate_action_lifecycle", "ir_dv01", "gamma_convexity"],
    },
    {
        "txn_code": "EXERCISE_ASSIGNMENT",
        "name": "Option Exercise / Assignment",
        "mv_effect": "Option MV extinguishes; underlying position created/removed at strike",
        "cash_effect": "Cash settles intrinsic value (cash-settled) or strike notional (physically settled)",
        "double_counting_guard": "Net option extinguishment against underlying booking difference from strike",
        "relevant_drivers": ["corporate_action_lifecycle", "price_spot_delta", "vol_vega"],
    },
    {
        "txn_code": "EXPIRY",
        "name": "Option / Future Expiry",
        "mv_effect": "Derivative MV settles to final intrinsic payoff (or 0 if OTM)",
        "cash_effect": "Cash settles final payoff / variation margin",
        "double_counting_guard": "Ensure final VM sweep is not double-counted with MTM settlement",
        "relevant_drivers": ["corporate_action_lifecycle", "theta_time_decay", "margin_collateral"],
    },
    {
        "txn_code": "REPO_OPEN_CLOSE",
        "name": "Repo / Reverse Repo Open or Close",
        "mv_effect": "Financing accrual moves linearly over ACT/360 (USD/EUR) or ACT/365F (GBP/JPY)",
        "cash_effect": "Cash leg exchanged against collateral leg at haircut",
        "double_counting_guard": "Separate collateral bond market move from repo financing interest",
        "relevant_drivers": ["carry_accrual", "margin_collateral", "ir_dv01"],
    },
    {
        "txn_code": "MARGIN_CALL_VM",
        "name": "Variation / Initial Margin Settlement",
        "mv_effect": "Cleared derivative/future MV resets toward 0 as VM settles",
        "cash_effect": "Cash collateral balance changes by VM paid/received",
        "double_counting_guard": "Reconcile VM cash movement directly against daily MTM change — never add both as P&L",
        "relevant_drivers": ["margin_collateral", "price_spot_delta", "ir_dv01"],
    },
    {
        "txn_code": "RATE_RESET_FIXING",
        "name": "Floating Rate Reset / Fixing",
        "mv_effect": "Next-period coupon locks at new benchmark fixing (SOFR/ESTR/SONIA/TONA)",
        "cash_effect": "No cash on reset date; future cashflow updates",
        "double_counting_guard": "Apply fixing change only once via front-stub discount curve / carry",
        "relevant_drivers": ["corporate_action_lifecycle", "ir_dv01", "carry_accrual"],
    },
    {
        "txn_code": "FX_SETTLEMENT",
        "name": "FX Spot / Forward Settlement",
        "mv_effect": "Settling FX legs roll off; residual local-currency cash revalues at EOD spot",
        "cash_effect": "Reciprocal currency cash legs move simultaneously",
        "double_counting_guard": "Separate FX translation on existing MV from FX forward-point carry",
        "relevant_drivers": ["fx_translation", "carry_accrual", "ir_dv01"],
    },
    {
        "txn_code": "CREDIT_EVENT",
        "name": "Credit Event / Restructuring / Default",
        "mv_effect": "Bond/CDS jumps to recovery value (JTD)",
        "cash_effect": "Auction settlement cashflow on settlement date",
        "double_counting_guard": "Do not apply continuous CS01 move on top of full Jump-to-Default move",
        "relevant_drivers": ["credit_cs01", "corporate_action_lifecycle", "xva_adjustment"],
    },
    {
        "txn_code": "NOVATION_UNWIND",
        "name": "Trade Unwind / Novation / Compression",
        "mv_effect": "Terminated derivative MV moves to 0",
        "cash_effect": "Upfront termination fee exchanged",
        "double_counting_guard": "Match termination fee against T-1 MV + XVA release",
        "relevant_drivers": ["corporate_action_lifecycle", "xva_adjustment", "ir_dv01"],
    },
]


# ============================================================================
# Canonical Desk / Book Position Code Routing Table (US / EMEA / APAC)
# ============================================================================

POSITION_CODES: List[Dict[str, Any]] = [
    {"code_prefix": "FI_UST", "name": "US Treasury Cash", "asset_class": "fixed_income", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/ACT"},
    {"code_prefix": "FI_CORP", "name": "Corporate Bond", "asset_class": "fixed_income", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "30/360"},
    {"code_prefix": "FI_MBS", "name": "Agency MBS / ABS", "asset_class": "fixed_income", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "30/360"},
    {"code_prefix": "FI_GILT", "name": "UK Gilt", "asset_class": "fixed_income", "jurisdiction": "EMEA", "default_rate": "SONIA", "default_day_count": "ACT/ACT"},
    {"code_prefix": "FI_BUND", "name": "Euro Sovereign Bond", "asset_class": "fixed_income", "jurisdiction": "EMEA", "default_rate": "ESTR", "default_day_count": "ACT/ACT"},
    {"code_prefix": "FI_JGB", "name": "Japan Government Bond", "asset_class": "fixed_income", "jurisdiction": "APAC", "default_rate": "TONA", "default_day_count": "ACT/365F"},
    {"code_prefix": "EQ_CASH", "name": "Cash Equities / ETF", "asset_class": "equity", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "EQ_EMEA", "name": "EMEA Cash Equities", "asset_class": "equity", "jurisdiction": "EMEA", "default_rate": "ESTR", "default_day_count": "ACT/360"},
    {"code_prefix": "EQ_APAC", "name": "APAC Cash Equities", "asset_class": "equity", "jurisdiction": "APAC", "default_rate": "TONA", "default_day_count": "ACT/365F"},
    {"code_prefix": "OPT_EQ", "name": "Equity / Index Option", "asset_class": "options", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/365F"},
    {"code_prefix": "OPT_FX", "name": "FX Option", "asset_class": "options", "jurisdiction": "GLOBAL", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "FUT_BOND", "name": "Bond / Treasury Future", "asset_class": "futures_forwards", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "FUT_CMD", "name": "Commodity Future / Forward", "asset_class": "futures_forwards", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "CMD_SWAP", "name": "Commodity Swap / Physical", "asset_class": "commodities", "jurisdiction": "GLOBAL", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "DER_IRS", "name": "Interest Rate / OIS Swap", "asset_class": "rates_derivatives", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "DER_XCCY", "name": "Cross-Currency Swap", "asset_class": "rates_derivatives", "jurisdiction": "GLOBAL", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "DER_CDS", "name": "Credit Default Swap / Index", "asset_class": "credit_derivatives", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "CASH_REPO", "name": "Repo / Reverse Repo / Cash", "asset_class": "cash_fx", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
    {"code_prefix": "LOAN_TL", "name": "Term Loan / Revolver", "asset_class": "loans", "jurisdiction": "US", "default_rate": "SOFR", "default_day_count": "ACT/360"},
]


def _make_rel_id(rtype: str, src: str, tgt: str) -> str:
    return "REL-" + hashlib.sha1(f"{rtype}:{src}:{tgt}".encode("utf-8")).hexdigest()[:12]


def _cypher_escape(val: Any) -> str:
    return str(val).replace("\\", "\\\\").replace("'", "\\'").replace("\n", " ").replace("\r", " ")


def build_okf_v2_graph(kb_dir: Path, out_dir: Path) -> Dict[str, Any]:
    ontology = load_mas_ontology()
    entities_path = kb_dir / "entities.jsonl"
    relations_path = kb_dir / "relations.jsonl"

    nodes_dir = out_dir / "nodes"
    edges_dir = out_dir / "edges"
    shards_ac_dir = out_dir / "shards" / "asset_class"
    shards_txn_dir = out_dir / "shards" / "txn_type"
    shards_pc_dir = out_dir / "shards" / "position_code"
    indexes_dir = out_dir / "indexes"

    for d in (nodes_dir, edges_dir, shards_ac_dir, shards_txn_dir, shards_pc_dir, indexes_dir):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Load & deduplicate existing entities
    nodes_by_id: Dict[str, Dict[str, Any]] = {}
    dropped_unknown_nodes = 0
    duplicate_nodes = 0

    with open(entities_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            e = json.loads(line)
            if e.get("type") not in VALID_ENTITY_TYPES:
                dropped_unknown_nodes += 1
                continue
            eid = e["id"]
            if eid in nodes_by_id:
                duplicate_nodes += 1
                continue
            nodes_by_id[eid] = e

    # Lookup helpers
    ac_id_by_key: Dict[str, str] = {}
    drv_by_key: Dict[str, Dict[str, Any]] = {}
    rr_by_jur: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for e in nodes_by_id.values():
        props = e.get("properties", {})
        if e["type"] == "AssetClass":
            key = props.get("asset_class_key") or e["name"].lower()
            ac_id_by_key[key] = e["id"]
        elif e["type"] == "ValuationDriver":
            key = props.get("driver_key") or e["name"].lower()
            drv_by_key[key] = e
        elif e["type"] == "ReferenceRate":
            jur = props.get("jurisdiction", "GLOBAL")
            rr_by_jur[jur].append({
                "name": e["name"],
                "currency": props.get("currency"),
                "type": props.get("rate_type"),
                "day_count": props.get("day_count"),
            })

    # 2. Seed TransactionType & PositionCode canonical nodes + edges
    extra_edges: List[Dict[str, Any]] = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for txn in TRANSACTION_TYPES:
        tid = f"TXNTYPE-{txn['txn_code']}"
        nodes_by_id[tid] = {
            "id": tid,
            "type": "TransactionType",
            "name": txn["name"],
            "properties": dict(txn),
            "sources": ["okf_v2_mas_rules"],
            "created_at": now_iso,
        }
        for d_key in txn["relevant_drivers"]:
            drv_ent = drv_by_key.get(d_key)
            if drv_ent:
                extra_edges.append({
                    "id": _make_rel_id("APPLIES_TO_TXN_TYPE", drv_ent["id"], tid),
                    "type": "APPLIES_TO_TXN_TYPE",
                    "source_id": drv_ent["id"],
                    "target_id": tid,
                    "properties": {"txn_code": txn["txn_code"]},
                    "sources": ["okf_v2_mas_rules"],
                })

    for pc in POSITION_CODES:
        pid = f"POSCODE-{pc['code_prefix']}"
        ac_key = pc["asset_class"]
        ac_spec = ontology.get("asset_classes", {}).get(ac_key, {})
        enriched_pc = dict(pc)
        enriched_pc["primary_drivers"] = ac_spec.get("primary_drivers", [])
        nodes_by_id[pid] = {
            "id": pid,
            "type": "PositionCode",
            "name": pc["name"],
            "properties": enriched_pc,
            "sources": ["okf_v2_mas_rules"],
            "created_at": now_iso,
        }
        if ac_key in ac_id_by_key:
            extra_edges.append({
                "id": _make_rel_id("MAPS_POSITION_CODE", pid, ac_id_by_key[ac_key]),
                "type": "MAPS_POSITION_CODE",
                "source_id": pid,
                "target_id": ac_id_by_key[ac_key],
                "properties": {"code_prefix": pc["code_prefix"]},
                "sources": ["okf_v2_mas_rules"],
            })

    # 3. Load, validate, repair mismatched EvidenceDocument links, and deduplicate relations
    # Build EvidenceDocument name -> id map and track max suffix to allocate clean IDs if needed
    evdoc_id_by_name: Dict[str, str] = {}
    max_evdoc_num = 0
    for eid, ent in nodes_by_id.items():
        if ent["type"] == "EvidenceDocument":
            evdoc_id_by_name[ent["name"].strip().lower()] = eid
            parts = eid.rsplit("-", 1)
            if len(parts) == 2 and parts[1].isdigit():
                max_evdoc_num = max(max_evdoc_num, int(parts[1]))

    def _get_or_create_evdoc(source_name: str) -> str:
        nonlocal max_evdoc_num
        key = source_name.strip().lower()
        if key in evdoc_id_by_name:
            return evdoc_id_by_name[key]
        max_evdoc_num += 1
        new_id = f"EVIDENCEDOCUMENT-{max_evdoc_num:04d}"
        nodes_by_id[new_id] = {
            "id": new_id,
            "type": "EvidenceDocument",
            "name": source_name,
            "properties": {
                "title": source_name,
                "publisher": "C:\\mas",
                "format": Path(source_name).suffix.lstrip(".").lower() or "document",
                "jurisdiction": "GLOBAL",
            },
            "sources": [source_name],
            "created_at": now_iso,
        }
        evdoc_id_by_name[key] = new_id
        return new_id

    edges_by_id: Dict[str, Dict[str, Any]] = {}
    dropped_unknown_edges = 0
    dropped_dangling_edges = 0
    duplicate_edges = 0
    repaired_evidence_links = 0

    def _ingest_edge(r: Dict[str, Any]) -> None:
        nonlocal dropped_unknown_edges, dropped_dangling_edges, duplicate_edges, repaired_evidence_links
        rtype = r.get("type")
        if rtype not in VALID_RELATION_TYPES:
            dropped_unknown_edges += 1
            return
        src = r.get("source_id")
        tgt = r.get("target_id")

        # Repair legacy counter-collision mismatches on ValuationDriver SUPPORTED_BY edges
        if rtype == "SUPPORTED_BY" and src in nodes_by_id and nodes_by_id[src]["type"] == "ValuationDriver":
            rel_sources = r.get("sources") or []
            if rel_sources:
                expected_src = rel_sources[0]
                tgt_node = nodes_by_id.get(tgt)
                if tgt_node is None or tgt_node["name"].strip().lower() != expected_src.strip().lower():
                    tgt = _get_or_create_evdoc(expected_src)
                    r = dict(r)
                    r["target_id"] = tgt
                    r["id"] = _make_rel_id(rtype, src, tgt) + "-" + hashlib.sha1(expected_src.encode("utf-8")).hexdigest()[:4]
                    repaired_evidence_links += 1

        if src not in nodes_by_id or tgt not in nodes_by_id:
            dropped_dangling_edges += 1
            return
        rid = r.get("id") or _make_rel_id(rtype, src, tgt)
        if rid in edges_by_id:
            # Merge mention counts when repairing/deduplicating ValuationDriver SUPPORTED_BY edges
            if rtype == "SUPPORTED_BY":
                prev_m = int(edges_by_id[rid].get("properties", {}).get("mentions", 0))
                new_m = int(r.get("properties", {}).get("mentions", 0))
                if new_m > prev_m:
                    edges_by_id[rid]["properties"]["mentions"] = new_m
            duplicate_edges += 1
            return
        edges_by_id[rid] = r

    with open(relations_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            _ingest_edge(json.loads(line))

    for r in extra_edges:
        _ingest_edge(r)

    # 4. Write canonical OKF v2.0 JSONL files
    nodes_out = nodes_dir / "nodes.jsonl"
    edges_out = edges_dir / "edges.jsonl"
    with open(nodes_out, "w", encoding="utf-8") as f:
        for n in nodes_by_id.values():
            f.write(json.dumps(n, ensure_ascii=False) + "\n")
    with open(edges_out, "w", encoding="utf-8") as f:
        for e in edges_by_id.values():
            f.write(json.dumps(e, ensure_ascii=False) + "\n")

    # 5. Build adjacency summaries for L1 shards
    driver_evidence: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    instruments_by_ac: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    for rel in edges_by_id.values():
        if rel["type"] == "SUPPORTED_BY":
            src_node = nodes_by_id.get(rel["source_id"])
            tgt_node = nodes_by_id.get(rel["target_id"])
            if src_node and src_node["type"] == "ValuationDriver" and tgt_node:
                d_key = src_node.get("properties", {}).get("driver_key", src_node["name"])
                driver_evidence[d_key].append({
                    "source": tgt_node["name"],
                    "mentions": int(rel.get("properties", {}).get("mentions", 1)),
                })
        elif rel["type"] == "BELONGS_TO_ASSET_CLASS":
            inst = nodes_by_id.get(rel["source_id"])
            ac = nodes_by_id.get(rel["target_id"])
            if inst and ac:
                ac_key = ac.get("properties", {}).get("asset_class_key", ac["name"].lower())
                instruments_by_ac[ac_key].append({
                    "id": inst["id"],
                    "name": inst["name"],
                    "type": inst.get("properties", {}).get("instrument_type", ""),
                })

    for d_key in driver_evidence:
        driver_evidence[d_key].sort(key=lambda x: x["mentions"], reverse=True)

    # 6. Write L1 shards + compute exact token estimates
    manifest_shards: Dict[str, Dict[str, Dict[str, Any]]] = {
        "asset_class": {},
        "txn_type": {},
        "position_code": {},
    }

    for ac_key, spec in ontology.get("asset_classes", {}).items():
        prim_drivers = spec.get("primary_drivers", [])
        formulas = {}
        ev_sum = {}
        drv_details = {}
        for dk in prim_drivers:
            de = drv_by_key.get(dk)
            if de:
                p = de.get("properties", {})
                formulas[dk] = p.get("formula", "")
                drv_details[dk] = {
                    "label": de["name"],
                    "formula": p.get("formula", ""),
                    "sign_convention": p.get("sign_convention", ""),
                    "inputs": p.get("inputs", []),
                }
            ev_sum[dk] = driver_evidence.get(dk, [])[:3]

        # Dedup instruments list
        seen_i = set()
        top_insts = []
        for item in instruments_by_ac.get(ac_key, []):
            if item["id"] not in seen_i:
                seen_i.add(item["id"])
                top_insts.append(item)

        shard = {
            "asset_class": ac_key,
            "label": spec.get("label", ac_key),
            "domain": spec.get("domain", "mas"),
            "description": spec.get("description", ""),
            "primary_drivers": prim_drivers,
            "driver_formulas": formulas,
            "driver_details": drv_details,
            "reference_rates": rr_by_jur,
            "top_instruments": top_insts[:25],
            "evidence_summary": ev_sum,
        }
        sp = shards_ac_dir / f"{ac_key}.json"
        sp.write_text(json.dumps(shard, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest_shards["asset_class"][ac_key] = {
            "path": f"shards/asset_class/{ac_key}.json",
            "bytes": sp.stat().st_size,
            "est_tokens_full": estimate_tokens(shard),
            "est_tokens_compact": estimate_tokens({
                k: shard[k] for k in ("asset_class", "label", "domain", "primary_drivers", "driver_formulas")
            }),
        }

    for txn in TRANSACTION_TYPES:
        code = txn["txn_code"]
        sp = shards_txn_dir / f"{code}.json"
        sp.write_text(json.dumps(txn, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest_shards["txn_type"][code] = {
            "path": f"shards/txn_type/{code}.json",
            "bytes": sp.stat().st_size,
            "est_tokens": estimate_tokens(txn),
        }

    for pc in POSITION_CODES:
        code = pc["code_prefix"]
        ac_key = pc["asset_class"]
        ac_spec = ontology.get("asset_classes", {}).get(ac_key, {})
        prim_drivers = ac_spec.get("primary_drivers", [])
        shard = dict(pc)
        shard["expected_drivers"] = prim_drivers
        shard["driver_formulas"] = {
            dk: drv_by_key[dk]["properties"].get("formula", "")
            for dk in prim_drivers if dk in drv_by_key
        }
        sp = shards_pc_dir / f"{code}.json"
        sp.write_text(json.dumps(shard, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest_shards["position_code"][code] = {
            "path": f"shards/position_code/{code}.json",
            "bytes": sp.stat().st_size,
            "est_tokens": estimate_tokens(shard),
        }

    # 7. Build SQLite + FTS5 local query index
    sqlite_path = indexes_dir / "okf_graph.sqlite"
    if sqlite_path.exists():
        sqlite_path.unlink()

    conn = sqlite3.connect(str(sqlite_path))
    cur = conn.cursor()
    cur.executescript("""
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = NORMAL;

        CREATE TABLE nodes (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            name TEXT NOT NULL,
            asset_class TEXT,
            jurisdiction TEXT,
            properties_json TEXT NOT NULL,
            sources_json TEXT NOT NULL
        );

        CREATE INDEX idx_nodes_type ON nodes(type);
        CREATE INDEX idx_nodes_name_lower ON nodes(lower(name));
        CREATE INDEX idx_nodes_ac ON nodes(asset_class);
        CREATE INDEX idx_nodes_jur ON nodes(jurisdiction);

        CREATE VIRTUAL TABLE nodes_fts USING fts5(
            name,
            type,
            content_text,
            content='',
            tokenize='unicode61'
        );

        CREATE TABLE edges (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            target_id TEXT NOT NULL,
            properties_json TEXT NOT NULL,
            sources_json TEXT NOT NULL
        );

        CREATE INDEX idx_edges_src_type ON edges(source_id, type);
        CREATE INDEX idx_edges_tgt_type ON edges(target_id, type);
        CREATE INDEX idx_edges_type ON edges(type);
    """)

    node_rows = []
    fts_rows = []
    for rowid, n in enumerate(nodes_by_id.values(), start=1):
        props = n.get("properties", {})
        ac = props.get("asset_class") or props.get("asset_class_key")
        jur = props.get("jurisdiction") or props.get("region")
        node_rows.append((
            n["id"], n["type"], n["name"], ac, jur,
            json.dumps(props, ensure_ascii=False, separators=(",", ":")),
            json.dumps(n.get("sources", []), ensure_ascii=False, separators=(",", ":")),
        ))
        content_bits = [
            str(props.get("definition", "")),
            str(props.get("formula", "")),
            str(props.get("description", "")),
            str(props.get("instrument_type", "")),
        ]
        fts_rows.append((rowid, n["name"], n["type"], " ".join(b for b in content_bits if b)))

    cur.executemany("INSERT INTO nodes VALUES (?, ?, ?, ?, ?, ?, ?)", node_rows)
    cur.executemany("INSERT INTO nodes_fts(rowid, name, type, content_text) VALUES (?, ?, ?, ?)", fts_rows)

    edge_rows = [
        (
            r["id"], r["type"], r["source_id"], r["target_id"],
            json.dumps(r.get("properties", {}), ensure_ascii=False, separators=(",", ":")),
            json.dumps(r.get("sources", []), ensure_ascii=False, separators=(",", ":")),
        )
        for r in edges_by_id.values()
    ]
    cur.executemany("INSERT INTO edges VALUES (?, ?, ?, ?, ?, ?)", edge_rows)
    conn.commit()
    conn.close()

    # 8. Export Neo4j Cypher (OKF v2.0)
    cypher_path = out_dir / "neo4j_mas_v2.cypher"
    _write_neo4j_cypher(nodes_by_id, edges_by_id, cypher_path)

    # 9. Compute deterministic build_hash, write L1 hot RAM bundle + L0 manifest + validation report
    hash_seed = f"{len(nodes_by_id)}|{len(edges_by_id)}|{repaired_evidence_links}|{sorted(nodes_by_id.keys())[:50]}"
    build_hash = hashlib.sha256(hash_seed.encode("utf-8")).hexdigest()[:16]

    # Single compact hot-RAM bundle (~5 KB) eliminating per-transaction disk I/O
    hot_ac = {}
    for ac_key, spec in ontology.get("asset_classes", {}).items():
        prim_drivers = spec.get("primary_drivers", [])
        hot_ac[ac_key] = {
            "asset_class": ac_key,
            "domain": spec.get("domain", "mas"),
            "driver_formulas": {
                dk: drv_by_key[dk]["properties"].get("formula", "")
                for dk in prim_drivers if dk in drv_by_key
            },
        }
    hot_tx = {t["txn_code"]: t for t in TRANSACTION_TYPES}
    hot_pc = {pc["code_prefix"]: pc for pc in POSITION_CODES}
    hot_rr = {}
    for e in nodes_by_id.values():
        if e["type"] == "ReferenceRate":
            p = e.get("properties", {})
            hot_rr[e["name"].upper()] = {
                "name": e["name"],
                "ccy": p.get("currency"),
                "jur": p.get("jurisdiction"),
                "dc": p.get("day_count"),
            }
    hot_index_path = out_dir / "shards" / "_index_compact.json"
    hot_bundle = {
        "build_hash": build_hash,
        "asset_classes": hot_ac,
        "txn_types": hot_tx,
        "position_codes": hot_pc,
        "reference_rates": hot_rr,
    }
    hot_index_path.write_text(
        json.dumps(hot_bundle, separators=(",", ":"), ensure_ascii=False), encoding="utf-8"
    )

    node_type_counts = Counter(n["type"] for n in nodes_by_id.values())
    edge_type_counts = Counter(r["type"] for r in edges_by_id.values())

    manifest = {
        "format": "Open Knowledge Format (OKF)",
        "schema_version": "2.1",
        "domain": "multi_asset_class",
        "build_hash": build_hash,
        "built_at": now_iso,
        "totals": {
            "nodes": len(nodes_by_id),
            "edges": len(edges_by_id),
            "asset_classes": len(manifest_shards["asset_class"]),
            "txn_types": len(manifest_shards["txn_type"]),
            "position_codes": len(manifest_shards["position_code"]),
        },
        "jurisdictions": list(ontology.get("jurisdictions", {}).keys()),
        "paths": {
            "hot_index": "shards/_index_compact.json",
            "nodes": "nodes/nodes.jsonl",
            "edges": "edges/edges.jsonl",
            "sqlite_index": "indexes/okf_graph.sqlite",
            "neo4j_cypher": "neo4j_mas_v2.cypher",
            "validation_report": "validation_report.json",
        },
        "shards": manifest_shards,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    validation = {
        "schema_version": "2.1",
        "build_hash": build_hash,
        "validated_at": now_iso,
        "valid_nodes": len(nodes_by_id),
        "valid_edges": len(edges_by_id),
        "repaired_evidence_links": repaired_evidence_links,
        "dropped_unknown_nodes": dropped_unknown_nodes,
        "duplicate_nodes_removed": duplicate_nodes,
        "dropped_unknown_edges": dropped_unknown_edges,
        "dropped_dangling_edges": dropped_dangling_edges,
        "duplicate_edges_removed": duplicate_edges,
        "hot_index_bytes": hot_index_path.stat().st_size,
        "sqlite_size_bytes": sqlite_path.stat().st_size,
        "manifest_est_tokens": estimate_tokens(manifest),
        "node_types": dict(sorted(node_type_counts.items())),
        "edge_types": dict(sorted(edge_type_counts.items())),
        "integrity_status": "PASS" if (dropped_unknown_nodes == 0 and dropped_unknown_edges == 0) else "WARN",
    }
    (out_dir / "validation_report.json").write_text(
        json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print("=" * 70)
    print("OKF v2.1 MAS KNOWLEDGE GRAPH BUILD COMPLETE")
    print(f"Build hash              : {build_hash}")
    print(f"Output directory        : {out_dir}")
    print(f"Valid nodes             : {len(nodes_by_id):,} (dups={duplicate_nodes}, unknown={dropped_unknown_nodes})")
    print(f"Valid edges             : {len(edges_by_id):,} (repaired={repaired_evidence_links}, dangling={dropped_dangling_edges}, dups={duplicate_edges})")
    print(f"Hot RAM index size      : {hot_index_path.stat().st_size:,} bytes")
    print(f"SQLite index size       : {sqlite_path.stat().st_size:,} bytes")
    print(f"Integrity status        : {validation['integrity_status']}")
    print("=" * 70)
    return validation


def _write_neo4j_cypher(nodes: Dict[str, Dict], edges: Dict[str, Dict], out_path: Path) -> None:
    lines: List[str] = [
        "// Neo4j import — OKF v2.0 Global Multi-Asset Class (MAS) Knowledge Graph",
        "// Execute in Neo4j Browser or cypher-shell",
        "",
    ]
    for etype in sorted({n["type"] for n in nodes.values()}):
        lines.append(
            f"CREATE CONSTRAINT {etype}_id IF NOT EXISTS FOR (n:{etype}) REQUIRE n.id IS UNIQUE;"
        )
    lines.append("")
    for n in nodes.values():
        props = n.get("properties", {})
        sets = [f"n.name = '{_cypher_escape(n['name'])}'"]
        for k, v in props.items():
            if v is None or isinstance(v, (dict, list)):
                continue
            val_s = _cypher_escape(v)[:500]
            sets.append(f"n.{k} = '{val_s}'")
        lines.append(
            f"MERGE (n:{n['type']} {{id: '{_cypher_escape(n['id'])}'}}) SET {', '.join(sets)};"
        )
    lines.append("")
    for r in edges.values():
        src = _cypher_escape(r["source_id"])
        tgt = _cypher_escape(r["target_id"])
        rid = _cypher_escape(r["id"])
        lines.append(
            f"MATCH (a {{id: '{src}'}}), (b {{id: '{tgt}'}}) "
            f"MERGE (a)-[r:{r['type']} {{id: '{rid}'}}]->(b);"
        )
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Build OKF v2.0 MAS Knowledge Graph")
    ap.add_argument("--kb-dir", type=Path, default=Path("C:/mas/global-fixed-income-kb/kb"))
    ap.add_argument("--out-dir", type=Path, default=Path("C:/mas/global-fixed-income-kb/graph/okf_v2"))
    args = ap.parse_args()
    build_okf_v2_graph(args.kb_dir, args.out_dir)
