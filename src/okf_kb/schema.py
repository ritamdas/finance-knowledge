"""OKF schema definitions for the Global Fixed Income Knowledge Base.

Defines entity types, relation types, and property constraints following
the Open Knowledge Format (OKF) and the Architecture Blueprint.
"""

from typing import Dict, List, Set

OKF_ENTITY_TYPES: Dict[str, Dict[str, List[str]]] = {
    "Instrument": {
        "required": ["id", "name", "instrument_type", "currency"],
        "optional": ["issuer", "maturity", "coupon_rate", "coupon_frequency",
                     "day_count", "isin", "cusip", "figi", "status",
                     "asset_class", "sub_asset_class", "jurisdiction",
                     "clearing_venue", "underlying"],
        "description": "Any multi-asset instrument (equity, bond, swap, option, future, forward, loan, commodity, CDS, MBS, cash/FX, etc.)",
    },
    "Issuer": {
        "required": ["id", "name", "sector", "domicile"],
        "optional": ["parent", "guarantor", "credit_rating"],
        "description": "Legal entity that issues fixed-income instruments",
    },
    "Coupon": {
        "required": ["id", "type", "rate", "frequency"],
        "optional": ["reset_index", "spread", "cap", "floor"],
        "description": "Coupon terms of an instrument",
    },
    "CashFlow": {
        "required": ["id", "type", "amount", "currency", "payment_date"],
        "optional": ["accrual_period", "day_count"],
        "description": "A single cash flow event",
    },
    "DayCountConvention": {
        "required": ["id", "name"],
        "optional": ["description", "jurisdiction"],
        "description": "Day count convention (ACT/360, ACT/ACT, 30/360, etc.)",
    },
    "MarketConvention": {
        "required": ["id", "name"],
        "optional": ["calendar", "settlement_days", "compounding", "business_day_rule"],
        "description": "Market convention (calendar, settlement, compounding, business-day rule)",
    },
    "YieldCurve": {
        "required": ["id", "curve_type", "currency", "valuation_date"],
        "optional": ["nodes", "methodology", "source"],
        "description": "Yield/discount curve",
    },
    "Spread": {
        "required": ["id", "spread_type", "benchmark", "value", "units", "date"],
        "optional": ["instrument", "source"],
        "description": "Credit or benchmark spread",
    },
    "MarketPrice": {
        "required": ["id", "price", "timestamp", "source", "side"],
        "optional": ["clean_dirty", "instrument", "venue"],
        "description": "Observed market price",
    },
    "CreditRating": {
        "required": ["id", "agency", "rating", "effective_date"],
        "optional": ["outlook", "instrument", "issuer"],
        "description": "Credit rating from an agency",
    },
    "CorporateAction": {
        "required": ["id", "event_type", "effective_date"],
        "optional": ["consideration", "ratio", "status", "affected_instruments"],
        "description": "Corporate action event (call, tender, maturity, restructuring)",
    },
    "CalculationMethod": {
        "required": ["id", "name", "formula"],
        "optional": ["inputs", "assumptions", "units", "rounding", "source", "version"],
        "description": "Deterministic calculation formula/method",
    },
    "Position": {
        "required": ["id", "instrument", "quantity", "nominal", "book_value", "market_value", "as_of_date"],
        "optional": ["factor", "status"],
        "description": "Portfolio position at a point in time",
    },
    "Transaction": {
        "required": ["id", "trade_date", "settlement_date", "side", "quantity", "cash", "status"],
        "optional": ["instrument", "price", "venue"],
        "description": "Trade or settlement transaction",
    },
    "ValuationMovement": {
        "required": ["id", "driver", "amount", "currency", "sign", "method", "evidence"],
        "optional": ["confidence", "position", "instrument"],
        "description": "Attributed component of market-value change",
    },
    "ReconciliationResult": {
        "required": ["id", "observed_delta", "attributed_delta", "residual", "confidence"],
        "optional": ["as_of_date", "position", "evidence_documents"],
        "description": "Reconciliation outcome for an instrument",
    },
    "EvidenceDocument": {
        "required": ["id", "publisher", "title", "url", "version", "date", "jurisdiction"],
        "optional": ["page", "section", "license", "checksum"],
        "description": "Source document supporting a rule or calculation",
    },
    "Concept": {
        "required": ["id", "name", "definition"],
        "optional": ["formula", "units", "category"],
        "description": "Abstract financial concept (duration, convexity, DV01, OAS, etc.)",
    },
    # ── MAS (Multi-Asset Class) Extensions ───────────────────────────────
    "AssetClass": {
        "required": ["id", "name", "domain"],
        "optional": ["description", "primary_drivers"],
        "description": "Multi-asset class taxonomy node (equity, fixed_income, options, futures_forwards, rates_derivatives, credit_derivatives, commodities, cash_fx, loans)",
    },
    "Jurisdiction": {
        "required": ["id", "name", "region"],
        "optional": ["currencies", "regulators"],
        "description": "Global market jurisdiction (US, EMEA, APAC, GLOBAL)",
    },
    "ReferenceRate": {
        "required": ["id", "name", "currency", "jurisdiction"],
        "optional": ["rate_type", "day_count"],
        "description": "Benchmark/reference interest rate (SOFR, ESTR, SONIA, TONA, EURIBOR, etc.)",
    },
    "ValuationDriver": {
        "required": ["id", "name", "formula", "sign_convention"],
        "optional": ["inputs", "asset_classes"],
        "description": "T-1 vs T market-value movement attribution driver (Delta, Gamma/Convexity, Vega, Theta, DV01, CS01, FX, Carry, Roll, Commodity Curve, Margin, Lifecycle, XVA, Residual)",
    },
    "VolatilitySurface": {
        "required": ["id", "underlying", "valuation_date"],
        "optional": ["surface_type", "smile_model", "currency"],
        "description": "Implied volatility surface/smile/cube for options and rate/FX derivatives",
    },
    "CollateralAgreement": {
        "required": ["id", "name"],
        "optional": ["agreement_type", "threshold", "mta", "currency", "clearing_venue"],
        "description": "CSA / margin / clearing collateral arrangement",
    },
    "GreeksProfile": {
        "required": ["id", "instrument", "as_of_date"],
        "optional": ["delta", "gamma", "vega", "theta", "rho", "vanna", "volga", "dv01", "cs01"],
        "description": "Sensitivity profile for a derivative or multi-asset position",
    },
    "TransactionType": {
        "required": ["id", "name", "mv_effect", "cash_effect"],
        "optional": ["txn_code", "double_counting_guard", "relevant_drivers"],
        "description": "Canonical trade or lifecycle transaction type rule for T-1 vs T attribution",
    },
    "PositionCode": {
        "required": ["id", "name", "asset_class"],
        "optional": ["code_prefix", "jurisdiction", "default_rate", "default_day_count", "primary_drivers"],
        "description": "Desk/book position code mapping to asset class, convention, and verification rules",
    },
}

