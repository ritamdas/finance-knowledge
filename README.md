# Global Fixed Income Knowledge Base (OKF)

Open Knowledge Format (OKF) knowledge base for explaining daily fixed-income market-value movements between T and T-1, with auditable evidence.

Based on the architecture blueprint: `C:\mas\Global_Fixed_Income_Knowledge_Base_Blueprint.pdf`

## Project Structure

```
global-fixed-income-kb/
├── pyproject.toml            # Project config & entry points
├── requirements.txt          # Python dependencies
├── README.md                 # This file
├── src/
│   └── okf_kb/
│       ├── __init__.py
│       ├── schema.py         # OKF entity/relation type definitions
│       ├── registry.py       # Canonical entity registry (deduplication)
│       ├── parser.py         # Markdown & text parsers
│       ├── ingest.py         # Main ingestion pipeline
│       ├── neo4j_export.py   # Neo4j Cypher export
│       ├── chroma_export.py  # ChromaDB vector export
│       └── cli.py            # Command-line interface
├── config/
│   └── okf_config.yaml       # Ingestion configuration
├── kb/                       # Generated knowledge base artifacts
│   ├── entities.jsonl        # OKF entities (JSONL)
│   ├── relations.jsonl       # OKF relations (JSONL)
│   ├── documents.jsonl       # ChromaDB-ready source documents
│   ├── neo4j.cypher          # Neo4j import script
│   └── index.md              # Human-readable index
├── data/
│   ├── chapters/             # Symlink or copy of markdown chapters
│   └── texts/                # Extracted text files (.txt, .pdf text)
├── tests/
│   └── test_ingest.py        # Unit tests
└── notebooks/
    └── explore.ipynb         # Jupyter notebook for exploration
```

## Quick Start

### 1. Install dependencies

```powershell
# Create virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install core dependencies
pip install -r requirements.txt

# Optional: install with Neo4j + ChromaDB support
pip install -e ".[neo4j,chromadb,pymupdf]"
```

### 2. Link your source data

Option A — Symlink to existing `C:\mas` files:

```powershell
# Link markdown chapters
New-Item -ItemType SymbolicLink -Path "data/chapters" -Target "C:\mas\fixed-income-practice-and-theory\chapters"

# Link extracted text
New-Item -ItemType SymbolicLink -Path "data/texts" -Target "C:\mas"
```

Option B — Copy files:

```powershell
Copy-Item -Path "C:\mas\fixed-income-practice-and-theory\chapters\*" -Destination "data\chapters\" -Recurse
Copy-Item -Path "C:\mas\fixed_income_securities.txt" -Destination "data\texts\"
```

### 3. Run ingestion

```powershell
# Core ingestion (markdown chapters + text files)
okf-ingest --chapters-dir data/chapters --text-dir data/texts --out-dir kb

# Or using python -m
python -m okf_kb.cli --chapters-dir data/chapters --text-dir data/texts --out-dir kb
```

### 4. Load into Neo4j

```powershell
# Start Neo4j (Docker or local install), then:
neo4j-admin database import full --overwrite-destination \
  --nodes=kb/neo4j.cypher \
  --relationships=kb/neo4j.cypher \
  neo4j

# Or execute the Cypher script in Neo4j Browser
```

### 5. Load into ChromaDB

```powershell
python -c "
from okf_kb.chroma_export import import_documents
import_documents('kb/documents.jsonl', collection_name='fixed-income-kb')
"
```

## OKF Schema

The knowledge base uses Google's Open Knowledge Format (OKF):

- **Entities**: Instrument, Issuer, Coupon, CashFlow, DayCountConvention, MarketConvention, YieldCurve, Spread, MarketPrice, CreditRating, CorporateAction, CalculationMethod, Position, Transaction, ValuationMovement, ReconciliationResult, EvidenceDocument, Concept
- **Relations**: ISSUED_BY, HAS_COUPON, REFERENCES_RATE, USES_DAY_COUNT, GENERATES_CASHFLOW, HAS_PRINCIPAL_SCHEDULE, SUBJECT_TO, PRICED_USING, DISCOUNTED_BY, HAS_SPREAD, HAS_OPTIONALITY, AFFECTS, EXPLAINS, SUPPORTED_BY, APPLICABLE_IN, VALID_DURING, HAS_MOVEMENT, HAS_RECONCILIATION, DERIVES_FROM, CITES, DUPLICATE_OF

## Deduplication

The CanonicalRegistry maps surface-form mentions (e.g., "ACT/360", "30/360", "DV01") to canonical entity IDs across all documents. If the same concept appears in multiple chapters, it is stored once with all source documents listed.

## Configuration

Edit `config/okf_config.yaml` to control:
- Which chapters to ingest
- Entity types to extract
- Deduplication rules
- Output format options

## Running Tests

```powershell
pytest tests/
```

## License

MIT
