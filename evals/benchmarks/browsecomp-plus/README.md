# BrowseComp-Plus pilot

[BrowseComp-Plus](https://github.com/texttron/BrowseComp-Plus) (Chen et al., 2025, [arXiv 2508.06600](https://arxiv.org/abs/2508.06600))
asks BrowseComp's hard-to-find, easy-to-check questions over a fixed corpus of 100,195 human-verified documents
instead of the live web. It fits the sandbox, which has no web access. This pilot runs research-better against no
skill on 25 of its 830 questions.

## What runs as the benchmark runs it

- **Questions and answers**: the benchmark's own, decrypted with its `scripts_build_index/decrypt_dataset.py`.
- **Prompt**: `QUERY_TEMPLATE_NO_GET_DOCUMENT` of `search_agent/prompts.py`, the default of its Anthropic client.
- **Search tool**: its BM25 searcher and `search` tool (`searcher/tools.py`), served over MCP under its server name,
  with its defaults: the top 5 hits, each snippet cut to 512 tokens of the Qwen3-0.6B tokenizer, no `get_document`,
  over its pre-built BM25 index of the full corpus.
- **Judge prompt**: `GRADER_TEMPLATE` of `scripts_evaluation/evaluate_run.py`, read the way its `parse_judge_response`
  reads `correct: yes|no`.

## What differs

- **25 questions, not 830**: a seeded random sample (`subset.yaml`, written by `make_subset.py`, seed 101), for cost.
- **Agent**: Claude Code (`claude -p`) in the eval sandbox, with the search tool as an MCP server it connects to,
  instead of the benchmark's Anthropic API client. Claude Code's own tools, such as a shell, are also available;
  its web tools are not.
- **Judge model**: the subscription's `claude -p` on a different model from the agent's, instead of Qwen3-32B
  (README) or gpt-4.1 (paper). No API key is used.
- **Score**: a run passes when its reply has the benchmark's `Exact Answer:` line (a script check) and the judge
  finds the answer correct. The benchmark scores the judge alone; a reply with no answer line fails both.

## Data

The questions and answers must never appear as plain text online, and this repository is public: it holds only query
ids. Keep the data outside the repository, in a folder named by `BROWSECOMP_PLUS_DATA`:

```sh
export BROWSECOMP_PLUS_DATA=~/better-ai-eval-data/browsecomp-plus
git clone https://github.com/texttron/BrowseComp-Plus.git "$BROWSECOMP_PLUS_DATA/upstream"
cd "$BROWSECOMP_PLUS_DATA"
uvx --from 'huggingface_hub[cli]' hf download Tevatron/browsecomp-plus-indexes --repo-type=dataset --include='bm25/*' --local-dir ./indexes
uv run --no-project --with datasets python -I upstream/scripts_build_index/decrypt_dataset.py \
    --output data/browsecomp_plus_decrypted.jsonl --generate-tsv data/queries.tsv
```

The BM25 index takes 2.0 GB and the decrypted file, which also holds each query's documents, 2.1 GB; the search
server's image takes 760 MB. The search server's image
(`skill_evals/sandbox/browsecomp_plus/`) installs Java 21, Pyserini and the tokenizer when it is built; it runs on the
sandbox's internal network with no route out, and reads the index read-only.

## Running

From `evals/`:

```sh
uv run --frozen inspect eval browsecomp_plus.py --max-samples 6 --no-fail-on-error --log-dir logs/browsecomp-plus
uv run --frozen python -m tools.report logs/browsecomp-plus/*.eval --latest --pr \
    --priorities benchmarks/browsecomp-plus/priorities.yaml --chart chart.svg
```

`-T queries=820,785` runs some questions of the subset, and `-T condition=skill` one condition. The default timeout
is an hour per run.
