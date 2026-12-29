# OKF v2.1 MAS Knowledge Graph — Skill & MCP Integration Guide

**Never load `nodes/nodes.jsonl` (735k tokens) or `edges/edges.jsonl` (1.01M tokens) into an agent context.**
Use `OKFGraphStore` for partial, indexed, cached, and zero-token-triaged access:

## 4-Level Progressive Disclosure

1. **L0 Router (`store.get_manifest(compact=True)`) — ~178 tokens**
   Lists available `asset_classes`, `txn_types`, `position_codes`, `jurisdictions`, and `build_hash`.
2. **L1 Hot RAM Bundle (`shards/_index_compact.json`, 14.9 KB) — ~0.08 ms, zero disk I/O**
   Supports `detail="ultra" | "compact" | "standard" | "full"` and `fields=[...]`:
   - `store.get_asset_class_pack("options", detail="ultra")` — **~153 tokens**
   - `store.get_txn_type_pack("COUPON_PAYMENT", detail="ultra")` — **~51 tokens**
   - `store.get_position_code_pack("FI_UST_10Y_2036", detail="ultra")` — **~18 tokens** (longest prefix match)
3. **Zero-Token Pre-Triage + Normalized Batching (Recommended for Prod)**
   ```python
   tri = store.triage_and_resolve_batch(positions, tolerance_pct=0.01, detail="ultra")
   # Clean positions are confirmed in Python with 0 LLM tokens!
   # Only tri["exceptions"] + tri["rule_packs"] (shared `refs` dict) go to the LLM.
   ```
   Or for lookup-only batching:
   ```python
   batch = store.batch_resolve_positions(positions, detail="ultra")
   # Shared packs appear ONCE in batch["refs"]["ac" | "tx" | "rr"]
   ```
4. **L2 Deep Lookup (only when investigating a break/residual)**
   - `store.get_driver_evidence("ir_dv01", top_k=3)` — single SQL JOIN
   - `store.search_nodes("convexity", limit=5)` — SQLite FTS5 (~1 ms)
   - `store.get_neighbors(node_id, edge_type="SUPPORTED_BY", direction="out")` — single SQL JOIN (~0.4 ms)

## Rebuild (Auto-Invalidates Cache via `build_hash`)

```powershell
.\.venv\Scripts\python.exe build_okf_kg.py --kb-dir kb --out-dir graph\okf_v2
```
