"""Summarize the available lab report without inventing field metrics."""
import argparse
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("report", nargs="?", default="lighthouse.json", type=Path)
args = parser.parse_args()
path = args.report
print(f"### Lab report: {path.name}")
if not path.exists():
    print("Lighthouse report unavailable; production field metrics not measured.")
else:
    report = json.loads(path.read_text())
    if report.get("runtimeError"):
        print("Lighthouse runtime error: lab report invalid.")
    else:
        for name, category in report.get("categories", {}).items():
            score = category.get("score")
            print(f"- {name}: {round(score * 100) if score is not None else 'unavailable'}")
        for name in ("largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time", "total-byte-weight"):
            audit = report.get("audits", {}).get(name, {})
            print(f"- {name}: {audit.get('displayValue', 'unavailable')}")
        requests = report.get("audits", {}).get("network-requests", {}).get("details", {}).get("items", [])
        for item in requests:
            if "/studio-assets/" in item.get("url", "") or item.get("url", "").endswith(":5055/"):
                print(f"- {item['url'].split('/')[-1] or 'Homepage HTML'}: transfer {item.get('transferSize')} bytes; decoded {item.get('resourceSize')} bytes")
        print("- Lab only; production field INP and Core Web Vitals require real-user data.")
