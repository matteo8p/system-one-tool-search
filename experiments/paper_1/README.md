# PAPER_1 experiment

Runs the experiment in `SPEC/Research/PAPER_1.md`: 5 tool search systems, 5 catalog sizes and 100 requests.

| File | Contents |
|---|---|
| `RESULTS.md`, `RESULTS.tex`, `RESULTS.pdf` | Every result, as tables |
| `results.csv` | One row per conversation, for making charts |
| `paper_v2/` | The paper: `main.tex`, `main.pdf`, references and figures |
| `paper/` | The earlier draft |
| `line_charts/` | Four simple line charts for the paper |
| `paper_charts/` | One chart for each question in `PAPER_1.md` |
| `charts/` | Every chart, as PDF and PNG. `all_charts.pdf` has them all |
| `runs/` | Every conversation, one file per system and catalog size |
| `pilot/` | The small trial run. Not used in the results |
| `catalogs.json` | The tools in each catalog |
| `failures.json` | Why each failed request failed, with a reason |
| `jev_misses.json` | Where Jev's failed searches lost each tool |
| `significance.json`, `shortlist_check.json` | Statistical tests, and how other shortlists rank the tools Jev missed |
| `timing.json`, `tool_tokens.json` | Search times, and the tokens each irrelevant tool uses |
| `reused_tests.json` | Requests that also appear in the old golden set |

## Run it again

Put your API keys in `test.txt` in the repo folder. Finished runs are skipped, so move `runs/` away first to start over. A full run costs about $24.

```bash
cd experiments/paper_1
set -a; source ../../test.txt; set +a
P=../../src/.venv/bin/python
$P catalogs.py    # Build the catalogs
./run_all.sh      # Run everything
$P tokens.py      # Count tokens
$P failures.py    # Label failures. Delete failures.json first to start over
$P jev_misses.py  # Replay Jev's failed searches
$P timing.py      # Time the searches, with nothing else running
$P significance.py    # Test Jev against each system. Makes no API calls
$P shortlist_check.py # Try other shortlists on Jev's misses. Makes no API calls
$P report.py      # Write the report. Makes no API calls
uv run --no-project --with matplotlib,numpy python line_charts.py   # Draw the four line charts
uv run --no-project --with matplotlib,numpy python paper_charts.py  # Draw one chart per question
uv run --no-project --with matplotlib,numpy python charts.py        # Draw the other charts
```
