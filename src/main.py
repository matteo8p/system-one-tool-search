"""Usage: uv run main.py configs/bm25_large.json"""

import json
import sys
from datetime import datetime
from pathlib import Path

from runner.evaluation import Evaluation

ROOT = Path(__file__).parent


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    config_path = Path(sys.argv[1])
    evaluation = Evaluation(json.loads(config_path.read_text()), ROOT)
    results = evaluation.run()

    output = ROOT / "results" / f"{config_path.stem}_{datetime.now():%Y-%m-%d_%H%M%S}.json"
    evaluation.save(output, results)
    print(json.dumps(evaluation.summarize(results), indent=2))
    print(f"Saved to {output}")


if __name__ == "__main__":
    main()
