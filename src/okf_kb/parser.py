"""Parsers for markdown chapters and plain text files.

Extracts entities, relations, and source documents from fixed-income
educational material and normalizes them into OKF format.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import List, Tuple

from okf_kb.registry import CanonicalRegistry


class ChapterParser:
    """Parse a fixed-income markdown chapter into OKF entities/relations."""

    def __init__(self, registry: CanonicalRegistry) -> None:
        self.reg = registry

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def parse_file(self, path: Path) -> Tuple[List[dict], List[dict], List[dict]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        return self.parse_text(text, source=path.name)

    def parse_text(
        self, text: str, source: str = "unknown"
    ) -> Tuple[List[dict], List[dict], List[dict]]:
        entities: List[dict] = []
        relations: List[dict] = []
        documents: List[dict] = []

        # ── Document-level entity ────────────────────────────────────
        doc_id, doc_ent = self.reg.get_or_create(
            "EvidenceDocument",
            source,
            properties={
                "title": source,
                "publisher": "fixed-income-practice-and-theory",
                "format": "markdown",
                "jurisdiction": "GLOBAL",
            },
            source=source,
        )
        entities.append(self._okf_entity(doc_ent))
        documents.append({
            "id": doc_id,
            "text": text[:4000],  # ChromaDB chunk
            "metadata": {"source": source, "type": "chapter", "doc_id": doc_id},
        })

        # ── Chapter title ────────────────────────────────────────────
        # Match "Chapter N: Title" or appendix files
        chapter_match = re.match(r"# Chapter\s+(\d+):\s*(.+)", text, re.MULTILINE)
        appendix_match = re.match(r"# (appendix_\w+)", text, re.MULTILINE)

        if chapter_match:
            chapter_num = chapter_match.group(1)
            chapter_title = chapter_match.group(2).strip()
            chapter_label = f"Chapter {chapter_num}: {chapter_title}"
        elif appendix_match:
            appendix_name = appendix_match.group(1)
            chapter_num = appendix_name
            chapter_title = appendix_name.replace("_", " ").title()
            chapter_label = f"Appendix {appendix_name}"
        else:
            chapter_num = "?"
            chapter_title = source
            chapter_label = source

        chap_id, _ = self.reg.get_or_create(
            "Concept",
            chapter_label,
            properties={
                "definition": f"Fixed income knowledge {chapter_label}",
                "category": "chapter",
                "chapter_number": chapter_num,
            },
            source=source,
        )
        entities.append(self._okf_entity(self.reg.id_to_entity[chap_id]))
        relations.append(self._okf_relation("SUPPORTED_BY", chap_id, doc_id, source))

        # ── Section headings as concepts ─────────────────────────────
        for m in re.finditer(r"^##+\s+(.+)$", text, re.MULTILINE):
            heading = m.group(1).strip()
            if heading.lower() in (
                "introduction", "learning objectives", "prerequisites", "follow-on"
            ):
                continue
            hid, _ = self.reg.get_or_create(
                "Concept",
                heading,
                properties={"category": "section", "chapter": chapter_num},
                source=source,
            )
            entities.append(self._okf_entity(self.reg.id_to_entity[hid]))
            relations.append(self._okf_relation("PART_OF", hid, chap_id, source))

        # ── Display formulas ($$...$$) ───────────────────────────────
        for i, m in enumerate(re.finditer(r"\$\$(.+?)\$\$", text, re.DOTALL)):
            formula = m.group(1).strip()[:500]
            fid, _ = self.reg.get_or_create(
                "CalculationMethod",
                f"Formula {chapter_num}.{i + 1}",
                properties={"formula": formula, "source_chapter": chapter_num},
                source=source,
            )
            entities.append(self._okf_entity(self.reg.id_to_entity[fid]))
            relations.append(self._okf_relation("DERIVES_FROM", fid, chap_id, source))

        # ── Boxed inline formulas (\boxed{...}) ──────────────────────
        for i, m in enumerate(re.finditer(r"\\boxed\{([^}]+)\}", text)):
            formula = m.group(1).strip()[:500]
            fid, _ = self.reg.get_or_create(
                "CalculationMethod",
                f"BoxedFormula {chapter_num}.{i + 1}",
                properties={"formula": formula, "source_chapter": chapter_num},
                source=source,
            )
            entities.append(self._okf_entity(self.reg.id_to_entity[fid]))
            relations.append(self._okf_relation("DERIVES_FROM", fid, chap_id, source))

        # ── Instrument-type mentions (heuristic) ─────────────────────
        instrument_keywords = [
            "bond", "note", "bill", "swap", "future", "frn", "floating-rate",
            "mbs", "abs", "cmo", "cdo", "tba", "repo", "cds", "treasury",
            "inflation-linked", "zero-coupon", "callable", "puttable",
            "convertible", "perpetual",
        ]
        found_instruments = set()
        for kw in instrument_keywords:
            if re.search(rf"\b{re.escape(kw)}\b", text, re.IGNORECASE):
                found_instruments.add(kw)

        for inst_name in found_instruments:
            iid, _ = self.reg.get_or_create(
                "Instrument",
                inst_name.title(),
                properties={"instrument_type": inst_name, "domain": "fixed_income"},
                source=source,
            )
            entities.append(self._okf_entity(self.reg.id_to_entity[iid]))
            relations.append(self._okf_relation("ISSUED_BY", iid, chap_id, source))

        # ── Day-count conventions ────────────────────────────────────
        for m in re.finditer(
            r"\b(ACT/ACT|ACT/360|ACT/365|30/360|30E/360|NL/360)\b", text
        ):
            dcc = m.group(1)
            did, _ = self.reg.get_or_create(
                "DayCountConvention",
                dcc,
                properties={"name": dcc, "category": "day_count"},
                source=source,
            )
            entities.append(self._okf_entity(self.reg.id_to_entity[did]))
            relations.append(self._okf_relation("USES_DAY_COUNT", chap_id, did, source))

        # ── Concept definitions (X is/are/means/defined as Y) ─────────
        for m in re.finditer(
            r"([A-Z][a-zA-Z\s]+)\s+(?:is|are|refers to|means|defined as)\s+([^.]{10,200})",
            text,
        ):
            concept_name = m.group(1).strip()
            definition = m.group(2).strip()
            if len(concept_name) < 60 and any(
                w in concept_name.lower()
                for w in [
                    "rate", "price", "yield", "spread", "duration", "convexity",
                    "dv01", "pv01", "accrual", "discount", "forward", "spot",
                    "par", "convention",
                ]
            ):
                cid, _ = self.reg.get_or_create(
                    "Concept",
                    concept_name,
                    properties={"definition": definition, "category": "financial_concept"},
                    source=source,
                )
                entities.append(self._okf_entity(self.reg.id_to_entity[cid]))
                relations.append(self._okf_relation("PART_OF", cid, chap_id, source))

        return entities, relations, documents

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _okf_entity(ent: dict) -> dict:
        return {
            "id": ent["id"],
            "type": ent["type"],
            "name": ent["name"],
            "properties": ent["properties"],
            "sources": sorted(list(ent["sources"])),
            "created_at": ent["created_at"],
        }

    @staticmethod
    def _okf_relation(
        rel_type: str,
        source_id: str,
        target_id: str,
        source: str,
        properties: Optional[dict] = None,
    ) -> dict:
        rel_id = "REL-" + hashlib.sha1(
            f"{rel_type}:{source_id}:{target_id}:{source}".encode()
        ).hexdigest()[:12]
        return {
            "id": rel_id,
            "type": rel_type,
            "source_id": source_id,
            "target_id": target_id,
            "properties": properties or {},
            "sources": [source],
        }


# ----------------------------------------------------------------------
# Plain text file parser
# ----------------------------------------------------------------------
def parse_text_file(
    path: Path, registry: CanonicalRegistry
) -> Tuple[List[dict], List[dict], List[dict]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    parser = ChapterParser(registry)
    return parser.parse_text(text, source=path.name)
