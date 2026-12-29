"""Unit tests for the OKF ingestion pipeline."""

import json
import tempfile
from pathlib import Path

from okf_kb.registry import CanonicalRegistry
from okf_kb.parser import ChapterParser
from okf_kb.schema import validate_entity, validate_relation, OKF_ENTITY_TYPES


def test_registry_deduplication():
    reg = CanonicalRegistry()
    eid1, _ = reg.get_or_create("Concept", "ACT/360", source="ch1.md")
    eid2, _ = reg.get_or_create("Concept", "ACT/360", source="ch2.md")
    assert eid1 == eid2, "Same concept should map to same ID"
    ent = reg.id_to_entity[eid1]
    assert "ch1.md" in ent["sources"]
    assert "ch2.md" in ent["sources"]


def test_entity_validation():
    valid = {
        "id": "CONCEPT-0001",
        "type": "Concept",
        "name": "DV01",
        "properties": {
            "definition": "Dollar value of 01 basis point change",
            "category": "financial_concept",
            "units": "currency per bp",
        },
    }
    assert validate_entity(valid) == []

    missing = {
        "id": "CONCEPT-0002",
        "type": "Concept",
        "name": "Test",
        "properties": {},  # missing definition
    }
    errors = validate_entity(missing)
    assert len(errors) > 0


def test_relation_validation():
    valid = {
        "id": "REL-0001",
        "type": "ISSUED_BY",
        "source_id": "INSTR-0001",
        "target_id": "ISSUER-0001",
        "properties": {},
        "sources": ["ch1.md"],
    }
    assert validate_relation(valid) == []

    invalid = {
        "id": "REL-0002",
        "type": "INVALID_TYPE",
        "source_id": "INSTR-0001",
        "target_id": "ISSUER-0001",
    }
    errors = validate_relation(invalid)
    assert len(errors) > 0


def test_chapter_parser(tmp_path):
    # Create a sample chapter
    chapter = """# Chapter 1: Test Chapter

## 1.1 Introduction

This chapter covers ACT/360 and ACT/ACT day count conventions.

The formula is $$PV = \\sum CF_i / (1+r)^t$$.

DV01 is defined as the dollar value of a 1bp change in yield.
"""
    md_file = tmp_path / "chapter_01_test.md"
    md_file.write_text(chapter, encoding="utf-8")

    reg = CanonicalRegistry()
    parser = ChapterParser(reg)
    entities, relations, documents = parser.parse_file(md_file)

    assert len(documents) == 1
    assert documents[0]["metadata"]["source"] == "chapter_01_test.md"

    # Check that ACT/360 and ACT/ACT were extracted as DayCountConvention
    dcc_entities = [e for e in entities if e["type"] == "DayCountConvention"]
    dcc_names = {e["name"] for e in dcc_entities}
    assert "ACT/360" in dcc_names
    assert "ACT/ACT" in dcc_names

    # Check that DV01 was extracted as Concept
    concept_entities = [e for e in entities if e["type"] == "Concept"]
    concept_names = {e["name"] for e in concept_entities}
    assert "DV01" in concept_names

    # Check that formula was extracted
    calc_entities = [e for e in entities if e["type"] == "CalculationMethod"]
    assert len(calc_entities) >= 1

    # Check relations exist
    assert len(relations) > 0


def test_jsonl_output_structure(tmp_path):
    """Verify that output JSONL records have required OKF fields."""
    reg = CanonicalRegistry()
    reg.get_or_create("Concept", "Test Concept", properties={"definition": "a test"}, source="test.md")
    reg.get_or_create("Instrument", "Test Bond", properties={"instrument_type": "bond", "currency": "USD"}, source="test.md")
    reg.get_or_create("Relation", "TEST_REL", source="test.md")  # will be skipped, not a valid type

    entities = reg.entities()
    for e in entities:
        assert "id" in e
        assert "type" in e
        assert "name" in e
        assert "properties" in e
        assert "sources" in e
        assert "created_at" in e
        assert e["type"] in OKF_ENTITY_TYPES