OKF_RELATION_TYPES: Dict[str, str] = {
    "ISSUED_BY": "Instrument → Issuer",
    "HAS_COUPON": "Instrument → Coupon",
    "REFERENCES_RATE": "Instrument → ReferenceRate/Benchmark",
    "USES_DAY_COUNT": "Coupon/CashFlow → DayCountConvention",
    "GENERATES_CASHFLOW": "Instrument/Coupon → CashFlow",
    "HAS_PRINCIPAL_SCHEDULE": "Instrument → PrincipalSchedule",
    "SUBJECT_TO": "Instrument → CorporateAction",
    "PRICED_USING": "Instrument → ValuationMethod/CalculationMethod",
    "DISCOUNTED_BY": "CashFlow → YieldCurve",
    "HAS_SPREAD": "Instrument → Spread",
    "HAS_OPTIONALITY": "Instrument → EmbeddedOption",
    "AFFECTS": "MarketEvent → Position",
    "EXPLAINS": "FinancialEvent → ValuationMovement",
    "SUPPORTED_BY": "Rule/Calculation → EvidenceDocument",
    "APPLICABLE_IN": "Convention → Jurisdiction",
    "VALID_DURING": "Term/Rule → EffectivePeriod",
    "HAS_MOVEMENT": "Position → ValuationMovement",
    "HAS_RECONCILIATION": "Position → ReconciliationResult",
    "DERIVES_FROM": "ValuationMovement → CalculationMethod",
    "CITES": "ReasoningStep → EvidenceDocument",
    "DUPLICATE_OF": "Entity → CanonicalEntity",
    # ── MAS (Multi-Asset Class) Extensions ───────────────────────────────
    "BELONGS_TO_ASSET_CLASS": "Instrument → AssetClass",
    "DRIVEN_BY": "Instrument/AssetClass → ValuationDriver",
    "REQUIRES_INPUT": "ValuationDriver/CalculationMethod → MarketInput/Concept",
    "SENSITIVE_TO": "Instrument/Position → GreeksProfile/ValuationDriver",
    "HEDGED_BY": "Instrument/Position → Instrument",
    "CLEARED_AT": "Instrument/CollateralAgreement → CCP/Venue",
    "HAS_GREEKS": "Position/Instrument → GreeksProfile",
    "HAS_UNDERLYING": "Derivative/Option/Future → Instrument/AssetClass",
    "PART_OF": "Concept/Section → DocumentConcept",
    "APPLIES_TO_TXN_TYPE": "ValuationDriver/Rule → TransactionType",
    "MAPS_POSITION_CODE": "PositionCode → AssetClass",
}

# Confidence levels per blueprint Section 10.3
CONFIDENCE_LEVELS: Set[str] = {"Confirmed", "Strong", "Probable", "Unresolved"}

# Valid signs for ValuationMovement
VALID_SIGNS: Set[str] = {"positive", "negative", "neutral"}

# Valid entity types
VALID_ENTITY_TYPES: Set[str] = set(OKF_ENTITY_TYPES.keys())

# Valid relation types
VALID_RELATION_TYPES: Set[str] = set(OKF_RELATION_TYPES.keys())


def validate_entity(entity: dict) -> List[str]:
    """Validate an OKF entity record. Returns list of error messages."""
    errors = []
    etype = entity.get("type")
    if etype not in VALID_ENTITY_TYPES:
        errors.append(f"Unknown entity type: {etype}")
        return errors

    spec = OKF_ENTITY_TYPES[etype]
    props = entity.get("properties", {})

    for req in spec["required"]:
        if req not in props or props[req] is None:
            errors.append(f"Missing required property '{req}' for {etype} '{entity.get('name')}'")

    return errors


def validate_relation(relation: dict) -> List[str]:
    """Validate an OKF relation record. Returns list of error messages."""
    errors = []
    rtype = relation.get("type")
    if rtype not in VALID_RELATION_TYPES:
        errors.append(f"Unknown relation type: {rtype}")
    if not relation.get("source_id"):
        errors.append("Missing source_id")
    if not relation.get("target_id"):
        errors.append("Missing target_id")
    return errors
