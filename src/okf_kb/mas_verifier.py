"""MAS T-1 vs T Market-Value Movement Verification Agent.

Queries the OKF/MAS Knowledge Graph (`entities.jsonl` and `relations.jsonl`)
to verify daily T-1 vs T market-value movements across all Multi-Asset Class
products:
- Fixed Income (Bonds, Treasuries, MBS/ABS, Corporate)
- Equity (Cash Equities, ETFs, Equity Swaps)
- Options (Vanilla/Exotic Greeks: Delta, Gamma, Vega, Theta, Rho)
- Futures & Forwards (Bond/Index/FX/Commodity Futures, CTD/Roll)
- Rates Derivatives (IRS, OIS, Swaptions, Caps/Floors, XVA)
- Credit Derivatives (CDS, CDX/iTraxx, CS01, JTD)
- Commodities (Spot, Storage, Convenience Yield, Curve Roll)
- Cash, Funding & FX (Repo, Deposits, FX Spot/Swaps, Margin)
- Loans (Term Loans, Revolvers, Leveraged Loans)

For each position it:
1. Looks up the canonical `AssetClass` node in the graph and its expected
   `DRIVEN_BY` -> `ValuationDriver` attribution formulas.
2. Resolves jurisdiction (`US` / `EMEA` / `APAC` / `GLOBAL`), reference rate
   (`SOFR`, `ESTR`, `SONIA`, `TONA`, ...), and day-count convention from the graph.
3. Gathers supporting `EvidenceDocument` citations via `SUPPORTED_BY` edges.
4. Evaluates each supplied driver movement, checks double-counting controls,
   computes `residual = observed_delta - attributed_delta`, assigns a confidence
   level (`Confirmed`, `Strong`, `Probable`, `Unresolved`), and flags any
   unexpected/missing primary drivers.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ============================================================================
# Input / Output Models
# ============================================================================

@dataclass
class PositionSnapshot:
    """One position's T-1 vs T snapshot and reported driver attributions."""

    position_id: str
    instrument_id: str
    asset_class: str              # e.g. "options", "fixed_income", "futures_forwards", "loans", "commodities"
    currency: str                 # e.g. "USD", "EUR", "GBP", "JPY"
    jurisdiction: str = "US"      # "US" | "EMEA" | "APAC" | "GLOBAL"
    as_of_date: str = ""
    reference_rate: Optional[str] = None
    mv_t_minus_1: float = 0.0
    mv_t: float = 0.0
    # Optional explicit reported driver amounts (signed, in reporting currency)
    drivers: Dict[str, float] = field(default_factory=dict)
    # Metadata flags to refine double-counting controls
    price_is_dirty: bool = False
    factor_includes_principal: bool = False
    notes: str = ""

    @property
    def observed_delta(self) -> float:
        return self.mv_t - self.mv_t_minus_1


@dataclass
class VerificationReport:
    """Structured audit report produced by MASVerificationAgent."""

    position_id: str
    instrument_id: str
    asset_class: str
    jurisdiction: str
    currency: str
    as_of_date: str
    observed_delta: float
    attributed_delta: float
    residual: float
    residual_pct: float
    confidence: str
    expected_drivers: List[str]
    reported_drivers: Dict[str, float]
    unexpected_drivers: List[str]
    missing_primary_drivers: List[str]
    reference_rate_info: Optional[Dict]
    double_counting_warnings: List[str]
    driver_formulas: Dict[str, str]
    evidence_citations: Dict[str, List[Dict]]
    verified_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> Dict:
        return asdict(self)

    def to_markdown(self) -> str:
        lines = [
            f"### Position Verification: `{self.position_id}` ({self.instrument_id})",
            f"- **Asset Class:** `{self.asset_class}` | **Jurisdiction:** `{self.jurisdiction}` | **Currency:** `{self.currency}` | **As Of:** `{self.as_of_date}`",
        ]
        if self.reference_rate_info:
            rr = self.reference_rate_info
            lines.append(
                f"- **Reference Rate:** `{rr.get('name')}` ({rr.get('rate_type')}, day count `{rr.get('day_count')}`, jurisdiction `{rr.get('jurisdiction')}`)"
            )
        lines.extend([
            f"- **Observed ΔMV (T - T-1):** `{self.observed_delta:,.2f} {self.currency}`",
            f"- **Attributed ΔMV:** `{self.attributed_delta:,.2f} {self.currency}`",
            f"- **Unexplained Residual:** `{self.residual:,.2f} {self.currency}` ({self.residual_pct:.2f}%)",
            f"- **Confidence:** **`{self.confidence}`**",
            "",
            "| Driver | Amount | Formula (from KB) | Top Evidence Sources |",
            "|---|---:|---|---|",
        ])
        for drv, amt in self.reported_drivers.items():
            formula = self.driver_formulas.get(drv, "—")
            cites = self.evidence_citations.get(drv, [])
            cite_str = ", ".join(f"{c['source']} ({c['mentions']})" for c in cites[:3]) or "—"
            lines.append(f"| `{drv}` | {amt:,.2f} | `{formula}` | {cite_str} |")

        if self.double_counting_warnings:
            lines.append("")
            lines.append("**Double-Counting / Control Warnings:**")
            for w in self.double_counting_warnings:
                lines.append(f"- ⚠️ {w}")
        if self.unexpected_drivers:
            lines.append("")
            lines.append(f"**Unexpected Drivers for `{self.asset_class}`:** {', '.join(f'`{d}`' for d in self.unexpected_drivers)}")
        if self.missing_primary_drivers:
            lines.append(f"**Primary Drivers Not Reported (0/omitted):** {', '.join(f'`{d}`' for d in self.missing_primary_drivers)}")
        return "\n".join(lines)


