import json
from pathlib import Path

base_path = Path("watches.json")
existing = json.loads(base_path.read_text(encoding="utf-8"))
by_id = {w["id"]: w for w in existing}

for part in sorted(Path("data").glob("part*.json")):
    items = json.loads(part.read_text(encoding="utf-8"))
    for w in items:
        by_id[w["id"]] = w

merged = list(by_id.values())
base_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Gotowe: {len(merged)} modeli / {len(set(w['brand'] for w in merged))} marek.")