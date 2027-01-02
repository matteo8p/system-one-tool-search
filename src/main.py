"""Runs one search method over the test cases.

Example: uv run --env-file .env main.py configs/jev.json --sizes 500 --tests 5
"""

import argparse
import json
from pathlib import Path

from runner.experiment import Experiment, summarize

ROOT = Path(__file__).parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("config", type=Path)
    parser.add_argument("--sizes", type=int, nargs="+", help="catalog sizes, instead of the config's")
    parser.add_argument("--tests", type=int, help="run only this many test cases")
    parser.add_argument("--out", type=Path, default=ROOT.parent / "runs" / "local", help="where to save")
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    for size in args.sizes or config["catalog_sizes"]:
        name = f"{args.config.stem}_{size}" + (f"_{args.tests}tests" if args.tests else "")
        output = args.out / f"{name}.json"
        if output.exists():
            print(f"{name}: already done, in {output}")
            continue
        print(f"{name}: running")
        results = Experiment(config, ROOT, size, args.tests).run(output)
        print(f"{name}: {summarize(results)}\nSaved to {output}")


if __name__ == "__main__":
    main()
