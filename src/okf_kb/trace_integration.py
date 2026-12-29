"""FINRA TRACE Data Integration Template.

Integrates FINRA TRACE (Trade Reporting and Compliance Engine) fixed-income
trade data into the OKF knowledge base as MarketPrice, Spread, and Transaction
entities.

Requires FINRA Gateway login at https://ews.finra.org/auth/logon

Per blueprint Section 5.2 (US sources): FINRA provides TRACE corporate and
agency bond data, structured-product data, and specifications.

Usage:
    python trace_integration.py --api-key <your-finra-api-key> --output-dir kb
"""

from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional
import time


class TRACEClient:
    """Client for FINRA TRACE fixed-income data.

    NOTE: This is a template. Actual API endpoints and authentication
    depend on your FINRA subscription level. Replace the placeholder
    methods with real API calls once you have FINRA Gateway credentials.
    """

    def __init__(self, api_key: Optional[str] = None,
                 base_url: str = "https://gateway.finra.org"):
        self.api_key = api_key
        self.base_url = base_url
        self.session = None  # Will be set after authentication

    def authenticate(self) -> bool:
        """Authenticate with FINRA Gateway.

        Requires FINRA EWS login credentials. Returns True on success.
        """
        if not self.api_key:
            print("WARNING: No FINRA API key provided. Running in demo mode.")
            print("  To get real data:")
            print("  1. Register at https://ews.finra.org/auth/logon")
            print("  2. Obtain API key from FINRA Gateway")
            print("  3. Pass --api-key to this script")
            return False
        # Placeholder: implement actual FINRA authentication here
        print("Authenticating with FINRA Gateway...")
        return True

    def get_bond_trade_activity(self, cusip: Optional[str] = None,
                                trade_date: Optional[str] = None,
                                limit: int = 1000) -> List[Dict]:
        """Retrieve TRACE bond trade activity.

        Returns list of trade records with:
        - trc_symbol, cusip, trade_date, trade_time, price, yield,
          volume, side (buy/sell), venue, reported_flag
        """
        # Placeholder: replace with actual FINRA API call
        print(f"  Fetching TRACE trade activity (cusip={cusip}, date={trade_date})...")
        return []

    def get_bond_market_data(self, cusip: Optional[str] = None) -> List[Dict]:
        """Retrieve TRACE bond market data (end-of-day prices, spreads)."""
        print(f"  Fetching TRACE market data (cusip={cusip})...")
        return []

    def get_structured_product_data(self, product_type: str = "ABS") -> List[Dict]:
        """Retrieve TRACE structured product data (ABS, CMO, MBS, TBA)."""
        print(f"  Fetching TRACE structured product data (type={product_type})...")
        return []


