import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
suite = sys.argv[1] if len(sys.argv) > 1 else "tasks"
for path in sorted(RESULTS.glob("*.json"), reverse=True):
    data = json.loads(path.read_text(encoding="utf-8"))
    if suite in data:
        print(path.name)
        for item in data[suite]["details"]:
            print(json.dumps(item, indent=2))
        break
else:
    print(f"No saved results for '{suite}'. Run: python -m evals.run --suite {suite}")
