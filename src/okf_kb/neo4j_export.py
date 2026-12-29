"""Export OKF knowledge base to Neo4j Cypher import script."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List


def export_cypher(
    entities_path: Path,
    relations_path: Path,
    output_path: Path,
) -> None:
    """Write a Neo4j Cypher import script from OKF JSONL files."""
    entities = _read_jsonl(entities_path)
    relations = _read_jsonl(relations_path)

    lines: List[str] = []
    lines.append("// Neo4j import — Global Fixed Income Knowledge Base (OKF)")
    lines.append("// Execute in Neo4j Browser or cypher-shell")
    lines.append("")

    # Constraints
    lines.append("// Constraints")
    entity_types = sorted({e["type"] for e in entities})
    for etype in entity_types:
        lines.append(
            f"CREATE CONSTRAINT {etype}_id IF NOT EXISTS "
            f"FOR (n:{etype}) REQUIRE n.id IS UNIQUE;"
        )
    lines.append("")

    # Node import
    lines.append("// Node import")
    for ent in entities:
        name_escaped = ent["name"].replace("'", "\\'")
        props = ent.get("properties", {})
        set_clauses = [f"n.name = '{name_escaped}'"]
        for k, v in props.items():
            if v is not None:
                v_str = str(v).replace("'", "\\'")
                set_clauses.append(f"n.{k} = '{v_str}'")
        set_clause = ", ".join(set_clauses)
        lines.append(
            f"MERGE (n:{ent['type']} {{id: '{ent['id']}'}}) "
            f"SET {set_clause};"
        )
    lines.append("")

    # Relationship import
    lines.append("// Relationship import")
    for rel in relations:
        src = rel["source_id"]
        tgt = rel["target_id"]
        rtype = rel["type"]
        rid = rel["id"]
        lines.append(
            f"MATCH (a {{id: '{src}'}}), (b {{id: '{tgt}'}}) "
            f"MERGE (a)-[r:{rtype} {{id: '{rid}'}}]->(b) "
            f"SET r.source_id = '{src}', r.target_id = '{tgt}';"
        )
    lines.append("")

    Path(output_path).write_text("\n".join(lines), encoding="utf-8")
    print(f"Neo4j Cypher written to {output_path} ({len(entities)} nodes, {len(relations)} relationships)")


def _read_jsonl(path: Path) -> List[dict]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records
