# Setup script for Global Fixed Income Knowledge Base
# Run in PowerShell: .\setup.ps1

Write-Host "=== Global Fixed Income KB Setup ===" -ForegroundColor Cyan

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Definition
Set-Location $projectRoot

# 1. Create virtual environment
Write-Host "Creating virtual environment..." -ForegroundColor Yellow
python -m venv .venv

# 2. Activate
Write-Host "Activating virtual environment..." -ForegroundColor Yellow
. .venv\Scripts\Activate.ps1

# 3. Install dependencies
Write-Host "Installing core dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt

# 4. Optional extras
Write-Host "Installing optional extras (neo4j, chromadb, pymupdf)..." -ForegroundColor Yellow
pip install neo4j chromadb pymupdf

# 5. Install in editable mode
Write-Host "Installing package in editable mode..." -ForegroundColor Yellow
pip install -e .

# 6. Link data directories
Write-Host "Linking source data directories..." -ForegroundColor Yellow
$chaptersTarget = "C:\mas\fixed-income-practice-and-theory\chapters"
$chaptersLink = "data\chapters"
if (-not (Test-Path $chaptersLink)) {
    New-Item -ItemType SymbolicLink -Path $chaptersLink -Target $chaptersTarget
    Write-Host "Linked chapters: $chaptersLink -> $chaptersTarget"
} else {
    Write-Host "Chapters link already exists"
}

$textsTarget = "C:\mas"
$textsLink = "data\texts"
if (-not (Test-Path $textsLink)) {
    New-Item -ItemType SymbolicLink -Path $textsLink -Target $textsTarget
    Write-Host "Linked texts: $textsLink -> $textsTarget"
} else {
    Write-Host "Texts link already exists"
}

# 7. Run ingestion
Write-Host "Running initial ingestion..." -ForegroundColor Yellow
okf-ingest --chapters-dir data/chapters --text-dir data/texts --out-dir kb --neo4j

Write-Host ""
Write-Host "=== Setup complete! ===" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Review kb/index.md for the human-readable index"
Write-Host "  2. Load kb/neo4j.cypher into Neo4j"
Write-Host "  3. Import kb/documents.jsonl into ChromaDB"
Write-Host "  4. Explore with: python -m okf_kb.cli --help"
