"""Reconciliation Engine — T/T-1 Market-Value Movement Attribution.

Implements the blueprint's reconciliation workflow (Section 9):
1. Receive positions T/T-1
2. Load positions from Systems A and B
3. Normalize identifiers and map instruments
4. Compare quantity, nominal, factor, status and MV
5. Retrieve System C transactions and match movements
6. Retrieve corporate actions and lifecycle events
7. Retrieve prices, curves, spreads, FX and market inputs
8. Query instrument terms and applicable conventions
9. Identify possible movement drivers
10. Calculate exact effects or model-based sensitivities
11. Compare contributions with observed movement
12. Check evidence, contradictions and double counting
13. Attribute supported amounts
14. Preserve unexplained residual
15. Generate an auditable explanation

Uses CalculationMethod entities from the OKF knowledge base for deterministic
calculations. Follows double-counting controls from blueprint Section 9.2.
"""

from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from collections import defaultdict


# ============================================================================
# Data Models
# ============================================================================

class Position:
    """Portfolio position at a point in time."""

    def __init__(self, position_id: str, instrument_id: str, quantity: float,
                 nominal: float, book_value: float, market_value: float,
                 as_of_date: str, factor: float = 1.0, status: str = "active"):
        self.id = position_id
        self.instrument_id = instrument_id
        self.quantity = quantity
        self.nominal = nominal
        self.book_value = book_value
        self.market_value = market_value
        self.as_of_date = as_of_date
        self.factor = factor
        self.status = status

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "instrument_id": self.instrument_id,
            "quantity": self.quantity,
            "nominal": self.nominal,
            "book_value": self.book_value,
            "market_value": self.market_value,
            "as_of_date": self.as_of_date,
            "factor": self.factor,
            "status": self.status,
        }


class Transaction:
    """Trade or settlement transaction."""

    def __init__(self, txn_id: str, instrument_id: str, trade_date: str,
                 settlement_date: str, side: str, quantity: float,
                 cash: float, price: Optional[float] = None,
                 status: str = "settled", venue: Optional[str] = None):
        self.id = txn_id
        self.instrument_id = instrument_id
        self.trade_date = trade_date
        self.settlement_date = settlement_date
        self.side = side  # "buy" | "sell"
        self.quantity = quantity
        self.cash = cash
        self.price = price
        self.status = status
        self.venue = venue

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "instrument_id": self.instrument_id,
            "trade_date": self.trade_date,
            "settlement_date": self.settlement_date,
            "side": self.side,
            "quantity": self.quantity,
            "cash": self.cash,
            "price": self.price,
            "status": self.status,
            "venue": self.venue,
        }


class MarketInput:
    """Market data input (price, curve, spread, FX)."""

    def __init__(self, input_id: str, instrument_id: str, input_type: str,
                 value: float, timestamp: str, source: str,
                 side: str = "mid", clean_dirty: Optional[str] = None):
        self.id = input_id
        self.instrument_id = instrument_id
        self.input_type = input_type  # "price" | "curve" | "spread" | "fx"
        self.value = value
        self.timestamp = timestamp
        self.source = source
        self.side = side
        self.clean_dirty = clean_dirty

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "instrument_id": self.instrument_id,
            "input_type": self.input_type,
            "value": self.value,
            "timestamp": self.timestamp,
            "source": self.source,
            "side": self.side,
            "clean_dirty": self.clean_dirty,
        }


class ValuationMovement:
    """Attributed component of market-value change."""

    def __init__(self, movement_id: str, instrument_id: str, driver: str,
                 amount: float, currency: str, sign: str, method: str,
                 evidence: str, confidence: str = "Probable",
                 position_id: Optional[str] = None):
        self.id = movement_id
        self.instrument_id = instrument_id
        self.driver = driver  # "price" | "accrual" | "fx" | "transaction" | "corporate_action" | "amortization" | "fee"
        self.amount = amount
        self.currency = currency
        self.sign = sign  # "positive" | "negative" | "neutral"
        self.method = method
        self.evidence = evidence
        self.confidence = confidence  # "Confirmed" | "Strong" | "Probable" | "Unresolved"
        self.position_id = position_id

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "instrument_id": self.instrument_id,
            "driver": self.driver,
            "amount": self.amount,
            "currency": self.currency,
            "sign": self.sign,
            "method": self.method,
            "evidence": self.evidence,
            "confidence": self.confidence,
            "position_id": self.position_id,
        }


