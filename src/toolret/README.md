# ToolRet

[ToolRet](https://arxiv.org/abs/2503.01763) is a public tool search benchmark with its own requests and correct answers. We use it to check that our results don't depend on tests we wrote ourselves.

Claude isn't involved. Each method ranks the same tools for the same requests, and we compare the rankings.

## Run it

```bash
cd src
uv run --group toolret -m toolret.main
```

This takes a few seconds after the first download, and needs no API keys, because it uses the saved scores in `scores/`.

To measure everything again, delete `scores/` and set `TYPESAFE_API_KEY`. That costs about $0.70 for Jev and takes roughly half an hour on an Apple M5 Max. Results can move slightly, because Jev's scores vary a little between calls.

## How it works

1. **Sample.** Pick 300 random requests, 100 from each of ToolRet's three categories.
2. **Shortlist.** Pick 100 of the 44,453 tools for each request, using BM25, embeddings, or a hybrid of both.
3. **Re-rank.** MiniLM, BGE and Jev each score the BM25 and hybrid shortlists.
4. **Grade.** Compare the top 10 tools with ToolRet's correct answers.

Every request runs twice: alone (`request`), and with the instruction ToolRet provides (`instruction`).

| File | What it does |
|---|---|
| `main.py` | Runs all the steps and prints the results |
| `dataset.py` | Downloads ToolRet and picks the requests |
| `shortlists.py` | BM25, embeddings and hybrid |
| `rerankers.py` | MiniLM, BGE and Jev |
| `metrics.py` | Grades the rankings |
| `scores/` | Saved shortlists and scores from our run |
| `results.json` | The numbers used in the paper |

## Reading the results

- **NDCG@10**: how close the correct tools are to the top. 100 is perfect.
- **Recall@10**: the share of correct tools that are in the top 10.
- **Complete@10**: the share of requests with every correct tool in the top 10.

These numbers aren't directly comparable with the ToolRet paper, because we use a sample and format the tools differently.