# ============================================================================
# Knowledge Graph Index
# ============================================================================

class MASKnowledgeGraph:
    """In-memory index over OKF/MAS `entities.jsonl` and `relations.jsonl`."""

    def __init__(self, kb_dir: Path):
        self.kb_dir = kb_dir
        self.entities: Dict[str, Dict] = {}
        self.outgoing: Dict[str, List[Dict]] = defaultdict(list)
        self.incoming: Dict[str, List[Dict]] = defaultdict(list)

        self.asset_classes_by_key: Dict[str, Dict] = {}
        self.drivers_by_key: Dict[str, Dict] = {}
        self.rates_by_name: Dict[str, Dict] = {}
        self.jurisdictions_by_name: Dict[str, Dict] = {}

        self._load()

    def _load(self) -> None:
        entities_path = self.kb_dir / "entities.jsonl"
        relations_path = self.kb_dir / "relations.jsonl"

        with open(entities_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                ent = json.loads(line)
                self.entities[ent["id"]] = ent
                etype = ent.get("type")
                props = ent.get("properties", {})
                if etype == "AssetClass":
                    key = props.get("asset_class_key") or ent["name"].lower()
                    self.asset_classes_by_key[key] = ent
                elif etype == "ValuationDriver":
                    key = props.get("driver_key") or ent["name"].lower()
                    self.drivers_by_key[key] = ent
                elif etype == "ReferenceRate":
                    self.rates_by_name[ent["name"].upper()] = ent
                elif etype == "Jurisdiction":
                    self.jurisdictions_by_name[ent["name"].upper()] = ent

        with open(relations_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rel = json.loads(line)
                self.outgoing[rel["source_id"]].append(rel)
                self.incoming[rel["target_id"]].append(rel)

    def get_expected_drivers(self, asset_class_key: str) -> List[Dict]:
        """Return ValuationDriver entities linked via AssetClass -> DRIVEN_BY."""
        ac_ent = self.asset_classes_by_key.get(asset_class_key)
        if not ac_ent:
            return []
        drivers: List[Dict] = []
        for rel in self.outgoing.get(ac_ent["id"], []):
            if rel["type"] == "DRIVEN_BY":
                drv = self.entities.get(rel["target_id"])
                if drv:
                    drivers.append(drv)
        return drivers

    def get_driver_evidence(self, driver_key: str, top_k: int = 5) -> List[Dict]:
        """Return top EvidenceDocuments linked to a ValuationDriver via SUPPORTED_BY."""
        drv = self.drivers_by_key.get(driver_key)
        if not drv:
            return []
        citations: List[Dict] = []
        for rel in self.outgoing.get(drv["id"], []):
            if rel["type"] == "SUPPORTED_BY":
                doc = self.entities.get(rel["target_id"])
                if doc:
                    mentions = int(rel.get("properties", {}).get("mentions", 1))
                    citations.append({
                        "source": doc["name"],
                        "mentions": mentions,
                        "matched_terms": rel.get("properties", {}).get("matched_terms", []),
                    })
        citations.sort(key=lambda c: c["mentions"], reverse=True)
        return citations[:top_k]

    def get_reference_rate_info(self, rate_name: Optional[str]) -> Optional[Dict]:
        if not rate_name:
            return None
        ent = self.rates_by_name.get(rate_name.upper())
        if not ent:
            return None
        props = ent.get("properties", {})
        return {
            "id": ent["id"],
            "name": ent["name"],
            "currency": props.get("currency"),
            "jurisdiction": props.get("jurisdiction"),
            "rate_type": props.get("rate_type"),
            "day_count": props.get("day_count"),
        }


# ============================================================================
# Verification Agent
# ============================================================================

class MASVerificationAgent:
    """Verifies T-1 vs T market-value movements against the MAS Knowledge Graph."""

    def __init__(self, kg: MASKnowledgeGraph):
        self.kg = kg

    def verify_position(
        self,
        snap: PositionSnapshot,
        *,
        confirmed_tol_pct: float = 0.01,
        strong_tol_pct: float = 0.05,
        top_k_evidence: int = 3,
    ) -> VerificationReport:
        observed = snap.observed_delta
        attributed = sum(snap.drivers.values())
        residual = observed - attributed
        denom = abs(observed) if abs(observed) > 1e-9 else 1.0
        residual_pct = (abs(residual) / denom) * 100.0 if abs(observed) > 1e-9 else 0.0

        # 1. Expected drivers from KG ontology
        expected_drv_ents = self.kg.get_expected_drivers(snap.asset_class)
        expected_keys = [
            e.get("properties", {}).get("driver_key", e["name"])
            for e in expected_drv_ents
        ]
        expected_set = set(expected_keys)
        reported_set = set(snap.drivers.keys())

        unexpected = sorted(reported_set - expected_set - {"model_unexplained_residual"})
        missing_primary = sorted(expected_set - reported_set)

        # 2. Formulas & evidence citations from KG
        driver_formulas: Dict[str, str] = {}
        evidence_citations: Dict[str, List[Dict]] = {}
        for d_key in snap.drivers.keys():
            drv_ent = self.kg.drivers_by_key.get(d_key)
            if drv_ent:
                driver_formulas[d_key] = drv_ent.get("properties", {}).get("formula", "")
            evidence_citations[d_key] = self.kg.get_driver_evidence(d_key, top_k=top_k_evidence)

        # 3. Reference rate & jurisdiction check
        rr_info = self.kg.get_reference_rate_info(snap.reference_rate)

        # 4. Double-counting & consistency controls
        warnings = self._check_controls(snap, rr_info)

        # 5. Confidence assignment
        if abs(observed) <= 1e-9 and abs(attributed) <= 1e-9:
            confidence = "Confirmed"
        elif (abs(residual) <= confirmed_tol_pct * abs(observed)) and not warnings:
            confidence = "Confirmed"
        elif abs(residual) <= strong_tol_pct * abs(observed):
            confidence = "Strong"
        elif abs(residual) <= 0.15 * abs(observed):
            confidence = "Probable"
        else:
            confidence = "Unresolved"

        return VerificationReport(
            position_id=snap.position_id,
            instrument_id=snap.instrument_id,
            asset_class=snap.asset_class,
            jurisdiction=snap.jurisdiction,
            currency=snap.currency,
            as_of_date=snap.as_of_date,
            observed_delta=observed,
            attributed_delta=attributed,
            residual=residual,
            residual_pct=residual_pct,
            confidence=confidence,
            expected_drivers=expected_keys,
            reported_drivers=dict(snap.drivers),
            unexpected_drivers=unexpected,
            missing_primary_drivers=missing_primary,
            reference_rate_info=rr_info,
            double_counting_warnings=warnings,
            driver_formulas=driver_formulas,
            evidence_citations=evidence_citations,
        )

    def _check_controls(
        self,
        snap: PositionSnapshot,
        rr_info: Optional[Dict],
    ) -> List[str]:
        warnings: List[str] = []
        d = snap.drivers

        # Dirty price vs accrued interest double-counting
        if snap.price_is_dirty and "carry_accrual" in d and ("ir_dv01" in d or "price_spot_delta" in d):
            warnings.append(
                "Dirty-price flag set while both price/IR move and carry_accrual are reported — "
                "verify accrued interest is not double-counted."
            )

        # Principal factor vs lifecycle double-counting
        if snap.factor_includes_principal and "corporate_action_lifecycle" in d:
            warnings.append(
                "Position factor already includes principal repayment while corporate_action_lifecycle "
                "is reported — verify redemption is not double-counted."
            )

        # Options: Delta reported without Gamma or Vega check
        if snap.asset_class == "options" and "price_spot_delta" in d and "gamma_convexity" not in d:
            warnings.append(
                "Option position reports Delta without Gamma/convexity — check large-move residual."
            )

        # Currency / jurisdiction mismatch check on reference rate
        if rr_info:
            rr_ccy = rr_info.get("currency")
            if rr_ccy and rr_ccy not in ("MULTI", snap.currency):
                warnings.append(
                    f"Reference rate {rr_info['name']} is typically {rr_ccy}, but position currency is {snap.currency}."
                )

        return warnings