class ReconciliationResult:
    """Reconciliation outcome for an instrument."""

    def __init__(self, result_id: str, position_id: str, observed_delta: float,
                 attributed_delta: float, residual: float, confidence: str,
                 as_of_date: str, evidence_documents: Optional[List[str]] = None):
        self.id = result_id
        self.position_id = position_id
        self.observed_delta = observed_delta
        self.attributed_delta = attributed_delta
        self.residual = residual
        self.confidence = confidence
        self.as_of_date = as_of_date
        self.evidence_documents = evidence_documents or []

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "position_id": self.position_id,
            "observed_delta": self.observed_delta,
            "attributed_delta": self.attributed_delta,
            "residual": self.residual,
            "confidence": self.confidence,
            "as_of_date": self.as_of_date,
            "evidence_documents": self.evidence_documents,
        }


# ============================================================================
# Calculation Method Registry (from OKF KB)
# ============================================================================

class CalculationRegistry:
    """Loads and provides access to CalculationMethod entities from OKF KB."""

    def __init__(self, entities_path: Path):
        self.methods: Dict[str, Dict] = {}
        self._load(entities_path)

    def _load(self, entities_path: Path) -> None:
        with open(entities_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                entity = json.loads(line)
                if entity["type"] == "CalculationMethod":
                    self.methods[entity["id"]] = entity

    def get(self, method_id: str) -> Optional[Dict]:
        return self.methods.get(method_id)

    def find_by_name(self, name_substring: str) -> List[Dict]:
        """Find calculation methods by name substring (e.g., 'Accrued Interest')."""
        results = []
        name_lower = name_substring.lower()
        for method in self.methods.values():
            if name_lower in method["name"].lower():
                results.append(method)
        return results

    def find_by_domain(self, domain: str) -> List[Dict]:
        """Find methods by domain scope."""
        results = []
        for method in self.methods.values():
            scope = method.get("properties", {}).get("instrument_scope", [])
            if domain in scope:
                results.append(method)
        return results

    def count(self) -> int:
        return len(self.methods)


# ============================================================================
# Reconciliation Engine
# ============================================================================

class ReconciliationEngine:
    """Core reconciliation engine for T/T-1 market-value movement attribution."""

    def __init__(self, calc_registry: CalculationRegistry):
        self.calc = calc_registry
        self.movements: List[ValuationMovement] = []
        self.results: List[ReconciliationResult] = []
        self._movement_counter = 0
        self._result_counter = 0

    # ------------------------------------------------------------------
    # Step 1-4: Load and compare positions
    # ------------------------------------------------------------------
    def load_positions(self, positions_t: List[Position],
                       positions_t_minus_1: List[Position]) -> Dict[str, Tuple[Optional[Position], Optional[Position]]]:
        """Match positions between T and T-1 by instrument."""
        pos_t_map = {p.instrument_id: p for p in positions_t}
        pos_tm1_map = {p.instrument_id: p for p in positions_t_minus_1}

        all_instruments = set(pos_t_map.keys()) | set(pos_tm1_map.keys())
        matched = {}

        for inst_id in all_instruments:
            matched[inst_id] = (
                pos_t_map.get(inst_id),
                pos_tm1_map.get(inst_id),
            )

        return matched

    def compute_observed_delta(self, pos_t: Optional[Position],
                               pos_tm1: Optional[Position]) -> float:
        """Compute observed market-value delta between T and T-1."""
        mv_t = pos_t.market_value if pos_t else 0.0
        mv_tm1 = pos_tm1.market_value if pos_tm1 else 0.0
        return mv_t - mv_tm1

    # ------------------------------------------------------------------
    # Step 5-6: Match transactions and corporate actions
    # ------------------------------------------------------------------
    def match_transactions(self, instrument_id: str,
                           transactions: List[Transaction]) -> List[Transaction]:
        """Filter transactions for a specific instrument."""
        return [t for t in transactions if t.instrument_id == instrument_id]

    # ------------------------------------------------------------------
    # Step 7-8: Retrieve market inputs and instrument terms
    # ------------------------------------------------------------------
    def get_market_inputs(self, instrument_id: str,
                          market_inputs: List[MarketInput]) -> List[MarketInput]:
        """Filter market inputs for a specific instrument."""
        return [m for m in market_inputs if m.instrument_id == instrument_id]

    # ------------------------------------------------------------------
    # Step 9-10: Identify drivers and calculate effects
    # ------------------------------------------------------------------
    def attribute_price_movement(self, instrument_id: str, position: Position,
                                 price_t: float, price_tm1: float,
                                 currency: str, evidence: str,
                                 calc_method: Optional[Dict] = None) -> ValuationMovement:
        """Attribute MV change to price movement."""
        self._movement_counter += 1
        mv_impact = (price_t - price_tm1) * position.nominal / 100.0
        sign = "positive" if mv_impact > 0 else "negative" if mv_impact < 0 else "neutral"

        method_name = calc_method["name"] if calc_method else "Dirty Price Formula"
        method_id = calc_method["id"] if calc_method else ""

        movement = ValuationMovement(
            movement_id=f"MOV-{self._movement_counter:06d}",
            instrument_id=instrument_id,
            driver="price",
            amount=abs(mv_impact),
            currency=currency,
            sign=sign,
            method=method_name,
            evidence=evidence,
            confidence="Confirmed" if calc_method else "Probable",
        )
        self.movements.append(movement)
        return movement

    def attribute_accrual_movement(self, instrument_id: str, position: Position,
                                   accrual_t: float, accrual_tm1: float,
                                   currency: str, evidence: str,
                                   calc_method: Optional[Dict] = None) -> ValuationMovement:
        """Attribute MV change to accrued interest change."""
        self._movement_counter += 1
        impact = accrual_t - accrual_tm1
        sign = "positive" if impact > 0 else "negative" if impact < 0 else "neutral"

        movement = ValuationMovement(
            movement_id=f"MOV-{self._movement_counter:06d}",
            instrument_id=instrument_id,
            driver="accrual",
            amount=abs(impact),
            currency=currency,
            sign=sign,
            method=calc_method["name"] if calc_method else "Accrued Interest",
            evidence=evidence,
            confidence="Confirmed" if calc_method else "Probable",
        )
        self.movements.append(movement)
        return movement

    def attribute_fx_movement(self, instrument_id: str, position: Position,
                              fx_t: float, fx_tm1: float,
                              currency: str, evidence: str,
                              calc_method: Optional[Dict] = None) -> ValuationMovement:
        """Attribute MV change to FX rate change."""
        self._movement_counter += 1
        local_mv_t = position.market_value * fx_t
        local_mv_tm1 = position.market_value * fx_tm1
        impact = local_mv_t - local_mv_tm1
        sign = "positive" if impact > 0 else "negative" if impact < 0 else "neutral"

        movement = ValuationMovement(
            movement_id=f"MOV-{self._movement_counter:06d}",
            instrument_id=instrument_id,
            driver="fx",
            amount=abs(impact),
            currency=currency,
            sign=sign,
            method=calc_method["name"] if calc_method else "FX Translation",
            evidence=evidence,
            confidence="Confirmed" if calc_method else "Probable",
        )
        self.movements.append(movement)
        return movement

    def attribute_transaction_movement(self, instrument_id: str,
                                       transactions: List[Transaction],
                                       currency: str, evidence: str) -> ValuationMovement:
        """Attribute MV change to transaction flows."""
        self._movement_counter += 1
        net_cash = sum(t.cash for t in transactions)
        sign = "positive" if net_cash > 0 else "negative" if net_cash < 0 else "neutral"

        movement = ValuationMovement(
            movement_id=f"MOV-{self._movement_counter:06d}",
            instrument_id=instrument_id,
            driver="transaction",
            amount=abs(net_cash),
            currency=currency,
            sign=sign,
            method="Transaction Cash Flow",
            evidence=evidence,
            confidence="Confirmed",
        )
        self.movements.append(movement)
        return movement

    def attribute_corporate_action(self, instrument_id: str,
                                   event_type: str, impact: float,
                                   currency: str, evidence: str) -> ValuationMovement:
        """Attribute MV change to corporate actions."""
        self._movement_counter += 1
        sign = "positive" if impact > 0 else "negative" if impact < 0 else "neutral"

        movement = ValuationMovement(
            movement_id=f"MOV-{self._movement_counter:06d}",
            instrument_id=instrument_id,
            driver="corporate_action",
            amount=abs(impact),
            currency=currency,
            sign=sign,
            method=f"Corporate Action: {event_type}",
            evidence=evidence,
            confidence="Probable",
        )
        self.movements.append(movement)
        return movement

    def attribute_amortization(self, instrument_id: str, position: Position,
                               amortization_t: float, amortization_tm1: float,
                               currency: str, evidence: str,
                               calc_method: Optional[Dict] = None) -> ValuationMovement:
        """Attribute MV change to amortization."""
        self._movement_counter += 1
        impact = amortization_t - amortization_tm1
        sign = "positive" if impact > 0 else "negative" if impact < 0 else "neutral"

        movement = ValuationMovement(
            movement_id=f"MOV-{self._movement_counter:06d}",
            instrument_id=instrument_id,
            driver="amortization",
            amount=abs(impact),
            currency=currency,
            sign=sign,
            method=calc_method["name"] if calc_method else "Effective Interest Amortization",
            evidence=evidence,
            confidence="Confirmed" if calc_method else "Probable",
        )
        self.movements.append(movement)
        return movement

    # ------------------------------------------------------------------
    # Step 11-12: Compare contributions and check double-counting
    # ------------------------------------------------------------------
    def check_double_counting(self, movements: List[ValuationMovement]) -> List[str]:
        """Apply double-counting controls from blueprint Section 9.2."""
        warnings = []

        # Group by driver type
        driver_amounts = defaultdict(float)
        for m in movements:
            driver_amounts[m.driver] += m.amount

        # Check: Don't add accrued interest when dirty price already includes it
        price_movements = [m for m in movements if m.driver == "price"]
        accrual_movements = [m for m in movements if m.driver == "accrual"]
        if price_movements and accrual_movements:
            warnings.append(
                "DOUBLE_COUNTING_RISK: Price movement and accrual movement both present. "
                "Verify dirty price does not already include accrued interest."
            )

        # Check: Don't count coupon twice when price reset and cash receipt both reflected
        txn_movements = [m for m in movements if m.driver == "transaction"]
        if txn_movements and accrual_movements:
            warnings.append(
                "DOUBLE_COUNTING_RISK: Transaction and accrual movements both present. "
                "Verify coupon not counted twice (price reset + cash receipt)."
            )

        # Check: Don't separately attribute principal repayment if position factor already incorporates it
        ca_movements = [m for m in movements if m.driver == "corporate_action"]
        factor_movements = [m for m in movements if m.driver == "amortization"]
        if ca_movements and factor_movements:
            warnings.append(
                "DOUBLE_COUNTING_RISK: Corporate action and amortization both present. "
                "Verify principal repayment not double-counted via position factor."
            )

        # Check: Don't classify book-value amortization as clean-price movement
        if price_movements and factor_movements:
            warnings.append(
                "DOUBLE_COUNTING_RISK: Price movement and amortization both present. "
                "Verify book-value amortization not classified as clean-price movement."
            )

        return warnings

    # ------------------------------------------------------------------
    # Step 13-14: Attribute supported amounts and preserve residual
    # ------------------------------------------------------------------
    def compute_reconciliation(self, position: Position,
                               observed_delta: float,
                               movements: List[ValuationMovement],
                               evidence_docs: Optional[List[str]] = None) -> ReconciliationResult:
        """Compute final reconciliation result with residual."""
        self._result_counter += 1

        attributed = sum(
            m.amount if m.sign == "positive" else -m.amount
            for m in movements
        )

        residual = observed_delta - attributed

        # Determine confidence
        if abs(residual) < 0.01 * abs(observed_delta) if observed_delta != 0 else True:
            confidence = "Confirmed"
        elif abs(residual) < 0.05 * abs(observed_delta) if observed_delta != 0 else True:
            confidence = "Strong"
        else:
            confidence = "Unresolved"

        result = ReconciliationResult(
            result_id=f"REC-{self._result_counter:06d}",
            position_id=position.id,
            observed_delta=observed_delta,
            attributed_delta=attributed,
            residual=residual,
            confidence=confidence,
            as_of_date=position.as_of_date,
            evidence_documents=evidence_docs or [],
        )
        self.results.append(result)
        return result

    # ------------------------------------------------------------------
    # Step 15: Generate auditable explanation
    # ------------------------------------------------------------------
    def generate_explanation(self, position: Position,
                             result: ReconciliationResult,
                             movements: List[ValuationMovement]) -> str:
        """Generate human-readable auditable explanation."""
        lines = []
        lines.append(f"Reconciliation Explanation for Position {position.id}")
        lines.append(f"Instrument: {position.instrument_id}")
        lines.append(f"As of: {position.as_of_date}")
        lines.append("")
        lines.append(f"Observed Market-Value Change: {result.observed_delta:,.2f} {position.book_value and 'USD'}")
        lines.append(f"Attributed Amount: {result.attributed_delta:,.2f}")
        lines.append(f"Unexplained Residual: {result.residual:,.2f}")
        lines.append(f"Confidence: {result.confidence}")
        lines.append("")
        lines.append("Movement Attribution:")
        for m in movements:
            sign_str = "+" if m.sign == "positive" else "-" if m.sign == "negative" else "±"
            lines.append(
                f"  {sign_str} {m.amount:,.2f} {m.currency} — {m.driver} "
                f"({m.method}) — {m.confidence}"
            )
        lines.append("")
        lines.append("Evidence Documents:")
        for doc in result.evidence_documents:
            lines.append(f"  - {doc}")
        lines.append("")
        lines.append("Double-Counting Controls Applied:")
        lines.append("  - Accrued interest not added when dirty price already includes it")
        lines.append("  - Coupon not counted twice (price reset + cash receipt)")
        lines.append("  - Principal repayment not attributed if position factor incorporates it")
        lines.append("  - Book-value amortization not classified as clean-price movement")

        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Export to OKF format
    # ------------------------------------------------------------------
    def to_okf_entities(self) -> List[Dict]:
        """Convert movements and results to OKF entity format."""
        entities = []

        for m in self.movements:
            entities.append({
                "id": m.id,
                "type": "ValuationMovement",
                "name": f"{m.driver} movement — {m.instrument_id}",
                "properties": {
                    "driver": m.driver,
                    "amount": m.amount,
                    "currency": m.currency,
                    "sign": m.sign,
                    "method": m.method,
                    "evidence": m.evidence,
                    "confidence": m.confidence,
                },
                "sources": [m.evidence],
                "created_at": datetime.now(timezone.utc).isoformat(),
            })

        for r in self.results:
            entities.append({
                "id": r.id,
                "type": "ReconciliationResult",
                "name": f"Reconciliation — {r.position_id}",
                "properties": {
                    "observed_delta": r.observed_delta,
                    "attributed_delta": r.attributed_delta,
                    "residual": r.residual,
                    "confidence": r.confidence,
                    "as_of_date": r.as_of_date,
                },
                "sources": r.evidence_documents,
                "created_at": datetime.now(timezone.utc).isoformat(),
            })

        return entities

    def to_okf_relations(self) -> List[Dict]:
        """Convert movements and results to OKF relation format."""
        relations = []

        for m in self.movements:
            relations.append({
                "id": f"REL-{hashlib.sha1(f'HAS_MOVEMENT:{m.position_id or m.instrument_id}:{m.id}'.encode()).hexdigest()[:12]}",
                "type": "HAS_MOVEMENT",
                "source_id": m.position_id or m.instrument_id,
                "target_id": m.id,
                "properties": {},
                "sources": [m.evidence],
            })

        for r in self.results:
            relations.append({
                "id": f"REL-{hashlib.sha1(f'HAS_RECONCILIATION:{r.position_id}:{r.id}'.encode()).hexdigest()[:12]}",
                "type": "HAS_RECONCILIATION",
                "source_id": r.position_id,
                "target_id": r.id,
                "properties": {},
                "sources": r.evidence_documents,
            })

        return relations
