"""Ontology-driven Multi-Asset Class (MAS) knowledge graph extractor.

Reads `ontology/mas_ontology.yaml` and builds/enriches the OKF knowledge graph
for a US-based global investment bank's T-1 vs T market-value movement
verification agent across:
- Equity, Fixed Income, Rates Derivatives, Credit Derivatives, Options,
  Futures & Forwards, Commodities, Cash/Funding/FX, and Loans
- Jurisdictions: US, EMEA, APAC, GLOBAL
- Global reference rates (SOFR, ESTR, SONIA, TONA, EURIBOR, etc.)
- Day-count conventions (ACT/360, ACT/ACT, ACT/365F, 30/360, 30E/360, BUS/252, ...)
- T-1 vs T ValuationDrivers (Delta, Gamma/Convexity, Vega, Theta, DV01, CS01,
  FX, Carry/Accrual, Roll-down, Commodity Curve, Margin/Collateral, Lifecycle,
  XVA, Unexplained Residual) linked back to EvidenceDocuments.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import yaml

from okf_kb.registry import CanonicalRegistry


DEFAULT_ONTOLOGY_PATH = Path(__file__).resolve().parents[2] / "ontology" / "mas_ontology.yaml"


def load_mas_ontology(ontology_path: Optional[Path] = None) -> Dict:
    """Load the declarative MAS ontology YAML."""
    path = ontology_path or DEFAULT_ONTOLOGY_PATH
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _okf_entity(ent: Dict) -> Dict:
    return {
        "id": ent["id"],
        "type": ent["type"],
        "name": ent["name"],
        "properties": ent["properties"],
        "sources": sorted(list(ent["sources"])) if isinstance(ent["sources"], set) else sorted(list(set(ent.get("sources", [])))),
        "created_at": ent.get("created_at") or datetime.now(timezone.utc).isoformat(),
    }


def _okf_relation(
    rel_type: str,
    source_id: str,
    target_id: str,
    source: str,
    properties: Optional[Dict] = None,
) -> Dict:
    rel_id = "REL-" + hashlib.sha1(
        f"{rel_type}:{source_id}:{target_id}:{source}".encode("utf-8")
    ).hexdigest()[:12]
    return {
        "id": rel_id,
        "type": rel_type,
        "source_id": source_id,
        "target_id": target_id,
        "properties": properties or {},
        "sources": [source],
    }


def _compile_word_pattern(keyword: str) -> re.Pattern[str]:
    """Compile a case-insensitive boundary-aware regex for a phrase."""
    escaped = re.escape(keyword.strip())
    # Allow flexible whitespace/hyphen inside multi-word terms
    escaped = escaped.replace(r"\ ", r"[\s\-]+")
    return re.compile(rf"(?<!\w){escaped}(?!\w)", re.IGNORECASE)


class MASExtractor:
    """Extracts MAS entities, asset-class mappings, and T-1 vs T driver evidence."""

    def __init__(self, ontology: Optional[Dict] = None, registry: Optional[CanonicalRegistry] = None):
        self.ontology = ontology or load_mas_ontology()
        self.registry = registry or CanonicalRegistry()

        # Precompile regexes once for high throughput on large textbooks
        self._asset_class_patterns: Dict[str, List[Tuple[str, re.Pattern[str]]]] = {}
        for ac_key, spec in self.ontology.get("asset_classes", {}).items():
            self._asset_class_patterns[ac_key] = [
                (kw, _compile_word_pattern(kw)) for kw in spec.get("keywords", [])
            ]

        self._driver_patterns: Dict[str, List[Tuple[str, re.Pattern[str]]]] = {}
        for d_key, spec in self.ontology.get("valuation_drivers", {}).items():
            self._driver_patterns[d_key] = [
                (kw, _compile_word_pattern(kw)) for kw in spec.get("keywords", [])
            ]

        self._jurisdiction_patterns: Dict[str, List[re.Pattern[str]]] = {}
        for j_key, spec in self.ontology.get("jurisdictions", {}).items():
            self._jurisdiction_patterns[j_key] = [
                _compile_word_pattern(kw) for kw in spec.get("keywords", [])
            ]

        self._rate_patterns: Dict[str, re.Pattern[str]] = {
            rate: _compile_word_pattern(rate)
            for rate in self.ontology.get("reference_rates", {}).keys()
        }

        dcc_list = self.ontology.get("day_count_conventions", [])
        dcc_alt = "|".join(re.escape(d) for d in sorted(dcc_list, key=len, reverse=True))
        self._dcc_pattern = re.compile(rf"(?<!\w)({dcc_alt})(?!\w)", re.IGNORECASE)

        # Lookup maps populated by seed_backbone()
        self.asset_class_ids: Dict[str, str] = {}
        self.driver_ids: Dict[str, str] = {}
        self.jurisdiction_ids: Dict[str, str] = {}
        self.rate_ids: Dict[str, str] = {}
        self.dcc_ids: Dict[str, str] = {}

    def seed_backbone(self, source: str = "mas_ontology.yaml") -> Tuple[List[Dict], List[Dict]]:
        """Seed deterministic MAS ontology nodes & T-1 vs T attribution backbone."""
        entities: List[Dict] = []
        relations: List[Dict] = []

        # 1. Jurisdictions
        for j_key, spec in self.ontology.get("jurisdictions", {}).items():
            jid, ent = self.registry.get_or_create(
                "Jurisdiction",
                j_key,
                properties={
                    "label": spec.get("label", j_key),
                    "region": spec.get("region", j_key),
                    "currencies": spec.get("currencies", []),
                },
                source=source,
            )
            self.jurisdiction_ids[j_key] = jid
            entities.append(_okf_entity(ent))

        # 2. Day count conventions
        for dcc in self.ontology.get("day_count_conventions", []):
            did, ent = self.registry.get_or_create(
                "DayCountConvention",
                dcc.upper(),
                properties={"name": dcc.upper(), "category": "day_count"},
                source=source,
            )
            self.dcc_ids[dcc.upper()] = did
            entities.append(_okf_entity(ent))

        # 3. Valuation Drivers (T-1 vs T movement components)
        for d_key, spec in self.ontology.get("valuation_drivers", {}).items():
            vid, ent = self.registry.get_or_create(
                "ValuationDriver",
                spec.get("label", d_key),
                properties={
                    "driver_key": d_key,
                    "formula": spec.get("formula", ""),
                    "inputs": spec.get("inputs", []),
                    "sign_convention": spec.get("sign_convention", ""),
                    "category": "t_minus_1_vs_t_driver",
                },
                source=source,
            )
            self.driver_ids[d_key] = vid
            entities.append(_okf_entity(ent))

        # 4. Asset Classes -> DRIVEN_BY -> ValuationDriver
        for ac_key, spec in self.ontology.get("asset_classes", {}).items():
            aid, ent = self.registry.get_or_create(
                "AssetClass",
                spec.get("label", ac_key),
                properties={
                    "asset_class_key": ac_key,
                    "domain": spec.get("domain", "mas"),
                    "description": spec.get("description", ""),
                    "primary_drivers": spec.get("primary_drivers", []),
                },
                source=source,
            )
            self.asset_class_ids[ac_key] = aid
            entities.append(_okf_entity(ent))

            for d_key in spec.get("primary_drivers", []):
                if d_key in self.driver_ids:
                    relations.append(
                        _okf_relation(
                            "DRIVEN_BY",
                            aid,
                            self.driver_ids[d_key],
                            source,
                            properties={"asset_class": ac_key, "driver": d_key},
                        )
                    )

        # 5. Reference Rates -> APPLICABLE_IN -> Jurisdiction, USES_DAY_COUNT -> DCC
        for rate_name, spec in self.ontology.get("reference_rates", {}).items():
            rid, ent = self.registry.get_or_create(
                "ReferenceRate",
                rate_name,
                properties={
                    "currency": spec.get("currency", ""),
                    "jurisdiction": spec.get("jurisdiction", "GLOBAL"),
                    "rate_type": spec.get("type", ""),
                    "day_count": spec.get("day_count", ""),
                },
                source=source,
            )
            self.rate_ids[rate_name] = rid
            entities.append(_okf_entity(ent))

            j_key = spec.get("jurisdiction", "GLOBAL")
            if j_key in self.jurisdiction_ids:
                relations.append(
                    _okf_relation("APPLICABLE_IN", rid, self.jurisdiction_ids[j_key], source)
                )
            dcc_key = (spec.get("day_count") or "").upper()
            if dcc_key in self.dcc_ids:
                relations.append(
                    _okf_relation("USES_DAY_COUNT", rid, self.dcc_ids[dcc_key], source)
                )

        return entities, relations

    def extract_from_document(
        self,
        text: str,
        source: str,
        *,
        doc_format: str = "document",
    ) -> Tuple[List[Dict], List[Dict], Dict]:
        """Extract MAS entities, asset-class links, and driver evidence from one doc."""
        entities: List[Dict] = []
        relations: List[Dict] = []

        # EvidenceDocument anchor
        doc_id, doc_ent = self.registry.get_or_create(
            "EvidenceDocument",
            source,
            properties={
                "title": source,
                "publisher": "C:\\mas",
                "format": doc_format,
                "jurisdiction": "GLOBAL",
                "text_length": len(text),
            },
            source=source,
        )
        entities.append(_okf_entity(doc_ent))

        # 1. Detect Jurisdictions mentioned
        detected_jurisdictions: Dict[str, int] = {}
        for j_key, patterns in self._jurisdiction_patterns.items():
            hits = sum(len(p.findall(text)) for p in patterns)
            if hits > 0 and j_key in self.jurisdiction_ids:
                detected_jurisdictions[j_key] = hits
                relations.append(
                    _okf_relation(
                        "APPLICABLE_IN",
                        doc_id,
                        self.jurisdiction_ids[j_key],
                        source,
                        properties={"mentions": hits},
                    )
                )

        # 2. Detect Reference Rates
        detected_rates: Dict[str, int] = {}
        for rate_name, pat in self._rate_patterns.items():
            hits = len(pat.findall(text))
            if hits > 0 and rate_name in self.rate_ids:
                detected_rates[rate_name] = hits
                relations.append(
                    _okf_relation(
                        "REFERENCES_RATE",
                        doc_id,
                        self.rate_ids[rate_name],
                        source,
                        properties={"mentions": hits},
                    )
                )

        # 3. Detect Day Count Conventions
        detected_dccs: Dict[str, int] = {}
        for m in self._dcc_pattern.finditer(text):
            dcc = m.group(1).upper()
            detected_dccs[dcc] = detected_dccs.get(dcc, 0) + 1
        for dcc, hits in detected_dccs.items():
            did, dent = self.registry.get_or_create(
                "DayCountConvention",
                dcc,
                properties={"name": dcc, "category": "day_count"},
                source=source,
            )
            self.dcc_ids[dcc] = did
            entities.append(_okf_entity(dent))
            relations.append(
                _okf_relation(
                    "USES_DAY_COUNT",
                    doc_id,
                    did,
                    source,
                    properties={"mentions": hits},
                )
            )

        # 4. Detect Asset Classes & Instruments -> BELONGS_TO_ASSET_CLASS
        detected_asset_classes: Dict[str, int] = {}
        detected_instruments = 0
        for ac_key, kw_pats in self._asset_class_patterns.items():
            ac_id = self.asset_class_ids.get(ac_key)
            ac_hits = 0
            for kw, pat in kw_pats:
                matches = pat.findall(text)
                if not matches:
                    continue
                hit_count = len(matches)
                ac_hits += hit_count
                detected_instruments += 1
                iid, ient = self.registry.get_or_create(
                    "Instrument",
                    kw.title(),
                    properties={
                        "instrument_type": kw.lower(),
                        "asset_class": ac_key,
                        "domain": self.ontology["asset_classes"][ac_key].get("domain", "mas"),
                        "currency": "MULTI",
                        "source_document": source,
                    },
                    source=source,
                )
                entities.append(_okf_entity(ient))
                if ac_id:
                    relations.append(
                        _okf_relation("BELONGS_TO_ASSET_CLASS", iid, ac_id, source)
                    )
                relations.append(
                    _okf_relation(
                        "SUPPORTED_BY",
                        iid,
                        doc_id,
                        source,
                        properties={"mentions": hit_count},
                    )
                )
            if ac_hits > 0:
                detected_asset_classes[ac_key] = ac_hits

        # 5. Detect ValuationDrivers (T-1 vs T attribution evidence)
        detected_drivers: Dict[str, int] = {}
        for d_key, kw_pats in self._driver_patterns.items():
            vid = self.driver_ids.get(d_key)
            if not vid:
                continue
            d_hits = 0
            matched_terms: List[str] = []
            for kw, pat in kw_pats:
                cnt = len(pat.findall(text))
                if cnt > 0:
                    d_hits += cnt
                    if len(matched_terms) < 6:
                        matched_terms.append(kw)
            if d_hits > 0:
                detected_drivers[d_key] = d_hits
                relations.append(
                    _okf_relation(
                        "SUPPORTED_BY",
                        vid,
                        doc_id,
                        source,
                        properties={
                            "mentions": d_hits,
                            "matched_terms": matched_terms,
                        },
                    )
                )

        stats = {
            "source": source,
            "chars": len(text),
            "asset_classes": detected_asset_classes,
            "valuation_drivers": detected_drivers,
            "jurisdictions": detected_jurisdictions,
            "reference_rates": detected_rates,
            "day_count_conventions": detected_dccs,
            "instrument_matches": detected_instruments,
        }
        return entities, relations, stats
