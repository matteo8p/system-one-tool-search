#!/bin/bash
# Runs the whole experiment: 5 systems x 5 catalog sizes x 100 tests.
# Regex, BM25 and Jev search on remote servers, so every size runs at once.
# Embeddings and MiniLM use this computer's CPU, so they run one size at a time.
# Reads ANTHROPIC_API_KEY and TYPESAFE_API_KEY from test.txt in the repo folder.
cd "$(dirname "$0")"
set -a; source ../../test.txt; set +a
for system in regex bm25 jev; do
  for size in 500 1000 2000 4000 7598; do
    ../../src/.venv/bin/python -u run.py $system --sizes $size "$@" &
  done
done
for system in embedding rerank; do
  ../../src/.venv/bin/python -u run.py $system "$@" &
done
wait
