import json
from collections import Counter, defaultdict

# Read all entities
entities = []
with open('kb/entities.jsonl') as f:
    for line in f:
        entities.append(json.loads(line))

# Read all relations
relations = []
with open('kb/relations.jsonl') as f:
    for line in f:
        relations.append(json.loads(line))

# Group entities by type
by_type = defaultdict(list)
for e in entities:
    by_type[e['type']].append(e)

print('=== ENTITY TYPES ===')
for t in sorted(by_type.keys()):
    print(f'{t}: {len(by_type[t])}')

print('\n=== SAMPLE INSTRUMENTS ===')
for e in by_type.get('Instrument', [])[:20]:
    props = e.get('properties', {})
    print(f'  {e["id"]}: {e["name"]} -> type={props.get("instrument_type","")}')

print('\n=== SAMPLE DAY COUNT CONVENTIONS ===')
for e in by_type.get('DayCountConvention', [])[:10]:
    props = e.get('properties', {})
    print(f'  {e["id"]}: {e["name"]} -> {props}')

print('\n=== SAMPLE CALCULATION METHODS (first 10) ===')
for e in by_type.get('CalculationMethod', [])[:10]:
    props = e.get('properties', {})
    formula = props.get('formula', '')
    print(f'  {e["id"]}: {e["name"]} -> {formula[:80]}')

print('\n=== RELATION TYPES ===')
rel_types = Counter(r['type'] for r in relations)
for t, c in rel_types.most_common():
    print(f'  {t}: {c}')

print('\n=== SAMPLE RELATIONS ===')
for r in relations[:10]:
    print(f'  {r["source_id"]} --[{r["type"]}]--> {r["target_id"]}')

# Instruments with sources
print('\n=== INSTRUMENTS WITH SOURCES ===')
for e in by_type.get('Instrument', []):
    print(f'  {e["name"]} ({e["id"]}) sources: {e.get("sources", [])}')
