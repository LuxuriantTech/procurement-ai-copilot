from __future__ import annotations

import argparse
import json
from pathlib import Path

from ml_matching import evaluate


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue baseline, ML et hybride hors familles.")
    parser.add_argument("--iterations", type=int, default=100)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    result = evaluate(latency_iterations=args.iterations)
    rendered = json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(f"{rendered}\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
