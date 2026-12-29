"""Canonical entity registry with cross-document deduplication.

Maps surface-form mentions (e.g. "ACT/360", "DV01", "SOFR") to canonical
OKF entity IDs. If the same concept appears in multiple documents, it is
stored once with all source documents listed.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, Optional, Set


class CanonicalRegistry:
    """Thread-unsafe registry for canonical OKF entities."""

    def __init__(self) -> None:
        self.name_to_id: Dict[str, str] = {}      # lowercased name -> canonical id
        self.id_to_entity: Dict[str, dict] = {}   # canonical id -> entity dict
        self.counters: Dict[str, int] = {}        # entity_type -> running counter

    def _next_id(self, etype: str) -> str:
        self.counters[etype] = self.counters.get(etype, 0) + 1
        return f"{etype.upper()}-{self.counters[etype]:04d}"

    def get_or_create(
        self,
        etype: str,
        name: str,
        properties: Optional[dict] = None,
        source: Optional[str] = None,
    ) -> tuple[str, dict]:
        """Get existing entity or create a new one.

        Returns (entity_id, entity_dict). Properties are merged — existing
        values are never overwritten by new ones.
        """
        key = name.strip().lower()
        if key in self.name_to_id:
            eid = self.name_to_id[key]
            ent = self.id_to_entity[eid]
            if properties:
                for k, v in properties.items():
                    if k not in ent["properties"] or ent["properties"][k] is None:
                        ent["properties"][k] = v
            if source:
                ent["sources"].add(source)
            return eid, ent

        eid = self._next_id(etype)
        ent = {
            "id": eid,
            "type": etype,
            "name": name.strip(),
            "properties": properties or {},
            "sources": {source} if source else set(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        self.name_to_id[key] = eid
        self.id_to_entity[eid] = ent
        return eid, ent

    def get_id(self, name: str) -> Optional[str]:
        """Return canonical id for a name, or None if not registered."""
        return self.name_to_id.get(name.strip().lower())

    def entities(self) -> list[dict]:
        """Return all registered entities as OKF dicts."""
        result = []
        for ent in self.id_to_entity.values():
            result.append({
                "id": ent["id"],
                "type": ent["type"],
                "name": ent["name"],
                "properties": ent["properties"],
                "sources": sorted(list(ent["sources"])),
                "created_at": ent["created_at"],
            })
        return result

    def entity_count(self) -> int:
        return len(self.id_to_entity)