class TRACEToOKF:
    """Converts FINRA TRACE data to OKF entities and relations."""

    def __init__(self):
        self.entities: List[Dict] = []
        self.relations: List[Dict] = []
        self._entity_counter = 0
        self._relation_counter = 0

    def _next_id(self, prefix: str) -> str:
        self._entity_counter += 1
        return f"{prefix}-{self._entity_counter:06d}"

    def _next_rel_id(self, source: str, target: str, rtype: str) -> str:
        self._relation_counter += 1
        raw = f"{rtype}:{source}:{target}:{self._relation_counter}"
        return "REL-" + hashlib.sha1(raw.encode()).hexdigest()[:12]

    def convert_trade_to_transaction(self, trade: Dict) -> Dict:
        """Convert a TRACE trade record to a Transaction entity."""
        txn_id = self._next_id("TRANSACTION")
        entity = {
            "id": txn_id,
            "type": "Transaction",
            "name": f"TRACE Trade — {trade.get('cusip', 'UNKNOWN')} — {trade.get('trade_date', 'UNKNOWN')}",
            "properties": {
                "trade_date": trade.get("trade_date", ""),
                "settlement_date": trade.get("settlement_date", ""),
                "side": trade.get("side", "").lower(),
                "quantity": trade.get("volume", 0),
                "cash": trade.get("price", 0) * trade.get("volume", 0) / 100.0,
                "price": trade.get("price"),
                "status": "settled" if trade.get("reported_flag") else "pending",
                "venue": "TRACE",
                "cusip": trade.get("cusip", ""),
                "trc_symbol": trade.get("trc_symbol", ""),
            },
            "sources": ["FINRA TRACE"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.entities.append(entity)
        return entity

    def convert_price_to_market_price(self, price_data: Dict) -> Dict:
        """Convert TRACE price data to MarketPrice entity."""
        price_id = self._next_id("MARKETPRICE")
        entity = {
            "id": price_id,
            "type": "MarketPrice",
            "name": f"TRACE Price — {price_data.get('cusip', 'UNKNOWN')} — {price_data.get('timestamp', 'UNKNOWN')}",
            "properties": {
                "price": price_data.get("price", 0),
                "timestamp": price_data.get("timestamp", ""),
                "source": "FINRA TRACE",
                "side": price_data.get("side", "mid"),
                "clean_dirty": price_data.get("clean_dirty", "clean"),
                "cusip": price_data.get("cusip", ""),
                "yield": price_data.get("yield"),
            },
            "sources": ["FINRA TRACE"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.entities.append(entity)
        return entity

    def convert_spread_to_spread_entity(self, spread_data: Dict) -> Dict:
        """Convert TRACE spread data to Spread entity."""
        spread_id = self._next_id("SPREAD")
        entity = {
            "id": spread_id,
            "type": "Spread",
            "name": f"TRACE Spread — {spread_data.get('cusip', 'UNKNOWN')} — {spread_data.get('benchmark', 'UNKNOWN')}",
            "properties": {
                "spread_type": spread_data.get("spread_type", "G-spread"),
                "benchmark": spread_data.get("benchmark", ""),
                "value": spread_data.get("value", 0),
                "units": "bp",
                "date": spread_data.get("date", ""),
                "cusip": spread_data.get("cusip", ""),
            },
            "sources": ["FINRA TRACE"],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.entities.append(entity)
        return entity

    def link_instrument_to_market(self, instrument_id: str,
                                  market_entity_id: str,
                                  relation_type: str = "HAS_SPREAD") -> Dict:
        """Create a relation between an instrument and a market entity."""
        rel_id = self._next_rel_id(instrument_id, market_entity_id, relation_type)
        relation = {
            "id": rel_id,
            "type": relation_type,
            "source_id": instrument_id,
            "target_id": market_entity_id,
            "properties": {},
            "sources": ["FINRA TRACE"],
        }
        self.relations.append(relation)
        return relation

    def export(self, entities_path: Path, relations_path: Path) -> None:
        """Export entities and relations to JSONL files."""
        with open(entities_path, "w", encoding="utf-8") as f:
            for e in self.entities:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")

        with open(relations_path, "w", encoding="utf-8") as f:
            for r in self.relations:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

        print(f"\nExported {len(self.entities)} entities and {len(self.relations)} relations")
        print(f"  Entities: {entities_path}")
        print(f"  Relations: {relations_path}")


# ============================================================================
# Example Usage
# ============================================================================

def example_usage():
    """Example of how to use the TRACE integration (demo mode)."""
    print("=" * 60)
    print("FINRA TRACE Integration — Example Usage")
    print("=" * 60)
    print()

    # Step 1: Create client (demo mode without API key)
    client = TRACEClient(api_key=None)
    client.authenticate()

    # Step 2: Create converter
    converter = TRACEToOKF()

    # Step 3: Example: Convert a sample trade
    sample_trade = {
        "cusip": "912828-6S-4",
        "trc_symbol": "UST10Y",
        "trade_date": "2026-12-19",
        "trade_time": "14:30:00",
        "price": 99.5,
        "yield": 4.25,
        "volume": 1000000,
        "side": "buy",
        "venue": "TRACE",
        "reported_flag": True,
    }

    txn = converter.convert_trade_to_transaction(sample_trade)
    print(f"Created Transaction: {txn['id']} — {txn['name']}")

    # Step 4: Example: Convert sample price
    sample_price = {
        "cusip": "912828-6S-4",
        "timestamp": "2026-12-19T16:00:00Z",
        "price": 99.48,
        "yield": 4.26,
        "side": "mid",
        "clean_dirty": "clean",
    }

    price = converter.convert_price_to_market_price(sample_price)
    print(f"Created MarketPrice: {price['id']} — {price['name']}")

    # Step 5: Link instrument to price
    instrument_id = "INSTR-TREASURY-10Y"
    converter.link_instrument_to_market(instrument_id, price["id"], "PRICED_USING")

    # Step 6: Export
    output_dir = Path("kb/trace_output")
    output_dir.mkdir(parents=True, exist_ok=True)
    converter.export(
        output_dir / "trace_entities.jsonl",
        output_dir / "trace_relations.jsonl",
    )

    print()
    print("To use with real FINRA data:")
    print("  1. Get FINRA Gateway credentials at https://ews.finra.org/auth/logon")
    print("  2. Replace the placeholder API calls in TRACEClient with real endpoints")
    print("  3. Run: python trace_integration.py --api-key YOUR_KEY --output-dir kb")
    print("  4. Merge output into KB: python merge_extracted.py --kb-dir kb")


if __name__ == "__main__":
    example_usage()
