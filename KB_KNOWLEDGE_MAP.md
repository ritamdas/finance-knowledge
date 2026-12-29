# Global Fixed Income Knowledge Base

**Source:** `C:\mas` — Fixed Income Knowledge Base Architecture Blueprint
**Generated:** 20 December 2026
**Format:** Open Knowledge Format (OKF)
**Stats:** 8,108 entities | 20,235 relations | 208 source documents

---

## Table of Contents

1. [Overview](#overview)
2. [Source Documents](#source-documents)
3. [Global Ontology](#global-ontology)
4. [Instrument Taxonomy](#instrument-taxonomy)
5. [Day Count Conventions](#day-count-conventions)
6. [Calculation Methods](#calculation-methods)
7. [Knowledge Graph (Neo4j)](#knowledge-graph-neo4j)
8. [Vector Database (ChromaDB)](#vector-database-chromadb)
9. [Usage Guide](#usage-guide)

---

## Overview

This knowledge base explains daily fixed-income market-value movements between T and T-1 with auditable evidence. It covers US, EMEA, and APAC markets across all fixed-income families: government, corporate, money market, securitized products, loans, repo, and rates/credit-linked instruments.

**Primary objective:** Explain why an account's fixed-income market value changed between T and T-1, identify expected and unexpected movements, and trace each explanation to instrument terms, transactions, corporate actions, market inputs, accounting adjustments, and source evidence.

**Architecture:** Temporal knowledge graph (Neo4j) + deterministic calculation engine + instrument/market reference data + provenance-aware document repository (ChromaDB) + reconciliation engine + LLM reasoning layer.

---

## Source Documents

The knowledge base ingests **208 documents** from `C:\mas`, including:

### Fixed-Income Core Texts

| Document | Type | Pages/Slides | Relevance |
|---|---|---|---|
| `Bruce Tuckman Fixed Income Securities.pdf` | PDF | 511 pages | Core fixed-income text — pricing, yield, risk, accrual |
| `the-handbook-of-financial-instruments-fabozzi.pdf` | PDF | 862 pages | Fixed-income instrument reference |
| `Options Futures and Other Derivatives by John C Hull.PDF` | PDF | 863 pages | Hull's derivatives bible — IRS, swaps, options on bonds |
| `Options, Futures and Other Derivatives 8th John Hull.pdf` | PDF | 869 pages | Hull 8th edition — derivatives pricing |
| `(Wiley Finance) John C. Hull-Risk Management and Financial Institutions.pdf` | PDF | 743 pages | Credit risk, financial institutions |
| `fixed_income_securities.txt` | Text | N/A | Bruce Tuckman full text |
| `Global_Fixed_Income_Knowledge_Base_Blueprint.pdf` | PDF | 14 pages | Architecture blueprint (this project's spec) |
| `fixed_income_securities_valuation_risk.pdf` | PDF | 1 page | Valuation & risk reference |
| `Box-Spreads-Paper_2025.pdf` | PDF | 5 pages | Rates/credit-linked instruments, arbitrage |
| `options-strategies-quick-guide-2025.pdf` | PDF | 35 pages | Options/fixed-income hybrid strategies |
| `principles-finance_-_WEB.pdf` | PDF | 629 pages | General finance foundations |
| `David G. Luenberger-Investment Science.pdf` | PDF | 510 pages | Investment science foundations |
| `(Wiley Finance Series) Carol Alexander-Market Risk Analysis.pdf` | PDF | 320 pages | Market risk quantification |

### MIT 15.433 Fixed Income Course Materials

| Document | Type | Pages | Topic |
|---|---|---|---|
| `1543313fixedincome1.pdf` | PDF | 22 pages | Fixed Income 1 |
| `1543314fixedincome2.pdf` | PDF | 14 pages | Fixed Income 2 |
| `1543315fixedincome3.pdf` | PDF | 32 pages | Fixed Income 3 |
| `1543317creditrisk1.pdf` | PDF | 15 pages | Credit Risk 1 |
| `1543318creditrisk2.pdf` | PDF | 22 pages | Credit Risk 2 |
| `1543316riskmanagement.pdf` | PDF | 27 pages | Risk Management |
| `154336capm1.pdf` | PDF | 20 pages | CAPM 1 |
| `154337capm2.pdf` / `154337capm2A.pdf` | PDF | 25+25 pages | CAPM 2 |
| `154331introduction.pdf` | PDF | 26 pages | Introduction |
| `154333portfolio1.pdf` | PDF | 20 pages | Portfolio 1 |
| `154334portfolio2.pdf` | PDF | 19 pages | Portfolio 2 |
| `154335portfolio3.pdf` | PDF | 15 pages | Portfolio 3 |
| `154332random_walk.pdf` | PDF | 27 pages | Random walk |
| `1543321a_hedge_funds.pdf` | PDF | 16 pages | Hedge funds |
| `1543320a_active_management.pdf` | PDF | 43 pages | Active management |
| `1543322marketefficiency.pdf` | PDF | 11 pages | Market efficiency |
| `1543323Commodities.pdf` | PDF | 13 pages | Commodities |
| `1543310equityoption1.pdf` | PDF | 28 pages | Equity options 1 |
| `1543311equityoption2.pdf` | PDF | 11 pages | Equity options 2 |
| `1543319securityanalysis.pdf` | PDF | 16 pages | Security analysis |
| `MIT15_401F08_lec04.pdf` | PDF | 66 pages | MIT lecture 4 |
| `MIT15_401F08_lec08.pdf` | PDF | 33 pages | MIT lecture 8 |
| `MIT15_401F08_lec10.pdf` | PDF | 31 pages | MIT lecture 10 |

### Markdown Chapters (52 chapters)

From `C:\mas\fixed-income-practice-and-theory\chapters/`:

- **Ch01–Ch04:** Market quoting, calendars, TVM, discount factors, money market building blocks
- **Ch05–Ch07:** Fixed-rate bond pricing, YTM, bond return decomposition
- **Ch08–Ch10:** Spreads, repo funding, treasury microstructure
- **Ch11–Ch17:** DV01, duration, convexity, key-rate DV01, curve construction
- **Ch18–Ch22:** OIS discounting, multi-curve, tenor basis, cross-currency
- **Ch23–Ch27:** Treasury futures, STIR futures, IRS mechanics, swap spreads
- **Ch28–Ch31:** Basis trades, FX spot/forwards, FX swaps, multi-currency risk
- **Ch32–Ch34:** Counterparty exposure, collateral discounting, XVA
- **Ch35–Ch45:** Default/recovery, survival probabilities, CDS mechanics, indices
- **Ch46–Ch52:** Index basis, CDO tranches, correlation, credit trading

### Appendices (A1–A6)

- A1: No arbitrage, numeraires, measure changes
- A2: Short rate models
- A3: HJM framework essentials
- A4: Market models, LMM swap calibration
- A5: Numerical methods (trees, PDE, Monte Carlo)
- A6: Credit portfolio modeling

### John C. Hull Textbook PowerPoint Slides (103 PPTX files)

| Textbook | Slides | Chapters |
|---|---|---|
| Options, Futures, and Other Derivatives, 11th Edition | Ch01–Ch37 | Derivatives pricing, swaps, options |
| Fundamentals of Futures and Options Markets, 9th Edition | Ch01–Ch25 | Derivatives fundamentals |
| Risk Management and Financial Institutions, 6th Edition | Ch01–Ch30 | Risk management |

---

## Global Ontology

The knowledge base follows the blueprint's 14 ontology domains:

| # | Domain | Entities | Coverage |
|---|---|---|---|
| 1 | Instrument taxonomy | All fixed-income families and subtypes | Government, corporate, money market, securitized, loans, repo, rates/credit-linked |
| 2 | Issuer and counterparty | Sovereigns, agencies, corporates, banks, SPVs | Credit ratings, domicile, sector |
| 3 | Contractual terms | Coupon, maturity, call, put, principal, covenants, redemption | Bond terms, swap terms |
| 4 | Cash flow | Coupon, principal, fees, interest, payment schedules | Cashflow schedules |
| 5 | Accrual and amortization | Interest accrual, premium/discount amortization, principal amortization | Day count, accrual periods |
| 6 | Valuation | Clean/dirty price, fair value, market value, valuation models | Bond pricing, swap valuation |
| 7 | Yield and curves | YTM, spot, forward, par, discount factors, spreads | Yield curves, discount curves |
| 8 | Risk | Duration, convexity, DV01, credit, liquidity, optionality | Risk measures |
| 9 | Credit and default | Ratings, PD, recovery, restructuring, credit events | CDS, credit spreads |
| 10 | Corporate actions | Calls, tenders, redemption, maturity, conversion, restructuring | Bond events |
| 11 | Market conventions | Day count, calendars, settlement, compounding, business-day rules | ACT/360, ACT/ACT, 30/360 |
| 12 | Trading and settlement | Trades, repo, clearing, settlement, financing | TRACE, market data |
| 13 | Accounting | Book value, amortized cost, impairment, accounting adjustments | Amortization, impairment |
| 14 | Reconciliation | Movement attribution, position changes, evidence, residuals | T/T-1 movement attribution |

---

## Instrument Taxonomy

Extracted from the markdown chapters and PDFs:

### Government Securities
- Sovereign bonds: fixed, floating, zero-coupon, inflation-linked, callable, perpetual, strips
- Treasury bills, notes, bonds
- Agency debt, supranational debt, sub-sovereign debt

### Corporate Debt
- Investment grade, high yield, private placement
- Senior secured, senior unsecured, subordinated
- Tier 1, Tier 2, AT1, convertible, exchangeable
- Callable, puttable, perpetual

### Money Market
- Commercial paper, certificates of deposit, bankers' acceptances, short-term notes

### Floating-Rate Securities
- FRN, inverse floater, leveraged floater, capped/floored floater, range accrual, CMS-linked

### Inflation-Linked
- CPI-linked, RPI-linked, principal-indexed, coupon-indexed

### Securitized Products
- MBS: agency, non-agency, RMBS, CMBS, pass-through, TBA
- ABS: auto, credit card, student loan, equipment, consumer
- CMO: sequential, PAC, TAC, support, IO, PO
- CLO, CDO, CBO, covered bonds

### Structured Notes
- Credit-, equity- and commodity-linked
- Callable, dual-currency, principal-protected

### Loans
- Term, revolving, syndicated, leveraged, mortgage
- Amortizing, bullet, delayed-draw

### Repo and Securities Financing
- Repo, reverse repo, buy/sell back, securities lending

### Rates and Credit-Linked Instruments
- CDS, IRS, cross-currency swaps, caps, floors, swaptions, bond futures

---

## Day Count Conventions

Extracted from chapters: **ACT/360, ACT/365, 30/360, 30E/360, NL/360**

These are used throughout the knowledge base for accrued interest calculations and yield conversions.

---

## Calculation Methods

Extracted formulas from `$$...$$` and `\boxed{}` blocks across all chapters:

### Key Formulas

| Formula | Domain | Source Chapter |
|---|---|---|
| `Cpn = Fc/m` | Coupon cashflow | Ch05 |
| `CF_i = Cpn` (i=1...N-1), `CF_N = Cpn + F` | Bond cashflow schedule | Ch05 |
| `Dirty price = Clean price + Accrued interest` | Valuation | Ch01, Ch05 |
| `Dirty MV = Nominal × (Clean + AI)/100` | Valuation | Blueprint §4.2 |
| `Reporting-currency MV = Local MV × FX` | FX | Blueprint §4.2 |
| `ΔP ≈ −Dmod × P × Δy + ½ × C × P × (Δy)²` | Rate/spread sensitivity | Blueprint §4.3 |
| `PV = Σ CF_i / (1+r)^t` | Present value | Ch05 |

---

## Knowledge Graph (Neo4j)

### Export File
`C:\mas\global-fixed-income-kb\kb\neo4j.cypher` (3.1 MB)

### Entity Counts

| Label | Count |
|---|---|
| Concept | 4,686 |
| CalculationMethod | 3,153 |
| EvidenceDocument | 208 |
| Instrument | 56 |
| DayCountConvention | 5 |

### Relationship Counts

| Type | Count |
|---|---|
| SUPPORTED_BY | 9,997 |
| PART_OF | 5,526 |
| DERIVES_FROM | 3,718 |
| ISSUED_BY | 930 |
| USES_DAY_COUNT | 64 |

### How to Load into Neo4j

```powershell
# Option 1: Neo4j Browser
# Open Neo4j Browser, paste contents of kb/neo4j.cypher

# Option 2: neo4j-admin import
neo4j-admin database import full --overwrite-destination \
  --nodes=kb/neo4j.cypher \
  --relationships=kb/neo4j.cypher \
  neo4j

# Option 3: cypher-shell
cypher-shell -f kb/neo4j.cypher
```

### Example Cypher Queries

```cypher
// Find all instruments and their day count conventions
MATCH (i:Instrument)-[:USES_DAY_COUNT]->(d:DayCountConvention)
RETURN i.name, d.name

// Find all calculation methods for a chapter
MATCH (c:CalculationMethod)-[:DERIVES_FROM]->(ch:Concept)
WHERE ch.name CONTAINS 'Chapter 5'
RETURN c.name, c.properties.formula

// Find all evidence documents supporting a concept
MATCH (e:EvidenceDocument)<-[:SUPPORTED_BY]-(c:Concept)
RETURN c.name, e.name
```

---

## Vector Database (ChromaDB)

### Export File
`C:\mas\global-fixed-income-kb\kb\documents.jsonl` (251 KB) — ChromaDB-ready

### How to Load into ChromaDB

```powershell
.\.venv\Scripts\Activate.ps1
.venv\Scripts\python.exe -c "
from okf_kb.chroma_export import import_documents
from pathlib import Path

# Import with persistence
import_documents(
    Path('kb/documents.jsonl'),
    collection_name='fixed-income-kb',
    persist_directory='kb/chroma_db'
)
"
```

### Example ChromaDB Queries

```python
from chromadb import PersistentClient

client = PersistentClient(path='kb/chroma_db')
collection = client.get_collection('fixed-income-kb')

# Semantic search
results = collection.query(
    query_texts=["DV01 calculation for floating rate note"],
    n_results=5
)

# Filter by source
results = collection.query(
    query_texts=["credit spread valuation"],
    n_results=5,
    where={"source": {"$eq": "Bruce Tuckman Fixed Income Securities.pdf"}}
)
```

---

## Usage Guide

### Re-ingest After Adding New Files

```powershell
.\.venv\Scripts\Activate.ps1

# 1. Run markdown + text ingestion
python -m okf_kb.cli --chapters-dir data/chapters --text-dir data/texts --out-dir kb --neo4j

# 2. Extract new PDFs/PPTXs
python batch_extract.py --out-dir kb

# 3. Merge extracted documents
python merge_extracted.py --kb-dir kb

# 4. Regenerate Neo4j Cypher
python -c "
from okf_kb.neo4j_export import export_cypher
from pathlib import Path
export_cypher(
    Path('kb/entities.jsonl'),
    Path('kb/relations.jsonl'),
    Path('kb/neo4j.cypher')
)
"
```

### Add a New Source Document

1. Place the file in `C:\mas` or `data/chapters/`
2. Run the appropriate extraction (markdown parser, PDF extractor, or PPTX extractor)
3. Merge into KB using `merge_extracted.py`
4. Regenerate Neo4j Cypher

### Query the Knowledge Base

**Graph queries (Neo4j):** Traverse instrument → coupon → day count → calculation method → evidence document

**Vector queries (ChromaDB):** Semantic search across all 149 source documents

**OKF JSONL:** Direct programmatic access to entities and relations

---

## File Structure

```
C:\mas\global-fixed-income-kb\
├── kb/
│   ├── entities.jsonl        # 8,073 OKF entities
│   ├── relations.jsonl       # 19,097 OKF relations
│   ├── documents.jsonl       # ChromaDB-ready documents
│   ├── neo4j.cypher          # Neo4j import script
│   └── extracted_documents.jsonl  # Raw PDF/PPTX extraction
├── src/okf_kb/
│   ├── schema.py             # OKF type definitions
│   ├── registry.py           # CanonicalRegistry (deduplication)
│   ├── parser.py             # Markdown/text parsers
│   ├── ingest.py             # Main pipeline
│   ├── neo4j_export.py       # Neo4j Cypher export
│   ├── chroma_export.py      # ChromaDB export
│   ├── pdf_extract.py        # PDF + PPTX extraction
│   └── cli.py                # CLI entry point
├── batch_extract.py          # Batch PDF/PPTX extraction
├── merge_extracted.py        # Merge extracted docs into KB
├── config/okf_config.yaml    # Ingestion configuration
├── sources/US/finra.yaml     # FINRA source registry entry
├── okf_schema.json           # OKF schema definition
├── pyproject.toml            # Project config
├── requirements.txt          # Dependencies
├── setup.ps1                 # One-click setup
└── README.md                 # Full usage guide
```

---

## Next Steps

1. **Load Neo4j:** Import `kb/neo4j.cypher` into Neo4j for graph traversal queries
2. **Load ChromaDB:** Import `kb/documents.jsonl` into ChromaDB for semantic search
3. **Add FINRA data:** Once you have FINRA Gateway login, add TRACE bond data as MarketPrice/Spread entities
4. **Add more sources:** SEC EDGAR, ECB, Bank of England, Bank of Japan, etc. (see `sources/US/finra.yaml` template)
5. **Build reconciliation engine:** Use the CalculationMethod entities to implement deterministic T/T-1 movement attribution
