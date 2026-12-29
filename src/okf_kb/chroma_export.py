"""Export OKF documents to ChromaDB vector database."""

from __future__ import annotations

import json
from pathlib import Path
from typing import List


def import_documents(
    documents_path: Path,
    collection_name: str = "fixed-income-kb",
    persist_directory: str | None = None,
) -> int:
    """Import OKF documents into ChromaDB.

    Returns the number of documents imported.
    """
    try:
        import chromadb
    except ImportError:
        raise ImportError(
            "chromadb is not installed. Install with: pip install chromadb"
        )

    records = _read_jsonl(documents_path)

    client = chromadb.PersistentClient(path=persist_directory) if persist_directory else chromadb.Client()
    collection = client.get_or_create_collection(name=collection_name)

    ids = [r["id"] for r in records]
    texts = [r["text"] for r in records]
    metadatas = [r["metadata"] for r in records]

    collection.add(ids=ids, documents=texts, metadatas=metadatas)
    print(f"Imported {len(records)} documents into ChromaDB collection '{collection_name}'")
    return len(records)


def _read_jsonl(path: Path) -> List[dict]:
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records
